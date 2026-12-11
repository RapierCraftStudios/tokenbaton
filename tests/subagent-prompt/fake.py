#!/usr/bin/env python3
"""A stand-in Claude session whose background sub-agent is stopped on a permission prompt (the screen of
   tests/fixtures/panes/prompt-subagent.ansi), while the main conversation's hook file says idle (its turn ended
   long ago, and a sub-agent's prompt never reaches it). Writes each key it gets to $FAKE_OUT.
   FAKE_OUT=<file> fake.py"""
import json, os, sys, termios, time, tty
open("/proc/self/comm", "w").write("claude")          # baton tells a session by a claude process in the pane
HERE = os.path.dirname(os.path.realpath(__file__))
home, pane, sock = os.environ["TOKENBATON_HOME"], os.environ["TMUX_PANE"].lstrip("%"), os.environ["TMUX"].split(",")[0]
os.makedirs(home + "/panes", exist_ok=True)
with open(f"{home}/panes/{pane}.tmp", "w") as f:
    f.write(f"idle {int(time.time()) - 600} fake-subagent {sock}\n")
os.replace(f"{home}/panes/{pane}.tmp", f"{home}/panes/{pane}")
scr = open(os.path.join(HERE, "..", "fixtures", "panes", "prompt-subagent.ansi")).read().rstrip("\n").split("\n")
sys.stdout.write("\x1b[H\x1b[2J" + "\r\n".join(scr)); sys.stdout.flush()
fd = sys.stdin.fileno(); tty.setcbreak(fd)
got = []
while True:
    k = os.read(fd, 16).decode(errors="replace")
    got.append(k)
    open(os.environ["FAKE_OUT"], "w").write(json.dumps(got))
