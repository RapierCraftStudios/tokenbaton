#!/usr/bin/env python3
"""one odd line from tmux never breaks the pane list. Live 2026-12-22 09:41: a row with an empty window size raised in
panes_info, so a terminal kept the wrong size after its viewer left. Part 1 feeds rows; part 2 is a real tmux server of
its own, with panes in folders whose names hold a tab and a newline.   python3 tests/panes-odd-line.py"""
import contextlib, importlib.machinery, importlib.util, io, os, shutil, subprocess, sys, tempfile, time

TMP = tempfile.mkdtemp(prefix="baton-panes-test-")
SOCK = f"baton-test-panes-{os.getpid()}"
os.environ.update(TOKENBATON_HOME=TMP, TOKENBATON_COPILOT_HOME=os.path.join(TMP, "copilot"), TOKENBATON_BOARD_TEST="1", TOKENBATON_TMUX_SOCKET=SOCK)
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    cond or fails.append(name)


def look():
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        return bw.panes_info(), err.getvalue()


try:
    real = bw.board.tmux
    good = "%1\t/a\t0\tw\t1\t0\t80\t24\t1:1"
    rows = [good, "%2\t/b\t0\tw\t1\t0\t\t\t1:1"]
    bw.board.tmux = lambda *a: "\n".join(rows)
    i, e = look()
    check("a row with an empty size is skipped, the others are read", list(i) == ["%1"] and i["%1"]["size"] == (80, 24), i)
    check("it is logged in one line", e.count("\n") == 1 and "%2" in e, e)
    check("and not again", look()[1] == "")
    rows[0] = "%1\t/a\t0\tw\t1\t0\t\t\t1:1"
    i, e = look()
    check("a pane read before keeps its last row", i.get("%1", {}).get("size") == (80, 24), i)
    rows[:] = [good]
    check("a pane tmux no longer lists is gone", list(look()[0]) == ["%1"])
    bw.board.tmux = lambda *a: 1 / 0
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        bw._fit_release_late("%1")
    check("the late size release logs an error instead of dying", "fit release: %1" in err.getvalue(), err.getvalue())

    bw.board.tmux, bw._panes_last = real, {}
    bw._panes_odd.clear()
    tm = lambda *a: subprocess.run(["tmux", "-L", SOCK, "-f", "/dev/null", *a], capture_output=True, text=True, check=True).stdout.strip()
    dirs = [os.path.join(TMP, d) for d in ("tab\there", "new\nline", "plain")]
    for d in dirs:
        os.mkdir(d)
    ids = [tm("new-session", "-d", "-P", "-F", "#{pane_id}", "-c", dirs[0], "sleep 60")]
    ids += [tm("new-window", "-d", "-P", "-F", "#{pane_id}", "-c", d, "sleep 60") for d in dirs[1:]]
    time.sleep(0.3)
    i, e = look()
    check("real tmux: folders with a tab or a newline don't hide the others", list(i) == [ids[2]] and i[ids[2]]["cwd"] == dirs[2], i)
    check("real tmux: each odd line logged once", e.count("skipped an odd line") == 3 and look()[1] == "", e)
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        bw.board.scan()
        bw.board.scan()
    check("real tmux: the session scan skips them too, each logged once", err.getvalue().count("scan: skipped") == 3, err.getvalue())
finally:
    subprocess.run(["tmux", "-L", SOCK, "kill-server"], capture_output=True)
    shutil.rmtree(TMP, ignore_errors=True)
print("\nALL PASS" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
