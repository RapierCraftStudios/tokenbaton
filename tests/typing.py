#!/usr/bin/env python3
"""what the user types straight into a session's terminal reaches the copilot: touch_note / touch_lines / the snapshot.
   No tmux, no server: the module's functions only.   python3 tests/typing.py"""
import importlib.machinery, importlib.util, os, re, sys, tempfile

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-typing-test-")
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
bw.sessions = lambda fresh=False: []
fails = 0


def check(name, cond, info=""):
    global fails
    print(("PASS  " if cond else "FAIL  ") + name + ("" if cond else f"  · {info!r}"))
    fails += not cond


bw.touch_note("%7", [{"text": "hello wrold"}, {"key": "BSpace"}, {"key": "BSpace"}, {"key": "BSpace"}, {"key": "BSpace"}])
bw.touch_note("%7", [{"text": "orld"}, {"key": "Enter"}])
bw.touch_note("%9", [{"key": "Down"}, {"key": "Enter"}])
bw.touch_note("%8", [{"paste": "x" * 120}])
bw.touch_note("bad", [{"text": "nope"}])
L1 = bw.touch_lines(take=False)
check("one line per session, in the order they were first typed into", [re.search(r"in (%\d+)", l)[1] for l in L1] == ["%7", "%9", "%8"], L1)
check("the line says YOU TYPED in <session> at HH:MM: <text>, Backspace applied, Enter as ⏎",
      re.fullmatch(r"- YOU TYPED in %7 at \d\d:\d\d: hello world⏎", L1[0]) is not None, L1[0])
check("keys without text are named", L1[1].endswith(": [↓]⏎"), L1[1])
check("the text is cut at 80 characters", L1[2].endswith(": " + "x" * 80 + "…"), L1[2])
check("not a pane: nothing kept", not any("nope" in l for l in L1), L1)
snap = bw.cop_snapshot()
check("the copilot's snapshot carries them", "THE USER TYPED STRAIGHT INTO" in snap and "YOU TYPED in %7" in snap, snap[-600:])
check("once: the next snapshot doesn't repeat them", "YOU TYPED" not in bw.cop_snapshot())
bw.touch_note("%7", [{"text": "again"}])
check("typing after that is a new event", "again" in "\n".join(bw.touch_lines()))
print("typing unit:", "all passed" if not fails else f"{fails} failed")
sys.exit(1 if fails else 0)
