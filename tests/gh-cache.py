#!/usr/bin/env python3
"""bin/tokenbaton-gh: one run per question for every baton process, back-off after failures, nothing asked during a rate limit.
A fake gh logs its runs; no network.        python3 tests/gh-cache.py"""
import importlib.machinery, importlib.util, os, stat, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [p for p in sys.path if os.path.realpath(p or ".") != HERE]      # tests/typing.py is not the stdlib's
T = tempfile.mkdtemp(prefix="gh-cache-")
os.makedirs(T + "/bin")
os.environ.update(TOKENBATON_GH_CACHE=T + "/cache", PATH=T + "/bin:" + os.environ["PATH"])
with open(T + "/bin/gh", "w") as f:
    f.write(f'#!/bin/sh\necho "$*" >> {T}/log\n[ -f {T}/sleep ] && sleep "$(cat {T}/sleep)"\n'
            f'[ -f {T}/err ] && {{ cat {T}/err >&2; exit 1; }}\necho "answer $*"\n')
os.chmod(T + "/bin/gh", 0o755)
MOD = os.path.join(HERE, "..", "bin", "tokenbaton-gh")
sys.dont_write_bytecode = True
L = importlib.machinery.SourceFileLoader("ghc", MOD)
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("ghc", L))
L.exec_module(m)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail != "" and not cond else ""))
    fails += not cond


def runs():
    return len(open(T + "/log").read().splitlines()) if os.path.exists(T + "/log") else 0


def put(n, s=None):
    if s is not None:
        with open(f"{T}/{n}", "w") as f:
            f.write(s)
    elif os.path.exists(f"{T}/{n}"):
        os.unlink(f"{T}/{n}")


check("an answer comes back as gh gave it", m.call(["gh", "pr", "list"], 60) == (0, "answer pr list\n", ""))
m.call(["gh", "pr", "list"], 60)
check("asked again within its ttl: no second gh", runs() == 1, runs())
m.call(["gh", "pr", "list", "-R", "o/r"], 60)
check("other arguments are another question", runs() == 2, runs())
time.sleep(0.3)
m.call(["gh", "pr", "list"], 0.2)
check("an answer older than this caller's ttl is fetched again", runs() == 3, runs())
modes = [stat.S_IMODE(os.stat(os.path.join(T, "cache", n)).st_mode) for n in os.listdir(T + "/cache") if n.endswith(".json")]
check("only the user can read the cache", stat.S_IMODE(os.stat(T + "/cache").st_mode) == 0o700 and set(modes) == {0o600}, modes)

n = runs()
put("sleep", "2")
code = (f"import importlib.machinery as a, importlib.util as b, sys\nsys.dont_write_bytecode = True\nL = a.SourceFileLoader('g', {MOD!r})\n"
        "m = b.module_from_spec(b.spec_from_loader('g', L)); L.exec_module(m)\nprint(m.call(['gh', 'run', 'list'], 60)[1])")
ps = [subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True) for _ in range(6)]
outs = [p.communicate()[0].strip() for p in ps]
check("six processes ask the same at once: all answered", outs == ["answer run list"] * 6, outs)
check("... by one gh", runs() - n == 1, runs() - n)
put("sleep")

put("err", "HTTP 502")
n = runs()
a, b = m.call(["gh", "issue", "list"], 1), m.call(["gh", "issue", "list"], 1)
check("a failure is reported, and kept: not asked again at once", a[0] == 1 and "502" in a[2] and b == a and runs() == n + 1, (a, b, runs() - n))
time.sleep(2.2)
m.call(["gh", "issue", "list"], 1)
time.sleep(2.2)
m.call(["gh", "issue", "list"], 1)
check("the wait doubles with each failure", runs() == n + 2, runs() - n)
put("err")
time.sleep(2)
check("... and a success ends it", m.call(["gh", "issue", "list"], 1)[0] == 0)

put("err", "HTTP 403: API rate limit exceeded")
m.call(["gh", "api", "a"], 1)
put("err")
n = runs()
r = m.call(["gh", "api", "b"], 1)
check("GitHub's rate limit stops every gh call", r[0] == 1 and "rate limit" in r[2] and runs() == n, r)
check("... but not answers already here", m.call(["gh", "pr", "list", "-R", "o/r"], 60)[0] == 0)
for x in os.listdir(T + "/cache"):
    if x.startswith("limit-"):
        m._write(f"{T}/cache/{x}", {"t": 0, "fails": 1, "until": 0})
check("... and ends", m.call(["gh", "api", "c"], 1)[0] == 0 and not any(x.startswith("limit-") for x in os.listdir(T + "/cache")))

put("sleep", "3")
try:
    m.call(["gh", "slow"], 5, timeout=0.5)
    late = False
except subprocess.TimeoutExpired:
    late = True
put("sleep")
check("a timeout is raised, then backs off like a failure", late and m.call(["gh", "slow"], 5)[0] == 124)
subprocess.run(["rm", "-rf", T])
print("all passed" if not fails else f"{fails} FAILED")
sys.exit(bool(fails))
