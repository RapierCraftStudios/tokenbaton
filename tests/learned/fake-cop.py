#!/usr/bin/env python3
"""stand-in copilot CLI for the learned-approvals e2e: keeps each prompt in $LEARN_PROMPT_DUMP (to check the snapshot's
STANDING APPROVALS), then answers like tests/tray/fake-cop.py"""
import os, subprocess, sys
prompt = sys.stdin.read()
if os.environ.get("LEARN_PROMPT_DUMP"):
    open(os.environ["LEARN_PROMPT_DUMP"], "w").write(prompt)
here = os.path.dirname(os.path.realpath(__file__))
r = subprocess.run([sys.executable, os.path.join(here, "..", "tray", "fake-cop.py"), *sys.argv[1:]], input=prompt, text=True)
sys.exit(r.returncode)
