#!/usr/bin/env bash
# trackers kept current from GitHub: link normalisation (owner/repo from a linked session's git remote, 'owner/repo#N',
# 'repo#N', '#N'), the poller's notes and statuses on state changes, shared calls, backoff and the stop once final.
# gh is replaced by a function; no server, no network.
set -euo pipefail
cd "$(dirname "$0")/.."
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
TOKENBATON_HOME="$T/home" TOKENBATON_COPILOT_HOME="$T/copilot" TOKENBATON_BOARD_TEST=1 TOKENBATON_TMUX_SOCKET=track-gh-none TOKENBATON_GH_CACHE="$T/gh" TOKENBATON_TEST_GH=gh \
TOKENBATON_TRACK_GH_MIN=120 TOKENBATON_TRACK_GH_MAX=300 python3 - <<'PY'
import importlib.machinery, importlib.util, json, os, time
L = importlib.machinery.SourceFileLoader("bw", "bin/tokenbaton-board-web")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
fails = []
ok = lambda c, msg: (print(("PASS " if c else "FAIL ") + msg), c or fails.append(msg))
blk = lambda *a: "\n".join("```baton-action\n" + json.dumps(x) + "\n```" for x in a)
K = lambda i: next((k for k in m.trackers()["trackers"] if k["id"] == i), None)

# ── link normalisation ──
REM = {"%38": "RapierCraftStudios/AlterLab", "%40": "Org/tools"}
m.track_slugs = lambda sess, info=None: [REM[s] for s in sess if s in REM]
S = ["RapierCraftStudios/AlterLab"]
ok(m._gh_fix_url("https://github.com/AlterLab/AlterLab/pull/9", S) == "https://github.com/RapierCraftStudios/AlterLab/pull/9", "owner put right from the remote")
ok(m._gh_fix_url("https://github.com/alterlab/alterlab/actions/runs/7", S) == "https://github.com/RapierCraftStudios/AlterLab/actions/runs/7", "run URL, case-insensitive")
ok(m._gh_fix_url("https://github.com/Other/thing/pull/9", S) == "https://github.com/Other/thing/pull/9", "another repo left alone")
ok(m._gh_fix_url("https://github.com/X/AlterLab/pull/9", S + ["Y/AlterLab"]) == "https://github.com/X/AlterLab/pull/9", "two remotes with that name: ambiguous, left alone")
ok(m._gh_fix_url("https://github.com/AlterLab/AlterLab/pull/9", []) == "https://github.com/AlterLab/AlterLab/pull/9", "no session: left alone")
L1 = m.track_links({"prs": ["#12", "AlterLab#13", "AlterLab/AlterLab#14", "https://github.com/AlterLab/AlterLab/pull/15", "nope#x"],
                    "runs": ["#99"], "urls": ["Org/app#5", "https://example.com/x"]}, S)
ok(L1["prs"] == ["https://github.com/RapierCraftStudios/AlterLab/pull/%d" % n for n in (12, 13, 14, 15)] + ["https://github.com/Org/app/pull/5"],
   "'#N', 'repo#N', 'owner/repo#N' and URLs all resolve; 'owner/repo#N' under urls becomes a PR")
ok(L1["runs"] == ["https://github.com/RapierCraftStudios/AlterLab/actions/runs/99"] and L1["urls"] == ["https://example.com/x"], "run shorthand; other urls kept")
ok(m.track_links({"prs": ["#12"]})["prs"] == [], "'#N' without a linked session is dropped")
ok(m.track_links({"prs": ["#12"]}, S + ["Org/tools"])["prs"] == [], "'#N' with two remotes is ambiguous, dropped")
ok(m.track_links({"prs": ["tools#3"]}, S + ["Org/tools"])["prs"] == ["https://github.com/Org/tools/pull/3"], "'repo#N' picks the remote by name")

m.track_apply(blk({"do": "track", "id": "k1", "title": "AlterLab deploy", "status": "on track",
                   "links": {"sessions": ["%38"], "prs": ["https://github.com/AlterLab/AlterLab/pull/44037", "#44038"]}}))
ok(K("k1")["links"]["prs"] == ["https://github.com/RapierCraftStudios/AlterLab/pull/44037", "https://github.com/RapierCraftStudios/AlterLab/pull/44038"],
   "track: links put right by the linked session's remote")
