#!/usr/bin/env python3
"""stand-in copilot CLI for the run-once e2e (test instance only): an IDLE wake gets tests/stream/fake-claude.py's steer
card (it runs by itself after the undo window when 'steer' is on); a turn holding [sflow:<base64 cards>] gets those
cards (tests/tray/fake-cop.py)"""
import os, re, subprocess, sys
prompt = sys.stdin.read()
here = os.path.dirname(os.path.realpath(__file__))
idle = "BATON WAKE" in prompt and re.search(r"IDLE \d+m: %\d+", prompt)
cmd = os.path.join(here, "..", "stream" if idle else "tray", "fake-claude.py" if idle else "fake-cop.py")
sys.exit(subprocess.run([sys.executable, cmd, *sys.argv[1:]], input=prompt, text=True).returncode)
