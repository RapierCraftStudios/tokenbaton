#!/usr/bin/env python3
"""stand-in copilot CLI for tests/owner-origin: appends every prompt it gets to cop-prompts.log in its cwd (the copilot dir)
(separated by a line of '=') and answers one line, so the test can read exactly what the copilot was shown."""
import json, os, sys, uuid
args = sys.argv[1:]
sid = args[args.index("--resume") + 1] if "--resume" in args else (args[args.index("--session-id") + 1] if "--session-id" in args else str(uuid.uuid4()))
prompt = sys.stdin.read()
with open(os.path.join(os.getcwd(), "cop-prompts.log"), "a") as f:     # cwd: the copilot dir
    f.write(prompt + "\n" + "=" * 20 + "\n")
def out(o): sys.stdout.write(json.dumps(o) + "\n"); sys.stdout.flush()
out({"type": "system", "subtype": "init", "session_id": sid})
out({"type": "assistant", "session_id": sid, "message": {"role": "assistant", "content": [{"type": "text", "text": "noted"}]}})
out({"type": "result", "subtype": "success", "is_error": False, "result": "noted", "session_id": sid})
