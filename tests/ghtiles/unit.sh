#!/usr/bin/env bash
# GitHub tiles, server side, from synthetic recorded replies (tests/ghtiles/make_fixtures.py): target parsing, the run
# and PR views (graph columns and needs edges, failures and test names up top, required checks), the ETag cache, one
# shared fetch however many pages ask, polling while it runs and stopping when it finishes, auto-open from the tracker
# poller (a run starting, a PR's checks starting, a merged PR's deploy run). No server, no network: runs here, niced.
set -euo pipefail
cd "$(dirname "$0")/../.."
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
nice -n19 python3 tests/ghtiles/make_fixtures.py "$T/fx" >/dev/null
mkdir -p "$T/live"; cp "$T/fx/running/"* "$T/live/"
TOKENBATON_HOME="$T/home" TOKENBATON_COPILOT_HOME="$T/copilot" TOKENBATON_BOARD_TEST=1 TOKENBATON_TMUX_SOCKET=ght-unit-none \
TOKENBATON_GHT_UNIT=1 TOKENBATON_GHT_FIXTURES="$T/live" TOKENBATON_GHT_EVERY=10 TOKENBATON_GHT_IDLE=45 FX="$T/fx" LIVE="$T/live" \
nice -n19 python3 - <<'PY'
import importlib.machinery, importlib.util, json, os, shutil, threading, time
L = importlib.machinery.SourceFileLoader("bw", "bin/tokenbaton-board-web")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
fails = []
ok = lambda c, msg, info="": (print(("PASS " if c else "FAIL ") + msg + ("" if c else f"  · {info}"[:400])), c or fails.append(msg))
FX, LIVE = os.environ["FX"], os.environ["LIVE"]
def state(s):
    for f in os.listdir(LIVE):
        if f.endswith(".json"): os.remove(os.path.join(LIVE, f))
    for f in os.listdir(os.path.join(FX, s)): shutil.copy(os.path.join(FX, s, f), LIVE)
def calls():
    try: return [l.split(" ", 1)[1] for l in open(os.path.join(LIVE, "calls.log")).read().splitlines()]
    except OSError: return []
def reset_calls():
    try: os.remove(os.path.join(LIVE, "calls.log"))
    except OSError: pass
RUN, PR = "acme/shop#run/7001", "acme/shop#pr/88"

# ── targets ──
T = lambda s: m.ght_target(s)[:2]
ok(T("https://github.com/acme/shop/actions/runs/7001") == (RUN, {}), "a run URL")
ok(T("https://github.com/acme/shop/actions/runs/7001/job/900003") == (RUN, {"sel": 900003}), "a job URL selects that job")
ok(T("https://github.com/acme/shop/actions/runs/7001/attempts/2") == (RUN, {}), "an attempt URL")
ok(T("https://github.com/acme/shop/pull/88") == (PR, {}) and T("https://github.com/acme/shop/pull/88/checks") == (PR, {"ghtab": "checks"}), "a PR URL, and its checks tab")
ok(T("acme/shop#run/7001")[0] == RUN and T("acme/shop#pr/88")[0] == PR and T("acme/shop#88")[0] == PR, "shorthand targets")
ok(T("<https://github.com/acme/shop/pull/88>.")[0] == PR, "brackets and a trailing full stop are dropped")
for bad in ("https://github.com/acme/shop/wiki/Home", "https://example.com/acme/shop/pull/1", "acme#run/1", "acme/shop#run/x", "", "javascript:alert(1)"):
    ok(m.ght_target(bad)[2] != "", f"refused: {bad!r}")
ok(m.ght_url(RUN) == "https://github.com/acme/shop/actions/runs/7001" and m.ght_url(PR) == "https://github.com/acme/shop/pull/88", "back to github.com")

# ── the run view, running ──
v = m.ght_build(RUN)
J = {j["name"]: j for j in v["jobs"]}
ok(v["kind"] == "run" and v["st"] == "in_progress" and not v["final"] and v["graph"], "running run: in progress, not final, graph from the workflow file", v["st"])
cols = {n: J[n]["col"] for n in J}
ok(cols == {"Check Skip Conditions": 0, "Detect Changes": 1, "Production Preflight": 1, "Build api": 2, "Build web": 2, "Build worker": 2,
            "Test API": 2, "Test Web": 2, "Deploy to Production": 3, "Post-Deploy Smoke Tests": 4, "Send Notification": 5}, "columns follow needs (matrix jobs matched by their name template)", cols)
