#!/usr/bin/env python3
"""tmux window fitting (fit_hold / fit_release): one look at the panes for all of them, resizes started together,
   windows already at the held size left alone, the newest hold wins, a release goes back to the older hold.
   A throwaway tmux server of its own (tmux -L baton-fit-unit-<pid>), never the real one or baton's.
   python3 tests/resize/fit.py"""
import importlib.machinery, importlib.util, os, subprocess, sys, tempfile

SOCK = f"baton-fit-unit-{os.getpid()}"
TMP = tempfile.mkdtemp(prefix="baton-fit-test-")
os.environ["TOKENBATON_HOME"] = TMP                 # never the real state dir
os.environ["TOKENBATON_TMUX_SOCKET"] = SOCK
os.environ.pop("TOKENBATON_BOARD_TEST", None)
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def t(*a):
    return subprocess.run(["tmux", "-L", SOCK, *a], capture_output=True, text=True).stdout


def size(pid):
    return t("display", "-p", "-t", pid, "#{window_width}x#{window_height}").strip()


try:
    t("-f", "/dev/null", "new-session", "-d", "-s", "u", "-x", "100", "-y", "30", "sleep 600")
    for _ in range(3):
        t("new-window", "-d", "-t", "u", "sleep 600")
    t("split-window", "-d", "-t", "u:0", "sleep 600")              # window 0 is split: never resized
    panes = t("list-panes", "-a", "-F", "#{window_index} #{pane_id}").split("\n")
    by_win = {}
    for row in filter(None, panes):
        w, p = row.split()
        by_win.setdefault(w, p)
    split, a, b, c = by_win["0"], by_win["1"], by_win["2"], by_win["3"]

    calls = {"list": 0, "resize": 0}
    real_info, real_popen = bw.panes_info, subprocess.Popen

    def info():
        calls["list"] += 1
        return real_info()

    def popen(cmd, *k, **kw):
        if "resize-window" in cmd:
            calls["resize"] += 1
        return real_popen(cmd, *k, **kw)

    bw.panes_info = info
    bw.subprocess.Popen = popen

    s1 = object()
    bw.fit_hold(s1, {a: (120, 40), b: (80, 24), c: (90, 20), split: (60, 20)})
    check("every single-pane window takes its panel's size", (size(a), size(b), size(c)) == ("120x40", "80x24", "90x20"),
          f"{size(a)} {size(b)} {size(c)}")
    check("a split window keeps its layout", size(split) != "60x20", size(split))
    check("one look at the panes for all of them", calls["list"] == 1, calls)
    check("one resize per window that needs it, started together", calls["resize"] == 3, calls)

    calls.update(list=0, resize=0)
    s2 = object()
    bw.fit_hold(s2, {a: (120, 40), b: (100, 30)})                  # a panel reconnects: a unchanged, b bigger
    check("a window already at that size is left alone", calls["resize"] == 1 and size(b) == "100x30", f"{calls} {size(b)}")

    calls.update(list=0, resize=0)
    bw.fit_release(s2)                                            # the newer stream ends: b goes back to the older hold
    check("a release goes back to the older hold", size(b) == "80x24", size(b))
    check("and leaves the windows that didn't change alone", calls["resize"] == 1, calls)
finally:
    bw.subprocess.Popen = subprocess.Popen
    subprocess.run(["tmux", "-L", SOCK, "kill-server"], capture_output=True)
    subprocess.run(["rm", "-rf", TMP])
print("all passed" if not fails else f"{fails} failed")
sys.exit(1 if fails else 0)
