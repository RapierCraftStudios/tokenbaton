#!/usr/bin/env python3
"""the copilot's stream parser (CopStream): text deltas as they arrive, baton fences split across deltas,
   one line per tool call, and the fallbacks (no partial messages, result only, errors, junk lines).
   Also the live feed for wake turns (live_emit / live_since). No network, no claude, no tmux.
   python3 tests/stream/parser.py"""
import importlib.machinery, importlib.util, json, os, sys, tempfile

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-stream-test-")
os.environ.setdefault("TOKENBATON_TMUX_SOCKET", "baton-stream-unit-none")
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def delta(t):
    return json.dumps({"type": "stream_event", "session_id": "S1",
                       "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": t}}})


def run(lines):
    cs, evs = bw.CopStream("old-sid", []), []
    for l in lines:
        evs += cs.feed(l)
    return cs, evs


# 1. deltas: each one goes out as it arrives, in order, and the text adds up
words = ["The ", "build ", "is ", "**green**", "."]
cs, evs = run([json.dumps({"type": "system", "subtype": "init", "session_id": "S1"})] + [delta(w) for w in words] +
              [json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "".join(words)}]}}),
               json.dumps({"type": "result", "subtype": "success", "result": "".join(words)})])
check("one delta event per text delta, in order", [e["text"] for e in evs if e["t"] == "delta"] == words, evs)
check("text is the deltas joined (the whole message isn't added again)", cs.text == "The build is **green**.", cs.text)
check("session id picked up", cs.sid == "S1")
check("streaming seen", cs.partial and not cs.err)

# 2. a baton fence split across deltas: open once the marker is whole, closed at its closing fence, never earlier
card = '```baton-action\n{"do": "layout", "op": "equalize"}\n```'
chunks = ["Tidy up.\n\n``", "`bat", "on-act", "ion\n{\"do\": \"lay", "out\", \"op\": \"equalize\"}\n`", "``", " done"]
cs = bw.CopStream("", [])
states = []
for c in chunks:
    evs = cs.feed(delta(c))
    states.append((cs.block, [e["kind"] for e in evs if e["t"] == "block"]))
check("half a fence marker opens nothing", states[0] == ("", []) and states[1] == ("", []) and states[2] == ("", []), states[:3])
check("block opens when 'baton-action' is whole", states[3] == ("action", ["action"]), states[3])
check("one backtick short of the closing fence: still open", states[4] == ("action", []), states[4])
check("closing fence closes it", states[5] == ("", [""]), states[5])
check("text after the block streams on", states[6] == ("", []) and cs.text == "Tidy up.\n\n" + card + " done", repr(cs.text))
check("the server still parses the card from the streamed text", [k for k, _ in bw.BLOCK_RE.findall(cs.text)] == ["action"])
cs = bw.CopStream("", [])
cs.feed(delta('```baton-read\n{"read": "%3"}\n```\n```baton-watch\n{"cancel'))
check("several fences in one delta: read closed, watch open", cs.block == "watch", cs.block)
cs = bw.CopStream("", [])
cs.feed(delta("```python\nx = 1\n```\n"))
check("an ordinary code fence is not a baton block", cs.block == "")

# 3. tool calls: one line each, done/failed/denied from the result; a new message after it is a new paragraph
tools = []
cs = bw.CopStream("", tools)
evs = []
for l in [delta("Checking."),
          json.dumps({"type": "assistant", "message": {"content": [
              {"type": "tool_use", "id": "a", "name": "Bash", "input": {"command": "gh pr checks 44037"}},
              {"type": "tool_use", "id": "b", "name": "Read", "input": {"file_path": "/home/x/app/server.py"}},
              {"type": "tool_use", "id": "c", "name": "Bash", "input": {"command": "rm -rf /"}}]}}),
          json.dumps({"type": "user", "message": {"content": [
              {"type": "tool_result", "tool_use_id": "a", "content": [{"type": "text", "text": "ci pass"}]},
              {"type": "tool_result", "tool_use_id": "b", "is_error": True, "content": "no such file"},
              {"type": "tool_result", "tool_use_id": "c", "is_error": True, "content": "guard: denied"}]}}),
          json.dumps({"type": "stream_event", "event": {"type": "message_start"}}),
          delta("All green.")]:
    evs += cs.feed(l)
lines = [e["line"] for e in evs if e["t"] == "tool"]
check("one muted line per tool call", lines == ["gh pr checks 44037", "reading server.py", "rm -rf /"], lines)
done = [(e["name"], e["ok"], e["denied"]) for e in evs if e["t"] == "tool_done"]
check("results mark each call ok / failed / denied", done == [("Bash", True, False), ("Read", False, False), ("Bash", False, True)], done)
check("tool calls recorded with their output", len(tools) == 3 and tools[0]["out"] == "ci pass")
check("no status line duplicates the tool line", not [e for e in evs if e["t"] == "status"])
check("text after a tool call starts a new paragraph", cs.text == "Checking.\n\nAll green.", repr(cs.text))

