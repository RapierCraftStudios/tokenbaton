#!/usr/bin/env python3
"""baton's log (audit of 2026-12-22, item 10): the learner's sweep logs a change, not each second of a countdown (4,244 of
7,070 lines), and warnings and errors have a file of their own, at most 5 MB with the one before it.
   nice -n19 python3 tests/log-noise.py"""
import os, sys
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [p for p in sys.path if os.path.realpath(p or ".") != HERE]      # tests/typing.py is not the stdlib's
import contextlib, importlib.machinery, importlib.util, io, re, shutil, tempfile, threading, traceback

T = tempfile.mkdtemp(prefix="baton-log-noise-")
os.environ.update(TOKENBATON_HOME=os.path.join(T, "home"), TOKENBATON_TMUX_SOCKET="log-noise-none")
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
errlog = bw.errlog
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({str(detail)[:400]})" if not cond else ""), flush=True)
    fails += not cond


def ticks(*lines, every=5):
    """what the sweep's ticks print, one tick every 5 s"""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        for i, l in enumerate(lines):
            bw.learn_tick_log(1000.0 + i * every, l)
    return out.getvalue().splitlines()


# ── the sweep's line ──
held = "learner sweep: 1 considered, 1 held, 0 run; held c:1 send %29: a page's window ({} s left)"
got = ticks(*[held.format(n) for n in range(90, 0, -5)])
check("a countdown is one line, not one a tick", got == [held.format(90)], got)
got = ticks(*[held.format(5)] * 100)
check("a tick that says what the last one said is not logged again, however long it lasts", got == [], got)
other = [held.format(5).replace("c:1", "c:2"), "learner sweep: 1 considered, 0 held, 1 run; run c:2 send %29 (x, runs in 60 s)",
         "learner sweep: 0 considered, 0 held, 0 run"]
check("another card held, a run, nothing left: each is logged", ticks(*other) == other)
two = "learner sweep: 2 considered, 2 held, 0 run; held a: a page's window ({} s left); held b: a page's window ({} s left)"
check("two countdowns in one line", len(ticks(two.format(80, 70), two.format(75, 65), two.format(70, 60))) == 1)

# ── the errors' own file ──
F = os.path.join(T, "logs", "baton-errors.log")
real = io.StringIO()
tee = errlog.Tee(real, F)
print("tracker gh:", ValueError("no é"), file=tee, flush=True)
kept = open(F, encoding="utf-8").read()
check("a line goes to the journal as before", real.getvalue() == "tracker gh: no é\n", real.getvalue())
check("... and into the file with its time", re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d tracker gh: no é\n", kept), kept)
check("only the owner's account can read it", os.stat(F).st_mode & 0o777 == 0o600, oct(os.stat(F).st_mode))
try:
    1 / 0
except ZeroDivisionError:
    traceback.print_exc(file=tee)
check("a traceback is kept whole", all(x in open(F).read() for x in ("Traceback", "1 / 0", "ZeroDivisionError")))


def many(i):
    for n in range(200):
        print("thread", i, "line", n, file=tee)


th = [threading.Thread(target=many, args=(i,)) for i in range(8)]
[t.start() for t in th]
[t.join() for t in th]
rows = [l[20:] for l in open(F).read().splitlines() if " thread " in l]
check("threads that print at once don't mix their lines", sorted(rows) == sorted(f"thread {i} line {n}" for i in range(8) for n in range(200)), rows[:5])

check("the cap is 5 MB", errlog.CAP == 5_000_000 and tee.half * 2 == errlog.CAP)
sizes, line = [], "x" * 3000
for n in range(4000):                                    # 12 MB
    print(n, line, file=tee)
    if n % 50 == 0:
        sizes.append(sum(os.path.getsize(os.path.join(T, "logs", f)) for f in os.listdir(os.path.join(T, "logs"))))
check("12 MB of errors: the files never pass 5 MB together", max(sizes) <= 5_000_000, max(sizes))
check("... there are two of them", sorted(os.listdir(os.path.join(T, "logs"))) == ["baton-errors.log", "baton-errors.log.1"], os.listdir(os.path.join(T, "logs")))
nums = [int(l.split()[2]) for f in (F + ".1", F) for l in open(f)]
check("... with the newest lines, none missing in between", nums == list(range(nums[0], 4000)) and len(nums) > 800, (nums[:1], nums[-1:], len(nums)))
size = os.path.getsize(F)
print("after a restart", file=errlog.Tee(io.StringIO(), F))
check("a restart goes on in the same file, counting what it holds", size < os.path.getsize(F) < size + 100)
print("y" * 100000, file=tee)
check("one huge line is cut", os.path.getsize(F) < size + 5000)

out = io.StringIO()
print("still printed", file=errlog.Tee(out, "/proc/none/baton-errors.log"))
check("a file that can't be written never stops what is printed", out.getvalue() == "still printed\n")
errlog.start(F)
mine = sys.stderr
errlog.start(F)
check("stderr is taken once", sys.stderr is mine and isinstance(mine, errlog.Tee) and mine.fileno() == mine.out.fileno())
sys.stderr = mine.out
shutil.rmtree(T)
print("log noise: " + ("all passed" if not fails else f"{fails} failed"))
sys.exit(1 if fails else 0)
