#!/usr/bin/env python3
"""copilot sketches: baton-sketch blocks are cleaned, versioned, kept, and drawn while the answer still streams.
   Synthetic state in a temp dir (no tmux, no network).  python3 tests/sketch.py"""
import importlib.machinery, importlib.util, io, json, os, sys, tempfile, types

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-sketch-test-")
os.environ.setdefault("TOKENBATON_TMUX_SOCKET", "baton-sketch-unit-none")
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


# 1. cleaning: only known types and keys survive, values are checked
raw = {"id": "c/1 x", "title": "Concepts\x07", "elements": [
    {"type": "rectangle", "id": "a", "x": 0, "y": 0, "width": 200, "height": 80, "backgroundColor": "#a5d8ff", "fillStyle": "solid",
     "label": {"text": "A: Two visitors", "fontSize": 500}, "link": "https://evil.example", "customData": {"x": 1}, "strokeColor": "url(javascript:1)"},
    {"type": "image", "fileId": "f1", "x": 0, "y": 0},
    {"type": "embeddable", "link": "https://evil.example", "x": 0, "y": 0, "width": 10, "height": 10},
    {"type": "arrow", "x": 100, "y": 80, "width": 0, "height": 60, "start": {"id": "a"}, "end": {"type": "ellipse", "label": {"text": "ship"}},
     "endArrowhead": "triangle", "points": [[0, 0], [0, 60]]},
    {"type": "text", "x": 1e9, "y": float("nan"), "text": "Recommended: A"},
    {"type": "text", "text": ""},
    "not an element"]}
sk = bw.sketch_clean(raw)
els = sk["elements"]
check("id and title are made safe", sk["id"] == "c1x" and sk["title"] == "Concepts", sk)
check("images, embeds, empty texts and junk are dropped", [e["type"] for e in els] == ["rectangle", "arrow", "text"], [e["type"] for e in els])
r = els[0]
check("links and unknown keys are dropped", "link" not in r and "customData" not in r and "fileId" not in str(els))
check("a bad color is dropped, a good one kept", "strokeColor" not in r and r["backgroundColor"] == "#a5d8ff")
check("numbers are clamped", r["label"]["fontSize"] == 96 and els[2]["x"] == 1e5 and els[2]["y"] == 0, (r["label"], els[2]))
check("arrow bindings and points survive", els[1]["start"] == {"id": "a"} and els[1]["end"]["type"] == "ellipse" and els[1]["points"] == [[0, 0], [0, 60]], els[1])
for bad in ({"elements": []}, {"elements": [{"type": "image"}]}, [], {"elements": "x"}):
    try:
        bw.sketch_clean(bad)
        check(f"nothing to draw is refused: {bad}", False)
    except ValueError:
        check(f"nothing to draw is refused: {str(bad)[:30]}", True)
check("an element cap", len(bw.sketch_clean({"elements": [{"type": "rectangle", "x": i} for i in range(1000)]})["elements"]) == bw.SKETCH_MAX_EL)

# 2. versions: the same id again is a new version; every version is kept (up to the cap)
m1 = bw.sketch_save(sk, "turnA")
m2 = bw.sketch_save({**sk, "title": "Concepts v2"}, "turnB")
check("same id → next version", (m1["v"], m2["v"]) == (1, 2), (m1, m2))
g = bw.sketch_get("c1x")
check("latest by default, with its version list", g["v"] == 2 and g["title"] == "Concepts v2" and [x["v"] for x in g["versions"]] == [1, 2], g)
check("an older version on request", bw.sketch_get("c1x", 1)["title"] == "Concepts")
check("unknown sketch", bw.sketch_get("nope") is None and bw.sketch_get("../../etc/passwd") is None)
check("listed, newest first", [x["id"] for x in bw.sketch_list()] == ["c1x"])
check("the poll stamp follows", bw.sketch_stamp()["id"] == "c1x" and bw.sketch_stamp()["v"] == 2)
for i in range(bw.SKETCH_MAX_VER + 5):
    bw.sketch_save(sk)
check("versions are capped", len(bw.sketch_get("c1x")["versions"]) == bw.SKETCH_MAX_VER)

# 3. live: a fake claude streams an answer; the sketch is saved and announced the moment its block closes,
#    before the answer ends, exactly once
block = json.dumps({"id": "flow", "title": "The flow", "elements": [{"type": "rectangle", "id": "a", "x": 0, "y": 0, "width": 100, "height": 50, "label": {"text": "A"}}]})
answer = f"Here is the flow.\n\n```baton-sketch\n{block}\n```\n\nAnd more text after it, then a bad one:\n```baton-sketch\n{{\"elements\": []}}\n```\nend"
pieces = [answer[i:i + 7] for i in range(0, len(answer), 7)]
lines = [json.dumps({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": t}}}) + "\n" for t in pieces]
lines.append(json.dumps({"type": "result", "result": answer}) + "\n")
p = types.SimpleNamespace(stdin=io.StringIO(), stdout=iter(lines))
p.stdin.close = lambda: None
evs, made, done = [], [], set()
em = bw.sketch_streamer(evs.append, "turnL", made, done)
cs = bw.cop_read_stream(p, "prompt", "", em)
text, err = cs.text, cs.err
sk_ev = [i for i, e in enumerate(evs) if e["t"] == "sketch"]
check("the stream is passed on whole", "".join(e["text"] for e in evs if e["t"] == "delta") == answer and not err)
check("one sketch event per block", len(sk_ev) == 2 and evs[sk_ev[0]].get("id") == "flow" and "error" in evs[sk_ev[1]], [evs[i] for i in sk_ev])
first_after = "".join(e["text"] for e in evs[sk_ev[0]:] if e["t"] == "delta")
close = answer.index("```\n\nAnd more") + 3                      # where the first block ends
check("drawn while the answer still streams (within a chunk of its block closing)",
      answer.endswith(first_after) and 0 <= (len(answer) - len(first_after)) - close < 7 and "a bad one" in first_after, first_after[:60])
check("saved as a sketch", bw.sketch_get("flow")["elements"][0]["label"]["text"] == "A")
check("the end-of-turn pass adds nothing twice", bw.sketch_apply(answer, "turnL", done) == [])
check("the copilot is told how to sketch", "```baton-sketch" in bw.COP_SYSTEM and '"sketch": "<id>"' in bw.COP_SYSTEM)

# 4. an ask can point at a sketch
acts = bw.cop_actions('```baton-action\n{"do": "ask", "id": "q1", "title": "Which?", "options": ["A", "B"], "sketch": "flow/x"}\n```')
check("an ask keeps its sketch link", acts[0].get("sketch") == "flowx", acts[0])

print(f"\n{'all passed' if not fails else str(fails) + ' failed'}")
sys.exit(1 if fails else 0)
