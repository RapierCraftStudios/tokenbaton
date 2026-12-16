#!/usr/bin/env python3
"""A stand-in session for tests/reconnect (test instance only): 1000 numbered lines into tmux history, then every
   TICK_S seconds (default 1.5) a 'tick N' line and 60 more (a screenful), so the history keeps growing and the page
   keeps syncing it.
   Marked idle like tokenbaton-hook, so baton lists it as a session."""
import os, sys, time

open("/proc/self/comm", "w").write("claude")          # baton tells a session by a claude process in the pane
home, pane, sock = os.environ["TOKENBATON_HOME"], os.environ["TMUX_PANE"].lstrip("%"), os.environ["TMUX"].split(",")[0]
sid = "55555555-6666-4777-8888-" + str(int(time.time() * 1000))[-12:]
os.makedirs(home + "/panes", exist_ok=True)
f = f"{home}/panes/{pane}"
open(f + ".tmp", "w").write(f"idle {int(time.time())} {sid} {sock}\n")
os.replace(f + ".tmp", f)
for i in range(1, 1001):
    print(f"line {i}")
sys.stdout.flush()
n = 0
while True:
    time.sleep(float(os.environ.get("TICK_S") or 1.5))
    n += 1
    print(f"tick {n}\n" + "\n".join(f"  pad {n}.{k}" for k in range(60)), flush=True)
