#!/usr/bin/env bash
# three fixes found 2026-12-19 08:00 right after the owner-asks ledger shipped. No server, no network (git is local).
#  1) a project copilot's bare tracker id: its own listed tracker, else the visible one with that exact id (the k61
#     replay: tokenbaton's project copilot meant the main copilot's k61, not its own closed pa233-k61), else a named error
#  2) {"do": "ask", "id": "aN", ...} goes to the ledger only: no "a question needs a title" (the a7 replay), ledger
#     errors on that block's own ACTIONS line; a decision ask still needs its title and never reaches the ledger
#  3) proof as owner/repo@SHA, commit:SHA or a bare SHA, resolved in the holder's / project's repo (tokenbaton by default)
set -euo pipefail
cd "$(dirname "$0")/.."
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
git init -q "$T/app" && git -C "$T/app" remote add origin git@github.com:Org/app.git
git -C "$T/app" -c user.email=t@t -c user.name=t commit -q --allow-empty -m one
APP_SHA="$(git -C "$T/app" rev-parse HEAD)"
TOKENBATON_HOME="$T/home" TOKENBATON_COPILOT_HOME="$T/copilot" TOKENBATON_BOARD_TEST=1 TOKENBATON_TMUX_SOCKET=ids-unit-none \
  APP="$T/app" APP_SHA="$APP_SHA" T="$T" python3 - <<'PY'
import importlib.machinery, importlib.util, json, os, subprocess, time
L_ = importlib.machinery.SourceFileLoader("bw", "bin/tokenbaton-board-web")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L_)); L_.exec_module(m)
A, L = m.askstore, m.ASKS
fails = []
ok = lambda c, msg: (print(("PASS " if c else "FAIL ") + msg), c or fails.append(msg))
blk = lambda *a: "\n".join("```baton-action\n" + json.dumps(x) + "\n```" for x in a)
K = lambda i: next((k for k in m.trackers()["trackers"] if k["id"] == i), None)
APP, APP_SHA = os.environ["APP"], os.environ["APP_SHA"]
B = {"key": "tokenbaton-3a233", "rule": "~/Projects/tokenbaton", "name": "tokenbaton"}
m.pcops = lambda mut=None: [B]
PANES = {"%337": {"cwd": os.path.expanduser("~/Projects/tokenbaton")}, "%9": {"cwd": APP}}
m.panes_info = lambda *a, **k: PANES
m.pcop_mine = lambda ctx=None: {"%337"} if (ctx or m.cop_ctx()) else set()
m.sessions = lambda *a, **k: []
now = time.time()

# ── 1) tracker ids: the k61 replay (live data of 08:00) ──
def seed(d):
    d["trackers"] += [
        {"id": "pa233-k61", "title": "Option clicks logged as free-text, cards dropped", "stages": ["find", "fix", "tests", "live", "re-send list"],
         "stage": "re-send list", "status": "done", "cop": B["key"], "since": now - 3 * 86400, "upd": now - 2.5 * 86400,
         "ended": now - 2.5 * 86400, "links": {"sessions": ["%307"]}, "hist": []},
        {"id": "k61", "title": "Owner asks ledger (baton)", "stages": ["design note", "build", "live", "verified"], "stage": "live",
         "status": "on track", "since": now - 3600, "upd": now - 600, "links": {"sessions": ["%337"]}, "hist": []},
        {"id": "pa233-k49", "title": "ForgeDock lanes", "stages": ["pr", "merge"], "stage": "pr", "status": "waiting", "cop": B["key"],
         "since": now - 3600, "upd": now - 600, "links": {}, "hist": []},
        {"id": "k49", "title": "main's k49", "stages": [], "stage": "", "status": "on track", "since": now, "upd": now,
         "links": {"sessions": ["%337"]}, "hist": []},
        {"id": "k70", "title": "AlterLab deploy", "stages": ["ci", "live"], "stage": "ci", "status": "on track", "since": now,
         "upd": now, "links": {"sessions": ["%12"]}, "hist": []}]
