#!/usr/bin/env python3
"""stale 'waiting on its own job' (2026-12-13: 'Copilot mode redesign', 'Learner risky-word false alarms', 'baton header
declutter' read '← 1 agent running' for an hour after every sub-agent and test run had ended). A session is on its own
job only while something really runs:
 - the mode line's '← 1 agent' (Claude Code's hint that ← lists the session's agents, finished ones too) is not a job;
 - a finished agent stays finished: an api-request-blob record that re-quotes its 'agentId:' start (no timestamp), a
   notice written before its launch result, or a task_status attachment all end it for good;
 - an agent with no notice is alive only while its sub-agent transcript moves or a tool shell runs (BG_QUIET_S);
 - an expired Monitor and a finished test-run shell are not jobs;
 - work only the screen claims ('1 shell', an agent row) needs a live tool shell or transcript movement in BG_QUIET_S.
   python3 tests/bg-stale.py"""
import datetime, importlib.machinery, importlib.util, json, os, sys, tempfile, time, types

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-bgstale-test-")
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
B = bw.board
fails = 0
NOW = time.time()
T0 = NOW - 3 * 3600                               # the claude process started 3 h ago
Q = bw.BG_QUIET_S
D = tempfile.mkdtemp(prefix="baton-bgstale-tr-")


def check(name, cond, got=""):
    global fails
    fails += not cond
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  got={got!r}"))


def iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def use(t, tid, name, **inp):
    return {"type": "assistant", "timestamp": iso(t), "message": {"content": [{"type": "tool_use", "id": tid, "name": name, "input": inp}]}}


def res(t, tid, text, typ="user"):
    r = {"type": typ, "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": text}]}}
    if t:
        r["timestamp"] = iso(t)
    return r


def note(t, task, status, op="enqueue"):
    return {"type": "queue-operation", "operation": op, "timestamp": iso(t),
            "content": f"<task-notification>\n<task-id>{task}</task-id>\n<status>{status}</status>\n</task-notification>"}


def agent(t, tid, aid, desc="Security review PR 44215"):
    return [use(t, tid, "Agent", description=desc, prompt="x", run_in_background=True),
            res(t + 1, tid, [{"type": "text", "text": f"Async agent launched successfully.\nagentId: {aid} (internal ID)"}])]


def status(t, aid, st="completed"):
    return {"type": "attachment", "timestamp": iso(t), "attachment": {"type": "task_status", "taskId": aid,
                                                                       "taskType": "local_agent", "status": st}}


def setup(name, rows, held=(), bare=0, sub=None, tr_age=None):
    """a transcript of these rows; sub: {agent id: seconds since its sub-agent transcript last moved}"""
    f = os.path.join(D, name.replace(" ", "_").replace("/", "_") + ".jsonl")
    with open(f, "w") as o:
        for r in rows:
            o.write(json.dumps(r) + "\n")
    if tr_age is not None:
        os.utime(f, (NOW - tr_age, NOW - tr_age))
    for aid, age in (sub or {}).items():
        os.makedirs(f[:-6] + "/subagents", exist_ok=True)
        g = f"{f[:-6]}/subagents/agent-{aid}.jsonl"
        open(g, "w").write("{}\n")
        os.utime(g, (NOW - age, NOW - age))
    bw.transcript_path = lambda sid, f=f: f
    bw.session_id_for = lambda pid: "00000000-0000-0000-0000-000000000000"
    bw.claude_proc = lambda ppid: ("4242", T0)
    bw.tool_shells = lambda cpid: (set(held), bare)
    bw._bgw.clear()
    bw._bgt.clear()
    return f


def bg(name, rows, want_job, contains="", **kw):
    setup(name, rows, **kw)
    s = types.SimpleNamespace(id="%1", state="idle", ppid="1", body=["● done", ""], foot="", bg="", since=None)
    job, stuck = bw.bg_state(s, NOW)
    check(name, bool(job) == want_job and contains in (job + stuck), (job, stuck))


S = NOW - 3600                                    # the work started an hour ago
# ── finished background agents ──
blob = res(None, "u1", [{"type": "text", "text": "Async agent launched successfully.\nagentId: af599 (internal ID)"}], typ="api-request-blob")
bg("finished agent re-quoted by an api-request-blob (no timestamp): not a job (the %239 case)",
   agent(S, "u1", "af599") + [note(S + 900, "af599", "completed"), note(S + 904, "af599", "completed", "remove"), blob], False,
   sub={"af599": 3000})
bg("agent notice enqueued before its launch result: not a job",
   [use(S, "u1", "Agent", description="d", prompt="x"), note(S + 1, "af600", "completed"),
    res(S + 2, "u1", "Async agent launched successfully.\nagentId: af600 (internal ID)")], False)
