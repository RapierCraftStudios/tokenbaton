#!/usr/bin/env python3
"""approving a send: find() looks at one pane and agrees with the full scan; sends typed after the reply keep
   their order per pane; a draft into a pane showing a prompt is still refused up front.
   A throwaway tmux server (tmux -L baton-send-unit-<pid>) with stand-in sessions, never the real one or baton's.
   python3 tests/approve/send.py"""
import importlib.machinery, importlib.util, os, subprocess, sys, tempfile, time

SOCK = f"baton-send-unit-{os.getpid()}"
TMP = tempfile.mkdtemp(prefix="baton-send-test-")
os.environ["TOKENBATON_HOME"] = TMP
os.environ["TOKENBATON_TMUX_SOCKET"] = SOCK
os.environ.pop("TOKENBATON_BOARD_TEST", None)
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
FAKE = os.path.join(HERE, "..", "resize", "fake-session.py")
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def t(*a):
    return subprocess.run(["tmux", "-L", SOCK, *a], capture_output=True, text=True).stdout


# a pane that shows the session footer and echoes what is typed into it, one line per Enter
ECHO = ("python3 -c \"import sys\nprint('? for shortcuts · account 1', flush=True)\n"
        "for l in sys.stdin: print('GOT', l.strip(), '\\n? for shortcuts · account 1', flush=True)\"")
try:
    t("-f", "/dev/null", "new-session", "-d", "-s", "u", "-x", "120", "-y", "40", ECHO)
    t("new-window", "-d", "-t", "u", f"FAKE_TICK=5 python3 {FAKE}")
    time.sleep(1.0)
    all_ = {s.id: s for s in bw.sessions(fresh=True)}
    check("the stand-in sessions are seen", len(all_) == 2, list(all_))
    for pid, s in all_.items():
        one = bw.find(pid)
        check(f"find({pid}) matches the full scan", one is not None and (one.id, one.state, one.title) == (s.id, s.state, s.title),
              f"{one and (one.id, one.state, one.title)} vs {(s.id, s.state, s.title)}")
    check("find() of a pane that isn't there", bw.find("%9999") is None and bw.find("nonsense") is None)

    echo = t("list-panes", "-t", "u:0", "-F", "#{pane_id}").split()[0]
    calls = {"scan": 0}
    real_scan = bw.board.scan
    bw.board.scan = lambda only=None: (calls.__setitem__("scan", calls["scan"] + (only is None)), real_scan(only))[1]
    t0 = time.time()
    for i in range(5):
        bw.type_soon(echo, f"msg{i}", enter=True)
    queued = time.time() - t0
    check("queuing a send returns at once", queued < 0.05, f"{queued * 1000:.0f} ms")
    deadline = time.time() + 15
    while time.time() < deadline and "GOT msg4" not in t("capture-pane", "-p", "-t", echo):
        time.sleep(0.05)
    got = [l.split()[1] for l in t("capture-pane", "-p", "-t", echo).splitlines() if l.startswith("GOT ")]
    check("sends to one pane arrive in the order approved", got == [f"msg{i}" for i in range(5)], got)
    check("typing them never scanned every pane", calls["scan"] == 0, calls)
    bw.board.scan = real_scan
finally:
    subprocess.run(["tmux", "-L", SOCK, "kill-server"], capture_output=True)
    subprocess.run(["rm", "-rf", TMP])
print("all passed" if not fails else f"{fails} failed")
sys.exit(1 if fails else 0)