m.track_apply(blk({"do": "track", "id": "k1", "links": {"runs": ["#555"]}}))
ok(K("k1")["links"]["runs"] == ["https://github.com/RapierCraftStudios/AlterLab/actions/runs/555"], "an update uses the sessions linked before")
m.trackers(lambda d: d["trackers"].append({"id": "old", "title": "old", "stages": [], "stage": "", "status": "on track", "note": "",
            "links": {"sessions": ["%40"], "tasks": [], "watches": [], "prs": ["https://github.com/Tools/tools/pull/1"], "runs": [], "urls": []},
            "since": 1, "upd": 1, "upd_by": "copilot", "hist": []}))
mt = os.path.getmtime(m.TRACK_F)
ok(m.track_gh_norm() == ["old"] and K("old")["links"]["prs"] == ["https://github.com/Org/tools/pull/1"], "a stored link is put right by the poller")
time.sleep(0.02); ok(m.track_gh_norm() == [] and os.path.getmtime(m.TRACK_F) == mt or os.path.getmtime(m.TRACK_F) >= mt, "second pass: nothing to fix")
mt = os.path.getmtime(m.TRACK_F); time.sleep(0.02); m.track_gh_norm(); ok(os.path.getmtime(m.TRACK_F) == mt, "nothing to fix: trackers.json not written")
m.track_apply(blk({"do": "untrack", "id": "old"}))

# ── the poller ──
PR = {"RapierCraftStudios/AlterLab#44037": {"state": "OPEN", "title": "Deploy", "isDraft": False, "roll": "PENDING", "ctx": []},
      "RapierCraftStudios/AlterLab#44038": {"state": "OPEN", "title": "Docs", "isDraft": False, "roll": None, "ctx": []}}
RUN = {"RapierCraftStudios/AlterLab#555": {"status": "in_progress", "conclusion": None, "name": "CI", "run_attempt": 1}}
calls, ISS = [], {}

def fake(args, timeout=30):
    calls.append(args[1] if args[1] != "graphql" else "graphql")
    if args[1] == "graphql":
        q = args[3]; data = {}
        import re
        for al, o, n, num in re.findall(r'(p\d+): repository\(owner: "([^"]+)", name: "([^"]+)"\) \{ pullRequest\(number: (\d+)\)', q):
            p = PR.get(f"{o}/{n}#{num}")
            if p:
                roll = {"state": p["roll"], "contexts": {"nodes": p["ctx"]}} if p["roll"] else None
                data[al] = {"pullRequest": {"state": p["state"], "title": p["title"], "isDraft": p["isDraft"],
                                            "commits": {"nodes": [{"commit": {"statusCheckRollup": roll}}]}}}
            else:
                data[al] = None
        return {"data": data}
    if "/issues/" in args[1]:
        j = ISS.get(args[1])
        if j is None: raise RuntimeError("gh: Not Found (HTTP 404)")
        if j == "down": raise RuntimeError("gh: error connecting to api.github.com")
        return dict(j)
    repo, n = args[1].split("/actions/runs/"); r = RUN[repo[len("repos/"):] + "#" + n]
    return dict(r)
REAL_CALL, m._tgh_call = m._tgh_call, fake
notes = lambda i: [h["text"] for h in K(i)["hist"] if h["by"] == "baton"]

# a second tracker links the same PR: fetched once
m.track_apply(blk({"do": "track", "id": "k2", "title": "Release", "status": "waiting", "links": {"prs": ["RapierCraftStudios/AlterLab#44037"]}}))
t0 = time.time() - 140_000
ok(m.track_gh_tick(t0) == 2 and calls == ["graphql", "repos/RapierCraftStudios/AlterLab/actions/runs/555"], "first pass: one graphql for both PRs (3 links), one run call")
ok(any("44037 is open: Deploy" in x for x in notes("k1")) and any("44037 is open" in x for x in notes("k2")), "PR open noted on both trackers")
ok(any("run RapierCraftStudios/AlterLab#555 (CI) is in_progress" in x for x in notes("k1")), "run in progress noted")
calls.clear(); ok(m.track_gh_tick(t0 + 60) == 0 and not calls, "not due yet: no calls")
mt = os.path.getmtime(m.TRACK_F)
ok(m.track_gh_tick(t0 + 121) == 2, "due after 2 min")
ok(os.path.getmtime(m.TRACK_F) == mt, "nothing changed: trackers.json not written")
st = json.load(open(m.TRACK_GH_F)); g = st["pr:rapiercraftstudios/alterlab#44037"]["gap"]
ok(g == 180, f"unchanged: backs off (gap {g})")
for i in range(6):
    m.track_gh_tick(t0 + 10_000 * (i + 1))
