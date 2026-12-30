#!/usr/bin/env python3
"""An exit card approved while its session works or waits on its own job (audit 2026-12-22, item 14: one card refused 4
times in 2 s). The approval is kept and /exit goes in once that is over, after every check again; a session that changed
in between gives the card back with the reason; a prompt or text in the box is refused without losing the card; only the
owner's approval waits; dismissed, restarted and proposed-again cards do the right thing. Real decision store and claims
in a temp dir, stand-in sessions, a real clean git checkout.
   python3 tests/exit-waits.py"""
import datetime, importlib.machinery, importlib.util, os, subprocess, sys, tempfile, time, types

T = tempfile.mkdtemp(prefix="baton-exitwait-test-")
os.environ.update(TOKENBATON_HOME=os.path.join(T, "home"), TOKENBATON_TMUX_SOCKET="exitwait-none-%d" % os.getpid(),
                  TOKENBATON_BOARD_AUTOLABEL="0", TOKENBATON_EXIT_SETTLE_S="10")
os.environ.pop("TMUX", None)
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]   # tests/typing.py must not stand in for typing
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else "")); fails += not cond


def git(d, *a):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main", "-C", d, *a],
                   check=True, capture_output=True)


R = os.path.join(T, "remote.git"); os.makedirs(R); git(R, "init", "-q", "--bare")
W = os.path.join(T, "proj"); subprocess.run(["git", "clone", "-q", R, W], check=True, capture_output=True)
open(os.path.join(W, "f"), "w").write("x"); git(W, "add", "-A"); git(W, "commit", "-qm", "c"); git(W, "push", "-q", "origin", "HEAD:main")

SS, typed, turns, IDENT = {}, [], {}, {}


def sess(pid, state="job", draft=""):
    SS[pid] = types.SimpleNamespace(id=pid, state=state, draft=draft, since=datetime.datetime.now(), title=pid, body=[],
                                    suggest="", harness="claude", stuck="")
    IDENT[pid] = {"sid": "s" + pid}
    return SS[pid]


bw.panes_info = lambda: {p: {"cwd": W} for p in SS}
bw.sessions = lambda fresh=False: list(SS.values())
bw.find = lambda pid: SS.get(pid)
bw.session_peek = lambda pid, max_age=10.0: SS.get(pid)
bw.dec_panes_gone = lambda pids: {p for p in pids if p not in SS}
bw.type_text = lambda s, text, enter, hold=False: typed.append((s.id, text))
bw.sessions_stale = lambda: None
bw.exit_ended = lambda pid: None                   # seeing the session end: tests/exit-click.py, tests/winboard.py
bw.pane_ident = lambda pid: IDENT.get(pid)
bw.card_ident = lambda pid: dict(IDENT[pid])
bw.pane_mismatch = lambda pid, *ex, now=None: "" if all(e == IDENT[pid] for e in ex if e) else "it is another session now"
bw.session_id_for = lambda pid: pid
bw.transcript_path = lambda sid: sid
bw.task_turns = lambda path: turns.get(path, [])
os.makedirs(bw.COP_DIR, exist_ok=True)
bw.dec_migrate(); bw.dec_log_follow()
bw.exit_git(W, wait=5)
n = [0]


def card(pid, state="job", draft="", again=False):
    if not again:
        sess(pid, state, draft)
    n[0] += 1
    t = time.time()
    c = {"do": "exit", "to": pid, "why": "its work is shipped", "cid": f"x{n[0]}.0"}
    bw.dec_raise_turn(t, [c])
    bw.cop_log(ev="turn", t=t, msg="m", answer="a", actions=[c])
    return c


def tray(c):
    bw._cache = list(SS.values())
    d = bw.decisions_build()
    return next((x for x in d["items"] if x["id"] == c["item"]), None), d["n"]


def approve(*cards):
    out = []
    bw.batch_run([{"i": i, "do": "exit", "to": c["to"], "card": c, "moved": " (it had changed)"} for i, c in enumerate(cards)], out.append)
    return sorted(out, key=lambda r: r["i"])


