#!/usr/bin/env python3
"""bin/tokenbaton-deploy: static-only changes reload without a restart, server changes restart at most once per window, a
refused deploy moves nothing, waiting deploys share one restart, every deploy is logged. A repo, a live checkout and a
stand-in systemctl of its own: never the real unit or tokenbaton-live.        python3 tests/deploy.py"""
import os, sys
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [p for p in sys.path if os.path.realpath(p or ".") != HERE]      # tests/typing.py is not the stdlib's
import importlib.machinery, importlib.util, json, re, shutil, subprocess, tempfile, threading, time

BIN = os.path.join(HERE, "..", "bin")
T = tempfile.mkdtemp(prefix="baton-deploy-")
ENV = {**os.environ, "TOKENBATON_LIVE": T + "/live", "TOKENBATON_HOME": T + "/home", "TOKENBATON_DEPLOY_UNIT": "fake-unit", "TOKENBATON_DEPLOY_UP_S": "2",
       "PATH": T + "/fake:" + os.environ["PATH"], "GIT_CONFIG_GLOBAL": "/dev/null", "TOKENBATON_DEPLOY_GAP": "600"}
ENV.pop("TOKENBATON_DEPLOY_URL", None)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def git(d, *a):
    return subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True, text=True, env=ENV).stdout.strip()


def push(**files):
    for f, text in files.items():
        f = {"page": "bin/tokenbaton-board-web.html", "server": "bin/tokenbaton-board-web", "voice": "bin/voice/voice.js"}[f]
        os.makedirs(os.path.dirname(f"{T}/work/{f}"), exist_ok=True)
        open(f"{T}/work/{f}", "w").write(text)
    git(T + "/work", "add", "-A")
    git(T + "/work", "commit", "-qm", "x")
    git(T + "/work", "push", "-q", "origin", "HEAD:main")
    return git(T + "/work", "rev-parse", "HEAD")


def unit(**kw):
    """the stand-in unit's state: active, start (epoch), pid, n (restarts asked), broken"""
    f = T + "/unit.json"
    d = json.load(open(f)) if os.path.exists(f) else {}
    if kw:
        json.dump({**d, **kw}, open(f, "w"))
    return {**d, **kw}


def go(*a, gap=None):
    r = subprocess.run([sys.executable, BIN + "/tokenbaton-deploy", *a], capture_output=True, text=True, cwd=T, timeout=60,
                       env={**ENV, **({"TOKENBATON_DEPLOY_GAP": str(gap)} if gap is not None else {})})
    return r.returncode, r.stdout + r.stderr