need = lambda n: sorted(x["name"] for x in v["jobs"] if x["id"] in J[n]["needs"])
ok(need("Deploy to Production") == ["Build api", "Build web", "Build worker", "Production Preflight", "Test API", "Test Web"], "deploy's edges: every matrix job plus the others", need("Deploy to Production"))
ok(need("Send Notification") == ["Deploy to Production", "Post-Deploy Smoke Tests"] and need("Check Skip Conditions") == [], "notify's edges; the first job has none")
d = J["Deploy to Production"]
ok(d["st"] == "in_progress" and [s["st"] for s in d["steps"]][:4] == ["success", "success", "in_progress", "queued"] and d["steps"][2]["ended"] == 0,
   "steps with states; the running step has no end", [s["st"] for s in d["steps"]])
ok(J["Post-Deploy Smoke Tests"]["st"] == "queued" and v["probs"] == [], "queued jobs; no problems yet")
ok(all(isinstance(j["started"], int) for j in v["jobs"]) and J["Build web"]["ended"] - J["Build web"]["started"] == 320, "times are epoch seconds")
ok(m.ght_log_view(RUN, J["Deploy to Production"]["id"]).get("error"), "a log needs the target registered (only jobs in a view)")

# ── the ETag cache ──
reset_calls(); s0 = dict(m._ght_stats)
m.ght_get("repos/acme/shop/actions/runs/7001")
ok(m._ght_stats["304"] == s0["304"] + 1 and len(calls()) == 1, "a repeat is a 304 from GitHub, answered from the cache", (m._ght_stats, s0))
wf_calls = [c for c in calls() if "contents" in c]
m.ght_build(RUN); ok(not [c for c in calls() if "contents" in c], "the workflow file at a commit is read once")

# ── one fetch however many pages ask ──
m._ght.clear(); m._ght_etag.clear(); reset_calls(); m._ght_stats["fetches"] = 0
slow = m._ght_call
def lag(*a, **k):
    time.sleep(0.15); return slow(*a, **k)
m._ght_call = lag
outs = []
th = [threading.Thread(target=lambda: outs.append(m.ght_view(RUN))) for _ in range(6)]
[t.start() for t in th]; [t.join() for t in th]
m._ght_call = slow
ok(m._ght_stats["fetches"] == 1 and len(outs) == 6 and all(o.get("view") and o["ver"] == 1 for o in outs), "six pages at once: one fetch, all get the view", (m._ght_stats["fetches"], [o.get("ver") for o in outs]))
ok(len([c for c in calls() if c == "repos/acme/shop/actions/runs/7001"]) == 1, "and one call for the run", calls())
ok(m.ght_view(RUN, have=1).get("same") and "view" not in m.ght_view(RUN, have=1), "a page that has this version gets 'same', not the view again")
ok(m.ght_view(PR)["view"]["kind"] == "pr", "a PR target is its own shared entry")

# ── polling: due while running, idle when nobody looks, stopped when finished ──
e = m._ght[RUN.lower()]; now = time.time()
ok(not m.ght_due(e, now) and m.ght_due(e, now + 10.5), "running: due again after GHT_EVERY (10 s), not before")
e["seen"] = now - 50
ok(not m.ght_due(e, now + 11), "no page asked in GHT_IDLE: not polled")
e["seen"] = now
state("failed"); reset_calls()
n = m.ght_tick(now + 11)
ok(n == 2 and m._ght[RUN.lower()]["ver"] == 2 and m._ght[RUN.lower()]["view"]["final"], "a tick fetched both targets; the run finished: a new version, final", (n, m._ght[RUN.lower()]["ver"]))
v = m._ght[RUN.lower()]["view"]
p = v["probs"][0] if v["probs"] else {}
ok(v["st"] == "failure" and len(v["probs"]) == 1 and p.get("name") == "Post-Deploy Smoke Tests" and p.get("step") == "Run smoke suite", "the failing job and step up top", v["probs"])
ok([x["msg"] for x in p.get("notes", [])] == ["Smoke tests failed on green: 2 of 24 (checkout total, login redirect). Traffic stays on blue."], "its failure annotation (not 'exit code 1', not warnings)", p.get("notes"))
ok(any("test_checkout_total_matches_cart" in t for t in p.get("tests", [])) and any("test_login_redirects" in t for t in p.get("tests", [])), "the failing tests from its log", p.get("tests"))
reset_calls()
for k in range(5):
    m.ght_tick(now + 30 + k * 15)