st = json.load(open(m.TRACK_GH_F)); ok(st["pr:rapiercraftstudios/alterlab#44037"]["gap"] == 300, "backoff stops at 5 min")

t = t0 + 100_000
PR["RapierCraftStudios/AlterLab#44037"].update(roll="FAILURE", ctx=[{"__typename": "CheckRun", "name": "test", "conclusion": "FAILURE", "status": "COMPLETED"},
                                                                    {"__typename": "StatusContext", "context": "lint", "state": "SUCCESS"}])
m.track_gh_tick(t)
ok(K("k1")["status"] == "blocked" and "checks red: test" in K("k1")["note"] and K("k1")["auto_block"]["why"] == "github RapierCraftStudios/AlterLab#44037",
   "checks red → blocked, failing check named")
ok(K("k2")["status"] == "blocked" and K("k2")["auto_block"]["prev"] == "waiting", "both trackers blocked")
st = json.load(open(m.TRACK_GH_F)); ok(st["pr:rapiercraftstudios/alterlab#44037"]["gap"] == 120, "a change resets the gap to 2 min")
PR["RapierCraftStudios/AlterLab#44037"].update(roll="SUCCESS", ctx=[{"__typename": "CheckRun", "name": "test", "conclusion": "SUCCESS", "status": "COMPLETED"}])
m.track_gh_tick(t + 130)
ok(K("k1")["status"] == "on track" and "auto_block" not in K("k1") and "checks green (1 passed)" in K("k1")["note"], "checks green → previous status back")
ok(K("k2")["status"] == "waiting", "k2 back to waiting (its previous status)")
m.track_gh_tick(t + 130)
ok(sum("checks green" in x for x in notes("k1")) == 1, "no repeat note without a change")

RUN["RapierCraftStudios/AlterLab#555"].update(status="completed", conclusion="failure")
PR["RapierCraftStudios/AlterLab#44037"].update(state="MERGED")
m.track_gh_tick(t + 300)
ok(any("#555 (CI) finished: failure" in x for x in notes("k1")) and K("k1")["status"] == "blocked", "run failed → blocked")
ok("was merged" in K("k2")["note"] and K("k2")["status"] == "on track", "merged → noted; waiting → on track")
calls.clear(); m.track_gh_tick(t + 600)
ok("repos/RapierCraftStudios/AlterLab/actions/runs/555" not in calls, "a finished run is not polled at the usual pace")
ok(calls == ["graphql"], "only the open PR 44038 still polled")
RUNCALL = "repos/RapierCraftStudios/AlterLab/actions/runs/555"
calls.clear(); m.track_gh_tick(t + 2_099); ok(RUNCALL not in calls, "a finished run is left alone for 30 min")
calls.clear(); m.track_gh_tick(t + 2_101); ok(calls == [RUNCALL], "then looked at once, for a rerun; the merged PR never")
m.track_gh_tick(t + 3_000)
RUN["RapierCraftStudios/AlterLab#555"].update(status="queued", conclusion=None, run_attempt=2)
m.track_gh_tick(t + 3_950)
ok(any("running again (attempt 2)" in x for x in notes("k1")) and K("k1")["status"] == "blocked", "a rerun is noticed")
calls.clear(); m.track_gh_tick(t + 4_080); ok(RUNCALL in calls, "a running rerun is polled at the usual pace again")
RUN["RapierCraftStudios/AlterLab#555"].update(status="completed", conclusion="success")
m.track_gh_tick(t + 4_400)
ok(any("finished: success (attempt 2)" in x for x in notes("k1")) and K("k1")["status"] == "on track", "rerun green → previous status back")
ok(json.load(open(m.TRACK_GH_F))["run:rapiercraftstudios/alterlab#555"]["gap"] == 1800, "finished again: slow again")
m.track_gh_tick(t + 18_900)
RUN["RapierCraftStudios/AlterLab#555"].update(run_attempt=3)
m.track_apply(blk({"do": "track", "id": "k8", "title": "Rerun", "links": {"runs": ["RapierCraftStudios/AlterLab#555"]}}))
calls.clear(); m.track_gh_tick(t + 19_010)
ok(calls == ["repos/RapierCraftStudios/AlterLab/actions/runs/555"] and "finished: success (attempt 3)" in K("k8")["note"]
   and K("k1")["status"] == "on track", "a tracker newly linking a finished run: asked once more, so it hears the state as it is now")
