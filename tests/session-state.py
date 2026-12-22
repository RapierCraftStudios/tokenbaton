#!/usr/bin/env python3
"""session state from the screen, on real pane captures (tests/fixtures/panes, tmux capture-pane -p -e):
   a working line above the input box means working whatever is listed below it; running sub-agents or background
   tasks are 'waiting on its own job', never 'your move'. And every 'needs you' wakes the copilot straight away, as
   its own turn, even while the owner is chatting with it.   python3 tests/session-state.py"""
import datetime, importlib.machinery, importlib.util, os, sys, tempfile, threading, time

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-state-test-")    # never the real state dir
os.environ.pop("TOKENBATON_BOARD_TEST", None)
HERE = os.path.dirname(os.path.realpath(__file__))
FIX = os.path.join(HERE, "fixtures", "panes")
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
board = bw.board
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


SCREENS, HOOKS = {}, {}
board.tmux = lambda *a: ("x" if a[0] == "list-sessions" else
                         "\n".join(f"{p}\t0.{i}\t/home/u/p\t{1000 + i}\t1:1" for i, p in enumerate(SCREENS)) if a[0] == "list-panes" else
                         SCREENS[a[a.index("-t") + 1]] if a[0] == "capture-pane" else "")
board.runs_claude = lambda pid, depth=4: True
board.hook_states = lambda: dict(HOOKS)


def state(name, text, hook=None):
    """(board state, baton state, job/background line) for one screen"""
    SCREENS.clear(); HOOKS.clear()
    SCREENS["%1"] = text
    if hook:
        HOOKS["%1"] = (hook, datetime.datetime.now() - datetime.timedelta(minutes=3))
    s = board.scan()[0]
    raw = s.state
    bw._with_job(s)
    return raw, s.state, getattr(s, "job", "")


p38 = open(os.path.join(FIX, "pane38.ansi")).read()
p148 = open(os.path.join(FIX, "pane148.ansi")).read()
t38 = open(os.path.join(FIX, "pane38.txt")).read()            # the same screens without styling: the variants below
t148 = open(os.path.join(FIX, "pane148.txt")).read()
check("fixtures are real captures with the input box", "❯" in p38 and "❯" in p148)

# (1) the reported misreads
r = state("%38", p38)
check("%38: spinner above the box, sub-agent list and update notice below: working", r[0] == "busy" and r[1] == "busy", r)
r = state("%38", p38, hook="idle")
check("%38 with a stale 'idle' hook: the screen's working line wins", r[1] == "busy", r)
r = state("%148", p148)
check("%148: working", r[1] == "busy", r)
SCREENS["%1"] = p38
check("%38: the working line is the session's activity", board.scan()[0].body[-1].startswith("✢ Thinking…"), board.scan()[0].body[-1])
check("%38: the footer is the status line under the box, not the sub-agent rows alone", "account 1" in board.scan()[0].foot)
check("%38: the account is found under a sub-agent list", board.scan()[0].acct == "account 1")


def without_spinner(t):
    return "\n".join(l for l in t.split("\n") if "Thinking…" not in l and "Bloviating…" not in l)


# main turn over, sub-agents still running: waiting on its own job, never your move
idle38 = without_spinner(t38).replace("esc to i…", "")
r = state("%38 idle", idle38)
check("main turn over, sub-agents running: waiting on its own job", r[0] == "idle" and r[1] == "job" and "sub-agents running" in r[2], r)
# background tasks only (no agent rows)
bg = "\n".join(l for l in idle38.split("\n") if "◯" not in l and "● main" not in l)
r = state("background tasks", bg)
check("main turn over, background tasks running: waiting on its own job", r[1] == "job" and "background task" in r[2], r)
# a plain finished turn (148 without spinner or esc to interrupt): your move
idle148 = without_spinner(t148).replace(" · esc to interrupt", "")
r = state("%148 idle", idle148)
check("plain finished turn: your move", r[1] == "idle", r)

