#!/usr/bin/env python3
"""Trackers for tests/topics/e2e.sh, written into a TEST instance's state folder:  seed.py <home>"""
import json, os, sys, time

home, now = sys.argv[1], time.time()
if not os.path.basename(home).startswith("tokenbaton-board-test"):
    sys.exit("only a test instance's folder")
K = lambda i, title, status="on track", ago=600, **k: {
    "id": i, "title": title, "stages": [], "stage": "", "status": status, "eta": "", "note": "tracking started", "since": now - 9000, "upd": now - ago,
    "upd_by": "copilot", "hist": [{"t": now - ago, "text": "tracking started", "by": "copilot", "stage": "", "status": status}],
    "links": {x: [] for x in ("sessions", "tasks", "watches", "prs", "runs", "urls")}, **k}
ks = [K("k1", "Checkout redesign"), K("k2", "Search latency", "waiting", 60), K("k3", "Invoice emails", "blocked", 1200)]
os.makedirs(os.path.join(home, "copilot"), exist_ok=True)
f = os.path.join(home, "copilot", "trackers.json")
with open(f + ".tmp", "w") as h:
    json.dump({"trackers": ks}, h)
os.replace(f + ".tmp", f)