m.trackers(seed)
with m.cop_in(B):
    snap = m.trackers_section(only=lambda k: k.get("cop", "") == B["key"] or bool(set(k["links"].get("sessions", [])) & {"%337"}))
    r = m.track_apply(blk({"do": "track", "id": "k61", "stage": "verified", "status": "done", "note": "live and verified"}))
ok(r[0]["op"] != "failed" and r[0]["id"] == "k61", f"k61 replay: bare k61 updates the main copilot's k61 ({r[0]})")
ok(K("k61")["stage"] == "verified" and K("k61")["status"] == "done", "k61 now at its own stage 'verified', done")
ok(K("pa233-k61")["stage"] == "re-send list" and K("pa233-k61")["upd"] < now - 86400, "its own closed pa233-k61 untouched")
ok("- k61 \"Owner asks ledger (baton)\"" in snap and "the main copilot's, linking your session; you may update it" in snap,
   "snapshot lists k61 exactly as it must be written, and whose it is")
ok("- pa233-k49 " in snap and "read-only for you: k49 means your own pa233-k49" in snap,
   "an own listed tracker shows its full id; a foreign one its bare id would shadow says so")
ok("pa233-k61" not in snap, "the closed own pa233-k61 isn't listed (so k61 can't mean it)")
with m.cop_in(B):
    r = m.track_apply(blk({"do": "track", "id": "k49", "stage": "merge"}))
ok(r[0]["id"] == "pa233-k49" and K("pa233-k49")["stage"] == "merge" and K("k49")["stage"] == "", "own listed tracker wins its bare id")
with m.cop_in(B):
    r = m.track_apply(blk({"do": "track", "id": "pa233-k49", "note": "full id"}))
ok(r[0]["id"] == "pa233-k49" and K("pa233-k49")["note"] == "full id", "full own id as listed works")
with m.cop_in(B):
    r = m.track_apply(blk({"do": "track", "id": "k70", "stage": "live"}))
ok(r[0]["op"] == "failed" and "matched tracker k70 “AlterLab deploy”, the main copilot's" in r[0]["error"]
   and "links none of your project's sessions" in r[0]["error"] and K("k70")["stage"] == "ci",
   f"a tracker it may not update: refused, naming it and why ({r[0].get('error')})")
with m.cop_in(B):
    r = m.track_apply(blk({"do": "track", "id": "k70", "title": "my own k70"}))
ok(r[0]["op"] == "tracking" and K("pa233-k70")["title"] == "my own k70" and K("k70")["title"] == "AlterLab deploy",
   "a new tracker with a title whose bare id an unseen tracker has: its own is made")
with m.cop_in(B):
    r = m.track_apply(blk({"do": "untrack", "id": "k61"}))
ok(r[0]["op"] == "failed" and "only its own copilot can untrack" in r[0]["error"] and K("k61"), "it can't untrack another copilot's")
with m.cop_in(B):
    r = m.track_apply(blk({"do": "track", "id": "k99", "title": "brand new"}))
ok(r[0]["id"] == "pa233-k99", "a brand-new id is still its own")
r = m.track_apply(blk({"do": "track", "id": "k61", "note": "main"}))
ok(r[0]["id"] == "k61" and K("k61")["note"] == "main", "the main copilot: ids as written")
L.mut(lambda d, e: [A._new(d, "w", {"kind": "filed"}, "copilot", "copilot", now) for _ in range(26)])
with m.cop_in(B):
    m.asks_bind_tracks(blk({"do": "track", "id": "k61", "ask": "a21"}))
ok(K("k61").get("ask") == "a21" and not K("pa233-k61").get("ask"), "binding a ledger line follows the same id rule")

