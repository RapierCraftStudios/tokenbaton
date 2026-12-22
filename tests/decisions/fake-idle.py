#!/usr/bin/env python3
"""A stand-in Claude session sitting idle at its input box, for a test instance only: it sets its pane state to idle
like tokenbaton-hook, shows a ❯ prompt, and appends every line it receives (what baton typed and sent with Enter) to
$FAKE_OUT; each starts a short turn (its pane state goes to busy and back); /exit ends it, as it ends Claude. Usage: FAKE_SID=<uuid> FAKE_OUT=<file> fake-idle.py"""
import os, sys, threading, time
open("/proc/self/comm", "w").write("claude")          # baton tells a session by a claude process in the pane
home, sid, out = os.environ["TOKENBATON_HOME"], os.environ["FAKE_SID"], os.environ["FAKE_OUT"]
pane, sock = os.environ["TMUX_PANE"].lstrip("%"), os.environ["TMUX"].split(",")[0]
f = f"{home}/panes/{pane}"
open(f + ".tmp", "w").write(f"idle {int(time.time())} {sid} {sock}\n")
os.replace(f + ".tmp", f)
idle_note = open(f).read()


def turn():
    """baton takes a prompt as sent once it sees the turn start: say so as tokenbaton-hook does"""
    for text, wait in ((f"busy {int(time.time())} {sid} {sock}\n", 1.0), (idle_note, 0)):
        open(f + ".tmp", "w").write(text); os.replace(f + ".tmp", f); time.sleep(wait)


# The scanner distinguishes the input box from a highlighted option by its rule.
prompt = "─" * 32 + "\n❯ "
sys.stdout.write("● Ready for the next step.\n\n" + prompt); sys.stdout.flush()
for line in sys.stdin:                                 # cooked mode: C-u/BSpace from baton's clear_input edit the line
    line = line.rstrip("\n")
    if line.strip():
        with open(out, "a") as o:                    # FAKE_TS=1: each line prefixed with when it arrived (epoch ms)
            o.write((f"{time.time() * 1000:.0f}\t" if os.environ.get("FAKE_TS") else "") + line + "\n")
    if line.strip() in ("/exit", "/quit"):           # as Claude does: /exit ends the session (baton's exit card waits for it)
        sys.exit(0)
    if line.strip():
        threading.Thread(target=turn, daemon=True).start()
    sys.stdout.write(prompt); sys.stdout.flush()
