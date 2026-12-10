#!/usr/bin/env python3
"""A stand-in Claude session for the test instance only: it 'replies' with FAKE_TEXT (written as an assistant turn to
   a transcript under $TOKENBATON_HOME/test-transcripts, which the test instance reads), marks its pane idle like
   tokenbaton-hook, shows the text, then waits. Usage: FAKE_SID=<uuid> FAKE_TEXT='...' fake-session.py"""
import datetime, json, os, sys, time
open("/proc/self/comm", "w").write("claude")          # baton tells a session by a claude process in the pane
sid, text, home = os.environ["FAKE_SID"], os.environ["FAKE_TEXT"], os.environ["TOKENBATON_HOME"]
pane, sock = os.environ["TMUX_PANE"].lstrip("%"), os.environ["TMUX"].split(",")[0]
os.makedirs(home + "/test-transcripts", exist_ok=True)
time.sleep(float(os.environ.get("FAKE_DELAY") or 0))
iso = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
row = {"type": "assistant", "timestamp": iso, "message": {"content": [{"type": "text", "text": text}]}}
with open(f"{home}/test-transcripts/{sid}.jsonl", "a") as f:
    f.write(json.dumps(row) + "\n")
f = f"{home}/panes/{pane}"
open(f + ".tmp", "w").write(f"idle {int(time.time())} {sid} {sock}\n")
os.replace(f + ".tmp", f)
sys.stdout.write("\x1b[H\x1b[2J● " + text.replace("\n", "\r\n  ") + "\r\n\r\n> ")
sys.stdout.flush()
while True:
    time.sleep(3600)
