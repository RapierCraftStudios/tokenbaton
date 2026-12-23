#!/usr/bin/env python3
"""One line per live process: total CPU so far, CPU of its live threads, cgroup, command. Then cpu.stat of each unit."""
import glob, json, os, sys, time
HZ = os.sysconf("SC_CLK_TCK")
def cpu(p):
    s = open(p).read(); f = s[s.rindex(")") + 2:].split(); return int(f[1]), (int(f[11]) + int(f[12])) / HZ, int(f[19]), s[s.index("(") + 1:s.rindex(")")]
out = {"t": time.time(), "load": open("/proc/loadavg").read().split()[:3], "psi": open("/proc/pressure/cpu").readline().strip(),
       "stat": open("/proc/stat").readline().split()[1:], "procs": [], "units": {}}
for d in os.listdir("/proc"):
    if not d.isdigit(): continue
    try:
        pp, c, st, comm = cpu(f"/proc/{d}/stat"); live = 0
        for t in os.listdir(f"/proc/{d}/task"):
            try: live += cpu(f"/proc/{d}/task/{t}/stat")[1]
            except OSError: pass
        cmd = open(f"/proc/{d}/cmdline", "rb").read().replace(b"\0", b" ").decode("utf8", "replace").strip()[:2000]
        out["procs"].append([int(d), pp, round(c, 2), round(live, 2), st, open(f"/proc/{d}/cgroup").read().strip().split("::")[-1], cmd or f"[{comm}]"])
    except (OSError, ValueError): pass
for p in glob.glob("/sys/fs/cgroup/**/cpu.stat", recursive=True):
    try: out["units"][os.path.dirname(p)[14:]] = int(open(p).readline().split()[1]) / 1e6
    except (OSError, ValueError, IndexError): pass
json.dump(out, open(sys.argv[1], "w"))
