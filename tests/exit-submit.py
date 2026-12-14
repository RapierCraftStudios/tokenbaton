#!/usr/bin/env python3
"""Ending a Claude session from baton (exit cards, /api/exit): /exit is typed, Enter pressed, and the send is confirmed
the way Claude really behaves. Stand-in Claudes (tests/exit/fake-claude-box.py) in a private tmux server draw Claude's
input box: one exits after a slow shutdown (its last frame still shows '❯ /exit'), one stays with the box emptied, one
whose slash menu takes the first Enter, one that never submits; and the session-flow stand-in (tests/decisions/
fake-idle.py), which must end on /exit like Claude (it did not: tests/sessionflow/e2e.sh's exit checks failed with 'Enter
was pressed twice and the text is still there' while the text had been sent). Codex's submit path is not touched here.
   python3 tests/exit-submit.py"""
import importlib.machinery, importlib.util, os, subprocess, sys, tempfile, time, shutil

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]   # tests/typing.py must not stand in for typing
T = tempfile.mkdtemp(prefix="baton-exit-test-")
SOCK = "baton-exit-%d" % os.getpid()
os.makedirs(os.path.join(T, "panes"))
os.environ.update(TOKENBATON_HOME=T, TOKENBATON_TMUX_SOCKET=SOCK, TOKENBATON_BOARD_AUTOLABEL="0")
os.environ.pop("TMUX", None)
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else "")); fails += not cond


def tmux(*a):
    return subprocess.run(["tmux", "-L", SOCK, *a], capture_output=True, text=True).stdout


def pane(cmd):
    return tmux("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "t:", f"{cmd}; echo SHELL-AFTER-CLAUDE; sleep 60").strip()


def look(p):
    for _ in range(40):
        s = next((x for x in bw.board.scan() if x.id == p), None)
        if s is not None:
            return s
        time.sleep(0.15)


def run(mode, **env):
    out = os.path.join(T, mode + ".out")
    e = " ".join(f"{k}={v}" for k, v in {"FAKE_MODE": mode, "FAKE_OUT": out, **env}.items())
    p = pane(f"env {e} python3 {HERE}/exit/fake-claude-box.py")
    s = look(p)
    s.before = bw.send_look(p)
    t0, err = time.time(), ""
    try:
        bw.type_text(s, "/exit", enter=True)
    except ValueError as x:
        err = str(x)
    took = time.time() - t0
    enters = [l for l in open(out).read().splitlines() if l.startswith("ENTER")] if os.path.exists(out) else []
    return p, s, err, took, enters


try:
    tmux("-f", "/dev/null", "new-session", "-d", "-s", "t", "-x", "160", "-y", "40", "sleep 3600")
    bw.EXIT_CONFIRM_S = 6

    p, s, err, took, enters = run("exits", FAKE_SHUTDOWN="2")
    check("the stand-in reads as an idle Claude with an empty box", s and s.state == "idle" and s.before == ("", False), s and (s.state, s.before))
    check("Claude that exits after a 2 s shutdown: sent, no error", err == "", err)
    check("…with one Enter (its last frame '❯ /exit' is not taken as 'not submitted')", enters == ["ENTER /exit"], enters)
    check("…and nothing typed into what follows it in the pane", "SHELL-AFTER-CLAUDE" in tmux("capture-pane", "-p", "-t", p)
          and tmux("capture-pane", "-p", "-t", p).rstrip().endswith("SHELL-AFTER-CLAUDE"), tmux("capture-pane", "-p", "-t", p)[-200:])

    p, s, err, took, enters = run("menu", FAKE_SHUTDOWN="0.5")
    check("Claude whose slash menu takes the first Enter: the second submits, no error", err == "" and len(enters) == 2, (err, enters))

    p, s, err, took, enters = run("stays")
    check("Claude that empties its box and stays: sent (the text left the box)", err == "" and enters == ["ENTER /exit"], (err, enters))

    p, s, err, took, enters = run("swallow")
    check("Claude that never takes the text: an error, after exactly two Enters", "not submitted" in err and len(enters) == 2, (err, enters))

    # the session-flow stand-in: ends on /exit, as Claude does, so exit cards confirm
    out = os.path.join(T, "idle.out")
    p = tmux("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "t:",
             f"env FAKE_SID=11111111-2222-4333-8444-000000000009 FAKE_OUT={out} python3 {HERE}/decisions/fake-idle.py; sleep 60").strip()
    s = look(p)
    err = ""
    try:
        bw.type_text(s, "/exit", enter=True)
    except ValueError as x:
        err = str(x)
    check("fake-idle.py ends on /exit like Claude: the exit is confirmed", err == "" and open(out).read() == "/exit\n", (err, open(out).read() if os.path.exists(out) else None))
finally:
    tmux("kill-server")
    shutil.rmtree(T, ignore_errors=True)

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
