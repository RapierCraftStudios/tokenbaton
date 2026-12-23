#!/usr/bin/env python3
"""live.py NAME: the live baton server's CPU in a trace: by what it starts, tmux split into captures for open terminals and the rest
(mostly its loops), and per thread when trace.sh read the threads. CPUTRACE_DIR: where the trace is."""
import collections, os, sys
sys.argv = ["analyse.py", sys.argv[1]]
f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "analyse.py")
G = {"__name__": "a", "__file__": f}; exec(compile(open(f).read(), f, "exec"), G)
t = collections.defaultdict(lambda: [0, 0.0])
for r in G["ALL"]:
    if r["s"] != "baton: live server": continue
    k = r["f"].split()[0]
    if k == "tmux": k += ": open terminals" if "#{cursor_x} #{cursor_y} #{history_size}" in r["cmd"] and "capture-pan" in r["cmd"] else ": the rest"
    t[k][0] += bool(r["started"] and not r.get("fork")); t[k][1] += r["cpu"]
print(f"{sys.argv[1]}: live server {sum(v[1] for v in t.values()):.1f} CPU-s in {G['dur']:.0f} s")
for k, v in sorted(t.items(), key=lambda i: -i[1][1]):
    if v[1] >= .1: print(f"{v[1]:8.1f} s {v[0]:6d} starts  {k}")
try: print(open(f"{G['R']}{sys.argv[1]}.threads").read(), end="")
except OSError: pass