ok(not [c for c in calls() if "7001" in c], "finished: the run is not fetched again", calls())
o = m.ght_view(RUN, force=True)
ok([c for c in calls() if c == "repos/acme/shop/actions/runs/7001"] and o["view"]["final"], "⟳ asks GitHub once more (a 304 here)")
lg = m.ght_log_view(RUN, p["job"])
ok(lg.get("lines") and lg["lines"][-1].startswith("05:43:") and any("error: Smoke tests failed" in l for l in lg["lines"]) and lg.get("err"), "log tail: to the last error, timestamps cut to the time, errors marked", lg.get("lines", [])[-3:])
ok(not any("\x1b" in l for l in lg["lines"]), "no terminal escapes in the log")
running_job = next(j for j in m.ght_build(RUN)["jobs"])
ok(m.ght_log_view(RUN, 123).get("error"), "a job of another run: refused")

# ── the PR view ──
pv = m._ght[PR.lower()]["view"]
req = [c for c in pv["checks"] if c["req"]]
ok(pv["state"] == "open" and len(req) == 1 and req[0]["name"] == "CI" and req[0]["st"] == "failure", "PR: the required check, red", req)
ok(all(c.get("target") == "acme/shop#run/7002" for c in pv["checks"] if c["run"]) and pv["checks"][1]["job"] == 800000, "each check run opens its run view, its job selected")
sc = [c for c in pv["checks"] if c["name"] == "ci/lint-report"]
ok(sc and sc[0]["st"] == "success" and not sc[0].get("target") and sc[0]["url"].startswith("https://ci.example.com"), "a status context links out")
ok(pv["slow"] and not pv["final"], "open PR, checks done: slow polling (GHT_SLOW), not stopped")
state("success"); m.ght_view(PR, force=True)
ok(m._ght[PR.lower()]["view"]["final"], "merged with checks done: stopped")

# ── auto-open ──
m.trackers(lambda d: d["trackers"].append({"id": "k1", "title": "deploy", "stages": [], "stage": "", "status": "on track", "note": "",
            "links": {"sessions": ["%5"], "tasks": [], "watches": [], "prs": ["https://github.com/acme/shop/pull/88"], "runs": ["https://github.com/acme/shop/actions/runs/7001"], "urls": []},
            "since": 1, "upd": time.time(), "upd_by": "copilot", "hist": []}))
m.panes_info = lambda: {"%5": {"cwd": os.environ["HOME"]}}
st0 = m.ght_stamp()
a = m.ght_on_track("run", "acme/shop#7001", None, {"status": "in_progress", "conclusion": "", "name": "Deploy to Production (Blue-Green)", "attempt": 1}, {"k1"})
ok(a and a["target"] == RUN and a["pids"] == ["%5"] and "started" in a["why"], "a linked run seen running opens its tile, in the linked session's tab", a)
ok(m.ght_stamp() != st0 and len(m.ght_opens()["items"]) == 1, "the open list's stamp changed (pages fetch the list)")
ok(m.ght_on_track("run", "acme/shop#7001", {"status": "in_progress", "attempt": 1}, {"status": "in_progress", "attempt": 1, "name": "x"}, {"k1"}) is None, "still running: not again")
ok(m.ght_on_track("run", "acme/shop#7001", {"status": "queued", "attempt": 1}, {"status": "in_progress", "attempt": 1, "name": "x"}, {"k1"}) is None, "queued → running: the same attempt, not again")
ok(m.ght_on_track("run", "acme/shop#7001", None, {"status": "completed", "conclusion": "success", "attempt": 1}, {"k1"}) is None, "a finished run doesn't open")
b = m.ght_on_track("run", "acme/shop#7001", {"status": "completed", "attempt": 1}, {"status": "in_progress", "attempt": 2, "name": "x"}, {"k1"})
ok(b and b["id"] != a["id"], "a re-run (attempt 2) opens it again")
c = m.ght_on_track("pr", "acme/shop#88", {"state": "OPEN", "checks": "green"}, {"state": "OPEN", "checks": "pending", "title": "Release"}, {"k1"})
ok(c and c["target"] == PR, "a linked PR's checks starting opens the PR tile")
reset_calls()
m.ght_on_track("pr", "acme/shop#88", {"state": "OPEN", "checks": "green"}, {"state": "MERGED", "checks": "green"}, {"k1"})
m.ght_merge_tick(time.time())
its = m.ght_opens()["items"]
dep = [x for x in its if x["target"] == RUN and "merged" in x["why"]]
ok(dep and dep[0]["pids"] == ["%5"], "merged: the deploy run on its merge commit opens", its[-1])
ok(not [x for x in its if "7003" in x["target"] or "7004" in x["target"]], "not other workflows, not runs on another branch")
m._ght_mw["acme/shop#88"]["next"] = 0; m.ght_merge_tick(time.time())
ok(len(m.ght_opens()["items"]) == len(its), "the merge watch opens each deploy run once")

