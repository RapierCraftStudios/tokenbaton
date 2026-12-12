#!/usr/bin/env python3
"""Goals and copilot tasks for a TEST baton's state dir (never the real one), next to tests/tray/seed.py's decisions and
tests/trackers-seed's trackers: a full top area for the phone copilot test.   seed-extra.py <test home> <pane ids...>"""
import json, os, sys, time
home, panes = os.path.realpath(sys.argv[1]), sys.argv[2:]
if home == os.path.realpath(os.path.expanduser("~/.tokenbaton")):
    sys.exit("refusing to seed the real baton's state")
now = time.time()
cop = os.path.join(home, "copilot"); os.makedirs(cop, exist_ok=True)
lim = {"max_live": 3, "max_total": 8, "budget": 15.0, "hours": 8, "overnight": False}
def goal(i, title, status, ntask):
    return {"id": f"g{i}", "title": title, "text": title, "status": status, "paused_why": "owner paused it" if status == "paused" else "",
            "limits": lim, "started": now - 7200, "ended": now - 600 if status == "done" else None, "report": "",
            "tasks": [{"id": f"g{i}t{k}", "text": f"{title}: step {k}", "status": ["done", "running", "todo"][k % 3], "attempts": 1} for k in range(ntask)],
            "sessions": [], "log": [{"t": now - 600 * k, "text": f"{title}: update {k}"} for k in range(3)]}
json.dump({"seq": 3, "goals": [goal(1, "Ship the invoice export", "paused", 4), goal(2, "Migrate the profile pool", "paused", 3),
                               goal(3, "Clean up stale worktrees", "done", 2)]}, open(os.path.join(cop, "goals.json"), "w"))
to = panes[0] if panes else ""
tasks = [{"id": f"t{k}", "to": to, "label": "auth-redirect", "q": f"status of step {k}?", "why": f"checking step {k}", "user": "",
          "t": now - 900 + k, "state": ["answered", "asked", "answered", "reported"][k % 4], "answer": f"Step {k} is done; tests pass.",
          "ta": now - 300 + k, "tc": now - 200, "waiting": ""} for k in range(5)]
json.dump(tasks, open(os.path.join(home, "baton-cop-tasks.json"), "w"))
# more trackers: 10 open in all with tests/trackers-seed's 3
import importlib.machinery, importlib.util
os.environ["TOKENBATON_HOME"] = home
L = importlib.machinery.SourceFileLoader("bw", os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../bin/tokenbaton-board-web"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
for k in range(7):
    m.track_apply("```baton-action\n" + json.dumps({"do": "track", "id": f"x{k}", "title": f"Release train {k}: service {k} rollout", "stages": ["build", "CI", "deploy"],
                  "stage": "CI", "status": ["on track", "waiting", "blocked"][k % 3], "note": f"step {k} running"}) + "\n```", now - 300)
print("goals 3, tasks 5, trackers +7")