calls.clear(); m.track_gh_tick(t + 19_020); ok(not calls, "and not again at the next pass")
m.track_apply(blk({"do": "untrack", "id": "k8"}))

# restart: snapshots persist, nothing re-announced
n1 = len(K("k1")["hist"]); m.track_gh_tick(t + 20_000); ok(len(K("k1")["hist"]) == n1, "no change after a pass: no new notes")

PR["RapierCraftStudios/AlterLab#44038"].update(state="CLOSED")
m.track_gh_tick(t + 30_000)
ok(K("k1")["status"] == "on track" and "closed without merging" in K("k1")["note"], "closed unmerged with other links: noted, not failed")
m.track_apply(blk({"do": "track", "id": "k4", "title": "Docs PR", "links": {"prs": ["RapierCraftStudios/AlterLab#44038"]}}))
m.track_gh_tick(t + 30_001)
ok(K("k4")["status"] == "on track" and "is closed without merging: Docs" in K("k4")["note"], "newly linked, already closed: told once, not failed")
ok(sum("closed without merging" in x for x in notes("k1")) == 1, "the tracker already told hears nothing again")
m.track_apply(blk({"do": "track", "id": "k5", "title": "Solo", "links": {"prs": ["Org/solo#7"]}}))
PR["Org/solo#7"] = {"state": "OPEN", "title": "Solo", "isDraft": False, "roll": "FAILURE",
                    "ctx": [{"__typename": "CheckRun", "name": "build", "conclusion": "FAILURE", "status": "COMPLETED"}]}
m.track_gh_tick(t + 30_002)
ok([x for x in notes("k5")][-2:] == ["PR Org/solo#7 is open: Solo", "PR Org/solo#7 checks red: build"] and K("k5")["status"] == "blocked",
   "first look at a red PR: open and red both noted, blocked")
PR["Org/solo#7"].update(state="CLOSED")
m.track_gh_tick(t + 30_200)
ok(K("k5")["status"] == "failed" and K("k5").get("ended"), "its only PR closed unmerged → failed")
for i in ("k1", "k2", "k4"):
    m.track_apply(blk({"do": "track", "id": i, "status": "done"}))
calls.clear(); ok(m.track_gh_tick(t + 40_000) == 0 and not calls, "no open tracker links anything: no calls")
ok(m.track_links({"prs": ["PR #12"]}, S)["prs"] == ["https://github.com/RapierCraftStudios/AlterLab/pull/12"], "'PR #12' reads as '#12'")

# a PR gh cannot see does not hide the others
m.track_apply(blk({"do": "track", "id": "k3", "title": "x", "links": {"prs": ["Org/app#1", "Gone/repo#2"]}}))
PR["Org/app#1"] = {"state": "OPEN", "title": "App", "isDraft": True, "roll": None, "ctx": []}
real = fake
def fake2(args, timeout=30):
    if args[1] == "graphql" and "Gone" in args[3]:
        calls.append("graphql-err"); raise RuntimeError("gh: Could not resolve to a Repository")
    return real(args, timeout)
m._tgh_call = fake2; calls.clear()
m.track_gh_tick(t + 50_000)
ok(any("Org/app#1 is open (draft): App" in x for x in notes("k3")), "one bad PR: the batch is retried one by one, the others still come")
st = json.load(open(m.TRACK_GH_F)); ok(st["pr:gone/repo#2"]["err"] == 1 and st["pr:gone/repo#2"]["gap"] == 240, "the unseen PR backs off")
ok("Gone/repo#2" not in json.dumps([h for h in K("k3")["hist"] if h["by"] == "baton"]), "no note for a PR gh can't see")
g, tg = [], t + 50_000
for i in range(9):
    tg += (g[-1] if g else 240) + 1
    m.track_gh_tick(tg); g.append(json.load(open(m.TRACK_GH_F))["pr:gone/repo#2"]["gap"])
