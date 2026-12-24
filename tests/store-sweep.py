#!/usr/bin/env python3
"""Old records don't stay open in the decision store (audit of 2026-12-22, item 17): once an hour, a prompt answered long ago
that has left the screen is closed, and so is a card whose session is gone. What may still be live is left alone.
   nice -n19 python3 tests/store-sweep.py"""
import os, sys
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [p for p in sys.path if os.path.realpath(p or ".") != HERE]      # tests/typing.py is not the stdlib's
import datetime, importlib.machinery, importlib.util, shutil, tempfile, time, types

T = tempfile.mkdtemp(prefix="baton-store-sweep-")
os.environ.update(TOKENBATON_HOME=os.path.join(T, "home"), TOKENBATON_COPILOT_HOME=os.path.join(T, "copilot"), TOKENBATON_TMUX_SOCKET="store-sweep-none")
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
H, NOW, fails = 3600, time.time(), 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({str(detail)[:400]})" if not cond else ""), flush=True)
    fails += not cond


def sess(pid, state="idle", body=()):
    return types.SimpleNamespace(id=pid, state=state, since=datetime.datetime.fromtimestamp(NOW - 9 * H), title=pid, body=list(body),
                                 harness="claude", draft="", suggest="")


ASK = ["Do you want to proceed?", "❯ 1. Yes", "  2. No"]
SS = [sess("%1"), sess("%2", "ask", ASK), sess("%3")]
TMUX = {"%1", "%2", "%3", "%4"}                            # %4: tmux has it, this scan missed it
bw.dec_panes_gone = lambda pids: {p for p in pids if p not in TMUX}
S = bw.ds()


def prompt(iid, pid, ago, decided=True, s=None):
    S.raise_item(iid, "prompt", ref=pid, session=pid, title="proceed?", t=NOW - ago * H, by="session",
                 body={"sig": bw.dec_prompt_sig_of(s) if s else "x", "ctx": ""})
    if decided:
        S.transition(iid, "approved", by="owner", how="owner click", answer="pressed 4", t=NOW - ago * H + 30)


def card(iid, to, ago=200, **body):
    S.raise_item(iid, "card", session=to, copilot="", title="t", t=NOW - ago * H, body={"do": "send", "to": to, "text": "x", **body})


prompt("s:%3:1", "%3", 70)                                  # the record of the audit
prompt("s:%2:1", "%2", 70, s=SS[1])                         # answered, but still on its screen
prompt("s:%4:1", "%4", 70)
prompt("s:%9:1", "%9", 70)                                  # its session is gone
prompt("s:%1:1", "%1", 0.5)                                 # answered half an hour ago: dec_prompts_sync has it
card("c:gone", "%9")
card("c:srv", "%7@1797000000")                             # another tmux server's session
card("c:live", "%1")
card("c:missed", "%4")
card("c:new", "")                                          # starts a session: none to be gone
S.raise_item("q:q1@1", "ask", ref="q1", session="%9", t=NOW - 200 * H)
S.raise_item("q:q2@1", "ask", ref="q2", session="%9", t=NOW - 200 * H)
S.transition("q:q2@1", "answered", by="owner", answer="b")
card("c:open", "%9", q="q1")
card("c:shut", "%9", q="q2")
card("c:running", "%9", cid="run.0", do="exit")
bw._claims_load(); bw._claims["run.0"] = {"st": "running", "t": NOW, "ev": None}
st = lambda i: S.get(i)["status"]
every = {r["id"]: r["status"] for r in S.recent(0)}

check("no scan yet: nothing is closed, and the hour isn't used up", bw.dec_sweep([], NOW) == 0 and {r["id"]: r["status"] for r in S.recent(0)} == every)
n = bw.dec_sweep(SS, NOW)
x = S.get("s:%3:1")
check("a prompt answered days ago is executed, by whom and how as recorded",
      (x["status"], x["decided_by"], x["how"], x["result"], x["decision"]) == ("executed", "owner", "owner click", "pressed 4", "approved"), x)
check("... also when its session is gone", st("s:%9:1") == "executed")
check("one that is still on its screen stays", st("s:%2:1") == "approved")
check("one whose pane this scan missed stays", st("s:%4:1") == "approved")
check("one answered just now stays (the scan's own look closes it)", st("s:%1:1") == "approved")
check("a card for a session that is gone expires, saying so", (st("c:gone"), S.get("c:gone")["reason"]) == ("expired", "its session is gone"))
check("... and one for an earlier tmux server's session", st("c:srv") == "expired")
check("cards for live sessions, for one the scan missed, and for new ones stay", [st(i) for i in ("c:live", "c:missed", "c:new")] == ["pending"] * 3)
check("an open question keeps its option cards; one that was answered doesn't", (st("c:open"), st("c:shut"), st("q:q1@1")) == ("pending", "expired", "pending"))
check("a card that is running now is never closed under it", st("c:running") == "pending")
check("it says how many", n == 5, n)

TMUX.discard("%4")
check("at most once an hour", bw.dec_sweep(SS, NOW + 3500) == 0 and st("c:missed") == "pending")
check("... then what went since", bw.dec_sweep(SS, NOW + 3700) == 3 and [st(i) for i in ("c:missed", "s:%4:1", "s:%1:1")] == ["expired", "executed", "executed"])
check("the next hour has nothing to do", bw.dec_sweep(SS, NOW + 7400) == 0)

SS[1].body = ["Another question?", "❯ 1. Yes", "  2. No"]
check("another prompt on that screen: the old one is closed", bw.dec_sweep(SS, NOW + 11100) == 1 and st("s:%2:1") == "executed")
prompt("s:%2:2", "%2", 70, s=SS[1])
bw._srv[0] = f"{int(NOW - 10 * H)}:1"
check("the same words in a pane of a newer tmux server are another session's", bw.dec_sweep(SS, NOW + 14800) == 1 and st("s:%2:2") == "executed")
shutil.rmtree(T)
print("store sweep: " + ("all passed" if not fails else f"{fails} failed"))
sys.exit(1 if fails else 0)