# through the tracker poller itself
m.track_gh_fetch_run = lambda key: {"status": "in_progress", "conclusion": "", "name": "Deploy", "attempt": 3}
m.track_gh_fetch_prs = lambda keys, _one=False: {}
n0 = len(m.ght_opens()["items"])
m.track_gh_tick()
ok(len(m.ght_opens()["items"]) == n0 + 1 and m.ght_opens()["items"][-1]["target"] == RUN, "the tracker poller's tick opens a newly running linked run", m.ght_opens()["items"][-1])

# ── the copilot's card ──
card = m.cop_card({"do": "open", "kind": "gh", "target": "https://github.com/acme/shop/actions/runs/7001/job/900009"}, {})
ok(card.get("kind") == "gh" and card["target"] == RUN and card.get("sel") == 900009 and not card.get("invalid"), "a copilot open card: the canonical target, the job selected", card)
bad = m.cop_card({"do": "open", "kind": "gh", "target": "https://github.com/acme/shop/wiki"}, {})
ok(bad.get("invalid"), "an unknown GitHub page: an invalid card, says why", bad)
# ── phase 3: issues ──
state("failed"); m._ght_etag.clear()
ok(m.ght_target("https://github.com/acme/shop/issues/81")[0] == "acme/shop#issue/81" and m.ght_target("acme/shop#issue/81")[0] == "acme/shop#issue/81", "issue URLs and targets")
ok(m.ght_url("acme/shop#issue/81") == "https://github.com/acme/shop/issues/81", "an issue back to github.com")
iv = m.ght_build("acme/shop#issue/81")
ok(iv["kind"] == "issue" and iv["state"] == "open" and "5 cents" in iv["html"] and [l["name"] for l in iv["labels"]] == ["bug", "checkout"] and iv["milestone"] == "December" and iv["assignees"] == ["dev"],
   "issue: body as GitHub renders it, labels, milestone, assignees", {k: iv.get(k) for k in ("state", "labels", "milestone", "assignees")})
ok([x["num"] for x in iv["prs"]] == [88] and [x["k"] for x in iv["timeline"]] == ["comment", "ref", "ref", "event"], "linked PRs (not referencing issues); the timeline", iv["prs"])
ok(iv["slow"] and not iv["final"], "an issue is looked at every GHT_SLOW while a page shows it")
mv = m.ght_build("acme/shop#issue/88")
ok(mv["kind"] == "pr" and mv["moved"] == "acme/shop#pr/88", "an issue URL that is a PR shows the PR")

# ── phase 4: commits, compares, files at a ref ──
FXSHA = "5be4c2d0a1f3e9b8c7d6e5f4a3b2c1d0e9f8a7b6"
C = "acme/shop#commit/" + FXSHA
for u, want in [(f"https://github.com/acme/shop/commit/{FXSHA}", (C, {})), (f"https://github.com/acme/shop/pull/88/commits/{FXSHA[:10]}", ("acme/shop#commit/" + FXSHA[:10], {})),
                ("https://github.com/acme/shop/compare/main...feature/x", ("acme/shop#compare/main...feature/x", {})), ("https://github.com/acme/shop/compare/v1.2..v1.3?expand=1", ("acme/shop#compare/v1.2..v1.3", {})),
                ("https://github.com/acme/shop/blob/main/app/cart.py#L12-L20", ("acme/shop#blob/main/app/cart.py", {"ghtab": "L12-20"})), ("https://github.com/acme/shop/blob/release/2026-12/a%20b.md", ("acme/shop#blob/release/2026-12/a b.md", {})),
                ("https://github.com/acme/shop/tree/main/app/", ("acme/shop#blob/main/app", {})), ("acme/shop#compare/main...feature/x", ("acme/shop#compare/main...feature/x", {}))]:
    ok(m.ght_target(u)[:2] == want, f"target {u}", m.ght_target(u))
for u in ("https://github.com/acme/shop/tree/main", "https://github.com/acme/shop", "https://github.com/acme/shop/commit/xyz", "https://github.com/acme/shop/compare/main"):
    ok(not m.ght_target(u)[0], f"not a view (stays a link): {u}")
