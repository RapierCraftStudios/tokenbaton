#!/usr/bin/env python3
"""A stand-in Claude whose screen is the reported pane's last frame (tests/fixtures/panes/tb-prompt-subagent.ansi, up
to Claude's exit): its turn over, a general-purpose sub-agent running under the box ('1 shell, 2 monitors'). Its hook
file says idle. On SIGTERM it prints Claude's goodbye ("Resume this session with: claude --resume <id>") and exits, so
the tokenbaton window shows its "[Enter] continue <id> on next account, q to quit" prompt under that frame.
   FAKE_SID=<uuid> fake-frame.py"""
import os, signal, sys, time
open("/proc/self/comm", "w").write("claude")          # baton tells a session by a claude process in the pane
HERE = os.path.dirname(os.path.realpath(__file__))
home, sid = os.environ["TOKENBATON_HOME"], os.environ["FAKE_SID"]
pane, sock = os.environ["TMUX_PANE"].lstrip("%"), os.environ["TMUX"].split(",")[0]
f = f"{home}/panes/{pane}"
open(f + ".tmp", "w").write(f"idle {int(time.time()) - 600} {sid} {sock}\n")
os.replace(f + ".tmp", f)
scr = open(os.path.join(HERE, "..", "fixtures", "panes", "tb-prompt-subagent.ansi")).read()
scr = scr.split("\nResume this session with:")[0].rstrip("\n").split("\n")
sys.stdout.write("\x1b[H\x1b[2J" + "\r\n".join(scr) + "\r\n"); sys.stdout.flush()


def bye(*_):
    sys.stdout.write(f"\r\nResume this session with:\r\nclaude --resume {sid}\r\n"); sys.stdout.flush()
    sys.exit(0)


signal.signal(signal.SIGTERM, bye)
while True:
    time.sleep(3600)
