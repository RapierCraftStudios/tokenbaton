#!/usr/bin/env python3
"""copilot speed: a lean OPEN TASKS section, /exit tasks, final-message tails in wake lines, relevant memories only.
   Synthetic state in a temp dir (no tmux, no network).  python3 tests/copilot-speed.py"""
import importlib.machinery, importlib.util, json, os, sys, tempfile, time, types

TMP = tempfile.mkdtemp(prefix="baton-speed-test-")
os.environ["TOKENBATON_HOME"] = TMP                 # never the real state dir
os.environ.setdefault("TOKENBATON_TMUX_SOCKET", "baton-speed-unit-none")
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def iso(t):
    import datetime
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def put_tasks(ts):
    bw.cop_tasks(lambda tasks: (tasks.clear(), tasks.extend(ts)))


now = time.time()
bw.sessions = lambda fresh=False: []
bw.panes_info = lambda: {}
bw.hung_info = lambda pid, now=None: None

# 1. OPEN TASKS: open tasks, plus those answered since the copilot's last turn
old = [{"id": f"t{i}", "to": "%9", "label": "old", "q": f"old question {i}", "t": now - 9000, "state": s,
        "answer": f"old answer {i} " * 20, "ta": now - 8000} for i, s in enumerate(["answered"] * 40 + ["reported"] * 30)]
recent = [{"id": "t100", "to": "%1", "label": "fresh", "q": "check the build", "t": now - 300, "state": "answered",
           "answer": "Build is green", "ta": now - 60},
          {"id": "t101", "to": "%2", "label": "read", "q": "look at logs", "t": now - 300, "state": "reported",
           "answer": "Logs are clean", "ta": now - 50, "tc": now - 10},
          {"id": "t102", "to": "%3", "label": "busy one", "q": "run the migration", "t": now - 3000, "state": "asked"}]
put_tasks(old + recent)
bw.cop_last_turn(now - 120)
check("last turn recorded", abs(bw.cop_last_turn() - (now - 120)) < 1)
keep, older = bw.snapshot_tasks(bw.cop_tasks())
check("only open + answered since last turn", [t["id"] for t in keep] == ["t100", "t101", "t102"], [t["id"] for t in keep])
check("older unreported answers counted", older == 40, older)
snap = bw.cop_snapshot()
sec = snap.split("OPEN TASKS", 1)[1]
check("snapshot lists the open task", "t102 %3" in sec and "open: run the migration" in sec)
check("snapshot lists the fresh answer", "t100 %1" in sec and "Build is green" in sec)
check("a read answer is marked as read", "user has read it" in sec)
check("old answers left out", "old answer" not in snap and "40 older answered tasks not listed" in snap)
check("OPEN TASKS stays small", len(sec) < 1200, len(sec))
os.unlink(bw.COP_LAST_F)
os.makedirs(bw.COP_DIR, exist_ok=True)
with open(bw.COP_ACT_F, "w") as f:
    f.write(json.dumps({"id": "a", "t": now - 55}) + "\n")
check("falls back to the newest activity record", abs(bw.cop_last_turn() - (now - 55)) < 1)
keep, _ = bw.snapshot_tasks(bw.cop_tasks())
check("fallback cutoff applies", [t["id"] for t in keep] == ["t101", "t102"], [t["id"] for t in keep])
os.unlink(bw.COP_ACT_F)
keep, _ = bw.snapshot_tasks(bw.cop_tasks())
check("no record: answers from the last hour", [t["id"] for t in keep] == ["t100", "t101", "t102"])

# 2. /exit tasks: done once the session has ended, never a stall alert, no wake
put_tasks([{"id": "t1", "to": "%5", "label": "done job", "q": "/exit", "t": now - 3600, "state": "asked"},
           {"id": "t2", "to": "%6", "label": "still here", "q": " /exit\n", "t": now - 3600, "state": "asked"},
           {"id": "t3", "to": "%7", "label": "real", "q": "fix the tests", "t": now - 3600, "state": "asked"}])