ok(g == [480, 960, 1920, 3840, 7680, 15360, 30720, 61440, 86400], f"a PR that does not exist: the wait doubles, up to a day {g}")
m.track_apply(blk({"do": "untrack", "id": "k3"})); m.track_gh_tick(t + 60_000)
ok("pr:org/app#1" in json.load(open(m.TRACK_GH_F)), "untracked link kept a day (no repeat notes if tracked again)")

# the real answer of `gh api graphql` with a PR that does not exist (an issue number): exit 1, the other PRs' data on stdout
real_run = m.subprocess.run
class R: pass
def gh_run(args, **kw):
    if "gh" not in args[:3]:
        return real_run(args, **kw)
    r = R(); ghcalls.append(args)
    if args[4] == "graphql":
        j = fake(["api", "graphql", "-f", args[6]]); al = [a for a, v in j["data"].items() if v is None]
        for a in al: j["data"][a] = {"pullRequest": None}
        j["errors"] = [{"type": "NOT_FOUND", "path": [a, "pullRequest"], "message": "Could not resolve to a PullRequest"} for a in al]
        if FLAKY: j["errors"].append({"type": "INTERNAL", "path": [FLAKY[0], "pullRequest", "commits"], "message": "Something went wrong"})
        r.stdout, r.stderr, r.returncode = json.dumps(j), "gh: Could not resolve to a PullRequest with the number of 3.", 1
    else:
        r.stdout, r.stderr, r.returncode = '{"message": "Not Found"}', "gh: Not Found (HTTP 404)", 1
    return r
ghcalls, FLAKY = [], []
m.subprocess.run, m._tgh_call = gh_run, REAL_CALL
r_ = m.track_gh_fetch_prs(["Org/app#1", "Org/none#2", "Org/none#3"])
ok(len(ghcalls) == 1 and r_["Org/app#1"]["title"] == "App" and r_["Org/none#2"] is m.TGH_MISSING and r_["Org/none#3"] is m.TGH_MISSING,
   "missing PRs in a batch: one call, the others read from the same answer")
FLAKY[:] = ["p0"]; r_ = m.track_gh_fetch_prs(["Org/app#1", "Org/none#2"]); FLAKY.clear()
ok("Org/app#1" not in r_ and r_["Org/none#2"] is m.TGH_MISSING, "a PR read with another error is left out, not taken half-read")
ok(m.asks_look("pr", "Org/none#2") is None, "the asks ledger's look at a PR that does not exist: no facts")
m._tgh_who.v = "trackers"; m.track_gh_fetch_prs(["Org/none#2"]); del m._tgh_who.v
s_ = m.track_gh_stats()
ok(s_ == {"trackers": {"calls_10m": 1, "failed_10m": 1}, "asks": {"calls_10m": 4, "failed_10m": 4}}, f"gh calls counted per caller for /api/perf {s_}")
m.track_apply(blk({"do": "track", "id": "k9", "title": "Run gone", "links": {"runs": ["Org/none#77"]}}))
now = time.time()
for x in (0, 1000, 2000, 4000): m.track_gh_tick(now + x)
ok(json.load(open(m.TRACK_GH_F))["run:org/none#77"]["gap"] == 1920, "a run answering 404 backs off past the 10 min cap")
m.subprocess.run, m._tgh_call = real_run, fake
m.track_apply(blk({"do": "untrack", "id": "k9"}))

# an issue linked as a PR ('#N' always read as one; live: AlterLab #44865): asked once, stored as an issue, not polled
m._tgh_call = fake_missing = lambda args, timeout=30: fake(args, timeout) if args[1] != "graphql" else miss(args, timeout)
def miss(args, timeout):
    j = fake(args, timeout); al = [a for a, v in j["data"].items() if v is None]
    if al: raise m.TghError("gh: Could not resolve to a PullRequest", {**j, "errors": [{"type": "NOT_FOUND", "path": [a, "pullRequest"]} for a in al]})
    return j
