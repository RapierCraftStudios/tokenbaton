#!/usr/bin/env python3
"""Is a session free to take a held send? Read off captured screens of Codex, pi and Claude Code, working and idle
(tests/fixtures/panes/idle/: their layouts as Codex 0.177.4 and pi 1.9 draw them, at 53 and 100 columns), and off Codex's
rollout. Live 2026-12-16: a held send to a Codex session went in mid-turn, because Codex's status line carried the
model's own header ('• Investigating … (1m 02s • esc to interrupt)', cut at 53 columns) that a fixed verb list missed,
and the rollout reader looked at the last 256 kB only, which a long turn's tool output had filled.
   python3 tests/sendq-idle.py"""
import importlib.machinery, importlib.util, json, os, sys, tempfile, time, types

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]
FIX = os.path.join(HERE, "fixtures", "panes")
T = tempfile.mkdtemp(prefix="baton-sendq-idle-")
os.makedirs(os.path.join(T, "panes"))
os.environ.update(TOKENBATON_HOME=T, TOKENBATON_TMUX_SOCKET="baton-sendq-idle-%d" % os.getpid(), TOKENBATON_BOARD_AUTOLABEL="0")
os.environ.pop("TMUX", None)
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
board, harness = bw.board, bw.harness
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else "")); fails += not cond


def cap(name):
    return open(os.path.join(FIX, name)).read().rstrip("\n").split("\n")


def plain(c):
    p = [l.rstrip() for l in board.unlink(c)]
    while p and not p[-1]:
        p.pop()
    return p


