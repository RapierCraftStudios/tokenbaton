#!/usr/bin/env python3
"""stand-in copilot CLI (TOKENBATON_COP_FAKE, test instance only): answers a message holding [text:<base64>] with that text,
else with "Noted.", three characters at a time, and keeps a transcript in $TOKENBATON_HOME/test-transcripts, so a reload
shows the conversation."""
import base64, datetime, json, os, re, sys, time, uuid

args = sys.argv[1:]
sid = next((args[args.index(k) + 1] for k in ("--resume", "--session-id") if k in args), str(uuid.uuid4()))
prompt = sys.stdin.read()
t = re.findall(r"\[text:([A-Za-z0-9+/=]+)\]", prompt.rpartition("\nUSER: ")[2])
text = base64.b64decode(t[-1]).decode() if t else "Noted."


def out(o):
    sys.stdout.write(json.dumps(o) + "\n"); sys.stdout.flush()


out({"type": "system", "subtype": "init", "session_id": sid})
out({"type": "stream_event", "session_id": sid, "event": {"type": "message_start"}})
for i in range(0, len(text), 3):
    out({"type": "stream_event", "session_id": sid, "event": {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text[i:i + 3]}}})
    time.sleep(0.008)
msg = {"role": "assistant", "content": [{"type": "text", "text": text}]}
d = os.path.join(os.environ["TOKENBATON_HOME"], "test-transcripts")
os.makedirs(d, exist_ok=True)
now = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
with open(os.path.join(d, sid + ".jsonl"), "a") as f:
    for o in ({"type": "user", "message": {"role": "user", "content": prompt}}, {"type": "assistant", "message": msg}):
        f.write(json.dumps({**o, "sessionId": sid, "uuid": str(uuid.uuid4()), "timestamp": now()}) + "\n")
out({"type": "assistant", "session_id": sid, "message": msg})
out({"type": "result", "subtype": "success", "is_error": False, "result": text, "session_id": sid})