# ── 2) do:ask with an aN id: the ledger only (the a7 replay) ──
L.mut(lambda d, e: A._find(d, "a7").update(holder="copilot:" + B["key"], cop=B["key"]))
a7 = {"do": "ask", "id": "a7", "state": "waiting", "until": "pr:RapierCraftStudios/ForgeDock#6945"}
q = {"do": "ask", "id": "q192", "title": "Merge #6945 now?", "options": ["yes", "no"]}
with m.cop_in(B):
    acts = m.cop_actions(blk(a7, q))
    notes = m.asks_apply(blk(a7, q))
ok(not any("needs a title" in str(c.get("invalid", "")) for c in acts), "a7 replay: no 'a question needs a title' card")
ok([c.get("q") for c in acts if c["do"] == "ask"] == ["pa233-q192"], "the decision ask in the same reply is still a question")
ok(len(notes) == 1 and notes[0]["id"] == "a7" and notes[0]["state"] == "waiting" and "ForgeDock#6945" in notes[0]["until"],
   f"a7 applied to the ledger, the decision ask never reaches it ({notes})")
ok(L.get("a7")["state"] == "waiting", "a7 is waiting")
acts = m.cop_actions(blk({"do": "ask", "id": "q5", "context": "no title"}))
ok(acts and acts[0].get("invalid") == "a question needs a title", "a real decision ask still needs its title")
ok(m.asks_is_ledger({"do": "ask", "split": "a3", "into": ["x", "y"]}) and m.asks_is_ledger({"do": "ask", "new": "x"})
   and not m.asks_is_ledger({"do": "ask", "id": "q1", "title": "t"}) and not m.asks_is_ledger({"do": "ask", "id": "ab12"}),
   "split / merge / new are ledger blocks; q1 and other ids are not")
bad = blk({"do": "ask", "id": "a7", "state": "waiting", "until": "pr:nonsense"},
          {"do": "ask", "id": "a8", "state": "done", "proof": "tokenbaton commit b727c3c5x on origin/main"})
with m.cop_in(B):
    acts = m.cop_actions(bad)
    m.asks_apply(bad)
    m.cop_log(ev="turn", actions=acts, msg="x", answer=bad)
    sec = m.cop_actions_section()
ok("ask a7 (ledger): FAILED: pr: needs owner/repo#N" in sec, "a bad until: the error on a7's own ACTIONS line")
ok("ask a8 (ledger): FAILED: proof 'tokenbaton commit b727c3c5x on origin/main' is not one I can check" in sec
   and "owner/repo@SHA" in sec, "a bad proof: the error on a8's line, with the forms it takes")
ok("needs a title" not in sec and "ask a7 (ledger): updated · waiting until PR" in sec, "no title error; the earlier update listed too")

# the rule widened (main copilot, 09:30): a line update with no options and no title is the ledger's too
for blk_, want, why in [
        ({"do": "ask", "id": "a25", "holder": "%9"}, True, "a25 holder update (AlterLab, 09:16)"),
        ({"do": "ask", "state": "waiting", "until": "time:+1h"}, True, "state + until, no id, no title"),
        ({"do": "ask", "id": "x1", "status": "doing"}, True, "status, no title"),
        ({"do": "ask", "id": "x2", "proof": "Org/app#3"}, True, "proof, no title"),
        ({"do": "ask", "id": "q3", "title": "Merge?", "state": "open"}, False, "a title: a question"),
        ({"do": "ask", "id": "q4", "options": ["yes", "no"], "holder": "%9"}, False, "options: a question")]:
    ok(m.asks_is_ledger(blk_) == want, f"routing: {why}")
with m.cop_in(B):
    acts = m.cop_actions(blk({"do": "ask", "id": "q4", "options": ["yes", "no"], "holder": "%9"}))
    notes = m.asks_apply(blk({"do": "ask", "id": "a25", "status": "needs you", "note": "owner picks"},
                             {"do": "ask", "id": "q4", "options": ["yes", "no"], "holder": "%9"}))
