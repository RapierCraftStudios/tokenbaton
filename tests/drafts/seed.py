#!/usr/bin/env python3
"""For tests/drafts/e2e.sh: one stand-in Claude per width, its empty box showing a dim suggestion, and a send card to each,
on a TEST baton. seed.py <test home> <tmux socket> <outdir>; prints {"390": pane, "1440": pane}"""
import json, os, subprocess, sys, time

home, sock, out = sys.argv[1:4]
if not sock.startswith("baton-test-"):
    sys.exit("never the real baton")
box = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "sendbox", "fake-box.py")
panes, cards = {}, []
for k, w in enumerate(("390", "1440")):
    json.dump({"hint": "sent the report, check it", "v": 1}, open(f"{out}/{w}.ctl", "w"))
    open(f"{out}/{w}.out", "w").close()
    panes[w] = subprocess.run(
        ["tmux", "-L", sock, "new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "test", "-c", out,
         "-e", f"FAKE_SID=22222222-2222-4333-8444-0000000e000{k}", "-e", f"FAKE_CTL={out}/{w}.ctl",
         "-e", f"FAKE_OUT={out}/{w}.out", "-e", f"TOKENBATON_HOME={home}", f"python3 {box}"],
        capture_output=True, text=True).stdout.strip()
    cards.append({"do": "send", "to": panes[w], "text": f"by card @{w}", "why": f"drafts {w}", "state": "idle", "cid": f"5e4dbc0e3e{k}{k}.{k}"})
json.dump(list(panes.values()), open(os.path.join(home, "test-own-panes.json"), "w"))
os.makedirs(os.path.join(home, "copilot"), exist_ok=True)
with open(os.path.join(home, "copilot", "log.jsonl"), "a") as f:
    f.write(json.dumps({"t": time.time() - 200, "ev": "turn", "msg": "drafts", "focus": "", "answer": "two sends", "actions": cards}) + "\n")
print(json.dumps(panes))
