#!/usr/bin/env python3
"""stand-in copilot CLI (TOKENBATON_COP_FAKE, test instance only). A message holding [sflow:<base64 JSON list of cards>]
is answered with those cards as baton-action blocks (an "ask" card becomes a pending question); else with a line.
[text:<base64>] sets the reply's text."""
import base64, json, re, sys, uuid
args = sys.argv[1:]
sid = args[args.index("--resume") + 1] if "--resume" in args else (args[args.index("--session-id") + 1] if "--session-id" in args else str(uuid.uuid4()))
prompt = sys.stdin.read().rpartition("\nUSER: ")[2]      # the message itself: the snapshot above it quotes earlier ones (the asks list)
partial = "--include-partial-messages" in args
def out(o): sys.stdout.write(json.dumps(o) + "\n"); sys.stdout.flush()
m = re.findall(r"\[sflow:([A-Za-z0-9+/=]+)\]", prompt)
cards = json.loads(base64.b64decode(m[-1])) if m else []
t = re.findall(r"\[text:([A-Za-z0-9+/=]+)\]", prompt)          # [text:<base64>]: the reply's text (long code, URLs, JSON)
text = base64.b64decode(t[-1]).decode() if t else "Here is what I propose." if cards else "Nothing to propose right now."
full = text + "".join("\n\n```baton-action\n" + json.dumps(c) + "\n```" for c in cards)
out({"type": "system", "subtype": "init", "session_id": sid})
if partial:
    out({"type": "stream_event", "session_id": sid, "event": {"type": "message_start"}})
    out({"type": "stream_event", "session_id": sid, "event": {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": full}}})
out({"type": "assistant", "session_id": sid, "message": {"role": "assistant", "content": [{"type": "text", "text": full}]}})
out({"type": "result", "subtype": "success", "is_error": False, "result": full, "session_id": sid})