live = lambda: git(T + "/live", "rev-parse", "HEAD")
log = lambda: [json.loads(l) for l in open(T + "/home/deploys.jsonl")]
try:
    os.makedirs(T + "/fake")
    with open(T + "/fake/systemctl", "w") as f:
        f.write(f"""#!{sys.executable}
import json, sys, time
f = {T + "/unit.json"!r}; d = json.load(open(f))
assert "fake-unit" in sys.argv, sys.argv
if "restart" in sys.argv:
    d["n"] += 1; d["pid"] += 1; d["start"] = int(time.time()); d["active"] = not d.get("broken"); json.dump(d, open(f, "w"))
else:
    print("ActiveState=" + ("active" if d["active"] else "failed")); print("ActiveEnterTimestamp=@%d" % d["start"]); print("MainPID=%d" % d["pid"])
""")
    os.chmod(T + "/fake/systemctl", 0o755)
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", T + "/origin"], check=True, env=ENV)
    subprocess.run(["git", "clone", "-q", T + "/origin", T + "/work"], check=True, env=ENV, capture_output=True)
    a = push(page="1", server="1")
    subprocess.run(["git", "clone", "-q", T + "/origin", T + "/live"], check=True, env=ENV)
    git(T + "/live", "checkout", "-q", "--detach", a)
    time.sleep(1.1)
    unit(active=True, start=int(time.time()), pid=100, n=0)          # the server started just now, on a
    time.sleep(1.1)

    rc, out = go()
    check("nothing new: nothing to do", rc == 0 and "already live" in out and unit()["n"] == 0, out)
    b = push(page="2", voice="2")
    rc, out = go("--dry-run")
    check("a dry run says so and moves nothing", rc == 0 and "no restart" in out and live() == a, out)
    rc, out = go()
    check("static files only: live moves, no restart, even right after one", rc == 0 and live() == b and unit()["n"] == 0, out)
    check("... logged as a reload", log()[-1]["did"] == "reload" and log()[-1]["to"] == b and log()[-1]["running"] == a, log())
    c = push(server="2")
    rc, out = go()
    check("a server change within 10 minutes of a start is refused (exit 3), and nothing moves", rc == 3 and live() == b and unit()["n"] == 0, (rc, out))
    check("... logged, with the time left", log()[-1]["did"] == "refused" and 500 < log()[-1]["left"] <= 600, log()[-1])
    d = push(page="3")
    rc, out = go()
    check("a page change on top of it waits too: a new page never runs on an old server", rc == 3 and live() == b, (rc, out))
    rc, out = go("--force")
    check("--force restarts now, with everything on main", rc == 0 and live() == d and unit()["n"] == 1, (rc, out))
    check("... logged as forced", log()[-1]["did"] == "restart" and log()[-1]["force"], log()[-1])
    e = push(server="3")
    unit(start=int(time.time()) - 601)
    # the unit's start is now before the checkout of d: what runs is b, so the plan still sees every server change since
    rc, out = go()
    check("10 minutes after the last start a server change restarts", rc == 0 and live() == e and unit()["n"] == 2, (rc, out))

    f_ = push(server="4")
    time.sleep(1.1)
    git(T + "/live", "fetch", "-q")
    git(T + "/live", "checkout", "-q", "--detach", f_)            # moved by hand, never restarted
    rc, out = go(gap=0)
    check("a checkout moved by hand without a restart is caught up", rc == 0 and unit()["n"] == 3 and "already" not in out, (rc, out))

    g = push(server="5")
    time.sleep(1.1)
    n0, res = unit()["n"], []
    unit(start=int(time.time()))
    th = [threading.Thread(target=lambda: res.append(go("--wait", gap=6))) for _ in range(3)]
    [t.start() for t in th]
    time.sleep(1.5)
    h = push(server="6")                                           # lands while they wait
    [t.join() for t in th]
    check("three waiting deploys share one restart", [r[0] for r in res] == [0, 0, 0] and unit()["n"] == n0 + 1, (res, unit()))
    check("... and it takes what landed meanwhile", live() == h, (live(), g, h))

    push(server="7")
    unit(broken=True)
    rc, out = go("--force")
    check("a server that doesn't come back is a failure, with the way back", rc == 1 and "--to " + h[:7] in out and log()[-1]["did"] == "failed", (rc, out))
    unit(broken=False)
    rc, out = go("--to", h)
    check("a unit that is down is started at once, on the commit asked for", rc == 0 and live() == h and unit()["active"], (rc, out))
    open(T + "/live/bin/tokenbaton-board-web", "a").write("edit")
    rc, out = go("--force")
    check("local edits in the live checkout are left alone", rc == 1 and "local changes" in out and live() == h, (rc, out))
    git(T + "/live", "checkout", "-q", "--", ".")
    git(T + "/live", "commit", "-q", "--allow-empty", "-m", "only here")
    rc, out = go("--force")
    check("a live commit that isn't on main is never dropped silently", rc == 1 and "isn't in origin/main" in out, (rc, out))
    check("the log reads", go("log")[1].count("\n") == len(log()))

    # the static list against what the server really holds in memory
    L = importlib.machinery.SourceFileLoader("dep", BIN + "/tokenbaton-deploy")
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dep", L))
    sys.dont_write_bytecode = True
    L.exec_module(m)
    seen, todo = set(), ["tokenbaton-board-web"]
    while todo:
        n = todo.pop()
        if n not in seen:
            seen.add(n)
            todo += re.findall(r'SourceFileLoader\([^\n]*"(tokenbaton-[a-z-]+)"\)', open(f"{BIN}/{n}").read())
    check("every module the server loads restarts it", len(seen) >= 8 and not [n for n in seen if m.STATIC.match("bin/" + n)], sorted(seen))
    check("so do the usage scanner it keeps running, and a file nobody listed", not m.STATIC.match("bin/tokenbaton-usage") and not m.STATIC.match("bin/tokenbaton-new"))
    check("the page and its scripts don't", all(m.STATIC.match(f) for f in ("bin/tokenbaton-board-web.html", "bin/page/usage.js", "bin/voice/voice.js", "bin/sketch/view.js", "README.md")))
finally:
    shutil.rmtree(T, ignore_errors=True)
print("\ndeploy: " + ("all passed" if not fails else f"{fails} failed"))
sys.exit(1 if fails else 0)
