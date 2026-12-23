#!/usr/bin/env python3
"""Seeds a TEST baton (never the real one) with four sessions on a prompt (screens.py).
   seed.py <test home> <test tmux socket name> <base url> <token> <dir for the keys files>
   prints {name: {"id", "title", "about"}} as JSON"""
import json, os, subprocess, sys, time, urllib.request
from screens import SCREENS

home, sock, base, tok, out = sys.argv[1:6]
if sock in ("", "default") or any(f":{p}" in base for p in (7461, 7465, 7471)):
    sys.exit("never the real baton")
HERE = os.path.dirname(os.path.realpath(__file__))
T = lambda *a: subprocess.run(["tmux", "-L", sock, *a], capture_output=True, text=True).stdout.strip()
SESSIONS = [("question", "Release CI"), ("edit", "Plan limits"), ("bash-warning", "Screenshots cleanup"), ("bash", "Release PR")]   # oldest first
sockpath, own, P = T("display-message", "-p", "#{socket_path}"), [], {}
os.makedirs(os.path.join(home, "panes"), exist_ok=True)
for i, (name, label) in enumerate(SESSIONS):
    pid = T("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "test", f"python3 {HERE}/fake.py {name} {out}/keys-{name}")
    own.append(pid)
    P[name] = {"id": pid, "title": SCREENS[name][2], "about": SCREENS[name][3]}
    with open(os.path.join(home, "panes", pid.lstrip("%")), "w") as f:
        f.write(f"ask {int(time.time()) - 60 * (len(SESSIONS) - i) * 3} fake-{i} {sockpath}\n")
json.dump(own, open(os.path.join(home, "test-own-panes.json"), "w"))
time.sleep(2)
for name, label in SESSIONS:
    req = urllib.request.Request(base + "/api/meta", data=json.dumps({"id": P[name]["id"], "label": label}).encode(),
                                 headers={"Content-Type": "application/json", "X-Board": "1", "Cookie": f"bt={tok}", "Origin": base})
    urllib.request.urlopen(req, timeout=15).read()
for _ in range(180):                                   # the tray takes a new name within a minute
    req = urllib.request.Request(base + "/api/sessions", headers={"Cookie": f"bt={tok}"})
    if {x.get("src") for x in json.loads(urllib.request.urlopen(req, timeout=15).read())["decisions"]["items"]} == {l for _, l in SESSIONS}:
        break
    time.sleep(0.5)
else:
    sys.exit("the prompts never got their names")
print(json.dumps(P))