# working lines that aren't: no false 'working'
lines = idle148.split("\n")
pi = max(i for i, l in enumerate(lines) if l.startswith("❯"))
r = state("bullet", "\n".join(lines[:pi - 1] + ["  - Running the tests…", "- Next: deploying…", "✻ Worked for 1m 34s", ""] + lines[pi - 1:]))
check("a list item or the turn-done line above the box is not a working line", r[1] == "idle", r)
r = state("old spinner", "\n".join(lines[:5] + ["✶ Bloviating… (1m 34s · ↓ 6.5k tokens)"] + lines[5:]))
check("a working line far up in the scrollback doesn't count", r[1] == "idle", r)
r = state("truncated footer", idle148.replace("PR #6900", "PR #6900 · esc to i…"))
check("a footer cut to 'esc to i…' still means working", r[1] == "busy", r)
ask = "\n".join(lines[:pi] + [" Do you want to proceed?", "❯ 1. Yes", "  2. No"] + lines[pi + 1:])
r = state("menu", ask)
check("a permission menu is still 'needs you'", r[1] == "ask", r)

# (2) 'needs you' wakes: straight away, its own turn, even while the owner chats
st = bw.auto_settings()
now = time.time()
bw._auto_last = now                                      # a wake just ran: an ordinary update would wait for the gap
bw._auto_q.clear(); bw._auto_kick.clear()
bw.auto_event({"t": now, "id": "%7", "from": "busy", "to": "ask", "label": "s7"})
check("a 'needs you' kicks the wake loop", bw._auto_kick.is_set())
due, why = bw.auto_next(list(bw._auto_q), st, now)
check("…and is due now, no debounce, no gap", due is not None and due <= now + 0.01, (due and due - now, why))
due, _ = bw.auto_next(list(bw._auto_q), {**st, "quiet_from": "00:00", "quiet_to": "23:59"}, now)
check("…even in quiet hours", due is not None and due <= now + 0.01, due and due - now)
check("…but not when wake turns are off", bw.auto_next(list(bw._auto_q), {**st, "wake": False}, now)[0] is None)
bw._auto_q.append({"t": now, "kind": "move", "id": "%8", "label": "s8"})
folded = bw.auto_since()
check("the owner's message folds in other updates, never a 'needs you'",
      [e["kind"] for e in bw._auto_q] == ["ask"] and "needs you" not in folded, (bw._auto_q, folded))
mv = [{"t": now, "kind": "move", "id": "%9", "label": "s9"}]
check("ordinary updates still wait for the gap", bw.auto_next(mv, {**st, "quiet_from": "", "quiet_to": ""}, now)[0] > now + 1)

# the real loop: the owner is chatting (copilot busy) when a session starts needing them
wakes = []
bw.auto_wake = lambda evs: wakes.append((time.time(), [e["kind"] for e in evs]))
for f in ("auto_execute", "goal_refresh"):
    setattr(bw, f, lambda *a, **k: None)
bw.goal_stalls = bw.auto_stalls = lambda *a, **k: None
bw.auto_settings = lambda new=None: {**st, "quiet_from": "", "quiet_to": ""}
bw._auto_q.clear(); bw._auto_runs.clear()
bw._cop_lock.acquire()                                    # the owner's chat turn
threading.Thread(target=bw.auto_loop, daemon=True).start()
time.sleep(0.5)
bw.auto_event({"t": time.time(), "id": "%7", "from": "busy", "to": "ask", "label": "s7"})
time.sleep(1.0)
check("while the owner's turn runs, nothing jumps in", wakes == [], wakes)
t_end = time.time()
bw._cop_lock.release(); bw._auto_kick.set()               # what the chat handler does when its turn ends
for _ in range(40):
    if wakes:
        break
    time.sleep(0.05)
check("the 'needs you' gets its own wake turn right after", wakes and wakes[0][1] == ["ask"], wakes)
check("…within a second, not the loop's 5 s tick", wakes and wakes[0][0] - t_end < 1.0, wakes and round(wakes[0][0] - t_end, 2))

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