try:
    # ── screens: (text in the box, working) as a held send's check reads them ──
    CODEX = [("idle/codex-working-header-53.txt", "", True, "the model's own header, its timer cut at 53 columns, ◦ bullet"),
             ("idle/codex-working-wait-53.txt", "", True, "Waiting for background terminal, 'esc to i…'"),
             ("idle/codex-working-compact-queued-53.txt", "", True, "compacting, with Codex's own queue under it"),
             ("idle/codex-working-reasoning-100.txt", "", True, "a reasoning header at 100 columns"),
             ("codex-working.ansi", "", True, "Working (real 0.177.4 capture)"),
             ("idle/codex-working-streaming-53.txt", "", True, "streaming a reply: no status line, 'esc to interrupt' in its footer"),
             ("idle/codex-idle-bgterm-53.txt", "", False, "idle: 'Worked for', a background terminal, '(8s total)' in its reply"),
             ("idle/codex-idle-draft-53.txt", "and the download test too", False, "idle with text typed in its box"),
             ("codex-idle.ansi", "", False, "idle (real 0.177.4 capture)")]
    for name, text, busy, what in CODEX:
        got = bw.look_screen(cap(name))
        check(f"Codex {what}: {'working' if busy else 'not working'}, box {text or 'empty'!r}", got == (text, busy), got)
        check(f"…the board's own scan agrees ({name})", bool(board.codex_working(plain(cap(name)), *board.codex_box(plain(cap(name))))) == busy)
    PI = [("idle/pi-working.txt", True, "working (its spinner above the box)"),
          ("idle/pi-compacting.txt", True, "compacting"), ("idle/pi-idle.txt", False, "idle (two blank lines above the box)")]
    for name, busy, what in PI:
        got = bw.look_screen(cap(name), lambda: harness.PI)
        check(f"pi {what}: {'working' if busy else 'not working'}, box empty", got == ("", busy), got)
    for name, text, busy, what in (("pane148.ansi", "", True, "working (real capture)"),
                                   ("idle/claude-idle.ansi", "", False, "idle, its dim suggestion in the box"),
                                   ("prompt-none.ansi", "ship it to staging", False, "idle with text typed (real capture)")):
        got = bw.look_screen(cap(name))
        check(f"Claude Code {what}: box {text or 'empty'!r}, {'working' if busy else 'not working'}", got == (text, busy), got)
    got = bw.look_screen(cap("codex-approve.ansi"))
    check("Codex approval prompt: no box (a held send waits; nothing is typed into it)", got[0] is None, got)

    # ── a send waits while a Codex or pi works, by the screen alone too (the scan said idle a moment ago) ──
    S = lambda **k: types.SimpleNamespace(**{"id": "%1", "state": "idle", "harness": "codex", **k})
    orig = bw.send_look
    for hn in ("codex", "pi"):
        bw.send_look = lambda pid: ("", True)
        check(f"{hn}: a working line on screen holds it though the scan said idle", bw.send_hold(S(harness=hn)) == "it is working")
        bw.send_look = lambda pid: ("", False)
        check(f"{hn}: idle with an empty box: it goes now", bw.send_hold(S(harness=hn)) == "")
    bw.send_look = lambda pid: ("", True)
    check("Claude Code working: it goes now (Claude Code queues it itself)", bw.send_hold(S(harness="claude")) == "")
    bw.send_look = orig

    # ── the rollout: a turn's start stays known however much it writes ──
    R = os.path.join(T, "rollout-2026-12-16T10-00-00-01a279f2-f976-7d60-a2b9-3fe8352c5cd5.jsonl")
    iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + ".%03dZ" % (t % 1 * 1000)   # ms, as Codex
    def ev(f, t, typ, **p):
        f.write(json.dumps({"timestamp": iso(t), "type": "event_msg", "payload": {"type": typ, **p}}) + "\n")
    def out(f, kb):
        blob = "x" * 1000
        for _ in range(kb):
            f.write(json.dumps({"timestamp": iso(time.time()), "type": "response_item",
                                "payload": {"type": "function_call_output", "output": blob}}) + "\n")
    with open(R, "w") as f:
        ev(f, time.time() - 60, "task_started"); ev(f, time.time() - 50, "task_complete")
        ev(f, time.time() - 30, "task_started"); out(f, 3000)            # 3 MB of tool output in one turn
    t = board.codex_tail(R)
    check("a turn that wrote 3 MB since it started still reads as working (first look)", t.get("state") == "busy", t)
    with open(R, "a") as f:
        out(f, 400)
    check("…and as it writes on (read on from the last look)", board.codex_tail(R).get("state") == "busy")
    with open(R, "a") as f:
        f.write('{"timestamp": "' + iso(time.time()) + '", "type": "event_msg", "payload": {"type": "task_comp')
    check("…a line still being written is left for the next look", board.codex_tail(R).get("state") == "busy")
    with open(R, "a") as f:
        f.write('lete"}}\n')
    check("…its turn's end: not working, at once", board.codex_tail(R).get("state") == "idle")
    board._cx_tail.clear()
    check("…and a fresh look (a restart of baton) says the same", board.codex_tail(R).get("state") == "idle")
    with open(R, "a") as f:
        ev(f, time.time(), "task_started"); out(f, 300)
    t0 = time.time(); board.codex_tail(R); took = time.time() - t0
    check(f"reading on costs only what was added ({took * 1000:.0f} ms < 100)", took < 0.1, took)

    # ── a Codex started again on a rollout whose last turn never ended (it died mid-turn) is not working ──
    fh = open(R)                                       # this process holds it open, as a codex does: it is "the codex"
    me = os.getpid()
    board._cx_procs.pop(me, None)
    P = plain(cap("codex-idle.ansi")); C = cap("codex-idle.ansi")
    with open(R, "a") as f:
        ev(f, board.proc_started(me) - 120, "task_started")    # from before this process started
    s = board.scan_codex("%9", "t:1.0", T, "1", me, C, P)
    check("a turn started before this Codex did (it died mid-turn, then resumed): not working", s.state == "idle", s.state)
    with open(R, "a") as f:
        ev(f, time.time(), "task_started")
    board._cx_procs.pop(me, None)
    s = board.scan_codex("%9", "t:1.0", T, "1", me, C, P)
    check("…a turn it started itself: working", s.state == "busy", s.state)
    fh.close()

    # ── pi without baton's extension: its spinner, not how recently a file changed ──
    for name, want in (("idle/pi-working.txt", "busy"), ("idle/pi-idle.txt", "idle")):
        c = cap(name)
        s = board.scan_pi("%8", "t:1.0", T, "1", 999999999, c, plain(c))
        check(f"pi without the extension, {name.split('/')[-1]}: {want}", s.state == want, s.state)
finally:
    __import__("shutil").rmtree(T, ignore_errors=True)
print("FAILED: %d" % fails if fails else "all ok")
sys.exit(1 if fails else 0)
