#!/usr/bin/env python3
"""a goal marked done stays done: no spawn, retry or reassign afterwards (approved by hand or not), its pending cards
cancelled and gone from the Decisions tray, task_status still applied, "kept open" only for the session's own worktree
and HEAD, and no respawn of a task whose last 2 sessions found nothing to do.   nice -n19 python3 tests/goal-done.py"""
import importlib.machinery, importlib.util, json, os, subprocess, sys, tempfile, time, types

T = tempfile.mkdtemp(prefix="baton-goaldone-test-")
os.environ["TOKENBATON_HOME"] = os.path.join(T, "home")
os.environ["TOKENBATON_COPILOT_HOME"] = os.path.join(T, "copilot")
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


S = {p: types.SimpleNamespace(id=p, state="idle", since=None, draft="", title=p, body=[]) for p in ("%1", "%2", "%3")}
bw.sessions = lambda fresh=False: list(S.values())
bw.find = lambda pid: S.get(pid)
bw.panes_info = lambda: {p: {"cwd": T, "npanes": 1} for p in S}
bw.goal_notice = lambda gid, text: None
bw.TEST_MODE = False
spawned = []
bw.start_session = lambda req, cop=None, t0=None: (spawned.append(req), {"id": f"%{100 + len(spawned)}"})[1]
bw.board.tmux = lambda *a: "test" if a and a[0] == "list-sessions" else ""
bw.meta_update = lambda *a, **k: None
ST = {"paused": False, "quiet": False}
bw.auto_quiet = lambda st: False


def seed(goals):
    os.makedirs(bw.COP_DIR, exist_ok=True)
    json.dump({"seq": len(goals), "goals": goals}, open(bw.GOALS_F, "w"))


def goal(gid, status="active", tasks=(), sessions=()):
    return {"id": gid, "title": gid, "text": "", "status": status, "created": 0, "started": time.time(), "limits": dict(bw.GOAL_DEFAULT),
            "tasks": [dict(t) for t in tasks], "sessions": [dict(s) for s in sessions], "log": [], "cop_cost": 0.0}


print("== a done goal never spawns, retries or reassigns again")
seed([goal("g1", "done", [{"id": "s1", "status": "running", "attempts": 1, "owner": "%1"}], [{"pid": "%1", "task": "s1"}]),
      goal("g2", "active", [{"id": "v1", "status": "pending", "attempts": 0}], [{"pid": "%2", "task": "v1"}])])
cards = [{"do": "spawn", "goal": "g1", "task": "s1", "prompt": "x"}, {"do": "spawn_many", "goal": "g1", "items": [{"task": "s1"}]},
         {"do": "retry", "goal": "g1", "task": "s1", "to": "%1", "text": "again"}, {"do": "reassign", "goal": "g1", "task": "s1"},
         {"do": "send", "goal": "g1", "to": "%1", "text": "x"}, {"do": "answer", "goal": "g1", "to": "%1", "key": "1"},
         {"do": "goal_done", "goal": "g1", "report": "again"}]
for c in cards:
    for manual in (False, True):
        why = bw.goal_block(c, ST, manual=manual)
        check(f"{c['do']} on done g1 refused ({'by hand' if manual else 'automatic'})", "g1 is done" in why, why)
check("stop on a done goal's session still allowed by hand", bw.goal_block({"do": "stop", "goal": "g1", "to": "%1"}, ST, manual=True) == "")
check("spawn on an active goal still allowed", bw.goal_block({"do": "spawn", "goal": "g2", "task": "v1"}, ST) == "",
      bw.goal_block({"do": "spawn", "goal": "g2", "task": "v1"}, ST))
bw.goal_ctl({"goal": "g2", "op": "stop"})
check("a stopped goal refuses spawns too", "g2 is stopped" in bw.goal_block({"do": "spawn", "goal": "g2", "task": "v1"}, ST, manual=True))