bg("agent ended by a task_status attachment only: not a job", agent(S, "u1", "af601") + [status(S + 600, "af601")], False)
bg("agent with no notice, sub-agent transcript silent 1 h, no shell: not a job",
   agent(S, "u1", "af602"), False, contains="ended without reporting back", sub={"af602": 3000})
bg("agent with no notice, no sub-agent transcript, started 1 h ago, no shell: not a job", agent(S, "u1", "af603"), False)
bg("agent with no notice, sub-agent transcript moved 1 min ago: still a job",
   agent(S, "u1", "af604"), True, contains="Security review", sub={"af604": 60})
bg("agent quiet but a tool shell runs (its test run): still a job", agent(S, "u1", "af605"), True, bare=1, sub={"af605": 3000})
bg("agent just launched (no sub-agent transcript yet): a job", agent(NOW - 30, "u1", "af606"), True)
# ── expired monitor, finished test run ──
bg("journal watch Monitor past its expiry, no notice: not a job",
   [use(S, "u2", "Monitor", command="journalctl -f", description="journal watch", timeout_ms=600000),
    res(S + 1, "u2", "Monitor started (task bmon1, expires in 10m)")], False, bare=1)
bg("background test run finished (its shell is gone), notice missed: not a job",
   [use(S, "u3", "Bash", command="pytest", description="test suite", run_in_background=True),
    res(S + 1, "u3", "Command running in background with ID: btest1. Output is being written to: /x/tasks/btest1.output")],
   False, held=set())
bg("background test run with its completed notice: not a job",
   [use(S, "u3", "Bash", command="pytest", description="test suite", run_in_background=True),
    res(S + 1, "u3", "Command running in background with ID: btest2. Output"), note(S + 300, "btest2", "completed")], False)

# ── the screen ──
done_box = ["● DONE 04f7f33", "", "✻ Sautéed for 3m 43s · done 8:54 PM", "", "─" * 40, "❯ ", "─" * 40,
            "  account 1 · 5h 29% · 7d 87%", "  ⏵⏵ bypass permissions on (shift+tab to cycle) · ← 1 agent"]
busy, act, bgtxt, foot = B.screen(done_box)
check("mode line '← 1 agent' alone: no background work on screen", bgtxt == "", bgtxt)
rows_box = done_box[:-1] + ["  ⏵⏵ bypass permissions on · 1 shell · ↓ to manage", "", "  ● main",
                            "  ◯ general-purpose  waiting on 1 shell · Assemble first full cut · since 6:…"]
check("a sub-agent row below the box: running", "sub-agent running" in B.screen(rows_box)[2], B.screen(rows_box)[2])


def wj(name, bgtxt, want, held=(), bare=0, tr_age=0, sub=None, body=("● DONE 04f7f33",), foot=""):
    setup(name, [], held=held, bare=bare, tr_age=tr_age, sub=sub)
    s = types.SimpleNamespace(id="%1", state="idle", ppid="1", body=list(body), foot=foot, bg=bgtxt,
                              since=datetime.datetime.fromtimestamp(NOW - 3600))
    bw._with_job(s, NOW)
    check(name, s.state == want, (s.state, s.job, s.stuck))


wj("screen '1 shell running', no tool shell, transcript silent 1 h: your move", "1 shell running", "idle", tr_age=3600)
wj("screen '1 shell running' and a live tool shell: own job", "1 shell running", "job", bare=1, tr_age=3600)
wj("screen agent row, transcript moved 1 min ago: own job", "1 sub-agent running: general-purpose", "job", tr_age=60)
wj("screen agent row, a sub-agent transcript moved 1 min ago: own job", "1 sub-agent running: x", "job", tr_age=3600,
   sub={"ab1": 60})
wj("screen agent row, everything silent 1 h, no shell: your move", "1 sub-agent running: x", "idle", tr_age=3600,
   sub={"ab1": 3600})
wj("words 'once it finishes' + footer '← 1 agent': not a job by the footer",
   "", "idle", tr_age=3600, body=("● I'll report once it finishes.",),
   foot="  ⏵⏵ bypass permissions on · ← 1 agent")

# ── latency: bg_quiet is a few /proc and stat calls ──
setup("perf", [], tr_age=3600, sub={f"a{i}": 3600 for i in range(30)})
s = types.SimpleNamespace(id="%1", state="idle", ppid="1", body=[], foot="", bg="1 shell running", since=None)
t = time.perf_counter()
for _ in range(200):
    bw._bgw.clear()
    bw.bg_quiet(s, NOW)
per = (time.perf_counter() - t) / 200 * 1000
check(f"bg_quiet with 30 sub-agent transcripts: {per:.3f} ms a call (< 1 ms)", per < 1.0, per)

print(f"\n{'FAILED ' + str(fails) if fails else 'all passed'}")
sys.exit(1 if fails else 0)
