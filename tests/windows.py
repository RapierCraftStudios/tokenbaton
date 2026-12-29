"""The native Windows port, end to end, with a stand-in for Claude Code and a throwaway home folder: no network, no
real account, nothing in the real ~/.claude.   py -3 tests/windows.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WIN = os.path.join(REPO, "bin", "tokenbaton_win.py")
passed = failed = 0
LOCK = threading.Lock()

# Writes a session record and a transcript as Claude Code does, then follows the scenario in $FAKE for its account.
FAKE = r'''
import json, os, subprocess, sys, time
a = sys.argv[1:]
cfg = os.environ["CLAUDE_CONFIG_DIR"]; n = cfg.rsplit("-", 1)[1]
with open(os.environ["FAKE_LOG"], "a") as f: f.write(json.dumps({"n": n, "args": a}) + "\n")
if a[:2] == ["auth", "login"]:
    json.dump({"claudeAiOauth": {"accessToken": "x", "refreshToken": "r"}}, open(cfg + "/.credentials.json", "w"))
    json.dump({"oauthAccount": {"accountUuid": os.environ["FAKE_UUID"]}}, open(cfg + "/.claude.json", "w"))
    sys.exit(0)
sid = a[a.index("--session-id" if "--session-id" in a else "--resume") + 1] if len(a) > 1 else "x"
do = json.loads(os.environ["FAKE"]).get(n, {})
now = lambda: time.strftime("%Y-%m-%dT%H:%M:%S.999Z", time.gmtime())
os.makedirs(cfg + "/projects/p", exist_ok=True)
def rec(status):
    p = cfg + "/sessions/%d.json" % os.getpid()
    json.dump({"pid": os.getpid(), "sessionId": sid, "startedAt": start, "status": status}, open(p + ".t", "w"))
    os.replace(p + ".t", p)
start = int(time.time() * 1000)
if do:
    kid = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    open(os.environ["FAKE_LOG"] + ".kid", "w").write(str(kid.pid))
    rec("busy")
    e = {"type": "assistant", "timestamp": now()}
    if do.get("error"): e["error"] = do["error"]
    with open(cfg + "/projects/p/" + sid + ".jsonl", "a") as f:
        f.write('{"type":"session-owner","accountUuid":"u%s"}\n' % n)
        f.write(json.dumps(e, separators=(",", ":")) + "\n")
        if do.get("request"):                    # refused, and asked again: that turn runs
            f.write('{"type":"api-request","timestamp":"%s"}\n' % now())
    sub = cfg + "/projects/p/" + sid + "/subagents"
    def helper(i, *entries):                     # a helper agent's own transcript
        os.makedirs(sub, exist_ok=True)
        with open(sub + "/agent-%d.jsonl" % i, "a") as f:
            for kind, content in entries: f.write(json.dumps({"type": kind, "timestamp": now(), "message": {"content": content}}) + "\n")
    TOOL, DONE = ("assistant", [{"type": "tool_use", "name": "Bash"}]), ("assistant", [{"type": "text", "text": "done"}])
    for i, how in enumerate(do.get("agents", [])):
        helper(i, TOOL, *([DONE] if how == "done" else []))
        if isinstance(how, (int, float)):
            import threading
            threading.Timer(how, helper, (i, DONE)).start()
    time.sleep(do.get("busy", 0)); rec(do["status"]); time.sleep(do.get("stay", 25)); kid.kill()
'''


def check(name, ok, got=""):
    global passed, failed
    with LOCK:
        passed, failed = passed + bool(ok), failed + (not ok)
        print("%s - %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else " (got: %s)" % (got,)), flush=True)


class Box:
    def __init__(self, count=2):
        self.t = tempfile.mkdtemp(prefix="tb test ")        # a space, as in many Windows user names
        self.home, self.acc = os.path.join(self.t, "home"), os.path.join(self.t, "acc")
        os.makedirs(os.path.join(self.home, ".claude", "projects"))
        os.makedirs(self.acc)
        self.write(os.path.join(self.home, ".claude", "settings.json"), "{}")
        self.write(os.path.join(self.t, "claude.py"), FAKE)
        self.log = os.path.join(self.t, "log")
        self.env = dict(os.environ, USERPROFILE=self.home, TOKENBATON_HOME=self.acc, TOKENBATON_PROFILES=str(count),
                        TOKENBATON_CLAUDE=os.path.join(self.t, "claude.py"), FAKE_LOG=self.log, FAKE="{}",
                        TOKENBATON_USAGE_URL="http://127.0.0.1:9/", TOKENBATON_NO_NOTIFY="1",
                        TOKENBATON_WATCH_EVERY="1", TOKENBATON_CHECK_EVERY="1")
        for k in ("CLAUDE_CONFIG_DIR", "TOKENBATON_SWITCH_AT", "TOKENBATON_START"):
            self.env.pop(k, None)

    @staticmethod
    def write(path, text):
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def acct(self, n, p5, p7, left, endpoint=None):
        d, now = os.path.join(self.home, ".claude-%d" % n), int(time.time())
        os.makedirs(d, exist_ok=True)
        self.write(d + "/.credentials.json", '{"claudeAiOauth":{"accessToken":"x","refreshToken":"r"}}')
        self.write(d + "/.claude.json", '{"oauthAccount":{"accountUuid":"u%d"}}' % n)
        self.write(self.acc + "/live.%d" % n, "%d %d %d %d %d\n" % (p5, now + 3600, p7, now + left, now))
        self.write(self.acc + "/used.%d" % n, "%d %d\n" % (p7 if endpoint is None else endpoint, now))
        self.write(self.acc + "/used.%d.retry" % n, "%d\n0\n" % (now + 900))

    def run(self, *a, stdin="q\n", timeout=60, **env):
        return subprocess.run([sys.executable, "-X", "utf8", WIN, *a], env=dict(self.env, **env), input=stdin,
                              capture_output=True, text=True, encoding="utf-8", timeout=timeout, cwd=self.t)

    def calls(self):
        try:
            with open(self.log) as f:
                return [json.loads(x) for x in f]
        except OSError:
            return []

    def done(self):
        shutil.rmtree(self.t, ignore_errors=True)


def alive(pid):
    out = subprocess.run(["tasklist", "/FI", "PID eq %s" % pid, "/NH"], capture_output=True, text=True).stdout
    return str(pid) in out


H = 3600


def picks():
    b = Box(4)
    b.acct(1, 10, 45, 125 * H), b.acct(2, 0, 6, 132 * H), b.acct(3, 0, 3, 18 * H), b.acct(4, 0, 59, 107 * H)
    r = b.run("--pick"); check("picks the account whose unused weekly quota resets soonest", r.stdout == "3\n", r)
    r = b.run("--pick", "--not", "3"); check("--not skips an account", r.stdout == "2\n", r)
    r = b.run("--pick", "--json"); check("--pick --json", json.loads(r.stdout) == {"account": 3, "usage": 3}, r)
    b.acct(3, 99, 3, 18 * H)
    r = b.run("--pick"); check("skips an account at the threshold", r.stdout == "2\n", r)
    b.acct(3, 0, 3, 18 * H, 99)
    r = b.run("--pick"); check("the endpoint's figure rules it out too", r.stdout == "2\n", r)
    for i in range(1, 5):
        b.acct(i, 100, 10, 50 * H)
    r = b.run("--pick"); check("no account with room: exit 1", r.returncode == 1 and not r.stdout, r)
    r = b.run("exec", "-p", "hi")
    check("exec on full accounts says so as a usage limit", r.returncode == 1 and "usage limit on every account" in r.stderr, r)
    b.acct(2, 0, 6, 132 * H)
    r = b.run("exec", "-p", 'a "quoted"\nline & more')
    check("exec runs on the account with room, arguments intact",
          b.calls() == [{"n": "2", "args": ["-p", 'a "quoted"\nline & more']}], b.calls())
    r = b.run("status"); check("status lists the profiles", r.returncode == 0 and r.stdout.count(" yes") == 4, r)
    b.done()


def switch(name, do, last=None, expect=True, wait=60, within=(0, 20), agents_s=60, other=0, **live):
    """Account 1 does `do`; the conversation should (or shouldn't) reach account 2."""
    b = Box()
    b.acct(1, live.get("p5", 100), 10, 50 * H), b.acct(2, other, 10, 50 * H)
    t = time.time()
    r = b.run("1", timeout=wait, FAKE=json.dumps({"1": do}), TOKENBATON_LIMIT_AGENTS_S=str(agents_s))
    took, c = time.time() - t, b.calls()
    if not expect:
        check(name, len(c) == 1, (c, r.stderr))
        b.done()
        return
    ok = len(c) == 2 and c[1]["n"] == "2" and c[0]["args"][:1] == ["--settings"]
    check(name, ok and within[0] <= took < within[1], (c, took, r.stderr))
    if ok:
        sid = c[0]["args"][3]
        check(name + " / same conversation, right message", c[1]["args"][2:4] == ["--resume", sid]
              and (c[1]["args"][4:] == last if isinstance(last, list) else last in c[1]["args"][4]), c[1])
        with open(b.log + ".kid") as f:
            check(name + " / what Claude had started is ended", not alive(f.read()))
        with open(os.path.join(b.home, ".claude", "projects", "p", sid + ".jsonl")) as f:
            owner = [json.loads(x) for x in f if "session-owner" in x][-1]
        check(name + " / the new account owns the conversation", owner["accountUuid"] == "u2", owner)
        with open(b.acc + "/switches.jsonl") as f:
            row = json.loads(f.read())
        check(name + " / the switch is logged", (row["from"], row["to"], row["auto"]) == ("1", "2", True), row)
        left = [x for x in os.listdir(os.path.join(b.home, ".claude", "sessions")) if x.endswith(".json")]
        check(name + " / no stale session record", not left, left)
    if do.get("error") == "authentication_failed":
        check(name + " / the account counts as logged out", os.path.exists(b.acc + "/login-dead.1"))
    b.done()


SWITCHES = [
    lambda: switch("full and idle: switches", {"status": "idle"}, []),
    lambda: switch("refused at the limit dialog: switches and continues", {"status": "waiting", "error": "rate_limit"},
           ["continue"], p5=50),
    lambda: switch("background tasks: switches and says so", {"status": "shell"}, "Background tasks"),
    lambda: switch("login refused: switches and continues", {"status": "waiting", "error": "authentication_failed"},
           ["continue"], p5=5),
    # refused at the limit while helper agents run: Claude still says "busy" (2026-12-29, "example session")
    lambda: switch("limit, helper agents at work: they get their time, then it switches", {"status": "busy", "error": "rate_limit", "agents": ["works"] * 3},
           "helper agents", within=(7, 22), agents_s=7),
    lambda: switch("limit, helper agents finished: switches at once", {"status": "busy", "error": "rate_limit", "agents": ["done", "done"]},
           "helper agents", within=(0, 16)),
    lambda: switch("limit, the last helper agent finishes: switches then", {"status": "busy", "error": "rate_limit", "agents": ["done", 6]},
           "helper agents", within=(6, 22)),
    lambda: switch("limit, but a new turn runs: never ended", {"status": "busy", "error": "rate_limit", "request": 1, "stay": 9}, expect=False),
    lambda: switch("limit, no other account has room: stays", {"status": "busy", "error": "rate_limit", "stay": 9}, expect=False, other=100),
    lambda: switch("a running turn is never ended", {"status": "busy", "stay": 7}, expect=False),
    lambda: switch("a question or permission prompt is never closed", {"status": "waiting", "stay": 7}, expect=False),
    lambda: switch("room left: stays", {"status": "idle", "stay": 7}, expect=False, p5=50),
]


def window():
    b = Box()
    b.acct(1, 5, 10, 50 * H), b.acct(2, 0, 10, 50 * H)
    r = b.run("1", stdin="\nq\n", FAKE='{"1":{"status":"idle","stay":3}}')
    c = b.calls()
    check("/exit then Enter: next account, same conversation",
          len(c) == 2 and c[1]["n"] == "2" and c[1]["args"][2:] == ["--resume", c[0]["args"][3]], (c, r.stderr))
    d = os.path.join(b.home, ".claude-1")
    check("settings, projects and sessions are links", all(os.path.realpath(os.path.join(d, x)) == os.path.realpath(
        os.path.join(b.home, ".claude", x)) for x in ("settings.json", "projects", "sessions")))
    os.unlink(d + "/settings.json")
    b.write(d + "/settings.json", '{"new":1}')
    os.utime(d + "/settings.json", (time.time() + 5,) * 2)
    b.run("1", "--profile-test")
    with open(os.path.join(b.home, ".claude", "settings.json")) as f:
        check("a rewritten settings.json is folded back into the shared one", f.read() == '{"new":1}'
              and os.path.islink(d + "/settings.json"))
    r = b.run("login", "3", FAKE_UUID="u3")
    check("login makes a profile", r.returncode == 0 and "profile 3 logged in" in r.stdout, r)
    r = b.run("login", "4", FAKE_UUID="u1")
    check("a second login to the same account is rejected", r.returncode == 1 and "rejected" in r.stderr
          and not os.path.exists(os.path.join(b.home, ".claude-4", ".credentials.json")), r)
    r = b.run("install-shims", os.path.join(b.t, "s h"))
    r = subprocess.run([os.path.join(b.t, "s h", "tokenbaton.cmd"), "--pick"], env=b.env, capture_output=True, text=True)
    check("the installed command runs", r.stdout.strip() in "12" and r.returncode == 0, r)

    # the status line, through each shell Claude Code may use
    code = "import sys; sys.path.insert(0, %r); import tokenbaton_win as w; print(w.statusline_cmd())" % os.path.dirname(WIN)
    cmd = subprocess.run([sys.executable, "-B", "-c", code], env=b.env, capture_output=True, text=True).stdout.strip()
    reset = int(time.time()) + 500
    data = json.dumps({"x": "é→", "rate_limits": {"five_hour": {"used_percentage": 42, "resets_at": reset}}},
                      ensure_ascii=False)
    env = dict(b.env, CLAUDE_CONFIG_DIR=d)
    git = shutil.which("git")
    bash = next((x for x in (os.path.join(git or "", *up, "bin", "bash.exe") for up in ([".."] * 2, [".."] * 3))
                 if git and os.path.isfile(os.path.normpath(x))), None)
    bash = bash and os.path.normpath(bash)
    for name, sh in (("Git Bash", [bash, "-c"]), ("PowerShell", ["powershell", "-NoProfile", "-Command"])):
        if not sh[0] or not shutil.which(sh[0]):
            continue
        if os.path.exists(b.acc + "/live.1"):
            os.unlink(b.acc + "/live.1")
        r = subprocess.run(sh + [cmd], input=data, env=env, capture_output=True, text=True, encoding="utf-8")
        ok = os.path.exists(b.acc + "/live.1") and open(b.acc + "/live.1").read().startswith("42 %d " % reset)
        check("the status line saves usage, run by " + name, ok and "5h 42%" in r.stdout, (cmd, r))
    b.done()


def console():
    """In a console of its own (hidden), so the terminal is saved, restored and read for real."""
    b = Box()
    b.acct(1, 100, 10, 50 * H), b.acct(2, 0, 10, 50 * H)
    hide = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=0)
    p = subprocess.Popen([sys.executable, "-X", "utf8", WIN, "1"], cwd=b.t, startupinfo=hide,
                         env=dict(b.env, FAKE='{"1":{"status":"idle"}}'), creationflags=subprocess.CREATE_NEW_CONSOLE)
    end = time.time() + 30
    while time.time() < end and len(b.calls()) < 2 and p.poll() is None:
        time.sleep(0.3)
    time.sleep(2)
    check("switches in a real console and stays up at the prompt", len(b.calls()) == 2 and p.poll() is None,
          (b.calls(), p.poll()))
    subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
    b.done()


# every scenario has its own home folder, so they run side by side
with ThreadPoolExecutor(6) as pool:
    for f in [pool.submit(f) for f in SWITCHES + [picks, window, console]]:
        f.result()
print("%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
