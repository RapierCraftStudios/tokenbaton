#!/usr/bin/env python3
"""A TEST baton's copilot files at the size the real ones had on 2026-12-22 (98 trackers 327 kB, 200 asks 250 kB, 30 tasks
60 kB): made-up text.   seed.py <test home>    (before the instance starts)"""
import json, os, sys, time
home = sys.argv[1]
if os.path.realpath(home) in (os.path.realpath(os.path.expanduser(p)) for p in ("~/.tokenbaton", "~/.claude-accounts")):
    sys.exit("never the real baton's state dir")
now, W = int(time.time()), "the nightly census came back four percent short so the export was run again on the second host and compared row by row ".split()
say = lambda n, k=0: " ".join(W[(i * 7 + k) % len(W)] for i in range(n // 5))
os.makedirs(os.path.join(home, "copilot"), exist_ok=True)
put = lambda f, d: json.dump(d, open(os.path.join(home, f), "w"), ensure_ascii=False)
put("copilot/trackers.json", {"trackers": [{"id": f"k{i}", "title": f"Tracker {i}: " + say(25, i), "stages": ["build", "test", "ship"], "stage": "test", "status": ["on track", "waiting", "blocked", "done", "done"][i % 5],
     "eta": None, "eta_t": None, "note": say(95, i), "upd": now - i * 60, "upd_by": "copilot", "since": now - 9000, "links": {},
     **({"ended": now - (600 if i < 10 else 90000)} if i % 5 > 2 else {}), "hist": [{"t": now - 9000 + j, "by": "copilot", "text": say(80, i + j)} for j in range(20)]} for i in range(98)]})
put("copilot/asks.json", {"seen": now - 500, "seq": 200, "lines": [{"id": f"a{i}", "words": say(350, i), "t": now - 90000 + i * 60, "where": {"kind": "copilot", "cop": ""}, "by": "owner", "cop": "", "holder": "copilot", "hsince": now - 9000,
     "state": ["doing", "done", "needs", "done", "noask", "waiting"][i % 6], "until": None, "proof": [], "note": say(75, i), "upd": now - (200 if i > 195 else 4000), "upd_by": "copilot",
     "hist": [{"t": now - 8000 + j, "by": "copilot", "text": say(95, i + j), "state": "doing"} for j in range(5)]} for i in range(200)]})
put("baton-cop-tasks.json", [{"id": f"c{i}", "to": "%1", "label": f"Session {i}", "q": say(800, i), "why": say(60, i), "user": "", "t": now - 5000 + i, "state": ["answered", "reported", "answered"][i % 3], "answer": say(1000, i), "ta": now - 900, "tc": now - 800} for i in range(30)])