def status(c):
    return bw.ds().get(c["item"])["status"]


def settle():
    """the watcher sees every session idle, and again after the settle time"""
    t = time.time()
    bw.exit_wait_tick(t); bw.exit_wait_tick(t + 11)


waiting = lambda c: c["item"] in bw.dec_state()["exitwait"]

# ── the card says it waits; approving keeps the approval ──
c = card("%1")
x, k = tray(c)
check("before approval: the card says what it waits for", x["waits"] == "it is waiting on its own job: once you approve, it exits when its job is done", x)
check("…and still counts as yours to decide", k == 1, k)
r = approve(c)[0]
check("approved: 'approved: exits when its job is done…', no error", r.get("done") == "approved: exits when its job is done…" and r.get("waits") and r.get("wt"), r)
check("nothing was typed, the store still has it pending", not typed and status(c) == "pending", (typed, status(c)))
x, k = tray(c)
check("tray: it stays, waiting on the session and not on the owner", x and x.get("waiting") and not x.get("waits") and k == 0, (x, k))
log = [d for d in bw._card_log(0) if d.get("ev") == "approve"]
check("the log has the approval as the page shows it (no 'it had changed' tail)", log and log[-1]["card"]["done"].endswith("job is done…") and log[-1]["card"].get("wt"), log[-1:])
check("ACTIONS tells the copilot it is approved", "APPROVED by the owner: baton sends /exit" in bw.cop_actions_section(), bw.cop_actions_section())
settle()
check("while the job runs: nothing is typed", not typed and waiting(c))
SS["%1"].state = "busy"; settle()
check("while its job's result is worked on: nothing is typed", not typed and waiting(c))
SS["%1"].state = "idle"; t = time.time()
bw.exit_wait_tick(t); bw.exit_wait_tick(t + 5)
check("just idle: not yet", not typed and waiting(c))
SS["%1"].state = "busy"; bw.exit_wait_tick(t + 6); SS["%1"].state = "idle"; bw.exit_wait_tick(t + 12)
check("a turn in between starts the wait over", not typed and waiting(c))
bw.exit_wait_tick(t + 23)
check("idle long enough: /exit, once", typed == [("%1", "/exit")] and status(c) == "executed" and not waiting(c), (typed, status(c)))
bw.exit_wait_tick(t + 60)
check("never again", len(typed) == 1, typed)
typed.clear()

# ── four clicks in two seconds ──
c = card("%2", "busy")
rs = [approve(c)[0] for _ in range(4)]
check("approved 4 times while it works: 4 times the same answer, no refusal", all(r.get("done") == "approved: exits when its turn is over…" for r in rs), rs)
SS["%2"].state = "idle"; settle()
check("…and one /exit", typed == [("%2", "/exit")], typed)
typed.clear()

# ── what changed in between gives it back ──
def back(name, pid, change, want):
    c = card(pid); approve(c); SS[pid].state = "idle"; undo = change(pid); settle()
    x, _ = tray(c)
    check(f"{name}: not ended, back in the tray with the reason", not typed and status(c) == "pending" and not waiting(c) and x
          and want in (x.get("held") or x.get("blocked") or "") and not x.get("waiting"), (typed, status(c), x))
    if undo:
        undo()
    return c


def said(pid, text):
    turns[pid] = [{"k": "you", "t": text, "ts": time.time() + 1}]


