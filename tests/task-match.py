#!/usr/bin/env python3
"""copilot task attribution and the possibly-hung detector, on synthetic transcripts (no tmux, no network).
   python3 tests/task-match.py"""
import importlib.machinery, importlib.util, json, os, sys, tempfile, types

TMP = tempfile.mkdtemp(prefix="baton-task-test-")
os.environ["TOKENBATON_HOME"] = TMP                 # never the real state dir
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)

T0 = 1_800_000_000.0
fails = 0


def iso(t):
    import datetime
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def user(t, text):
    return {"type": "user", "timestamp": iso(t), "message": {"role": "user", "content": text}}


def queued(t, text):
    return {"type": "attachment", "timestamp": iso(t), "attachment": {"type": "queued_command", "prompt": text}}


def ai(t, text):
    return {"type": "assistant", "timestamp": iso(t), "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def tool(t, tid, cmd):
    return {"type": "assistant", "timestamp": iso(t), "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": cmd}}]}}


def result(t, tid):
    return {"type": "user", "timestamp": iso(t), "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": tid, "content": "ok"}]}}


def transcript(name, recs):
    p = os.path.join(TMP, name + ".jsonl")
    with open(p, "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in recs)
    return bw.task_turns(p)


def task(tid, t, q, **kw):
    return {"id": tid, "to": "%1", "t": t, "q": q, "state": "asked", **kw}


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


LONG_A = "Run the AlterLab no-milestone issues end to end at max lanes, using marcode2. " * 8
LONG_B = "Backup decision: option (a), free about 4 GB on OVH, prod-safe only, list what you'd remove first. " * 6

# 1. two sends to one session, the first queued mid-turn (t9 / t23 of 2026-12-10): each gets its own answer
items = transcript("two-sends", [
    user(T0, "earlier work"), ai(T0 + 5, "working on the design gate"),
    queued(T0 + 60, f'<pasted_content id="fd7c">\n{LONG_A}\n</pasted_content>'),
    ai(T0 + 300, "Design gate done. Lanes started on marcode2: 12 issues."),
    user(T0 + 9000, f'<pasted_content id="aa11">\n{LONG_B}\n</pasted_content>'),
    ai(T0 + 9100, "Freed 4.6 GB on OVH."),
])
a9 = bw.cop_task_answer(task("t9", T0 + 59, LONG_A), "idle", items)
a23 = bw.cop_task_answer(task("t23", T0 + 9000.5, LONG_B), "idle", items)
check("queued send matched and answered", a9 and "Lanes started" in a9["answer"], a9)
check("queued task's answer stops at the next send", a9 and "Freed" not in a9["answer"], a9 and a9["answer"])
check("second task gets its own answer", a23 and a23["answer"] == "Freed 4.6 GB on OVH.", a23)

# 2. stamped after a slow paste (t30): the turn is 1.3 s older than the task
items = transcript("slow-paste", [user(T0 - 1.3, LONG_B), ai(T0 + 30, "Removed the volume.")])
a = bw.cop_task_answer(task("t30", T0, LONG_B), "idle", items)
check("turn older than the stamp still matches", a and a["answer"] == "Removed the volume.", a)

# 3. a busy session isn't answered until its turn ends, unless a later send began after its reply
items = transcript("busy", [user(T0, LONG_A), ai(T0 + 10, "starting")])
check("busy and no later send: still open", bw.cop_task_answer(task("t1", T0, LONG_A), "busy", items) is None)
items = transcript("busy-next", [user(T0, LONG_A), ai(T0 + 10, "done with A"), user(T0 + 20, "something else"),
                                 ai(T0 + 25, "on it")])
a = bw.cop_task_answer(task("t1", T0, LONG_A), "busy", items)
check("later send after a reply closes it even while busy", a and a["answer"] == "done with A", a)

# 4. two queued sends merged into one turn: one turn closes both tasks
q1 = "Please also check the nightly backup gate arithmetic and report the projected percentage."
q2 = "And list every dangling docker image on OVH with its size, without removing anything yet."
items = transcript("merged", [user(T0 - 100, "long job"), ai(T0 - 90, "running"),
                              queued(T0 + 5, q1 + "\n" + q2), ai(T0 + 50, "Gate at 84%. Images: 3 dangling, 1.2 GB.")])
a1 = bw.cop_task_answer(task("t1", T0, q1), "idle", items)
a2 = bw.cop_task_answer(task("t2", T0 + 2, q2), "idle", items)
check("merged turn closes the first send", a1 and "84%" in a1["answer"], a1)
check("merged turn closes the second send", a2 and "84%" in a2["answer"], a2)

# 5. a long paste cut short in the transcript
items = transcript("cut", [user(T0 + 1, LONG_A[:300]), ai(T0 + 9, "ok, starting the lanes")])
a = bw.cop_task_answer(task("t1", T0, LONG_A), "idle", items)
check("send cut short still matches", a and a["match"] == "text", a)

# 6. small edits (a typo fixed in the box) still match
edited = LONG_B.replace("prod-safe", "production-safe", 1)
items = transcript("fuzzy", [user(T0 + 1, edited), ai(T0 + 9, "listing")])
a = bw.cop_task_answer(task("t1", T0, LONG_B), "idle", items)
check("fuzzy: an edited send still matches", a is not None, a)

# 7. short replies need a whole line, never a substring of some other message
items = transcript("short", [user(T0 + 1, "yesterday's run failed, yes or no?"), ai(T0 + 5, "no")])
check("'yes' doesn't match a longer message", bw.task_locate(task("t1", T0, "yes"), items) < 0)
items = transcript("short2", [user(T0 + 1, "yes"), ai(T0 + 5, "going ahead")])
check("'yes' matches 'yes'", bw.task_locate(task("t1", T0, "yes"), items) >= 0)

# 8. a turn before the task (outside the slack) is never claimed
items = transcript("before", [user(T0 - 60, LONG_A), ai(T0 - 50, "old answer")])
check("earlier identical send isn't claimed", bw.task_locate(task("t1", T0, LONG_A), items) < 0)

# 9. no matching turn at all: the time-based fallback says so
items = transcript("nomatch", [user(T0 + 1, "something unrelated entirely, about the weather"), ai(T0 + 5, "sunny")])
t = task("t1", T0, LONG_A)
check("unmatched: no match by text", bw.task_locate(t, items) < 0)
u = bw.cop_task_unmatched(t, items)
check("unmatched fallback carries what was said, flagged", u["match"] == "time" and "sunny" in u["answer"], u)

# 10. an interrupted turn (ends on a tool call) waits while idle-with-no-text; the unmatched rule doesn't apply
items = transcript("interrupted", [user(T0, LONG_A), tool(T0 + 3, "x1", "sleep 999")])
check("turn ending on a tool call isn't answered yet", bw.cop_task_answer(task("t1", T0, LONG_A), "idle", items) is None)

# 11. queue counts
q = bw.cop_queue([task("a", T0, "x"), task("b", T0 + 5, "y"), {**task("c", T0, "z"), "state": "answered"}])
check("queue counts only open tasks", q == {"%1": (2, T0)}, q)

# 12. possibly hung: no token/transcript progress for HUNG_MIN minutes; progress resets it
path = os.path.join(TMP, "hung.jsonl")
with open(path, "w") as f:
    f.write(json.dumps(user(T0, "go")) + "\n" + json.dumps(tool(T0 + 1, "b1", "npm test")) + "\n")
bw.session_id_for = lambda pid: "s"
bw.transcript_path = lambda sid: path
sess = types.SimpleNamespace(id="%1", state="busy", body=["x", "✻ Crunching… (2m 3s · ↓ 4.1k tokens)"])
bw._hung_last[0] = 0
bw.hung_check([sess], now=T0)
bw._hung_last[0] = 0
bw.hung_check([sess], now=T0 + bw.HUNG_MIN * 60 + 5)
h = bw.hung_info("%1", now=T0 + bw.HUNG_MIN * 60 + 5)
check("hung after HUNG_MIN without progress", h and h["min"] >= bw.HUNG_MIN and "npm test" in h["running"], h)
sess.body[-1] = "✻ Crunching… (12m 9s · ↓ 4.3k tokens)"
bw._hung_last[0] = 0
bw.hung_check([sess], now=T0 + bw.HUNG_MIN * 60 + 30)
check("new tokens reset it", bw.hung_info("%1", now=T0 + bw.HUNG_MIN * 60 + 31) is None)
sess.state = "idle"
bw._hung_last[0] = 0
bw.hung_check([sess], now=T0 + 3 * bw.HUNG_MIN * 60)
check("an idle session is never hung", bw.hung_info("%1") is None)

# 13. the monitor's check end to end: normal answer, turn ended without a reply, no match at all
import time as _t
now = _t.time()
paths = {"%5": transcript("e2e-ok", [user(now - 900, LONG_A), ai(now - 880, "All lanes done.")]) and os.path.join(TMP, "e2e-ok.jsonl"),
         "%6": transcript("e2e-int", [user(now - 900, LONG_B), tool(now - 890, "z", "sleep 999")]) and os.path.join(TMP, "e2e-int.jsonl"),
         "%7": transcript("e2e-none", [user(now - 900, "unrelated words about lunch plans today"), ai(now - 890, "pizza")]) and os.path.join(TMP, "e2e-none.jsonl")}
bw.session_id_for = lambda pid: pid
bw.transcript_path = lambda sid: paths.get(sid)
bw.cop_tasks(lambda ts: ts.extend([{**task("t5", now - 901, LONG_A), "to": "%5"}, {**task("t6", now - 901, LONG_B), "to": "%6"},
                                   {**task("t7", now - 901, LONG_A), "to": "%7"}]))
for p in paths:
    bw._idle_since[p] = now - 600
ss = [types.SimpleNamespace(id=p, state="idle", body=[]) for p in paths]
bw.cop_tasks_check(ss)
got = {t["id"]: t for t in bw.cop_tasks()}
check("e2e: answered", got["t5"]["state"] == "answered" and got["t5"]["answer"] == "All lanes done.", got["t5"])
check("e2e: turn without a final reply closes, flagged", got["t6"]["state"] == "answered"
      and "without a final reply" in got["t6"]["answer"], got["t6"])
check("e2e: unmatched closes by time, flagged", got["t7"]["state"] == "answered" and got["t7"]["match"] == "time", got["t7"])
check("e2e: answered tasks wake the copilot", sum(1 for e in bw._auto_q if e["kind"] == "task") == 3, bw._auto_q)

print(f"\n{'all passed' if not fails else str(fails) + ' failed'}")
sys.exit(1 if fails else 0)
