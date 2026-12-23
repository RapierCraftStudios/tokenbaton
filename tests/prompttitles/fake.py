#!/usr/bin/env python3
"""A stand-in Claude session stopped on one of the prompts of screens.py; each key it gets is added to a file.
   fake.py <name in SCREENS> <keys file>"""
import os, sys, tty
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from screens import SCREENS
open("/proc/self/comm", "w").write("claude")          # baton tells a session by a claude process in the pane
fd = sys.stdin.fileno()
tty.setraw(fd)
sys.stdout.write("\x1b[H\x1b[2J" + SCREENS[sys.argv[1]][1].replace("\n", "\r\n"))
sys.stdout.flush()
while k := os.read(fd, 16):
    with open(sys.argv[2], "ab") as f:
        f.write(k)
