#!/usr/bin/env python3
"""Seeds a TEST baton (never the real one) with stand-in sessions for the Waiting view: 4 'needs you' with
   on-screen options, 6 'your move', 2 working, waiting for different lengths of time, with names and groups.
   seed.py <test home> <test tmux socket name> <base url> <token>      prints {label: pane id} as JSON"""
import json, os, subprocess, sys, tempfile, time, urllib.error, urllib.request

home, sock, base, tok = sys.argv[1:5]
if sock in ("", "default") or any(f":{p}" in base for p in (7461, 7465, 7471)) or \
        os.path.realpath(home) in (os.path.realpath(os.path.expanduser(p)) for p in ("~/.tokenbaton", "~/.claude-accounts")):
    sys.exit("never the real baton, its tmux server or its state dir")
HERE = os.path.dirname(os.path.realpath(__file__))
T = lambda *a: subprocess.run(["tmux", "-L", sock, *a], capture_output=True, text=True).stdout.strip()
sockpath = T("display-message", "-p", "#{socket_path}")
now = time.time()
S = [  # (label, group, state, minutes waiting, spec)
    ("Release PR #44037", "AlterLab", "ask", 3, {"tool": "Bash command", "cmd": "gh pr merge 44037 --squash --delete-branch",
      "said": ["CI is green on release/2026-12-10 and the backup gate passed. Merging now."],
      "question": "Do you want to proceed?", "options": ["Yes", "Yes, and don't ask again for gh pr merge commands", "No, and tell Claude what to do differently (esc)"]}),
    ("Agent-ready launch ad", "SpectraCut", "ask", 12, {"tool": "Question", "cmd": "",
      "said": ["Three concepts are ready: A Two visitors, B Weight, C Through the agent's eyes. I recommend A with B's exploded shot."],
      "question": "Which concept should I script?", "options": ["A + B's shot", "A", "B", "C"]}),
    ("Legion C: cleanup", "Infra", "ask", 27, {"tool": "Bash command", "cmd": "ssh legion 'wsl.exe --shutdown'",
      "said": ["C: has 2.5 GB free. The computeshare agent is idle and no CI job is running on Legion."],
      "question": "Do you want to proceed?", "options": ["Yes", "No"]}),
    ("Marcode2 CI runners", "Infra", "ask", 55, {"tool": "Edit file", "cmd": "/etc/systemd/system/actions-runner@.service",
      "said": ["Three runners fit in 12 GB with a 4-core slice each."], "question": "Do you want to make this edit?",
      "options": ["Yes", "Yes, allow all edits during this session", "No"]}),
    ("Copilot tracking panel", "tokenbaton", "idle", 2, {"said": ["Merged as 9c1f2ab. The Tracking strip is collapsed by default and remembers its state per browser. All suites pass."]}),
    ("ForgeDock batch drain", "ForgeDock", "idle", 8, {"said": ["Six of the eight issues are merged. #6898 is blocked on the macOS runner: should I retry it or skip it in this batch?"]}),
    ("householdiq hotfix 2.4.1", "householdiq", "idle", 19, {"said": ["2.4.1 is live and healthy. Error rate is back to baseline."]}),
    ("Sound and edit-rhythm engine", "SpectraCut", "idle", 41, {"said": ["The beat grid now snaps cuts to the music. Do you want the 120 BPM or the 96 BPM version for the ad?"]}),
    ("Usage ledger", "tokenbaton", "idle", 95, {"said": ["The daily ledger is in. Lifetime totals now survive deleted transcripts."]}),
    ("AlterLab docs refresh", "AlterLab", "idle", 240, {"said": ["Docs PR #44102 is open with the new rate-limit page. Waiting for your review."]}),
    ("Marketing site section", "tokenbaton", "busy", 0, {"said": ["Building the hero section."]}),
    ("Voice dictation", "tokenbaton", "busy", 0, {"said": ["Running the voice e2e on Legion."]}),
]
ids, specs = {}, tempfile.mkdtemp(prefix="baton-wait-seed-")
own_f = os.path.join(home, "test-own-panes.json")
try:
    own = set(json.load(open(own_f)))
except (OSError, ValueError):
    own = set()
for i, (label, group, state, mins, sp) in enumerate(S):
    sp = {**sp, "state": state, "title": label.lower().replace(" ", "-"), "acct": 1 + i % 4}
    f = os.path.join(specs, f"s{i}.json")
    json.dump(sp, open(f, "w"))
    pid = T("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "test", f"python3 {HERE}/fake-pane.py {f}")
    ids[label] = pid
    own.add(pid)
    hook_state = {"ask": "ask", "idle": "idle", "busy": "busy"}[state]
    os.makedirs(os.path.join(home, "panes"), exist_ok=True)
    with open(os.path.join(home, "panes", pid.lstrip("%")), "w") as fh:
        fh.write(f"{hook_state} {int(now - mins * 60)} fake-{i} {sockpath}\n")
json.dump(sorted(own), open(own_f, "w"))
# the instance sees new panes on its next scan, later on a loaded machine: retried while it says "that session is gone"
deadline = time.time() + 60
for label, group, *_ in S:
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
