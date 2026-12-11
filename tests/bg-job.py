#!/usr/bin/env python3
"""background work read from the transcript: a turn that ends while its run_in_background shells, Monitors, async
agents or a ScheduleWakeup are pending is 'waiting on its own job', not 'your move'; a job that died without
reporting back or went silent for BG_STUCK_S is 'possibly stuck'; a busy hook under an idle screen goes idle.
   python3 tests/bg-job.py"""
import datetime, importlib.machinery, importlib.util, json, os, sys, tempfile, time, types

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-bgjob-test-")
os.environ["TOKENBATON_CALM_S"] = "0.3"
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0
NOW = time.time()
T0 = NOW - 600                                    # the session's claude process started 10 minutes ago
D = tempfile.mkdtemp(prefix="baton-bgjob-tr-")


def iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def use(t, tid, name, **inp):
    return {"type": "assistant", "timestamp": iso(t), "message": {"content": [{"type": "tool_use", "id": tid, "name": name, "input": inp}]}}


def res(t, tid, text):
    return {"type": "user", "timestamp": iso(t), "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": text}]}}


def note(t, task, status=None, ev=None):
    body = f"<task-notification>\n<task-id>{task}</task-id>\n" + (f"<status>{status}</status>\n" if status else "") + \
           (f"<event>{ev}</event>\n" if ev else "") + "</task-notification>"
    return {"type": "queue-operation", "timestamp": iso(t), "content": body}


def said(t, text):
    return {"type": "assistant", "timestamp": iso(t), "message": {"content": [{"type": "text", "text": text}]}}


def shell(t, tid, task, desc="CI run 48571821198"):
    return [use(t, tid, "Bash", command="until gh run view 1; do sleep 60; done", description=desc, run_in_background=True),
            res(t + 1, tid, f"Command running in background with ID: {task}. Output is being written to: /x/tasks/{task}.output")]


def monitor(t, tid, task, tmo=1800000, desc="staging CI on marcode2"):
    return [use(t, tid, "Monitor", command="while :; do sleep 30; done", description=desc, timeout_ms=tmo),
            res(t + 1, tid, f"Monitor started (task {task}, expires in 30m unless the source ends first)")]


def run(name, rows, want_job, want_stuck=False, held=(), bare=0, contains="", now=NOW, start=T0, extra=None):
    global fails
    f = os.path.join(D, name.replace(" ", "_") + ".jsonl")
    with open(f, "w") as o:
        for r in rows:
            o.write(json.dumps(r) + "\n")
    bw.transcript_path = lambda sid, f=f: f
    bw.session_id_for = lambda pid: "00000000-0000-0000-0000-000000000000"
    bw.claude_proc = lambda ppid: ("4242", start)
    bw.tool_shells = lambda cpid: (set(held), bare)
    bw._bgw.clear()
    s = types.SimpleNamespace(id="%1", state="idle", ppid="1", body=["● done", ""], foot="", bg="", since=None)
    if extra:
        extra(f)
    job, stuck = bw.bg_state(s, now)
    ok = bool(job) == want_job and bool(stuck) == want_stuck and (contains in (job or stuck))
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + f"  job={job!r} stuck={stuck!r}")


S = T0 + 60
run("shell running, turn over (the %130 case)", shell(S, "u1", "bzir41utr") + [said(S + 5, "Waiting on the fan-out notification.")],
    True, held={"bzir41utr"}, contains="CI run 48571821198")
run("shell finished: completed notice", shell(S, "u1", "bzir41utr") + [note(S + 99, "bzir41utr", "completed")], False, held=set())
run("shell failed: failed notice", shell(S, "u1", "b1") + [note(S + 99, "b1", "failed")], False)
run("shell killed by TaskStop", shell(S, "u1", "b1") + [use(S + 9, "u2", "TaskStop", task_id="b1"),
                                                        res(S + 10, "u2", '{"message":"Successfully stopped task: b1 (sleep)"}')], False)
run("moved to the background after its timeout", [use(S, "u1", "Bash", command="make", description="full build"),
                                                  res(S + 120, "u1", "Command did not complete within its 120s timeout and was moved to the background (ID: bmv1). Output")],
    True, held={"bmv1"}, contains="full build")
run("shell died without a notice: possibly stuck", shell(S, "u1", "b1"), False, True, held=set(), contains="ended without reporting back")
run("shell just ended, notice not written yet: neither", shell(NOW - 30, "u1", "b1"), False, False, held=set())
run("task from before this claude process (a resume): ignored", shell(T0 - 3600, "u1", "bold"), False, held=set())
run("monitor running", monitor(S, "u3", "bwq0ugg89") + [note(S + 50, "bwq0ugg89", ev="Test API: failure")], True, bare=1, contains="monitor")
run("monitor expired without a notice: not a job", monitor(T0 - 0, "u3", "bm", tmo=60000), False, bare=0, now=T0 + 300, start=T0 - 10)
run("monitor stream ended", monitor(S, "u3", "bm") + [note(S + 70, "bm", "completed")], False, bare=0)
run("monitor shell gone before expiry: stuck", monitor(S, "u3", "bm"), False, True, bare=0)
run("async agent running", [use(S, "u4", "Agent", description="Verify deleted tests", prompt="x", run_in_background=True),
                            res(S + 1, "u4", [{"type": "text", "text": "Async agent launched successfully.\nagentId: a1b2c3d4e5 (internal)"}])],
    True, contains="Verify deleted tests")
