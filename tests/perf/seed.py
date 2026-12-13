#!/usr/bin/env python3
"""Seeds a TEST baton (never the real one) with N stand-in sessions for the speed test: a realistic mix of
   'needs you' (with on-screen options), 'your move' and working, across groups, each with a few paragraphs.
   seed.py <test home> <test tmux socket name> <base url> <token> [n=40]     prints {label: pane id} as JSON"""
import json, os, subprocess, sys, tempfile, time, urllib.error, urllib.request

home, sock, base, tok = sys.argv[1:5]
N = int(sys.argv[5]) if len(sys.argv) > 5 else 40
if sock in ("", "default") or any(f":{p}" in base for p in (7461, 7465, 7471)) or \
        os.path.realpath(home) in (os.path.realpath(os.path.expanduser(p)) for p in ("~/.tokenbaton", "~/.claude-accounts")):
    sys.exit("never the real baton, its tmux server or its state dir")
FAKE = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "waiting", "fake-pane.py")
T = lambda *a: subprocess.run(["tmux", "-L", sock, *a], capture_output=True, text=True).stdout.strip()
sockpath = T("display-message", "-p", "#{socket_path}")
GROUPS = ["AlterLab", "SpectraCut", "Infra", "tokenbaton", "ForgeDock", "householdiq", "Marcode"]
PARA = ("The migration ran on the staging copy first and every table checked out against the row counts. "
        "Two indexes were rebuilt and the slow query on the usage page dropped from 1.9 s to 80 ms. ")
now, ids, specs = time.time(), {}, tempfile.mkdtemp(prefix="baton-perf-seed-")
own_f = os.path.join(home, "test-own-panes.json")
try:
    own = set(json.load(open(own_f)))
except (OSError, ValueError):
    own = set()
S = []
for i in range(N):
    state = "ask" if i % 5 == 0 else "busy" if i % 3 == 0 else "idle"
    label, group = f"Perf session {i:02d}", GROUPS[i % len(GROUPS)]
    sp = {"state": state, "title": f"perf-{i}", "acct": 1 + i % 4, "said": [PARA * (1 + i % 3), f"Step {i}: done. Should I go on?"]}
    if state == "ask":
        sp.update(tool="Bash command", cmd=f"gh pr merge {44000 + i} --squash", question="Do you want to proceed?", options=["Yes", "No"])
    f = os.path.join(specs, f"s{i}.json")
    json.dump(sp, open(f, "w"))
    pid = T("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "test", f"python3 {FAKE} {f}")
    if not pid.startswith("%"):
        sys.exit(f"tmux -L {sock} new-window gave no pane for {label}")
    ids[label] = pid
    own.add(pid)
    os.makedirs(os.path.join(home, "panes"), exist_ok=True)
    with open(os.path.join(home, "panes", pid.lstrip("%")), "w") as fh:
        fh.write(f"{state} {int(now - (i + 1) * 90)} fake-{i} {sockpath}\n")
    S.append((label, group))
json.dump(sorted(own), open(own_f, "w"))
# the instance sees new panes on its next scan: on a loaded machine that can take well over a second, so a label is retried
# while the reply is 400 "that session is gone" (for up to 60 s), instead of a fixed wait
deadline = time.time() + 60
for label, group in S:
    while True:
        req = urllib.request.Request(base + "/api/meta", data=json.dumps({"id": ids[label], "label": label, "group": group}).encode(),
                                     headers={"Content-Type": "application/json", "X-Board": "1", "Cookie": f"bt={tok}", "Origin": base})
        try:
            urllib.request.urlopen(req, timeout=10).read()
            break
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            if e.code != 400 or "gone" not in body or time.time() > deadline:
                sys.exit(f"labelling {label} ({ids[label]}) failed: {e.code} {body[:200]}")
            time.sleep(0.5)
print(json.dumps(ids))