ok(m.ght_url("acme/shop#compare/main...feature/x") == "https://github.com/acme/shop/compare/main...feature/x" and m.ght_url("acme/shop#blob/main/app/cart.py") == "https://github.com/acme/shop/blob/main/app/cart.py", "back to github.com")
cv = m.ght_build(C)
ok(cv["kind"] == "commit" and cv["title"] == "fix: cart totals round to cents" and (cv["add"], cv["rm"], cv["nfiles"]) == (4, 1, 2) and cv["parents"] == ["c" * 40] and cv["final"], "commit: message, size, parent; final", {k: cv.get(k) for k in ("title", "add", "rm", "nfiles")})
ok("files" not in cv and [f["name"] for f in m.ght_files(C, 1)["files"]] == ["app/cart.py", "app/login.py"], "a commit's diffs come a page at a time, not in its view")
pv = m.ght_build("acme/shop#compare/main...feature/x")
ok(pv["kind"] == "compare" and (pv["ahead"], pv["ncommits"], pv["nfiles"], pv["add"]) == (2, 2, 3, 4) and [c["user"] for c in pv["commits"]] == ["dev", "Dev Person"] and pv["slow"], "compare: ahead, commits, files", pv.get("commits"))
ok(len(m.ght_files("acme/shop#compare/main...feature/x", 1)["files"]) == 3, "a compare's files")
rv = m.ght_build("acme/shop#blob/main/docs/README.md")
ok(rv["kind"] == "blob" and rv["ref"] == "main" and rv["path"] == "docs/README.md" and "<h1>Shop</h1>" in rv["html"] and rv["text"].startswith("# Shop"), "a README: its text and GitHub's HTML of it", rv.get("html", "")[:60])
dv = m.ght_build("acme/shop#blob/main/app")
ok([x["name"] for x in dv["dir"]] == ["cart.py", "templates", "auth.py"], "a folder lists its entries")
fv = m.ght_build("acme/shop#blob/main/app/cart.py")
ok(fv["text"].count("\n") == 39 and not fv["binary"] and not fv["html"] and not fv["final"], "a code file at a branch (looked at again; at a sha it's final)")
try:
    m.ght_build("acme/shop#blob/main/nope.py"); ok(False, "a missing file errors")
except LookupError:
    ok(True, "a missing file errors")

# ── phase 2: the PR page ──
state("failed"); m._ght_etag.clear()
v = m.ght_build(PR)
ok(v["kind"] == "pr" and v["checks"] and "<strong>2026-12-14</strong>" in v["html"], "PR page: checks and GitHub's rendered description", v.get("html", "")[:80])
ok((v["add"], v["rm"], v["files"], v["commits"]) == (120, 14, 3, 4) and v["labels"][0]["name"] == "release" and v["milestone"] == "December" and v["requested"] == ["carol"], "size, labels, milestone, requested reviewers")
ks = [x["k"] for x in v["timeline"]]
ok(ks == ["commits", "event", "comment", "review", "review", "ref"], "timeline: commits folded, a label, a comment, reviews, a reference", ks)
ok(v["timeline"][0]["n"] == 2 and v["timeline"][0]["first"] == "feat: cart totals", "two pushes in a row are one entry (first line of each message)", v["timeline"][0])
ok(v["reviews"] == {"dave": "changes_requested", "erin": "approved"}, "the latest review per reviewer", v["reviews"])
ok(v["timeline"][-1]["num"] == 81 and not v["timeline"][-1]["pr"], "a cross-reference from an issue")
f = m.ght_files(PR, 1)
ok([x["name"] for x in f["files"]] == ["app/cart.py", "app/login.py", "assets/logo.png"] and not f["more"], "files: one page")
ok(f["files"][1]["old"] == "app/auth.py" and f["files"][2]["nopatch"] and f["files"][0]["patch"].startswith("@@ -10,4"), "a rename, a binary without a diff, a patch")
ok(m.ght_files(RUN, 1).get("error"), "files only for a PR")
ok(m.ght_target("https://github.com/acme/shop/pull/88/files")[1] == {"ghtab": "files"} and m.ght_target("https://github.com/acme/shop/pull/88/checks")[1] == {"ghtab": "checks"}, "a PR's files or checks URL opens that tab")
ok(m.ght_img_ok("https://github.com/acme/shop/blob/design/captures/cart-after.png?raw=true") and m.ght_img_ok("https://private-user-images.githubusercontent.com/1/2.png?jwt=x"), "image proxy: repo images and GitHub's image hosts")
for bad in ("https://evil.example/x.png", "http://user-images.githubusercontent.com/x.png", "https://github.com/acme/shop/issues/1", "https://githubusercontent.com.evil.example/x.png", "javascript:x"):
    ok(not m.ght_img_ok(bad), f"image proxy refuses {bad}")
try:
    m.ght_img("https://evil.example/x.png"); ok(False, "ght_img refuses another host")
except ValueError:
    ok(True, "ght_img refuses another host")

print(f"\n{'all passed' if not fails else str(len(fails)) + ' failed'}")
raise SystemExit(1 if fails else 0)
PY

nice -n19 node tests/ghtiles/page.mjs
