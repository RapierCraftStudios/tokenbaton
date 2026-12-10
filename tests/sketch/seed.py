#!/usr/bin/env python3
"""puts two sketches into a TEST instance's state dir for tests/sketch/e2e.mjs (never the real baton's):
   TOKENBATON_HOME=~/.cache/tokenbaton-board-test-<x> python3 tests/sketch/seed.py"""
import importlib.machinery, importlib.util, os, sys

home = os.environ.get("TOKENBATON_HOME", "")
if not home or "test" not in os.path.basename(os.path.realpath(home)):
    sys.exit("TOKENBATON_HOME must be a test instance's state dir")
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
for n in ("concepts", "flow"):                     # start over: the test expects versions 1 and 2
    try:
        os.remove(os.path.join(bw.SKETCH_DIR, n + ".json"))
    except FileNotFoundError:
        pass
box = lambda i, x, label, color: {"type": "rectangle", "id": i, "x": x, "y": 0, "width": 230, "height": 110, "backgroundColor": color,
                                  "fillStyle": "solid", "roundness": {"type": 3}, "label": {"text": label}}
concepts = {"id": "concepts", "title": "Ad concepts A, B, C", "elements": [
    box("a", 0, "A: Two visitors\nbrowser | terminal\nlowest risk", "#a5d8ff"),
    box("b", 270, "B: Weight\nhomepage in 3D layers\n2-3 GPU-days", "#ffd8a8"),
    box("c", 540, "C: Agent's eyes\nfirst-person\nexplains the why", "#d0bfff"),
    {"type": "arrow", "x": 115, "y": 110, "width": 0, "height": 80, "start": {"id": "a"}, "end": {"id": "pick"}},
    {"type": "ellipse", "id": "pick", "x": 15, "y": 190, "width": 200, "height": 70, "label": {"text": "recommended"}},
    {"type": "text", "x": 270, "y": 205, "text": "B's 3 s exploded shot can join A at 6-9 s", "fontSize": 16}]}
bw.sketch_save({**concepts, "elements": concepts["elements"][:3]}, "seed")    # v1: just the boxes
print(bw.sketch_save(bw.sketch_clean(concepts), "seed"))                    # v2: with the recommendation
print(bw.sketch_save(bw.sketch_clean({"id": "flow", "title": "Approve flow", "elements": [
    box("p", 0, "pick an option", "#b2f2bb"), box("r", 300, "its cards run", "#b2f2bb"),
    {"type": "arrow", "x": 230, "y": 55, "width": 70, "height": 0, "start": {"id": "p"}, "end": {"id": "r"}}]}), "seed"))
