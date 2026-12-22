#!/usr/bin/env python3
"""For tests/sendbox/e2e.sh: two stand-in Claudes with a folded paste in the box ('good', and 'lost', which loses every
Enter) and a send card to each, on a TEST baton. seed.py <test home> <tmux socket> <outdir>; prints {"good", "lost"}: panes"""
import json, os, subprocess, sys, time

home, sock, out = sys.argv[1:4]
if not sock.startswith("baton-test-"):
    sys.exit("never the real baton")
here = os.path.dirname(os.path.realpath(__file__))
old = "\n".join(f"line {i} of the old pasted prompt, long enough to matter" for i in range(12))
panes, cards = {}, []
for k, (name, mode) in enumerate((("good", ""), ("lost", "lost"))):
    text = f"Sendbox card for {name}: " + " ".join(f"{name}{i}" for i in range(40))
    json.dump({"draft": old, "paste": True, "mode": mode, "v": 1}, open(f"{out}/{name}.ctl", "w"))
    json.dump(text, open(f"{out}/{name}.want", "w"))
    open(f"{out}/{name}.out", "w").close()
    panes[name] = subprocess.run(
        ["tmux", "-L", sock, "new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "test", "-c", out,
         "-e", f"FAKE_SID=11111111-2222-4333-8444-0000000e000{k}", "-e", f"FAKE_CTL={out}/{name}.ctl",
         "-e", f"FAKE_OUT={out}/{name}.out", "-e", f"TOKENBATON_HOME={home}", f"python3 {here}/fake-box.py"],
        capture_output=True, text=True).stdout.strip()
    cards.append({"do": "send", "to": panes[name], "text": text, "why": f"sendbox {name}", "state": "idle",
                  "cid": f"5e4dbc0e2e{k}{k}.{k}"})
json.dump(list(panes.values()), open(os.path.join(home, "test-own-panes.json"), "w"))
time.sleep(2)
os.makedirs(os.path.join(home, "copilot"), exist_ok=True)
with open(os.path.join(home, "copilot", "log.jsonl"), "a") as f:
    f.write(json.dumps({"t": time.time() - 200, "ev": "turn", "msg": "sendbox", "focus": "", "answer": "two sends", "actions": cards}) + "\n")
print(json.dumps(panes))