ok(acts and acts[0].get("invalid") == "a question needs a title", "a question with options and no title still needs its title")
ok(len(notes) == 1 and notes[0]["id"] == "a25" and L.get("a25")["state"] == "needs", "status maps to the line's state; the question isn't the ledger's")
with m.cop_in(B):
    acts = m.cop_actions(blk({"do": "ask", "state": "waiting", "until": "time:+1h"}))
    notes = m.asks_apply(blk({"do": "ask", "state": "waiting", "until": "time:+1h"}))
ok(acts == [] and notes[0]["op"] == "failed" and "no line" in notes[0]["error"], "a ledger update with no line id fails on its own line, never as a question")
with m.cop_in(B):                                # turns logged before the fix: the old misrouted card is not shown
    m.cop_log(ev="turn", actions=[{"do": "ask", "q": "pa233-a7", "title": "", "invalid": "a question needs a title"},
                                  {"do": "ask", "q": "pa233-q9", "title": "", "invalid": "a question needs a title"}], msg="x", answer="")
    sec = m.cop_actions_section()
ok("pa233-a7" not in sec and sec.count("couldn't run: a question needs a title") == 1, "old a7 misroute hidden; a real title-less question still shown")

# a21 replay: closed with a checked proof at 08:03 stays done (no re-close, a tick keeps it)
L.mut(lambda d, e: A._find(d, "a21").update(state="done", proof=[{"url": "https://github.com/RapierCraftStudios/tokenbaton/commit/b727c3c520aa1267bcadbd79a735c1d4b65c6209",
                                                                  "kind": "commit", "status": "ok", "t": now, "checked": now}]))
A.tick(L, lambda k, key: {"exists": True, "on_default": True} if k == "commit" else None, now + 60)
ok(L.get("a21")["state"] == "done" and L.get("a21")["proof"][-1]["status"] == "ok", "a21 stays done after a tick")

# ── 3) proof forms ──
ok(A.gh_key("Org/app@abc1234") == ("commit", "Org/app@abc1234"), "owner/repo@sha is a commit")
ok(A.bare_sha("commit:ABC1234") == "abc1234" and A.bare_sha("b727c3c") == "b727c3c" and not A.bare_sha("b727c3"), "commit:SHA and bare SHA")
ok(A.remote_repo("git@github.com:Org/app.git") == "Org/app" and A.remote_repo("https://github.com/Org/app") == "Org/app"
   and A.remote_repo("ssh://git@github.com/Org/app.git") == "Org/app", "remotes: ssh, https")
x = A.apply(L, {"id": "a9", "proof": "Org/app@" + APP_SHA[:9]}, "copilot")
ok(x["proof"] == "https://github.com/Org/app/commit/" + APP_SHA[:9], "owner/repo@sha → its commit URL")
L.mut(lambda d, e: A._find(d, "a10").update(holder="%9"))
x = m.askstore.apply(L, {"id": "a10", "state": "done", "proof": "commit:" + APP_SHA[:8]}, "copilot", lambda p: True, repo_dirs=m.asks_repo_dirs)
ok(x["proof"] == f"https://github.com/Org/app/commit/{APP_SHA}", f"commit:SHA in the holder session's repo, full sha ({x['proof']})")
here = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
repo = A.git_repo(".")[0]
if repo and here:                                  # a mirror without .git (the test runner's tests/on-runner copy) can't resolve
    x = m.askstore.apply(L, {"id": "a11", "state": "done", "proof": here[:7]}, "copilot", lambda p: True, repo_dirs=m.asks_repo_dirs)
    ok(repo.endswith("/tokenbaton") and x["proof"] == f"https://github.com/{repo}/commit/{here}",
       f"a bare sha on a main-copilot line → tokenbaton ({x['proof']})")
else:
    print("SKIP bare sha → tokenbaton: not run from a git checkout")
L.mut(lambda d, e: A._find(d, "a12").update(holder="copilot:" + B["key"], cop=B["key"]))
ok(m.asks_repo_dirs(L.get("a12"), "copilot:" + B["key"])[0] == os.path.expanduser("~/Projects/tokenbaton"), "a project line: its project's folder")
try:
    A.apply(L, {"id": "a13", "proof": "abc1234"}, "copilot", repo_dirs=lambda x, by: [os.environ["T"]])
    ok(False, "no repo: refused")