print("== every approve path runs through goal_run's own check (a question pick, auto mode, batch)")
seed([goal("g1", "done", [{"id": "s1", "status": "running", "attempts": 1, "owner": "%1"}], [{"pid": "%1", "task": "s1"}])])
n0 = len(spawned)
for c in cards[:4]:
    for run in (lambda c: bw.goal_run(c, manual=True), bw.aa_run_card, lambda c: bw.cop_pick_run(c, "q1", "Yes")):
        try:
            r = run(dict(c))
        except ValueError as ex:
            r = "refused: " + str(ex)
        check(f"{c['do']} on done g1 refused via {getattr(run, '__name__', 'run')}", "g1 is done" in r, r)
check("nothing started", len(spawned) == n0, spawned[n0:])
check("goal_done on a done goal through goal_run: a no-op, not an error",
      "already done" in bw.goal_run({"do": "goal_done", "goal": "g1", "report": "x"}))

print("== goal_done twice: the second changes nothing")
seed([goal("g3", "active", [{"id": "a", "status": "running"}], [])])
check("first goal_done finishes it", bw.goal_run({"do": "goal_done", "goal": "g3", "report": "r1"}) == "goal done")
e1 = bw.goal_get("g3")["ended"]
time.sleep(0.01)
r2 = bw.goal_run({"do": "goal_done", "goal": "g3", "report": "r2"})
g3 = bw.goal_get("g3")
check("second goal_done: already done, no new ended, report kept", "already done" in r2 and g3["ended"] == e1 and g3["report"] == "r1", (r2, g3))
check("one 'goal done' line in the log", sum(1 for e in g3["log"] if e["text"] == "goal done") == 1, g3["log"])

print("== finishing cancels its automatic cards and drops its wakes")
seed([goal("g4", "active", [{"id": "s1", "status": "running"}], [{"pid": "%1", "task": "s1"}]), goal("g5", "active")])
bw.auto_feed(lambda f: f["wakes"].append({"id": 1, "t": time.time(), "actions": [
    {"do": "spawn", "goal": "g4", "task": "s1", "auto": "queued", "due": time.time() + 60},
    {"do": "retry", "goal": "g4", "task": "s1", "to": "%1", "auto": "page", "due": time.time() + 60},
    {"do": "close", "goal": "g4", "to": "%1", "auto": "queued", "due": time.time() + 60},
    {"do": "spawn", "goal": "g5", "task": "x", "auto": "queued", "due": time.time() + 60}]}))
with bw._auto_lock:
    bw._auto_q[:] = [{"t": 1, "kind": "gact", "goal": "g4"}, {"t": 1, "kind": "gact", "goal": "g5"}, {"t": 1, "kind": "idle", "id": "%3"}]
bw.goal_finish("g4", "done")
A = bw.auto_feed()["wakes"][-1]["actions"]
check("g4's queued spawn and page retry cancelled", [a["auto"] for a in A[:2]] == ["cancelled", "cancelled"] and all(a.get("dismissed") for a in A[:2]), A)
check("g4's close card (cleanup) and g5's spawn untouched", A[2]["auto"] == "queued" and A[3]["auto"] == "queued", A)
check("g4's wakes dropped, others kept", [e.get("goal") for e in bw._auto_q] == ["g5", None], bw._auto_q)
bw.auto_execute()
check("auto_execute never runs a cancelled card", not any(r.get("prompt") == "x" for r in spawned))

print("== task_status applies to done goals")
seed([goal("g6", "done", [{"id": "s1", "status": "running", "owner": "%1"}, {"id": "s2", "status": "pending"}],
           [{"pid": "%9", "task": "s1"}, {"pid": "%1", "task": "s1"}])])
reply = ('```baton-action\n{"do": "task_status", "goal": "g6", "task": "s1", "status": "done", "note": "nothing to do: already live on main"}\n```\n'
         '```baton-action\n{"do": "task_status", "goal": "g6", "task": "s2", "status": "done"}\n```\n'
         '```baton-action\n{"do": "task_status", "goal": "g6", "task": "zz", "status": "done"}\n```\n'
         '```baton-action\n{"do": "goal_plan", "goal": "g6", "tasks": [{"id": "n1", "text": "new"}]}\n```')
