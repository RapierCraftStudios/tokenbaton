#!/usr/bin/env python3
"""Topics in every state the flow has, for tests/flow/e2e.sh, written into a TEST instance's state folder:  seed.py <home>"""
import json, os, sys, time

home, now, H, D = sys.argv[1], time.time(), 3600, 86400
if not os.path.basename(home).startswith("tokenbaton-board-test"):
    sys.exit("only a test instance's folder")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../bin"))
import topics

ks, rec = [], {}


def topic(i, title, ago=H, work=True, status="on track", eta=0, ended=0, now_="", **r):
    t = now - ago
    ks.append({"id": i, "title": title, "stages": [], "stage": "", "status": status, "eta": time.strftime("%H:%M", time.localtime(eta)) if eta else "", "eta_t": eta or None,
               "note": "tracking started", "since": t, "upd": t, "upd_by": "copilot", **({"ended": ended} if ended else {}),
               "hist": [{"t": t, "text": "tracking started", "by": "copilot", "stage": "", "status": status}],
               "links": {x: (["w9%s" % i[1:]] if x == "watches" and work else []) for x in ("sessions", "tasks", "watches", "prs", "runs", "urls")}})
    rec[i] = {"now": now_, "r": r}


moved = lambda s, ago=2 * H: {"news": s, "news_t": now - ago}
topic("k1", "Release 4", 2 * D, eta=now + 3 * H, now_="Waiting for tonight's backup.", moved="Now 11:00. It was 10:00.", moved_t=now - 2 * H, focus=1, focus_by="baton", focus_t=now - D, focus_why="baton picked it: you wrote about it 9 times on 3 of your last 3 days here.")
topic("k2", "Newsletter sign-up", 3 * H, wait="you", now_="It needs your sign-in at the mail provider.", focus=1, focus_by="you", focus_t=now - D, focus_why="You marked it.")
topic("k3", "Search latency", 5 * H, now_="Trying a smaller index.", focus=1, focus_by="you", focus_t=now - 2 * D, focus_why="You said “search is my main thing”.", **moved("Holds at 240 ms on the new index."))
for i, t in enumerate(("Invoice emails", "Dark mode on tablets", "Status page", "Signup form", "Usage alerts"), 4):
    topic(f"k{i}", t, 3 * D, now_="Built, ships with the release.", wait="topic:k1", wait_t=now - 3 * D)
topic("k9", "Price test", 2 * D, now_="The rehearsal passed.", wait=f"time:{int(now + 3 * D)}")
topic("k10", "Onboarding A/B test", 4 * D, now_="Running, collecting data.", wait=f"time:{int(now + 16 * D)}")
topic("k11", "Homepage photos", 8 * D, wait="you", now_="Six photos to choose from.")
topic("k12", "Glossary pages", 3 * D, now_="Nine of twenty written.")
topic("k13", "Old importer", 9 * D, now_="Nobody asked again.")
topic("k14", "Backup rotation", 3 * D, status="done", ended=now - 5 * H, **moved("Live since this morning. No rollback.", 5 * H))
topic("k15", "Make a podcast", 6 * H, work=False)
topic("k16", "Exam prep", 2 * H, now_="Chapter 4.", own=1)
topic("k17", "Load test", 4 * H, now_="Two of five runs done.")
topic("k18", "Docs search", 6 * H, now_="Reading the logs.")
topic("k19", "Billing export", 7 * H, now_="Writing the CSV.")
topic("k20", "Cookie notice", 8 * H, now_="Copy is with legal.", wait="text:legal's answer")
os.makedirs(os.path.join(home, "copilot"), exist_ok=True)
f = os.path.join(home, "copilot", "trackers.json")
with open(f + ".tmp", "w") as h:
    json.dump({"trackers": ks}, h)
os.replace(f + ".tmp", f)
S = topics.Store(os.path.join(home, "copilot", "topics.db"))
title = {k["id"]: k["title"] for k in ks}
for i, r in rec.items():
    S.brief(i, r["now"], None, title[i], "", now - 4 * D)
    if r["r"]:
        S.put(i, title[i], "", **r["r"])
E = lambda i, text, kind="reply", q="": {"topic": i, "title": title.get(i, ""), "tcop": "", "cop": "", "how": "marker" if i else "none", "kind": kind, "text": text, "q": q}
S.file("a1", [E("k1", "eta release?", "you"), E("k1", "About 10:00. The backup has to finish first.")], now - 8 * H)
S.file("a2", [E("k1", "Free some disk space so the backup completes?", "decision", "q1")], now - 7 * H)
S.answer("q1", "Yes, clean up the old dumps, but keep the last two weeks where they are", now - 6 * H)
S.file("a3", [E("k1", "Roll back by itself if checks fail?", "decision", "q2")], now - 3 * D)
S.answer("q2", "Yes", now - 3 * D + 60)
S.file("a4", [E("k10", "what happened to that ab testing thing", "you"), E("k10", "It is running, with a verdict in two weeks.")], now - 4 * D)
S.file("a5", [E("", "make a video about it some day", "you")], now - 5 * D)
if "--away" in sys.argv:
    with open(os.path.join(home, "copilot", "owner-here.json"), "w") as h:
        json.dump({"t": now - 12 * H, "away": [0, 0]}, h)
