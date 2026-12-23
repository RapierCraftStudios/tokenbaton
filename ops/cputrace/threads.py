#!/usr/bin/env python3
"""threads.py PID SECONDS: CPU per thread name of one process over the window (two reads of /proc, nothing else)."""
import collections, os, sys, time
def rd(p):
    o = {}
    for t in os.listdir(f"/proc/{p}/task"):
        try:
            s = open(f"/proc/{p}/task/{t}/stat").read(); f = s[s.rindex(")") + 2:].split()
            o[t] = (s[s.index("(") + 1:s.rindex(")")], int(f[11]), int(f[12]), int(f[13]) + int(f[14]))
        except OSError: pass
    return o
def tot(p):
    s = open(f"/proc/{p}/stat").read(); f = s[s.rindex(")") + 2:].split(); return [int(x) for x in f[11:15]]
p, w = sys.argv[1], float(sys.argv[2])
a, ta = rd(p), tot(p); time.sleep(w); b, tb = rd(p), tot(p)
g = collections.defaultdict(lambda: [0, 0, 0])
for t, (n, u, s, _) in b.items():
    o = a.get(t, (n, 0, 0, 0)); g[n][0] += u - o[1]; g[n][1] += s - o[2]; g[n][2] += 1
print("process user/sys/children user/sys s:", [(y - x) / 100 for x, y in zip(ta, tb)])
for n, v in sorted(g.items(), key=lambda i: -i[1][0] - i[1][1])[:25]: print(f"{v[0]/100:7.2f} user {v[1]/100:7.2f} sys  {v[2]:3d} thr  {n}")