notes = bw.goal_apply(reply, False)
g6 = bw.goal_get("g6")
check("task_status done sticks on a done goal", [t["status"] for t in g6["tasks"]] == ["done", "done"], g6["tasks"])
check("its note kept", g6["tasks"][0].get("note", "").startswith("nothing to do"), g6["tasks"][0])
check("a noop note marks the owner's session, not the older one", g6["sessions"][1].get("noop") and not g6["sessions"][0].get("noop"), g6["sessions"])
check("an unknown task is reported failed", any(n["op"] == "failed" and "zz" in n["error"] for n in notes), notes)
check("goal_plan on a done goal still refused", [t["id"] for t in g6["tasks"]] == ["s1", "s2"] and any(n["op"] == "failed" and n["goal"] == "g6" and "open goal" in n["error"] for n in notes), notes)

print("== no respawn after 2 sessions that found nothing to do")
seed([goal("g7", "active", [{"id": "v3", "status": "running", "attempts": 2}, {"id": "v4", "status": "pending"}],
           [{"pid": "%7", "task": "v3", "last": "Nothing to do: release B is already live on be970ab."},
            {"pid": "%8", "task": "v3", "noop": True}, {"pid": "%9", "task": "v4", "noop": True}])])
for c in ({"do": "spawn", "goal": "g7", "task": "v3"}, {"do": "reassign", "goal": "g7", "task": "v3"},
          {"do": "spawn_many", "goal": "g7", "items": [{"task": "v4"}, {"task": "v3"}]}):
    why = bw.goal_block(c, ST, manual=True)
    check(f"{c['do']} of v3 refused even by hand", "v3" in why and "nothing to do" in why, why)
check("v4 (only one noop session) may run", bw.goal_block({"do": "spawn", "goal": "g7", "task": "v4"}, ST) == "",
      bw.goal_block({"do": "spawn", "goal": "g7", "task": "v4"}, ST))
check("noop words", all(bw.NOOP_RE.search(x) for x in ("Nothing to do, already live", "It is already deployed", "no changes needed")))
check("not noop", not any(bw.NOOP_RE.search(x) for x in ("Done: merged 4ea6253 and deployed", "tests pass; pushed", "what to do next?")))
tp = os.path.join(T, "t.jsonl")
with open(tp, "w") as f:
    f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "working on it"}]}}) + "\n")
    f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "Nothing to do: v3 is already live."}]}}) + "\n")
    f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {}}]}}) + "\n")
    f.write(json.dumps({"type": "user", "message": {"content": "ok"}}) + "\n")
check("last words read from a transcript", bw.transcript_last_said(tp) == "Nothing to do: v3 is already live.", bw.transcript_last_said(tp))

