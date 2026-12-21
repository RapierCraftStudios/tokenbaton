#!/usr/bin/env python3
"""tests/tray/fake-cop.py, plus a transcript (test instance only): the prompt and the reply go to
$TOKENBATON_HOME/test-transcripts/<sid>.jsonl, which the test instance's copilot history reads, so a reload shows them."""
import datetime, io, json, os, re, runpy, sys, uuid
args = sys.argv[1:]
sid = args[args.index("--resume") + 1] if "--resume" in args else (args[args.index("--session-id") + 1] if "--session-id" in args else None)
prompt = sys.stdin.read()
buf, real = io.StringIO(), sys.stdout
sys.stdin, sys.stdout = io.StringIO(prompt), buf
try:
    runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../tray/fake-cop.py"), run_name="__main__")
finally:
    sys.stdout = real
out = buf.getvalue(); real.write(out); real.flush()
reply = ""
for line in out.splitlines():
    try: d = json.loads(line)
    except ValueError: continue
    if d.get("type") == "result": reply = d.get("result", ""); sid = sid or d.get("session_id")
home = os.environ.get("TOKENBATON_HOME", "")
if home and sid and os.environ.get("TOKENBATON_BOARD_TEST") == "1":
    os.makedirs(home + "/test-transcripts", exist_ok=True)
    iso = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    with open(f"{home}/test-transcripts/{sid}.jsonl", "a") as f:
        f.write(json.dumps({"type": "user", "timestamp": iso, "message": {"role": "user", "content": prompt}}) + "\n")
        f.write(json.dumps({"type": "assistant", "timestamp": iso, "message": {"role": "assistant", "content": [{"type": "text", "text": reply}]}}) + "\n")
