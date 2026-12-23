#!/usr/bin/env python3
"""A test server never starts the real gh (or forgedock, which crawls GitHub), whatever a page asks for; the live baton's
commands are the ones they were. A real server on a free port, its own home and tmux socket, with a gh and a forgedock first
on PATH that log every start; no network.        python3 tests/test-server-gh.py        BIN=<another checkout's bin>"""
import os, sys
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [p for p in sys.path if os.path.realpath(p or ".") != HERE]      # tests/typing.py is not the stdlib's
import importlib.machinery, importlib.util, json, shutil, socket, subprocess, tempfile, time, urllib.error, urllib.parse, urllib.request

BIN = os.environ.get("BIN") or os.path.join(HERE, "..", "bin")
T = os.path.realpath(tempfile.mkdtemp(prefix="test-server-gh-"))
LOG, FIX = T + "/calls.log", T + "/gh.json"
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({str(detail)[:600]})" if detail != "" and not cond else ""))
    fails += not cond


def calls():
    return open(LOG).read().splitlines() if os.path.exists(LOG) else []


for d in ("/bin", "/fake", "/h/Projects/app"):
    os.makedirs(T + d)
for p in ("/bin/gh", "/bin/forgedock", "/fake/gh"):
    with open(T + p, "w") as f:
        f.write(f'#!/bin/sh\necho "{p} $*" >> {LOG}\necho "[]"\n')
    os.chmod(T + p, 0o755)