bw._auto_q.clear()
bw.TEST_MODE = False
st = bw.auto_settings()
s6 = types.SimpleNamespace(id="%6", state="busy", body=["x"])
s7 = types.SimpleNamespace(id="%7", state="busy", body=["y"])
bw._screen.clear()
bw._screen["%6"] = (hash("x"), now - 7200)
bw._screen["%7"] = (hash("y"), now - 7200)
bw.auto_stalls(st, [s6, s7])
stalls = [e["task"] for e in bw._auto_q if e["kind"] == "stall"]
check("no stall alert for /exit tasks", stalls == ["t3"], stalls)
bw._auto_q.clear()
bw.panes_info = lambda: {"%5": {"cwd": "/x"}}           # %5's pane is still there, but Claude has left it
bw.transcript_path = lambda sid: None
bw.cop_tasks_check([s6, s7])
by = {t["id"]: t for t in bw.cop_tasks()}
check("/exit done when its session has ended", by["t1"]["state"] == "reported" and by["t1"].get("tc"), by["t1"])
check("/exit still open while Claude runs in it", by["t2"]["state"] == "asked")
check("a closed /exit wakes nobody", not [e for e in bw._auto_q if e["kind"] == "task"])
check("queue no longer counts it", "%5" not in bw.cop_queue())
bw.panes_info = lambda: {}
bw.cop_tasks_check([s7])
check("/exit done when its pane is gone", next(t for t in bw.cop_tasks() if t["id"] == "t2")["state"] == "reported")

# 3. wake lines carry the end of the session's final message
tp = os.path.join(TMP, "s1.jsonl")
long_reply = "Started. " + "lots of detail " * 60 + "FINAL: PR #12 merged, CI green, nothing left to do."
with open(tp, "w") as f:
    for r in [{"type": "user", "timestamp": iso(now - 100), "message": {"role": "user", "content": "ship it"}},
              {"type": "assistant", "timestamp": iso(now - 90), "message": {"role": "assistant", "content": [{"type": "text", "text": "earlier"}]}},
              {"type": "assistant", "timestamp": iso(now - 20), "message": {"role": "assistant", "content": [{"type": "text", "text": long_reply}]}}]:
        f.write(json.dumps(r) + "\n")
bw.session_id_for = lambda pid: "s1" if pid == "%1" else None
bw.transcript_path = lambda sid: tp if sid == "s1" else None
evs = [{"t": now - 10, "kind": "move", "id": "%1", "label": "shipper"},
       {"t": now - 10, "kind": "move", "id": "%2", "label": "no transcript"}]
_, lines = bw.auto_lines(evs, st)
check("move line ends with the final message", lines[0].endswith('nothing left to do."') and "its final message ends:" in lines[0], lines[0])
tail = lines[0].split("its final message ends: ", 1)[1]
check("tail is ~600 chars, one line", 550 <= len(tail) <= bw.WAKE_SAID + 3 and "\n" not in tail, len(tail))
check("no transcript: plain line", lines[1].endswith("your move"), lines[1])
check("tail kept on the event (looked up once)", "said" in evs[0])
bw.auto_task_answered({"id": "t9", "to": "%1", "label": "shipper", "answer": "line one\n\nAll done: deployed v3."})
e = bw._auto_q[-1]
_, lines = bw.auto_lines([e], st)
check("task line carries the answer's end", 'its final message ends: "line one All done: deployed v3."' in lines[0], lines[0])
check("a stray quote or control char can't break the line", "\x1b" not in bw._wclean("a\x1b[31mb", 10))

# 4. COPILOT MEMORY: index for all, full text only for the relevant ones
for name, typ, desc, text in [
        ("clean-up-finished-branch-sessions", "feedback", "End a session once its task is done", "Send /exit when the branch work is merged.\nWhy: clutter."),
        ("marcode2-for-alterlab-orchestration", "project", "marcode2 may run AlterLab orchestration lanes", "Authorised 2026-12-10 for ForgeDock lanes."),
        ("refer-to-sessions-by-name", "feedback", "Use session names, not ids", "Say 'ForgeDock batch drain', not %12.")]:
    bw.mem_write(name, typ, text, desc)
ctx = bw.mem_context("what's up")
check("every memory indexed", all(n in ctx for n in ("clean-up-finished", "marcode2-for", "refer-to-sessions")))
check("nothing in full when nothing is relevant", "in full:" not in ctx and "Authorised" not in ctx)
ctx = bw.mem_context("BATON WAKE w3\n- 21:00 %4 \"lanes\" finished its turn; its final message ends: \"marcode2 orchestration lanes ready\"")
check("relevant memory in full", "Authorised 2026-12-10" in ctx)
check("unrelated memories stay index-only", "Send /exit when" not in ctx and "Say 'ForgeDock" not in ctx)
check("full text is capped", ctx.count("\n## ") <= bw.MEM_FULL_MAX)

print("\n" + ("all passed" if not fails else f"{fails} FAILED"))
sys.exit(1 if fails else 0)