except ValueError as ex:
    ok("can't tell which repo" in str(ex) and "owner/repo@SHA" in str(ex), "no repo to resolve in: refused, saying how to write it")
# a82 / a241 / a271 replay: a commit of a repository with no GitHub remote was looked up in tokenbaton, and not found
NOTES = os.path.join(os.environ["T"], "notes")
g = lambda *a: subprocess.run(["git", "-C", NOTES, "-c", "user.name=t", "-c", "user.email=t@t", *a], capture_output=True, text=True, check=True).stdout.strip()
os.mkdir(NOTES); g("init", "-q", "-b", "main"); g("commit", "-q", "--allow-empty", "-m", "a note"); N1 = g("rev-parse", "HEAD")
g("checkout", "-q", "-b", "side"); g("commit", "-q", "--allow-empty", "-m", "two"); N2 = g("rev-parse", "HEAD")
dirs = lambda x, by: [APP, NOTES, "."]
res = lambda p: A.resolve_proof(p, {}, "copilot", dirs)
ok(res(N1[:8]) == f"local:{NOTES}@{N1}", "a commit only a local repository has: that one, not the first GitHub checkout")
ok(res(APP_SHA[:8]) == f"https://github.com/Org/app/commit/{APP_SHA}", "a commit the GitHub checkout has: its URL")
try:
    res("deadbeefdeadbeef"); ok(False, "a commit no checkout has: refused")
except ValueError as ex:
    ok("Org/app" in str(ex) and "owner/repo@SHA" in str(ex), f"a commit no checkout has: refused, naming where it looked ({ex})")
v = A.proof_verdict({"url": res(N1)}, m.asks_look)
ok(v[0] == "ok" and "local" in v[1] and "main branch" in v[1], f"on its main branch: proof, marked local ({v[1]})")
v = A.proof_verdict({"url": res(N2)}, m.asks_look)
ok(v[0] == "failed" and "not on its main branch" in v[1], "on a side branch only: no proof")
ok(A.proof_verdict({"url": f"local:{NOTES}@{'0' * 40}"}, m.asks_look)[0] == "failed", "a local commit that isn't there: no proof")
A.apply(L, {"id": "a13", "state": "done", "proof": N1}, "copilot", repo_dirs=dirs)
A.tick(L, lambda k, key: m.asks_look(k, key) if k == "local" else None, now + 60)      # no network
ok(L.get("a13")["state"] == "done" and L.get("a13")["proof"][-1]["kind"] == "local", "the line closes on a local commit")
v = A.proof_verdict({"url": "https://github.com/Org/app/commit/" + APP_SHA}, lambda k, key: {"exists": True, "on_default": True} if k == "commit" and key == "Org/app@" + APP_SHA else None)
ok(v[0] == "ok" and "on the default branch" in v[1], "a resolved commit is checked against the default branch")
ok("proof forms:" in m.COP_SYSTEM and "until forms:" in m.COP_SYSTEM and "owner/repo@SHA" in m.COP_SYSTEM, "the prompt lists proof and until forms")
if repo and here:
    r = subprocess.run(["bin/tokenbaton-asks", "done", "a14", here[:10], "--as", "%5"], capture_output=True, text=True,
                       env={**os.environ, "TOKENBATON_HOME": os.environ["TOKENBATON_HOME"]})
    ok(r.returncode == 0 and f"proof https://github.com/{repo}/commit/{here}" in r.stdout, f"CLI: bare sha resolved and shown ({r.stdout.strip()} {r.stderr.strip()})")
else:
    print("SKIP CLI bare sha: not run from a git checkout")

print(f"\n{'ALL PASS' if not fails else str(len(fails)) + ' FAILED'}")
raise SystemExit(1 if fails else 0)
PY