c = back("a message went to it", "%3", lambda p: said(p, "one more thing"), "something was sent to it after you approved")
r = approve(c)[0]
check("…approving it again ends it at once", r.get("done") == "ended" and typed == [("%3", "/exit")], (r, typed))
typed.clear()
back("the owner typed in its terminal", "%4", lambda p: bw._touch.__setitem__(p, time.time() + 1), "something was sent to it after you approved")
back("text in its box", "%5", lambda p: setattr(SS[p], "draft", "half"), "its input box has text")
back("another session in its pane", "%6", lambda p: IDENT.__setitem__(p, {"sid": "other"}), "another session")
back("its job died", "%7", lambda p: setattr(SS[p], "stuck", "x"), "its job stopped without reporting back")
real = bw.ds().pending
bw.ds().pending = lambda kind=None, **kw: [{"id": "t:1"}] if kind == "choice" and kw.get("session") else real(kind=kind, **kw)
back("it ended with a choice for the owner", "%8", lambda p: None, "a choice for you")
del bw.ds().pending


def dirty(pid):
    f = os.path.join(W, "late"); open(f, "w").write("l")
    return lambda: (os.remove(f), bw._exit_git.clear(), bw.exit_git(W, wait=5))


undo = dirty("%9"); c = card("%9"); approve(c); SS["%9"].state = "idle"; settle()
check("its folder is dirty: the owner's click counts all the same", typed == [("%9", "/exit")] and status(c) == "executed", (typed, status(c)))
typed.clear(); undo()

c = card("%10"); approve(c); said("%10", "<task-notification><task-id>b1</task-id></task-notification>")
SS["%10"].state = "idle"; settle()
check("its job's own report is no message from anyone: it ends", typed == [("%10", "/exit")], typed)
typed.clear()

# ── what can't wait is refused, and the card is not lost ──
for pid, state, draft, why in (("%11", "ask", "", "it is showing a prompt"), ("%12", "idle", "half", "its input box has text")):
    c = card(pid, state, draft); r = approve(c)[0]
    x, _ = tray(c)
    check(f"{why}: refused, the card stays to approve again", r.get("error") == "not ending it: " + why and status(c) == "pending" and x and x["waits"] == "not yet: " + why, (r, x))
c = card("%13")
with bw.dec_as("auto", "auto-approve"):
    check("an automatic approval never waits", bw.exit_hold("%13", c["item"]) is None and not waiting(c))

lines = []
bw.learn_tick_log = lambda now, line: lines.append(line)
bw._learn["promoted"] = {"exit": {"on": True}}
bw.aa_settings = lambda new=None: {"on": True, "types": {}}
bw.auto_settings = lambda new=None: {"paused": False, "wake": True, "scale": 1.0}
bw.auto_quiet = lambda st=None: False
c = card("%17"); approve(c); tray(c); bw.learn_sweep(time.time())
check("the learner leaves a card the owner approved alone", lines and f"{c['item']} exit %17: approved: exits when" in lines[-1], lines[-1:])
bw._learn["promoted"] = {}

# ── the card's other ends ──
c = card("%14"); approve(c); bw.decisions_act("dismiss", c["item"]); SS["%14"].state = "idle"; settle()
check("dismissed while it waits: never ended", not typed and status(c) == "dismissed" and not waiting(c), (typed, status(c)))
c = card("%15"); approve(c); c2 = card("%15", again=True)
check("proposed again while it waits: the old card is superseded", status(c) == "superseded" and c2["item"] != c["item"], status(c))
bw.exit_wait_tick(); x, _ = tray(c2)
check("…and the approval goes with it", waiting(c2) and not waiting(c) and x.get("waiting"), x)
bw._exit_idle.clear(); SS["%15"].state = "idle"; settle()       # as after a restart: only what is on disk is left
check("…it still ends, from what is on disk", typed == [("%15", "/exit")] and status(c2) == "executed", (typed, status(c2)))
typed.clear()
c = card("%16"); approve(c); SS["%16"].state = "idle"; bw._stopping.set(); settle(); bw._stopping.clear()
check("baton is stopping: it still waits, for after the restart", not typed and waiting(c) and status(c) == "pending", (typed, status(c)))
settle()
check("…and then ends", typed == [("%16", "/exit")], typed)

print(); print("all passed" if not fails else f"{fails} failed"); sys.exit(1 if fails else 0)
