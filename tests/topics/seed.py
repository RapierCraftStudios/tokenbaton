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

# three automatic updates, as their turns would have left them: one with two topics, one with a question, one not filed whole;
# and a check by hand that was good enough, with plenty filed, so that the switch may be used
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../bin"))
import topics
S = topics.Store(os.path.join(home, "copilot", "topics.db"))
E = lambda topic, text, kind="update", q="": {"topic": topic, "title": next((k["title"] for k in ks if k["id"] == topic), ""), "tcop": "", "cop": "", "how": "marker" if topic else "none", "kind": kind, "text": text, "q": q}
W = {5: [E("k1", "**Staging** passed its checks."), E("k2", "Latency holds at 240 ms.")], 6: [E("k3", "The template needs a colour."), E("k3", "Which colour?", "decision", "q9")],
     7: [E("k1", "The old page is gone."), E("", "And the printer is out of paper.")]}
for w, es in W.items():
    S.file(f"seed{w}", es, now - 3000 + w, wake=w)
for i in range(60):
    S.file(f"fill{i}", [E("k3", "Nothing new.")], now - 5000 + i)
S.set_pref("check", {"right": 47, "total": 50, "t": now})
text = lambda w: "\n\n".join(e["text"] for e in W[w] if e["kind"] == "update")
f = os.path.join(home, "copilot", "auto-feed.json")
with open(f + ".tmp", "w") as h:
    json.dump({"seq": 7, "v": 3, "wakes": [{"id": w, "t": now - 3000 + w, "lines": [f"- 10:0{w} a session finished"], "text": text(w), "cop": "",
                                            "actions": [{"do": "ask", "id": "q9", "q": "q9", "title": "Which colour?", "options": ["Blue", "Green"], "auto": "needs you"}] if w == 6 else []} for w in W]}, h)
os.replace(f + ".tmp", f)