print("== kept open: only the session's own worktree and HEAD")
def git(d, *a):
    return subprocess.run(["git", "-C", d, *a], capture_output=True, text=True, check=True, env={**os.environ,
                          "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}).stdout.strip()
R, shared, wt = os.path.join(T, "remote.git"), os.path.join(T, "shared"), os.path.join(T, "wt")
subprocess.run(["git", "init", "-q", "--bare", "-b", "main", R], check=True)
subprocess.run(["git", "clone", "-q", R, shared], check=True, capture_output=True)
open(os.path.join(shared, "a"), "w").write("1")
git(shared, "add", "a"); git(shared, "commit", "-qm", "one"); git(shared, "push", "-q", "-u", "origin", "main")
git(shared, "checkout", "-qb", "feat/voice-dictation"); open(os.path.join(shared, "b"), "w").write("old")
git(shared, "add", "b"); git(shared, "commit", "-qm", "old voice work"); git(shared, "checkout", "-q", "main")
open(os.path.join(shared, "a"), "w").write("2"); git(shared, "stash", "push", "-qm", "someone else's")
check("the old check is fooled by another branch and the stash", "feat/voice-dictation" in bw.git_unsaved(shared) and "stash" in bw.git_unsaved(shared))
check("own check: clean main in the shared checkout is not at risk", bw.git_own_unsaved(shared) == "", bw.git_own_unsaved(shared))
git(shared, "worktree", "add", "-q", "--detach", wt, "main")
check("own check: a detached worktree on pushed main is not at risk", bw.git_own_unsaved(wt) == "", bw.git_own_unsaved(wt))
open(os.path.join(wt, "a"), "w").write("3")
check("own check: uncommitted changes in its worktree count", bw.git_own_unsaved(wt) == "uncommitted changes", bw.git_own_unsaved(wt))
git(wt, "commit", "-qam", "mine")
check("own check: an unpushed commit on its own HEAD counts", "unpushed commits on a detached HEAD" in bw.git_own_unsaved(wt), bw.git_own_unsaved(wt))
open(os.path.join(shared, "c"), "w").write("x"); git(shared, "add", "c"); git(shared, "commit", "-qm", "ahead")
check("own check: ahead of its upstream counts", "1 unpushed commit(s) on main" in bw.git_own_unsaved(shared), bw.git_own_unsaved(shared))
check("not a git folder", "not a git folder" in bw.git_own_unsaved(T))

print("== goal_finish keeps open only sessions with their own unsaved work")
git(shared, "reset", "-q", "--hard", "origin/main")
seed([goal("g8", "active", [], [{"pid": "%1", "task": "s1"}, {"pid": "%2", "task": "s2"}])])
bw.panes_info = lambda: {"%1": {"cwd": shared, "npanes": 1}, "%2": {"cwd": wt, "npanes": 1}}
arch = []
bw.meta_update = lambda pid, **k: arch.append(pid) if k.get("archived") else None
bw.goal_finish("g8", "ok")
kept = [e["text"] for e in bw.goal_get("g8")["log"] if e["text"].startswith("kept open")]
check("the shared checkout's session is archived despite the old branch and stash", arch == ["%1"], arch)
check("the worktree with its own unpushed commit is kept open", len(kept) == 1 and "%2" in kept[0] and "voice" not in kept[0], kept)

print("== Decisions tray: a done goal's cards expire")
seed([goal("g9", "done"), goal("g10", "active")])
now = time.time()
with open(bw.COP_LOG, "a") as f:
    f.write(json.dumps({"t": now - 60, "ev": "turn", "actions": [
        {"do": "spawn", "goal": "g9", "task": "s1", "prompt": "p", "name": "Live switch"},
        {"do": "spawn_many", "goal": "g9", "items": [{"task": "s2"}]},
        {"do": "spawn", "goal": "g10", "task": "t1", "prompt": "p", "name": "Other"}]}) + "\n")
d = bw.decisions_build(sessions_now=[], now=now)
gs = [(i["card"].get("do"), i["card"].get("goal")) for i in d["items"]]
check("g9's spawn cards are gone from the tray, g10's stays", ("spawn", "g10") in gs and not any(g == "g9" for _, g in gs), gs)
g9 = [x for x in bw.ds().recent(0) if x["kind"] == "card" and x["body"].get("goal") == "g9"]
check("the copilot sees them as expired (the decision store)", len(g9) == 2 and all(x["status"] == "expired" and x["reason"] == "goal g9 is done" for x in g9),
      [(x["id"], x["status"], x["reason"]) for x in g9])
bw.goal_finish("g10", "ok")
d = bw.decisions_build(sessions_now=[], now=now + 1)
check("finishing g10 drops its pending spawn card from the tray at once", not any(i["card"].get("goal") == "g10" for i in d["items"]), d["items"])

print()
print("all passed" if not fails else f"{fails} failed")
sys.exit(1 if fails else 0)