with open(FIX, "w") as f:
    json.dump({"pr list -R acme/app": [], "pr list -R acme/app --state merged": [
        {"number": 7, "title": "from the fixture", "mergedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "author": {}}]}, f)
G = ["git", "-C", T + "/h/Projects/app", "-c", "user.name=t", "-c", "user.email=t@t"]
for a in (["init", "-q", "-b", "main"], ["remote", "add", "origin", "https://github.com/acme/app.git"], ["commit", "-q", "--allow-empty", "-m", "x"]):
    subprocess.run(G + a, check=True)
open(T + "/h/Projects/app/forge.yaml", "w").close()
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("TOKENBATON_", "GH_", "GITHUB_", "TMUX"))}
ENV.update(HOME=T + "/h", PATH=T + "/bin:" + os.environ["PATH"], TOKENBATON_BOARD_TEST="1", TOKENBATON_BOARD_AUTOLABEL="0", BATON_STT_AUTOFETCH="0")
IMG = ("https://github.com/acme/app/blob/main/a.png", "https://github.com/user-attachments/assets/1")


def server(name, **env):
    """the Work view until its fetches are in, its refresh button, and GitHub tiles → (Work view's repo, tile answers, gh starts)"""
    if os.path.exists(LOG):
        os.unlink(LOG)
    home = f"{T}/{name}"
    os.makedirs(home + "/panes")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    sock = f"tsgh-{os.getpid()}-{name}"
    subprocess.run(["tmux", "-L", sock, "-f", "/dev/null", "new-session", "-d", "-s", "test"], check=True, env={**ENV, "TOKENBATON_HOME": home})
    out = open(home + "/server.log", "wb")
    p = subprocess.Popen([sys.executable, BIN + "/tokenbaton-board-web", "--bind", "127.0.0.1", "--port", str(port)], stdout=out, stderr=out,
                         env={**ENV, "TOKENBATON_HOME": home, "TOKENBATON_TMUX_SOCKET": sock, "TOKENBATON_GH_CACHE": home + "/cache", **env})

    def get(path):
        rq = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={"Cookie": "bt=" + open(home + "/board-web.token").read().strip()})
        try:
            return urllib.request.urlopen(rq, timeout=20).read().decode()
        except urllib.error.HTTPError as ex:
            return ex.read().decode()

    def work():
        end, r = time.time() + 40, {}
        while time.time() < end:
            r = next(iter(json.loads(get("/api/work"))["repos"]), {})
            if r.get("gh") and not r["ghBusy"] and not r["fdBusy"]:
                break
            time.sleep(0.5)
        return r
    try:
        for _ in range(120):
            try:
                get("/api/ws")
                break
            except OSError:
                if p.poll() is not None:
                    sys.exit("the server ended:\n" + open(home + "/server.log").read()[-2000:])
                time.sleep(0.25)
        work()
        get("/api/work/refresh")
        time.sleep(1)
        r = work()
        tiles = [get("/api/gh?target=" + urllib.parse.quote(t)) for t in ("acme/app#pr/1", "acme/app#run/2", "acme/app#issue/3")]
        tiles += [get("/api/gh/img?u=" + urllib.parse.quote(u)) for u in IMG]
        time.sleep(1)
        return r, tiles, calls()
    finally:
        p.terminate()
        try:
            p.wait(15)
        except subprocess.TimeoutExpired:
            p.kill()
        subprocess.run(["tmux", "-L", sock, "kill-server"], capture_output=True)


r, tiles, c = server("fixture", TOKENBATON_GH_FIXTURE=FIX)
check("the Work view, its refresh and GitHub tiles on a test server: no gh and no forgedock started", not c, c)
check("... the repo is there, its GitHub data from the fixture", r.get("slug") == "acme/app" and [m["title"] for m in (r.get("gh") or {}).get("merged", [])] == ["from the fixture"], r)
check("... the tiles say why they are empty, images stay off the network", all("test server" in t for t in tiles[:3]) and tiles[3:] == ["no network in tests"] * 2, tiles)
r, tiles, c = server("fake", TOKENBATON_TEST_GH=T + "/fake/gh")
check("with TOKENBATON_TEST_GH the same page starts that program (so this test would see a call), never PATH's gh",
      any("pr list -R acme/app --state merged --limit 1000" in x for x in c) and any(" api -i " in x for x in c) and all(x.startswith("/fake/gh") for x in c), c)

# ── the live baton: the same commands as before, whatever the test variables say ──
for k in [k for k in os.environ if k.startswith("TOKENBATON_")]:
    del os.environ[k]
os.environ.update(TOKENBATON_GH_CACHE=T + "/live-cache", TOKENBATON_GH_FIXTURE=FIX, TOKENBATON_TEST_GH="/nowhere/gh")
sys.dont_write_bytecode = True
L = importlib.machinery.SourceFileLoader("ghc", os.path.join(BIN, "tokenbaton-gh"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("ghc", L))
L.exec_module(m)
ran = []
m.subprocess = type("S", (), {"run": staticmethod(lambda a, **k: ran.append(a) or subprocess.CompletedProcess(a, 0, "[]", "")),
                              "TimeoutExpired": subprocess.TimeoutExpired, "CompletedProcess": subprocess.CompletedProcess})
m.call(["gh", "pr", "list"], 60)
m.call(["forgedock", "stats"], 60, prefix=("nice", "-n19", "ionice", "-c3"))
m.run(["gh", "api", "-i", "x"], capture_output=True)
m.run(["gh", "auth", "token"], prefix=(), capture_output=True, text=True)
check("live: every command runs as it did", ran == [["nice", "-n10", "gh", "pr", "list"], ["nice", "-n19", "ionice", "-c3", "forgedock", "stats"],
                                                 ["nice", "-n10", "gh", "api", "-i", "x"], ["gh", "auth", "token"]], ran)
src = open(os.path.join(BIN, "tokenbaton-board-web")).read()
direct = [l.strip() for l in src.splitlines() if '"gh", "a' in l and "ghcache.run(" not in l and not l.strip().startswith("args = ")]
check("board-web starts gh only through tokenbaton-gh", not direct and "subprocess.run(args, capture_output=True, timeout=timeout,\n" not in src, direct)
shutil.rmtree(T)
print("all passed" if not fails else f"{fails} FAILED")
sys.exit(bool(fails))
