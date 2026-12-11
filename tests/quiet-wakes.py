#!/usr/bin/env python3
"""a session that stays 'waiting on its own job' and ends a turn with no news ('Still waiting on the agents.')
is coalesced, not a copilot wake; state changes, PRs, commits, outcomes, and the first finish after a copilot
send always wake. Counted in /api/perf. Synthetic transcripts, no tmux, no copilot turn.
python3 tests/quiet-wakes.py"""
import datetime, importlib.machinery, importlib.util, json, os, sys, tempfile, time, types

TMP = tempfile.mkdtemp(prefix="baton-quietwake-test-")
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



def say(pid, text):
    append(pid, ai(time.time(), text))


def turn(pid, frm, to, text=None):
    """a turn end: optional new final message, then the state change; returns the wake lines"""
    if text is not None:
        say(pid, text)
    ev(pid, frm, to)
    return lines()


append("%1", user(T0, "audit the public pages"), ai(T0 + 30, "Launched 4 agents to audit the public pages."))
n0 = bw._quiet["n"]

# the session rests in 'job' (its agents running), as it does between no-news turns
check("first finish into job wakes (no earlier state known)", len(turn("%1", "busy", "job")) == 1)
for frm, to in (("job", "busy"),):
    ev("%1", frm, to)

# 1. suppress: job → job with no-news lines
for i, txt in enumerate(["Still waiting on the agents.", "Nothing new since the last update.", "No change; the agents are still running.",
                         "Still running.", "Waiting on the 4 audit agents.", "No news yet, still waiting on the background jobs."]):
    ls = turn("%1", "busy", "job", txt)
    check(f"no-news finish {txt!r}: no wake", ls == [], ls)
check("…each counted once", bw._quiet["n"] - n0 == 6, bw._quiet["n"] - n0)
check("…and listed with its text", bw._quiet["last"][-1]["said"].startswith("No news yet"), bw._quiet["last"][-1:])
r = bw.perf_report()
check("/api/perf reports the count", r.get("quiet_wakes", {}).get("n") == bw._quiet["n"], r.get("quiet_wakes"))

# 2. the wake loop sees nothing to wake for (no copilot turn)
say("%1", "Still waiting on the agents to finish.")
ev("%1", "busy", "job")
q = take()
check("wake loop: a no-news job finish is nothing new", bw.auto_new_turns(q) == [], q)
bw.auto_wake(q)
check("…and runs no copilot turn", turns == [], turns)

# 3. nearly identical to the previous final message (long, no pattern): no wake
LONG = ("Three of four audit agents are working through the marketing pages, pricing page, docs index and legal pages; "
        "the fourth is checking the blog templates and RSS output. I'll summarise when all four report back to me.")
check("a long progress line (not a pattern) wakes the first time", len(turn("%1", "busy", "job", LONG)) == 1)
check("…the same line again (case/punctuation aside): no wake", turn("%1", "busy", "job", LONG.upper() + "!!") == [])

# 4. must wake: news in the text, even short and pattern-like
for txt in ("Still waiting on the agents; PR #4410 is open.", "Still waiting on CI for commit 4bd8a13.",
            "Still running, but the link checker failed on /pricing.", "Still waiting: lint passed, tests next.",
            "Still waiting on the agents, one is blocked on a login.", "Still running; got an error from the sitemap agent.",
            "Still waiting on https://github.com/x/y/pull/12 to finish."):
    ls = turn("%1", "busy", "job", txt)
    check(f"news {txt[:50]!r}: wakes", len(ls) == 1, ls)

# 5. must wake: state changes
ls = turn("%1", "busy", "idle", "Still waiting on the agents.")
check("job → your move (idle) with a no-news line: wakes", len(ls) == 1 and "your move" in ls[0], ls)
ev("%1", "idle", "busy")
ls = turn("%1", "busy", "job", "Still waiting on the agents again.")
check("your move → job (rested idle before): wakes", len(ls) == 1, ls)
ev("%1", "job", "busy")
ls = turn("%1", "busy", "ask", "Still waiting on the agents.")
check("job → needs you: wakes", any("needs you" in l for l in ls), ls)
ev("%1", "ask", "busy")
ls = turn("%1", "busy", "job", "Nothing new.")
check("needs you → job: wakes", len(ls) == 1, ls)
check("…then job → job no-news: quiet again", turn("%1", "busy", "job", "Still nothing new here.") == [])

# 6. must wake: the first finish after a copilot send, and only the first
bw.cop_task_add("%1", "any news on the audit?", {"why": "check"}, time.time() - 1)
ls = turn("%1", "busy", "job", "Still waiting on the agents.")
check("first finish after a copilot send: wakes", len(ls) == 1, ls)
check("…the next no-news finish is quiet again", turn("%1", "busy", "job", "No change, still waiting on the agents.") == [])

# 7. a no-news finish isn't reported later as new (same final message landing idle after its job ends)
ev("%1", "job", "idle")
ev("%1", "idle", "busy")
ls = turn("%1", "busy", "job", "Still running.")
check("rested idle (job ended) → job: wakes", len(ls) == 1, ls)

# 8. ordinary sessions never go quiet
ls = turn("%2", "busy", "idle", "Still waiting on the agents.")
check("not a job session: wakes", len(ls) == 1, ls)

# 9. folded updates drop quiet finishes too
ev("%1", "job", "busy")
say("%1", "Still waiting on the agents.")
ev("%1", "busy", "job")
check("a user turn folds in no quiet finish", "Still waiting on the agents" not in bw.auto_since())

# 10. after a restart nothing is known: the 'job → busy' event that starts the turn says where it rested
bw._end_state.pop("%1", None)
ev("%1", "job", "busy")
ls = turn("%1", "busy", "job", "Still waiting on the agents (after a restart).")
check("first finish since a restart, rested in job: no wake", ls == [], ls)
bw._end_state.pop("%1", None)
ev("%1", "idle", "busy")
ls = turn("%1", "busy", "job", "Still waiting on the agents, after a restart.")
check("…rested idle: wakes", len(ls) == 1, ls)

# 11. latency: the decision is a regex and a compare
e = {"kind": "move", "id": "%9", "t": time.time(), "job": "x", "prev": "job", "said": "Still waiting on the agents.", "skey": (1, 2)}
t0 = time.perf_counter()
for i in range(2000):
    e.pop("quiet", None)
    bw.quiet_finish(e)
us = (time.perf_counter() - t0) / 2000 * 1e6
check(f"quiet_finish costs {us:.1f} µs (< 1 ms, under nice 19)", us < 1000)

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
