#!/usr/bin/env python3
"""copilot wakes on every turn end that carries a NEW final message, whatever state the session lands in
('waiting on its own job' included), never twice for the same final message, never for spinner or tool-only
changes. Synthetic transcripts, no tmux, no copilot turn.   python3 tests/job-wake.py"""
import datetime, importlib.machinery, importlib.util, json, os, sys, tempfile, time, types

TMP = tempfile.mkdtemp(prefix="baton-jobwake-test-")
os.environ["TOKENBATON_HOME"] = TMP                 # never the real state dir
os.environ.pop("TOKENBATON_BOARD_TEST", None)
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0
T0 = time.time() - 3600


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def ai(t, text):
    return {"type": "assistant", "timestamp": iso(t), "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def tool(t, tid, cmd):
    return {"type": "assistant", "timestamp": iso(t), "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": cmd}}]}}


def result(t, tid):
    return {"type": "user", "timestamp": iso(t), "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tid, "content": "ok"}]}}


def user(t, text):
    return {"type": "user", "timestamp": iso(t), "message": {"role": "user", "content": text}}


PATHS = {"%1": os.path.join(TMP, "rev.jsonl"), "%2": os.path.join(TMP, "plain.jsonl"), "%3": None}


def append(pid, *recs):
    with open(PATHS[pid], "a") as f:
        f.writelines(json.dumps(r) + "\n" for r in recs)


JOB = "Waiting on the CI run for #44080 to finish before merging."
SESS = {"%1": types.SimpleNamespace(id="%1", state="job", job=JOB, title="reviewer"),
        "%2": types.SimpleNamespace(id="%2", state="idle", job="", title="plain"),
        "%3": types.SimpleNamespace(id="%3", state="job", job=JOB, title="no transcript")}
bw.sessions = lambda fresh=False: list(SESS.values())
bw.session_id_for = lambda pid: pid
bw.transcript_path = lambda sid: PATHS.get(sid)
turns = []
bw.cop_turn = lambda msg, *a, **k: turns.append(msg)
bw.cop_cost = lambda: 0.0
ST = bw.auto_settings()


def ev(pid, frm, to, dt=0):
    bw.auto_event({"t": time.time(), "id": pid, "from": frm, "to": to, "label": SESS[pid].title})


def take():
    with bw._auto_lock:
        q = list(bw._auto_q)
        bw._auto_q.clear()
    return q


def lines():
    return bw.auto_lines(take(), ST)[1]


REPORT = "Review of #44080: two blocking issues (unchecked error in the retry path, missing test for the 429 branch). Report posted."
append("%1", user(T0, "review #44080"), tool(T0 + 5, "t1", "gh pr diff 44080"), result(T0 + 6, "t1"), ai(T0 + 60, REPORT),
       tool(T0 + 61, "t2", "watch-ci 44080 &"), result(T0 + 62, "t2"))

# 1. the reported bug: a turn ending with a real report, landing in 'waiting on its own job'
ev("%1", "busy", "job")
q = take()
check("busy → waiting on its own job queues a wake", len(q) == 1 and q[0]["kind"] == "move" and q[0].get("job") == JOB, q)
evs, ls = bw.auto_lines(q, ST)
check("wake line says it finished its turn: waiting on its own job", len(ls) == 1 and "finished its turn: waiting on its own job" in ls[0], ls)
check("…and that it's not the user's move / not to nudge", ls and "not on the user" in ls[0] and "don't nudge" in ls[0], ls)
check("…and carries the end of its final message", ls and "missing test for the 429 branch" in ls[0], ls)

# 2. the background watcher restarts (tool only), spinner flips busy → job again: same final message, no wake
append("%1", tool(time.time(), "t3", "watch-ci 44080 &"), result(time.time(), "t3"))
ev("%1", "busy", "job")
check("tool-only turn, same final message: no wake line", lines() == [])
ev("%1", "busy", "job")
q = take()
check("…and the wake loop sees nothing new (no copilot turn, no slot)", bw.auto_new_turns(q) == [], q)
bw.auto_wake(q)
check("auto_wake with only repeats runs no copilot turn", turns == [], turns)

# 3. the same final message seen again through another state: busy → idle still doesn't repeat it
ev("%1", "busy", "idle")
check("same final message landing idle: no second wake", lines() == [])

# 4. state flips that aren't turn ends queue nothing
for frm, to in (("idle", "job"), ("job", "idle"), ("job", "busy"), ("idle", "busy")):
    ev("%1", frm, to)
check("idle↔job and → busy flips queue nothing", take() == [])

# 5. a new final message wakes again, once
append("%1", ai(time.time(), "CI finished green on #44080; the two review findings still stand."))
ev("%1", "busy", "job")
ls = lines()
check("a NEW final message wakes again", len(ls) == 1 and "CI finished green" in ls[0], ls)
ev("%1", "busy", "job")
check("…once", lines() == [])

# 6. a job turn end with no final text at all (tool-only from the start): no wake
PATHS["%4"] = os.path.join(TMP, "toolonly.jsonl")
SESS["%4"] = types.SimpleNamespace(id="%4", state="job", job=JOB, title="tool only")
append("%4", user(T0, "babysit the deploy"), tool(T0 + 2, "t9", "deploy-watch &"), result(T0 + 3, "t9"))
ev("%4", "busy", "job")
check("job turn end with no final text: no wake", lines() == [])
ev("%3", "busy", "job")
check("job turn end with no transcript: no wake", lines() == [])

# 7. ordinary turn ends keep working, and are deduped the same way
append("%2", user(T0, "fix the typo"), ai(T0 + 30, "Fixed the typo in README and pushed."))
ev("%2", "busy", "idle")
ls = lines()
check("busy → idle with a new final message: your move", len(ls) == 1 and "finished its turn: your move" in ls[0] and "Fixed the typo" in ls[0], ls)
ev("%2", "busy", "idle")
check("busy → idle, same final message: no second wake", lines() == [])
SESS["%5"] = types.SimpleNamespace(id="%5", state="idle", job="", title="unknown transcript")
PATHS["%5"] = None
ev("%5", "busy", "idle")
check("busy → idle with no readable transcript still wakes (as before)", len(lines()) == 1)
ev("%2", "busy", "ask")
check("questions still wake", any("needs you" in l for l in lines()))

# 8. a user message folds pending events into its turn: those final messages count as reported
append("%2", ai(time.time(), "Done: tests pass on the branch."))
ev("%2", "busy", "idle")
folded = bw.auto_since()
check("folded into the user's turn", "Done: tests pass" in folded, folded)
ev("%2", "busy", "job")
check("…and never wake again afterwards", lines() == [])

# 9. a real wake runs one copilot turn carrying the job line
append("%1", ai(time.time(), "Merged? No: waiting on the second CI run for #44081 before I report."))
ev("%1", "busy", "job")
bw.auto_wake(take())
check("auto_wake runs one copilot turn with the job line", len(turns) == 1 and "waiting on its own job" in turns[0] and "#44081" in turns[0],
      turns[-1][:300] if turns else "")

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