run("async agent done", [use(S, "u4", "Agent", description="v", prompt="x"), res(S + 1, "u4", "Async agent launched successfully. agentId: a1b2"),
                         note(S + 90, "a1b2", "completed")], False)
run("ScheduleWakeup pending", [use(S, "u5", "ScheduleWakeup", delaySeconds=1200, prompt="x", reason="CI")], True, contains="wakes itself")
run("ScheduleWakeup long past", [use(T0 - 0 + 1, "u5", "ScheduleWakeup", delaySeconds=60, prompt="x")], False, now=T0 + 3000)
STK = bw.BG_STUCK_S
run("alive but silent past the limit: stuck", shell(NOW - STK - 900, "u1", "bq"), False, True, held={"bq"},
    start=NOW - STK - 1000, contains="no output for")
run("monitor re-armed for its whole life (<= 1 h) is never past its own expiry", monitor(NOW - 3000, "u3", "bme", tmo=3600000)
    + [note(NOW - 60, "bme", ev="x")], True, bare=1, start=NOW - STK - 1000, now=NOW)
run("Bash in the foreground (no run_in_background): nothing", [use(S, "u6", "Bash", command="ls"), res(S + 1, "u6", "a\nb")], False)


# incremental reads: a notice appended later ends the task
f = os.path.join(D, "inc.jsonl")
open(f, "w").write("".join(json.dumps(r) + "\n" for r in shell(S, "u1", "binc")))
t1 = dict(bw.bg_tasks(f))
with open(f, "a") as o:
    o.write(json.dumps(note(S + 50, "binc", "completed")) + "\n" + '{"partial": ')    # a half-written line waits
t2 = dict(bw.bg_tasks(f))
ok = "binc" in t1 and "binc" not in t2
fails += not ok
print(("ok   " if ok else "FAIL ") + "incremental read: a later notice ends the task, a half line waits")


# _with_job: transcript first, then the screen's words; words alone for longer than BG_STUCK_S are stuck
def wj(name, text, since_ago, want_state, want_stuck, has_tr=True):
    global fails
    f = os.path.join(D, "wj.jsonl")
    open(f, "w").write("")
    bw.transcript_path = lambda sid: f if has_tr else None
    bw._bgw.clear()
    s = types.SimpleNamespace(id="%1", state="idle", ppid="1", body=["● x", ""] + text.split("\n"), foot="", bg="",
                              since=datetime.datetime.fromtimestamp(NOW - since_ago))
    bw._with_job(s, NOW)
    ok = s.state == want_state and bool(s.stuck) == want_stuck
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + f"  state={s.state} job={s.job!r} stuck={s.stuck!r}")


wj("words only, recent: job", "● Pushed. Waiting for CI to finish on #44080.", 300, "job", False)
wj("words only, 3 h with nothing running: stuck", "● Pushed. Waiting for CI to finish on #44080.", 3 * 3600, "idle", True)
wj("words only, no transcript: job as before", "● Pushed. Waiting for CI to finish on #44080.", 3 * 3600, "job", False, has_tr=False)
wj("plain finish: your move", "● Done. All tests pass.", 60, "idle", False)

# the reverse: a busy hook under an idle screen (an Esc-interrupted turn never runs Stop)
B = bw.board
idle_screen = ["● working on it", "  ⎿  Interrupted · What should Claude do instead?", "", "─" * 20, "❯ ", "─" * 20, "  ⏵⏵ bypass permissions on"]
hook = ("busy", datetime.datetime.fromtimestamp(NOW - 60))
B._calm.clear()
a = B.calm_hook("%9", hook, idle_screen)
time.sleep(0.35)
b = B.calm_hook("%9", hook, idle_screen)
ok = a[0] == "busy" and b[0] == "idle"
fails += not ok
print(("ok   " if ok else "FAIL ") + f"stale busy hook under an idle box: busy at first, idle after CALM_S ({a[0]} -> {b[0]})")
B._calm.clear()
fresh = ("busy", datetime.datetime.now())
c = B.calm_hook("%9", fresh, idle_screen)
ok = c[0] == "busy"
fails += not ok
print(("ok   " if ok else "FAIL ") + "a hook that just said busy stays busy (prompt just sent)")
ask_screen = ["Do you want to proceed?", "❯ 1. Yes", "  2. No"]
B._calm.clear()
B.calm_hook("%9", hook, ask_screen); time.sleep(0.35)
d = B.calm_hook("%9", hook, ask_screen)
ok = d[0] == "busy"
fails += not ok
print(("ok   " if ok else "FAIL ") + "a permission menu is not an idle box")

print(f"\n{'FAILED ' + str(fails) if fails else 'all passed'}")
sys.exit(1 if fails else 0)
