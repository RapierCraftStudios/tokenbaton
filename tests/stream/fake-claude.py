#!/usr/bin/env python3
"""a stand-in for `claude -p --output-format stream-json --include-partial-messages`, for the test instance only
   (TOKENBATON_COP_FAKE). It streams a scripted answer word by word: a paragraph, one Bash tool call, a second
   paragraph, then a baton-action card whose fence arrives a few characters at a time, then the result.
   FAKE_DELAY: seconds between deltas (default 0.08). Without --include-partial-messages it sends whole messages.
   FAKE_REJECT=1: refuse --include-partial-messages the way a CLI without it would."""
import json, os, sys, time, uuid

args = sys.argv[1:]
partial = "--include-partial-messages" in args
sid = args[args.index("--resume") + 1] if "--resume" in args else (args[args.index("--session-id") + 1] if "--session-id" in args else str(uuid.uuid4()))
sys.stdin.read()
if partial and os.environ.get("FAKE_REJECT") == "1":      # an older CLI: the streaming flag is unknown
    sys.stderr.write("error: unknown option '--include-partial-messages'\n")
    sys.exit(1)
delay = float(os.environ.get("FAKE_DELAY") or "0.08")       # the test launcher passes it empty when unset


def out(o):
    sys.stdout.write(json.dumps(o) + "\n")
    sys.stdout.flush()


def say(text, step=None):
    """one assistant text message: deltas (word by word, or `step` characters at a time), then the whole message"""
    if partial:
        out({"type": "stream_event", "session_id": sid, "event": {"type": "message_start"}})
        chunks = [text[i:i + step] for i in range(0, len(text), step)] if step else [w for w in text.replace(" ", " \0").split("\0")]
        for c in chunks:
            out({"type": "stream_event", "session_id": sid,
                 "event": {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": c}}})
            time.sleep(delay)
    out({"type": "assistant", "session_id": sid, "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}})


out({"type": "system", "subtype": "init", "session_id": sid})
p1 = ("Streaming check: **the build on main is green** and the two working sessions are both mid-task. "
      "Nothing needs you right now, but one pull request is still waiting on checks.")
say(p1)
out({"type": "assistant", "session_id": sid, "message": {"role": "assistant", "content": [
    {"type": "tool_use", "id": "tu1", "name": "Bash", "input": {"command": "gh pr checks 44037"}}]}})
time.sleep(delay * 6)
out({"type": "user", "session_id": sid, "message": {"role": "user", "content": [
    {"type": "tool_result", "tool_use_id": "tu1", "content": "ci  pass  2m"}]}})
p2 = "The checks on 44037 passed. I suggest evening out the panels so both sessions stay readable.\n\n"
card = '```baton-action\n{"do": "layout", "op": "equalize", "why": "two sessions side by side"}\n```'
say(p2)
say(card, step=4)
full = p1 + p2 + card
out({"type": "result", "subtype": "success", "is_error": False, "result": full, "session_id": sid})