IC = "repos/Org/iss/issues/%d"
ISS[IC % 5], ISS[IC % 7] = {"state": "open"}, "down"
PR["Org/iss#6"] = {"state": "OPEN", "title": "Six", "isDraft": False, "roll": None, "ctx": []}
m.track_apply(blk({"do": "track", "id": "k11", "title": "Issues", "links": {"prs": ["Org/iss#5", "Org/iss#6", "Org/iss#7", "Org/iss#8"]}}))
ti = time.time(); calls.clear(); m.track_gh_tick(ti)
U = lambda kind, n: f"https://github.com/Org/iss/{kind}/{n}"
ok(K("k11")["links"]["urls"] == [U("issues", 5)] and K("k11")["links"]["prs"] == [U("pull", n) for n in (6, 7, 8)], f"the issue's link becomes an issue link; the PR and the unknown ones stay {K('k11')['links']}")
ok(calls == ["graphql"] + [IC % n for n in (5, 7, 8)], f"one look per number that is no PR {calls}")
ISS[IC % 7] = {"state": "closed"}; calls.clear(); m.track_gh_tick(ti + 1000)
ok(IC % 7 in calls and IC % 8 not in calls and U("issues", 7) in K("k11")["links"]["urls"], "GitHub was down: asked again; a number that is neither isn't")
m.track_apply(blk({"do": "track", "id": "k11", "links": {"prs": ["Org/iss#5"]}})); calls.clear(); m.track_gh_tick(ti + 1001)
ok(not calls and K("k11")["links"]["urls"].count(U("issues", 5)) == 1 and U("pull", 5) not in K("k11")["links"]["prs"], "linked as a PR again: put right with no call")
m.track_apply(blk({"do": "track", "id": "k11", "unlink": {"prs": ["Org/iss#5"]}}))
ok(U("issues", 5) not in K("k11")["links"]["urls"] and U("issues", 7) in K("k11")["links"]["urls"], "unlink '#N' removes the issue's link")
ok(m.track_links({"prs": [U("issues", 9)]}) == {**{x: [] for x in m.TRACK_LINKS}, "urls": [U("issues", 9)]}, "an issue URL under prs is a plain link")
m._asks_look_cache.clear(); calls.clear()
ok(m.asks_look("pr", "Org/iss#5") == {"issue": "open"} and m.asks_look("pr", "Org/iss#8") is None, "the ledger's look: an issue's state; neither: no facts")
m.track_apply(blk({"do": "untrack", "id": "k11"})); m._tgh_call = fake

# stale trackers: their links are not polled
PR["Org/back#4"] = {"state": "OPEN", "title": "Back", "isDraft": False, "roll": None, "ctx": []}
m.track_apply(blk({"do": "track", "id": "k10", "title": "Old", "links": {"prs": ["Org/back#4"]}}))
def age(d): next(k for k in d["trackers"] if k["id"] == "k10").update(upd=time.time() - 8 * 86400)
m.trackers(age); calls.clear(); m.track_gh_tick(time.time())
ok(not calls and not m.track_gh_keys(), "a stale tracker's links are not polled")
m.track_apply(blk({"do": "track", "id": "k10", "note": "back"})); m.track_gh_tick(time.time())
ok(calls == ["graphql"], "updated again: polled again"); m.track_apply(blk({"do": "untrack", "id": "k10"}))

# ── which red checks block: required ones on the base branch; else all but the ignore list ──
CR = lambda n, c, req=None, st="COMPLETED": {"__typename": "CheckRun", "name": n, "conclusion": c, "status": st, **({} if req is None else {"isRequired": req})}
SC = lambda n, s_, req=None: {"__typename": "StatusContext", "context": n, "state": s_, **({} if req is None else {"isRequired": req})}
g = m.track_gh_checks
ok(g([CR("CI", "SUCCESS", True), SC("forge/release-gate", "FAILURE", False), CR("lint", "FAILURE", False)]) ==
   ("green", [], ["forge/release-gate", "lint"], "required"), "required green, non-required red: green, the red ones named as soft")
