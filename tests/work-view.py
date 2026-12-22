#!/usr/bin/env python3
"""The Work view's background work: gh and ForgeDock are asked only while a page shows the view, by one worker each; merged
PRs are fetched once, then only the new ones; worktrees and repos without a GitHub remote cost no git process each time;
a test server starts no transcript scan of its own.        python3 tests/work-view.py"""
import os, sys
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [p for p in sys.path if os.path.realpath(p or ".") != HERE]      # tests/typing.py is not the stdlib's
import importlib.machinery, importlib.util, json, subprocess, tempfile, threading, time

T = os.path.realpath(tempfile.mkdtemp(prefix="work-view-"))
os.environ.update(HOME=T, TOKENBATON_HOME=T + "/home", TOKENBATON_COPILOT_HOME=T + "/cop", TOKENBATON_BOARD_TEST="1",
                  TOKENBATON_TMUX_SOCKET="work-view-none", TOKENBATON_GH_CACHE=T + "/cache")
os.makedirs(T + "/home")
os.makedirs(T + "/Projects")
sys.dont_write_bytecode = True
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail != "" and not cond else ""))
    fails += not cond


def wait(f, s=10):
    end = time.time() + s
    while time.time() < end and not f():
        time.sleep(0.02)
    return f()


def iso(ago):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - ago))


calls, busy, most, DOWN = [], [0], [0], [False]
MERGED = [(1, iso(5 * 86400)), (2, iso(3600))]


def gh(args, ttl, timeout=40, cwd=None, prefix=()):
    busy[0] += 1
    most[0] = max(most[0], busy[0])
    calls.append((args, ttl))
    time.sleep(0.02)
    busy[0] -= 1
    if DOWN[0]:
        return 1, "", "HTTP 502"
    if args[0] == "forgedock":
        return 0, '{"v": 1}', ""
    if "merged" in args:
        return 0, json.dumps([{"number": n, "title": "t", "mergedAt": at, "author": {}} for n, at in MERGED]), ""
    return 0, "[]", ""


bw.ghcache.call = gh
bw.gh_data("o/a")
time.sleep(0.2)
check("no page shows the view: nothing is fetched", not calls, calls)
bw._work_seen[0] = time.time()
for s in "abcd":
    bw.gh_data("o/" + s)
check("a page shows it: every repo is fetched", wait(lambda: all(bw._gh["o/" + s]["data"] for s in "abcd")) and len(calls) == 16, len(calls))
check("... by one worker, one gh at a time", most[0] == 1 and sum(t.name == "work-gh" for t in threading.enumerate()) == 1, most[0])
n = len(calls)
time.sleep(0.3)
check("... and a finished fetch starts no other", len(calls) == n, len(calls) - n)

e = bw._gh["o/a"]
MERGED = [(2, iso(3600)), (3, iso(60))]
e["t"] = 0
bw.gh_data("o/a")
wait(lambda: not e["busy"])
ask = next(a for a, _ in reversed(calls) if "merged" in a)
check("merged PRs: from then on only since yesterday", ask[ask.index("--search") + 1] == "merged:>=" + iso(86400)[:10], ask)
check("... joined with those known", [m["n"] for m in e["data"]["merged"]] == [3, 2, 1], e["data"]["merged"])
e.update(t=0, force=True)
bw.gh_data("o/a")
wait(lambda: not e["busy"])
check("the refresh button takes nothing from the cache", calls[-1][1] == 5 and "force" not in e, calls[-1][1])
DOWN[0], e["t"] = True, 0
bw.gh_data("o/a")
wait(lambda: not e["busy"])
n, e["t"] = len(calls), time.time() - bw.GH_TTL - 5
bw.gh_data("o/a")
time.sleep(0.2)
check("a repo that can't be read is asked more rarely", len(calls) == n and e["errn"] == 1, (len(calls) - n, e["errn"]))
DOWN[0] = False

os.makedirs(T + "/Projects/fd")
open(T + "/Projects/fd/forge.yaml", "w").close()
bw._work_seen[0] = 0
bw.fd_stats("o/fd", T + "/Projects/fd")
time.sleep(0.2)
check("ForgeDock: no crawl while nobody looks", not any(a[0] == "forgedock" for a, _ in calls))
bw._work_seen[0] = time.time()
bw.fd_stats("o/fd", T + "/Projects/fd")
check("... one when a page does", wait(lambda: bw._fd["o/fd"]["data"] == {"v": 1}) and sum(a[0] == "forgedock" for a, _ in calls) == 1)


def G(*a, d=T + "/Projects/r"):
    return subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True, text=True).stdout.strip()


os.makedirs(T + "/Projects/r")
G("init", "-q", "-b", "main")
G("commit", "-q", "--allow-empty", "-m", "x")
G("worktree", "add", "-q", T + "/Projects/r-wt")
G("worktree", "add", "-q", T + "/Projects/deep/er/wt2")
for name in ("r-wt", "deep/er/wt2"):
    d = f"{T}/Projects/{name}"
    want = os.path.dirname(G("rev-parse", "--path-format=absolute", "--git-common-dir", d=d))
    check(f"main checkout of {name} as git says", bw.main_checkout(d) == want, bw.main_checkout(d))
slugs, real = [], bw.gh_slug
bw.gh_slug = lambda d: slugs.append(d) or real(d)
bw.panes_info, bw.sessions = lambda *a: {}, lambda *a: []
w = bw.work()
bw.work()
check("a repo without a GitHub remote is looked up once", slugs == [T + "/Projects/r"] and [r["name"] for r in w["repos"]] == ["r"], (slugs, w["repos"]))

started = []


class P:
    def poll(self):
        return None


bw.subprocess = type("S", (), {**{k: v for k, v in vars(subprocess).items() if not k.startswith("__")},
                               "Popen": staticmethod(lambda a, **k: started.append(a) or P())})
threading.Thread(target=bw.usage_loop, daemon=True).start()
time.sleep(0.3)
check("a test server starts no transcript scan by itself", not started, started)
bw.usage_api()
check("... only when the usage page is asked for", len(started) == 1 and "watch" in started[0], started)
subprocess.run(["rm", "-rf", T])
print("all passed" if not fails else f"{fails} FAILED")
sys.stdout.flush()
os._exit(bool(fails))
