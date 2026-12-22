#!/usr/bin/env python3
"""the test baton's shared layout: 12 live terminals in the main window's tab, 6 of them in a second tab (the pop-out), 12 others in a third.  layout.py <test home> <base url>"""
import json, sys, urllib.request
h, base = sys.argv[1:3]; ids = list(json.load(open(h + "/ids.json")).values()); tok = open(h + "/board-web.token").read().strip()
tab = lambda i, n, ps: {"id": i, "name": n, "kind": "manual", "layout": "auto", "slots": [{"pin": p, "cur": p} for p in ps], "focus": 0, "max": None, "cols": {}}
one = lambda: {"layout": "auto", "cols": {}, "slots": [], "focus": 0, "max": None}
ws = {"tiling": 1, "term": one(), "inbox": one(), "tabs": [tab("t1", "Main", ids[:12]), tab("t2", "Second", ids[6:12]), tab("t3", "Third", ids[12:24])]}
r = urllib.request.Request(base + "/api/ws", data=json.dumps({"ws": ws, "dev": "freeze"}).encode(), headers={"Content-Type": "application/json", "X-Board": "1", "Cookie": "bt=" + tok, "Origin": base})
print(urllib.request.urlopen(r, timeout=10).read()[:200].decode())