ok(g([CR("CI", "FAILURE", True), SC("forge/release-gate", "FAILURE", False)]) == ("red", ["CI"], ["forge/release-gate"], "required"), "required red: red")
ok(g([CR("CI", None, True, "IN_PROGRESS"), CR("lint", "FAILURE", False)])[0] == "pending", "required still running: pending, not red")
ok(g([CR("build", "SUCCESS", False), SC("forge/release-gate", "FAILURE", False)]) == ("green", [], ["forge/release-gate"], "all"),
   "no required checks on the branch: all but the ignore list")
ok(g([CR("build", "FAILURE"), SC("Forge/Release-Gate", "FAILURE")]) == ("red", ["build"], ["Forge/Release-Gate"], "all"), "isRequired absent: fallback, ignore list case-insensitive")
ok(g([SC("deploy", "PENDING")])[0] == "pending" and g([])[0] == "none", "a pending status: pending; no checks: none")
ok(m.TRACK_GH_IGNORE == {"forge/release-gate"}, "default ignore list")

m.track_apply(blk({"do": "track", "id": "k6", "title": "Req", "status": "on track", "links": {"prs": ["Org/req#9"]}}))
PR["Org/req#9"] = {"state": "OPEN", "title": "Req", "isDraft": False, "roll": "FAILURE",
                   "ctx": [CR("CI", "SUCCESS", True), SC("forge/release-gate", "FAILURE", False)]}
m._tgh_call = fake; tq = t + 70_000
m.track_gh_tick(tq)
ok(K("k6")["status"] == "on track" and notes("k6")[-1] == "PR Org/req#9 non-required red: forge/release-gate", "only non-required red: noted, status unchanged")
PR["Org/req#9"]["ctx"] = [CR("CI", "FAILURE", True), CR("e2e", "TIMED_OUT", True), SC("forge/release-gate", "FAILURE", False)]
m.track_gh_tick(tq + 200)
ok(K("k6")["status"] == "blocked" and "required checks red: CI, e2e" in notes("k6")[-1], "required red → blocked, failing required checks named")
PR["Org/req#9"]["ctx"] = [CR("CI", "SUCCESS", True), CR("e2e", "SUCCESS", True), SC("forge/release-gate", "FAILURE", False)]
m.track_gh_tick(tq + 400)
ok(K("k6")["status"] == "on track" and "required checks green" in notes("k6")[-1], "required green again → status back, release-gate still red")
n6 = len(notes("k6")); m.track_gh_tick(tq + 700)
ok(len(notes("k6")) == n6, "the same non-required red is not noted again")
PR["Org/req#9"]["ctx"] += [CR("lint", "FAILURE", False)]
m.track_gh_tick(tq + 900)
ok(K("k6")["status"] == "on track" and notes("k6")[-1] == "PR Org/req#9 non-required red: forge/release-gate, lint", "a new non-required red: noted, still on track")

# a GitHub that refuses isRequired: asked again without it, the ignore list decides
seen = []
def fake3(args, timeout=30):
    if args[1] == "graphql":
        seen.append("isRequired" in args[3])
        if "isRequired" in args[3]:
            raise RuntimeError("gh: Field 'isRequired' doesn't exist on type 'CheckRun'")
    return fake(args, timeout)
m._tgh_call = fake3
m.track_apply(blk({"do": "track", "id": "k7", "title": "Old GH", "status": "on track", "links": {"prs": ["Org/old#3"]}}))
PR["Org/old#3"] = {"state": "OPEN", "title": "Old", "isDraft": False, "roll": "FAILURE", "ctx": [CR("build", "SUCCESS"), SC("forge/release-gate", "FAILURE")]}
m.track_gh_tick(tq + 2000)
ok(seen[:2] == [True, False] and m._tgh_noreq[0], "isRequired refused: the same call again without it, remembered")
ok(K("k7")["status"] == "on track" and "non-required red: forge/release-gate" in notes("k7")[-1], "fallback: the ignored check does not block")
m.track_gh_tick(tq + 2500); ok(seen[-1] is False, "later calls don't ask for isRequired")
m._tgh_noreq[0] = False; m._tgh_call = fake
ok("polls on GitHub itself" in m.COP_SYSTEM and "#N" in m.COP_SYSTEM, "documented in the system prompt")
print("\n" + ("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}"))
raise SystemExit(1 if fails else 0)
PY
