#!/usr/bin/env python3
"""sketches for tests/panels/e2e.mjs, in a TEST instance's state dir only (never the real baton's):
   TOKENBATON_HOME=<test state dir> python3 tests/panels/seed.py            two sketches: concepts v1+v2, flow v1
   TOKENBATON_HOME=<test state dir> python3 tests/panels/seed.py concepts   one more version of concepts (4 boxes)"""
import importlib.machinery, importlib.util, os, sys

home = os.environ.get("TOKENBATON_HOME", "")
if not home or "test" not in os.path.basename(os.path.realpath(home)):
    sys.exit("TOKENBATON_HOME must be a test instance's state dir")
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
box = lambda i, x, label, color: {"type": "rectangle", "id": i, "x": x, "y": 0, "width": 200, "height": 100, "backgroundColor": color,
                                  "fillStyle": "solid", "label": {"text": label}}
if sys.argv[1:] == ["concepts"]:
    print(bw.sketch_save(bw.sketch_clean({"id": "concepts", "title": "Concepts, redrawn", "elements": [
        box("a", 0, "A", "#a5d8ff"), box("b", 240, "B", "#ffd8a8"), box("c", 480, "C", "#d0bfff"), box("d", 720, "D: new", "#b2f2bb")]}), "e2e"))
    sys.exit(0)
for n in ("concepts", "flow"):
    try:
        os.remove(os.path.join(bw.SKETCH_DIR, n + ".json"))
    except FileNotFoundError:
        pass
bw.sketch_save(bw.sketch_clean({"id": "concepts", "title": "Concepts", "elements": [box("a", 0, "A", "#a5d8ff")]}), "e2e")
print(bw.sketch_save(bw.sketch_clean({"id": "concepts", "title": "Concepts", "elements": [
    box("a", 0, "A", "#a5d8ff"), box("b", 240, "B", "#ffd8a8"), box("c", 480, "C", "#d0bfff")]}), "e2e"))
print(bw.sketch_save(bw.sketch_clean({"id": "flow", "title": "Approve flow", "elements": [
    box("p", 0, "pick an option", "#b2f2bb"), box("r", 300, "its cards run", "#b2f2bb"),
    {"type": "arrow", "x": 200, "y": 50, "width": 100, "height": 0, "start": {"id": "p"}, "end": {"id": "r"}}]}), "e2e"))