# 4. fallbacks
cs, evs = run([json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "Part one."}]}}),
               json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "Part two."}]}}),
               json.dumps({"type": "result", "subtype": "success", "result": "Part two."})])
check("no partial messages: whole messages are the answer, as before streaming", cs.text == "Part one.\n\nPart two." and not cs.partial, repr(cs.text))
check("... and still go to the page as deltas", "".join(e["text"] for e in evs if e["t"] == "delta") == cs.text)
cs, evs = run([json.dumps({"type": "result", "subtype": "success", "result": "only a result"})])
check("result only: the result is the answer", cs.text == "only a result" and evs == [{"t": "delta", "text": "only a result"}], evs)
cs, evs = run(["not json", "", "[1, 2]", delta("ok"), '{"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "input_json_delta", "partial_json": "{"}}}'])
check("junk lines and non-text deltas are skipped", cs.text == "ok" and len(evs) == 1, evs)
cs, evs = run([delta("half an ans"), json.dumps({"type": "result", "subtype": "error_during_execution", "is_error": True, "result": "overloaded"})])
check("an error result is reported, the text so far kept", cs.err == "overloaded" and cs.text == "half an ans", (cs.err, cs.text))
cs, evs = run([json.dumps({"type": "result", "subtype": "error_max_turns", "is_error": True})])
check("an error with no message falls back to its subtype", cs.err == "error_max_turns")
cs, evs = run([])
check("no output at all: nothing parsed (the caller retries without streaming or reports)", cs.lines == 0 and cs.text == "")


# 5. cop_read_stream drives a process's stdout through the parser
class P:
    def __init__(self, lines):
        self.stdout = iter(l + "\n" for l in lines)
        self.stdin = type("I", (), {"write": lambda s, x: None, "close": lambda s: None})()
got = []
cs = bw.cop_read_stream(P([delta("a"), delta("b")]), "prompt", "", got.append)
check("cop_read_stream emits each event as its line arrives", [e["text"] for e in got] == ["a", "b"] and cs.text == "ab")

# 6. the live feed for wake turns: replay for late joiners, only newer events for listeners, nothing outside a turn
bw.live_emit({"t": "delta", "text": "stray"})
check("events outside a turn are dropped", bw.live_of("")["events"] == [] and bw.live_of("")["seq"] == 0)
bw.live_emit({"t": "start", "turn": 7, "wake": 7, "lines": ["- x"]})
bw.live_emit({"t": "delta", "text": "Hel"})
with bw._live_cv:
    seen = bw.live_of("")["seq"]
bw.live_emit({"t": "delta", "text": "lo"})
bw.live_emit({"t": "end"})
with bw._live_cv:
    new, seq = bw.live_since(seen)
check("a listener gets only what's newer", [e.get("text", e["t"]) for e in new] == ["lo", "end"], new)
check("every event carries its turn", all(e["turn"] == 7 for e in new))
check("after 'end' the turn is over (late joiners get no backlog)", bw.live_of("")["turn"] is None)
bw.live_emit({"t": "start", "turn": 8})
with bw._live_cv:
    new, _ = bw.live_since(seq)
check("a new turn starts a fresh backlog", [e["t"] for e in bw.live_of("")["events"]] == ["start"] and [e["t"] for e in new] == ["start"])


# 7. a whole turn through cop_turn with the stand-in CLI: streamed, cards only from the final parse; and a CLI that
#    rejects the streaming flag gets the same answer whole (today's behaviour)
bw.sessions = lambda fresh=False: []
bw.panes_info = lambda: {}
bw.hung_info = lambda pid, now=None: None
bw.COP_FAKE = os.path.join(HERE, "fake-claude.py")
os.environ["FAKE_DELAY"] = "0"
for reject in ("0", "1"):
    os.environ["FAKE_REJECT"] = reject
    bw._cop_partial["ok"] = True
    got = []
    bw.cop_turn("how are things?", "", [], got.append)
    kinds = [e["t"] for e in got]
    done = next(e for e in got if e["t"] == "done")
    tag = "flag rejected: " if reject == "1" else ""
    check(tag + "answer streamed before 'done'", kinds.index("delta") < kinds.index("done") and kinds.count("delta") >= (3 if reject == "1" else 20), kinds.count("delta"))
    check(tag + "tool line in the stream", any(e["t"] == "tool" and e["line"] == "gh pr checks 44037" for e in got))
    check(tag + "the card comes only with 'done', parsed from the whole answer",
          [c["do"] for c in done["actions"]] == ["layout"] and not any(e.get("actions") for e in got if e["t"] != "done"), done["actions"])
    check(tag + "streamed text adds up to the answer", "".join(e["text"] for e in got if e["t"] == "delta") == done["text"])
    check(tag + ("streaming switched off for this process" if reject == "1" else "streaming stays on"), bw._cop_partial["ok"] == (reject == "0"))

print("all ok" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
