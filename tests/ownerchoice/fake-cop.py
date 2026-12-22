#!/usr/bin/env python3
"""stand-in copilot CLI (TOKENBATON_COP_FAKE, test instance only): notes when it was called and with what in
$TOKENBATON_HOME/cop-calls.jsonl, and has nothing to propose"""
import json, os, sys, time, uuid
args = sys.argv[1:]
flag = next((f for f in ("--resume", "--session-id") if f in args), "")
sid = args[args.index(flag) + 1] if flag else str(uuid.uuid4())
prompt = sys.stdin.read()
with open(os.path.join(os.environ["TOKENBATON_HOME"], "cop-calls.jsonl"), "a") as f:
    f.write(json.dumps({"t": time.time(), "prompt": prompt}) + "\n")
for o in ({"type": "system", "subtype": "init", "session_id": sid},
          {"type": "assistant", "session_id": sid, "message": {"role": "assistant", "content": [{"type": "text", "text": "Noted."}]}},
          {"type": "result", "subtype": "success", "is_error": False, "result": "Noted.", "session_id": sid}):
    print(json.dumps(o), flush=True)
