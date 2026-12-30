"""baton on native Windows: the terminal emulator, the process reader, the pane host, the stand-ins for tmux and /proc, and
the board itself with a stand-in for Claude Code. A throwaway home and port: no network, no account, nothing in the real
~/.claude or ~/.tokenbaton.   py -3 tests/winboard.py [vt keys proc stop panes move board resume limit exit]   (needs Git for Windows and pywinpty)"""
import json, os, shutil, socket, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(REPO, "bin")
TMP = os.path.realpath(tempfile.mkdtemp(prefix="winboard-"))      # the long path: the temp folder may come as C:\Users\RUNNER~1\…
for k in [k for k in os.environ if k.startswith(("TOKENBATON_", "TMUX", "BATON_"))]:
    del os.environ[k]
os.environ["TOKENBATON_HOME"] = os.path.join(TMP, "tb home")          # a space, as in many Windows user names
os.makedirs(os.environ["TOKENBATON_HOME"])
sys.path.insert(0, BIN)
import board_win, panehost, vt, winproc
passed = failed = 0
LOCK = threading.Lock()


def ok(what, good, got=""):
    global passed, failed
    with LOCK:
        passed, failed = passed + bool(good), failed + (not good)
        if not good:
            print(f"FAIL {what}: {got!r}"[:900], flush=True)


def eq(what, got, want):
    ok(what, got == want, got)


def until(f, s=10):
    end = time.time() + s
    while time.time() < end:
        if v := f():
            return v
        time.sleep(0.05)
    return f()


def test_vt():
    def scr(data, w=10, h=3, **k):
        s = vt.Screen(w, h, **k)
        for i in range(0, len(data), 3):                              # sequences cut anywhere
            s.feed(data[i:i + 3])
        return s
    eq("text", scr("ab\r\ncd").capture(), "ab\ncd\n\n")
    eq("colours", scr("\x1b[1;31mx\x1b[0m\x1b[2my").capture(0, 0, True), "\x1b[1m\x1b[31mx\x1b[0m\x1b[2my\x1b[0m\n")
    eq("true colour, both forms", scr("\x1b[38;2;1;2;3ma\x1b[48:2::4:5:6mb").capture(0, 0, True),
       "\x1b[38;2;1;2;3ma\x1b[0m\x1b[38;2;1;2;3m\x1b[48;2;4;5;6mb\x1b[0m\n")
    eq("link", scr("\x1b]8;;http://x\x1b\\a\x1b]8;;\x07b").capture(0, 0, True), "\x1b]8;;http://x\x1b\\a\x1b]8;;\x1b\\b\n")
    s = scr("漢" * 6)
    eq("wide characters wrap whole", (s.capture(), s.x, s.y), ("漢" * 5 + "\n漢\n\n", 2, 1))
    eq("half a wide character is blanked", scr("漢\x1b[1;2Hx").capture(0, 0), " x\n")
    eq("combining mark", scr("e\u0301x").capture(0, 0), "e\u0301x\n")
    s = scr("1\r\n2\r\n3\r\n4\r\n5")
    eq("history", (s.capture("-"), len(s.history)), ("1\n2\n3\n4\n5\n", 2))
    eq("joined lines", scr("x" * 25, h=4).capture(join=True), "x" * 25 + "\n\n")
    s = scr("main\x1b[?1049h\x1b[Halt")
    eq("alternate screen", (s.alt, s.capture(0, 0)), (True, "alt\n"))
    s.feed("\x1b[?1049l")
    eq("and back", (s.alt, s.capture(0, 0), s.x), (False, "main\n", 4))
    eq("margins keep the footer", scr("a\r\nb\r\nF\x1b[1;2r\x1b[2;1H\nc").capture(), "b\nc\nF\n")
    eq("insert and delete", scr("abcd\x1b[1;2H\x1b[P\x1b[@").capture(0, 0), "a cd\n")
    eq("erase", scr("abcdef\x1b[1;3H\x1b[K").capture(0, 0), "ab\n")
    s = scr("1\r\n2\r\n3")
    s.resize(6, 2)
    eq("shrinking keeps the cursor's line", (s.capture("-"), s.y), ("1\n2\n3\n", 1))
    r = []
    vt.Screen(10, 3, reply=r.append).feed("ab\x1b[c\x1b[6n")
    eq("answers ConPTY's questions", r, ["\x1b[?62;22c", "\x1b[1;3R"])
    s = scr("\x1b[?1002h\x1b[?1006h\x1b[?2004h")
    eq("modes", (s.mouse, 2004 in s.modes), (True, True))


def test_keys():
    k = panehost.keycode
    eq("keys", [k(x) for x in ("Enter", "Escape", "Up", "BTab", "C-c", "M-x", "C-u", "BSpace", "PPage", "S-Up", "Space", "a")],
       ["\r", "\x1b", "\x1b[A", "\x1b[Z", "\x03", "\x1bx", "\x15", "\x7f", "\x1b[5~", "\x1b[1;2A", " ", "a"])
    eq("cursor mode", k("Up", True), "\x1bOA")
    eq("not a key", k("hello"), None)
    eq("flags", panehost.opts(["-pe", "-S", "-120", "-t%1", "--", "-x"], "St"), ({"p": "", "e": "", "S": "-120", "t": "%1"}, ["-x"]))


# run in a process of its own: the stand-ins change how that process sees files
STANDINS = r'''
import winhost, json, os, signal, subprocess, sys
p = sys.argv[1]; out = {}
out["comm"] = open(f"/proc/{p}/comm").read().strip()
out["args"] = open(f"/proc/{p}/cmdline", "rb").read().split(b"\0")[-3].decode()
out["ppid"] = open(f"/proc/{p}/stat").read().rsplit(")", 1)[1].split()[1]
os.kill(int(p), 0)                       # on Windows' own os.kill this is Ctrl+C
out["alive"] = os.path.exists(f"/proc/{p}")
try: os.kill(int(p), signal.SIGUSR1)
except OSError: out["usr1"] = "refused"
out["alive2"] = os.path.exists(f"/proc/{p}")
os.kill(int(p), signal.SIGTERM)
out["join"] = os.path.join("C:\\a", "b") + " " + os.path.relpath("C:/a/b/c", "C:/a")
out["bash"] = subprocess.run(["bash", "-c", "echo hi"], capture_output=True, text=True).stdout.strip()
out["none"] = subprocess.run(["tmux", "-L", "nobody", "list-panes"], capture_output=True, text=True).returncode
with open(sys.argv[2] + "-script", "w") as f:
    f.write("#!/usr/bin/env python3\nimport fcntl, sys\nprint(__name__, sys.argv[1:], fcntl.LOCK_EX)\n")
out["script"] = subprocess.run(["nice", "-n19", sys.argv[2] + "-script", "a b"], capture_output=True, text=True).stdout.strip()
seen = sys.argv[2] + "-args.py"
with open(seen, "w") as f:
    f.write("import json, os, sys, time\na = sys.argv[1:]\nf = a[a.index('--append-system-prompt-file') + 1]\n"
            "print(json.dumps([os.getpid(), len(open(f, encoding='utf-8').read()), a[-1]]), flush=True)\ntime.sleep(60)\n")
import winproc
q = subprocess.Popen([os.path.dirname(winhost.__file__) + "/tokenbaton-profile", "1", "-p", "--append-system-prompt", "é" * 60000, "end"],
                     stdout=subprocess.PIPE, text=True, env={**os.environ, "TOKENBATON_CLAUDE": seen, "USERPROFILE": sys.argv[2] + "-home"})
pid, out["long prompt"], out["last"] = json.loads(q.stdout.readline())
q.kill(); q.wait(10)
import time; time.sleep(0.3)
out["claude ended with its launcher"] = not winproc.alive(pid)
import fcntl
with open(sys.argv[2], "w") as a, open(sys.argv[2]) as b:
    fcntl.flock(a, fcntl.LOCK_EX)
    try: fcntl.flock(b, fcntl.LOCK_EX | fcntl.LOCK_NB); out["lock"] = "taken twice"
    except BlockingIOError: out["lock"] = "held"
print(json.dumps(out))
'''


def test_proc():
    d = os.path.join(TMP, "proc é")
    os.makedirs(d)
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "a b", "ü"], cwd=d, env={**os.environ, "MARK": "漢 x"})
    until(lambda: winproc.argv(p.pid))
    eq("argv", winproc.argv(p.pid)[-2:], ["a b", "ü"])
    eq("environ", winproc.environ(p.pid).get("MARK"), "漢 x")
    eq("cwd", os.path.normcase(winproc.cwd(p.pid)), os.path.normcase(d))
    eq("parent", winproc.parent(p.pid), os.getpid())
    ok("created", abs(winproc.created(p.pid) - time.time()) < 20)
    r = subprocess.run([sys.executable, "-X", "utf8", "-c", STANDINS, str(p.pid), os.path.join(TMP, "lock")], capture_output=True, text=True,
                       env={**os.environ, "PYTHONPATH": BIN}, encoding="utf-8")
    got = json.loads(r.stdout) if r.returncode == 0 else r.stderr[-700:]
    eq("/proc, signals, paths, programs, locks", got, {
        "comm": "python", "args": "a b", "ppid": str(os.getpid()), "alive": True, "usr1": "refused", "alive2": True, "join": "C:/a/b b/c",
        "bash": "hi", "none": 1, "script": "__main__ ['a b'] 2", "long prompt": 60000, "last": "end", "claude ended with its launcher": True, "lock": "held"})
    ok("TERM ended it", until(lambda: p.poll() is not None))
    ok("and it reads as gone", not winproc.alive(p.pid))


def test_stop():
    """tokenbaton board stop ends the board and its own usage watcher: not another board's, nor anything else it started"""
    d = os.path.join(TMP, "stop"); os.makedirs(d)
    wait, watch = "import time; time.sleep(60)", [os.path.join(d, "tokenbaton-usage"), "watch", "--state", os.path.join(d, "usage"), "--every", "60"]
    board = f"import subprocess, sys\nfor a in ({watch!r}, ['-c', {wait!r}, 'other']): subprocess.Popen([sys.executable, *a])\n{wait}"
    for f, t in (("tokenbaton-usage", wait), ("tokenbaton-board-web", board)):
        with open(os.path.join(d, f), "w", encoding="utf-8") as h:
            h.write(t)
    foreign = subprocess.Popen([sys.executable, *watch])
    b = subprocess.Popen([sys.executable, os.path.join(d, "tokenbaton-board-web")])
    kids = {}
    try:
        ok("the board and its two", until(lambda: kids.update({winproc.argv(k)[-1]: k for k in winproc.children(b.pid) if winproc.argv(k)}) or {"60", "other"} <= set(kids)), kids)
        board_win.write(board_win.PID, b.pid)
        eq("stop", board_win.stop(False), 0)
        ok("the board and its watcher end", until(lambda: not winproc.alive(b.pid) and not winproc.alive(kids["60"]), 5))
        ok("nothing else does", winproc.alive(kids["other"]) and foreign.poll() is None)
    finally:
        for p in (b.pid, foreign.pid, *kids.values()):
            winproc.terminate(p)


def test_panes():
    n, d = "t1", os.path.join(TMP, "my project")
    os.makedirs(d)
    t = lambda *a, inp="": panehost.call(a, inp, n)
    eq("no host yet", t("list-sessions")[0], 1)
    eq("ensure", panehost.ensure(n), "")
    try:
        eq("new window", t("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "0:", "-c", d, "-n", "one"), (0, "%1\n", ""))
        text = lambda: t("capture-pane", "-p", "-t", "%1")[1]
        t("send-keys", "-t", "%1", "-l", "--", "echo \"pane=$TMUX_PANE\" 'é ❯ 漢'\\;", ";", "send-keys", "-t", "%1", "Enter")
        ok("typed text runs", until(lambda: "\npane=%1 é ❯ 漢\n" in text()), text())
        got = t("display-message", "-p", "-t", "%1", "#{b:pane_current_path}|#{pane_current_command}|#{window_name}|#{pane_dead}")[1]
        eq("formats", got, "my project|bash|one|0\n")
        t("send-keys", "-t", "%1", "-l", "ping -n 30 127.0.0.1", ";", "send-keys", "-t", "%1", "Enter")
        front = lambda: t("display", "-p", "-t", "%1", "#{pane_current_command}")[1].strip()
        ok("the program in front", until(lambda: front().upper() == "PING"), front())
        t("send-keys", "-t", "%1", "C-c")
        ok("C-c ends it", until(lambda: front() == "bash"), front())
        until(lambda: text().rstrip().endswith("\n$"))              # its prompt: from then on it takes a paste as one
        t("load-buffer", "-b", "x", "-", inp="echo l1\necho l2")
        t("paste-buffer", "-p", "-d", "-b", "x", "-t", "%1")
        ok("a paste isn't submitted", until(lambda: "$ echo l1\necho l2" in text()), text())
        t("send-keys", "-t", "%1", "C-c")
        t("resize-window", "-t", "%1", "-x", "90", "-y", "20")
        eq("resize", t("display", "-p", "-t", "%1", "#{window_width}x#{window_height}")[1], "90x20\n")
        eq("a pane that is gone stops the rest", t("display", "-p", "-t", "%99", "x", ";", "list-sessions")[:2], (1, ""))
        other = subprocess.run([sys.executable, os.path.join(BIN, "panehost.py"), "-L", n, "list-panes", "-a"], capture_output=True, text=True,
                               env={**os.environ, "TOKENBATON_HOME": os.path.join(TMP, "other")})
        ok("another state folder has its own", other.returncode == 1 and "no server" in other.stderr, other.stderr)
        pid = int(t("display", "-p", "-t", "%1", "#{pane_pid}")[1])
        t("kill-window", "-t", "%1")
        eq("closed", (t("list-panes", "-a", "-F", "#{pane_id}")[1], until(lambda: not winproc.alive(pid))), ("", True))
    finally:
        t("kill-server")
    ok("ended", until(lambda: t("list-sessions")[0] == 1))


def test_move():
    """conversations of other terminals: found, listed, and resumed in a pane, an open one only once it has ended"""
    base, d = os.path.join(TMP, "move"), os.path.join(TMP, "side project")
    sids = ["%08d-0000-4000-8000-000000000000" % i for i in range(3)]
    os.makedirs(os.path.join(base, "sessions")); os.makedirs(os.path.join(base, "projects", "x")); os.makedirs(d)
    for s in sids[:2]:
        with open(os.path.join(base, "projects", "x", s + ".jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "cwd": d, "message": {"content": "<system-reminder>no</system-reminder>build the é game"}}) + "\n")
    echo = os.path.join(TMP, "echo-launch").replace("\\", "/")
    with open(echo, "w", newline="\n") as f:
        f.write('#!/usr/bin/env bash\necho "launched $* in $(basename "$PWD")"\n')
    env = {**os.environ, "BATON_TMUX": "winpanes/x,1,0"}
    sleep = [sys.executable, "-c", "import time; time.sleep(60)"]
    ps = [subprocess.Popen(sleep), subprocess.Popen(sleep, env=env)]
    for p, s in zip(ps, (sids[1], sids[2])):
        with open(os.path.join(base, "sessions", f"{p.pid}.json"), "w", encoding="utf-8") as f:
            json.dump({"pid": p.pid, "sessionId": s, "cwd": d, "kind": "interactive", "name": "open one", "startedAt": int(time.time() * 1000)}, f)
    os.environ.update(TOKENBATON_BOARD_TEST="1", TOKENBATON_TEST_LAUNCH=echo)
    board_win.BASE, was = base, board_win.BASE
    try:
        until(lambda: winproc.environ(ps[1].pid))
        cs = board_win.conversations()
        eq("the open one first; the one in baton left out", [(c["sid"], c["name"], bool(c["pid"])) for c in cs],
           [(sids[1], "open one", True), (sids[0], "build the é game", False)])
        eq("host", panehost.ensure(), "")
        shown = lambda i: panehost.call(["capture-pane", "-p", "-t", f"%{i}"])[1]
        eq("a closed one opens at once", board_win.move("é game"), 0)
        ok("resumed in its folder", until(lambda: f"launched --resume {sids[0]} in side project" in shown(1)), shown(1))
        th = threading.Thread(target=board_win.move, args=("open one",))
        th.start()
        time.sleep(1.5)
        ok("an open one waits", th.is_alive() and panehost.call(["list-panes", "-a", "-F", "#{pane_id}"])[1] == "%1\n")
        ps[0].terminate()
        th.join(20)
        ok("and moves once it ended", until(lambda: f"launched --resume {sids[1]} in side project" in shown(2)), shown(2))
    finally:
        board_win.BASE = was
        for p in ps:
            p.kill()
        panehost.call(["kill-server"])


FAKE = r'''
import sys, time
sys.stdout.reconfigure(encoding="utf-8")
def box(busy=False):
    print("\x1b[2J\x1b[H● hello from the stand-in" + ("\n\n✻ Working… (1s · esc to interrupt)" if busy else "") +
          "\n\n" + "─" * 40 + "\n❯ \n" + "─" * 40 + "\n  ? for shortcuts", flush=True)
box()
for line in sys.stdin:
    box(True); time.sleep(3); box()
'''


def stand_in():
    """a program whose process is called claude, as the real one's is: this Python under that name"""
    d, base = os.path.join(TMP, "claude"), sys.base_prefix
    if os.path.exists(os.path.join(d, "start")):
        return os.path.join(d, "start").replace("\\", "/")
    os.makedirs(d)
    for x in os.listdir(base):
        if x.lower().endswith(".dll"):
            shutil.copy(os.path.join(base, x), d)
    shutil.copy(os.path.join(base, "python.exe"), os.path.join(d, "claude.exe"))
    with open(os.path.join(d, "fake.py"), "w", encoding="utf-8") as f:
        f.write(FAKE)
    with open(os.path.join(d, "start"), "w", newline="\n") as f:
        f.write(f"#!/usr/bin/env bash\nd=\"$(cygpath -m \"$(dirname \"$0\")\")\"\nPYTHONHOME='{base}' exec \"$d/claude.exe\" \"$d/fake.py\"\n")
    return os.path.join(d, "start").replace("\\", "/")


class Board:
    """a board of its own: a throwaway home, port and pane host"""
    def __init__(self, name, **env):
        s = socket.socket(); s.bind(("127.0.0.1", 0)); self.port = s.getsockname()[1]; s.close()
        self.home, self.sock, self.log = os.path.join(TMP, name), name, os.path.join(TMP, name + ".log")
        os.makedirs(self.home, exist_ok=True)
        self.env = {**os.environ, "TOKENBATON_HOME": self.home, "TOKENBATON_BOARD_TEST": "1", "TOKENBATON_TMUX_SOCKET": name,
                    "TOKENBATON_BOARD_AUTOLABEL": "0", "TOKENBATON_TRACK_GH": "0", "TOKENBATON_ASKS_LOOP": "0", "BATON_STT_AUTOFETCH": "0", **env}

    def start(self):
        with open(self.log, "a", encoding="utf-8") as f:
            self.p = subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(BIN, "tokenbaton-board-web"), "--port", str(self.port)],
                                      env=self.env, stdout=f, stderr=f)
        return until(self.up, 40)

    def said(self):
        with open(self.log, encoding="utf-8") as f:
            return f.read()

    def token(self):
        with open(os.path.join(self.home, "board-web.token")) as f:
            return f.read().strip()

    def api(self, path, body=None):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", None if body is None else json.dumps(body).encode(),
                                   {"Cookie": "bt=" + self.token(), "X-Board": "1", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=30) as x:
                b = x.read().decode()
                return json.loads(b) if not path.endswith("/batch") else [json.loads(l) for l in b.splitlines() if l.strip()]
        except urllib.error.HTTPError as e:
            return json.load(e)

    def up(self):
        try:
            return self.api("/api/accounts")
        except OSError:
            return None

    def screen(self, pid):
        return subprocess.run([sys.executable, "-X", "utf8", os.path.join(BIN, "panehost.py"), "-L", self.sock, "capture-pane", "-p", "-t", pid], env=self.env,
                              capture_output=True, text=True, encoding="utf-8").stdout.rstrip()

    def end(self):
        self.p.terminate()
        subprocess.run([sys.executable, os.path.join(BIN, "panehost.py"), "-L", self.sock, "kill-server"], env=self.env, capture_output=True)


# Claude Code as the real launcher starts it: a session record (with no "tmux", as on Windows), its arguments kept, and a screen
CLAUDE = r'''
import json, os, subprocess, sys, time
here, a = os.path.dirname(os.path.abspath(__file__)), sys.argv[1:]
if os.path.basename(sys.executable) != "claude.exe":
    sys.exit(subprocess.call([here + "/claude.exe", os.path.abspath(__file__), *a], env={**os.environ, "PYTHONHOME": sys.base_prefix}))
sys.stdout.reconfigure(encoding="utf-8")
cfg, i = os.environ["CLAUDE_CONFIG_DIR"], a.index("--resume" if "--resume" in a else "--session-id")
with open(os.environ["USERPROFILE"] + "/calls", "a", encoding="utf-8") as f:
    f.write(json.dumps({"n": cfg[-1], "args": a[i:], "cwd": os.getcwd(), "pane": os.environ.get("TMUX_PANE")}) + "\n")
with open(cfg + f"/sessions/{os.getpid()}.json", "w") as f:
    json.dump({"pid": os.getpid(), "sessionId": a[i + 1], "startedAt": int(time.time() * 1000), "kind": "interactive", "status": "idle"}, f)
print("\x1b[2J\x1b[H● hello from the stand-in\n\n" + "─" * 40 + "\n❯ \n" + "─" * 40 + "\n  ? for shortcuts", flush=True)
time.sleep(300)
'''


def test_resume():
    """a saved conversation reopened by its ID: the board, the pane and the real launcher, with stand-in accounts and Claude"""
    home, d = os.path.join(TMP, "resume home"), os.path.join(TMP, "resume home", "Projects", "app one")
    sid = lambda n: f"{n:08d}-aaaa-4000-8000-00000000000a"
    pj = os.path.join(home, ".claude", "projects", "".join(c if c.isalnum() else "-" for c in d))
    exe = os.path.dirname(stand_in())
    fake, sh, now = os.path.join(exe, "claude.py"), os.path.join(exe, "launch"), int(time.time())
    for x in (d, pj):
        os.makedirs(x)
    with open(fake, "w", encoding="utf-8") as f:
        f.write(CLAUDE)
    with open(sh, "w", newline="\n") as f:                        # a pane doesn't inherit the board's settings: given here
        f.write(f"#!/usr/bin/env bash\nexport TOKENBATON_CLAUDE='{fake}' TOKENBATON_PROFILES=2 TOKENBATON_USAGE_URL=http://127.0.0.1:9/\n"
                f"exec '{BIN.replace(chr(92), '/')}/win/tokenbaton' \"$@\"\n")
    for n, text in ((1, "paint the boat"), (2, "sweep the deck")):
        with open(os.path.join(pj, sid(n) + ".jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "session-owner", "accountUuid": "u1", "sessionId": sid(n)}, separators=(",", ":")) + "\n"
                    + json.dumps({"type": "user", "cwd": d, "message": {"content": text}}) + "\n")
    b = Board("t3", USERPROFILE=home, HOME=home, TOKENBATON_TEST_LAUNCH=sh.replace("\\", "/"), TOKENBATON_PROFILES="2",
              TOKENBATON_USAGE_URL="http://127.0.0.1:9/")
    for n, used in ((1, 100), (2, 10)):                           # the account it is from is at its limit
        c = os.path.join(home, f".claude-{n}")
        os.makedirs(c)
        for f, x in (("/.credentials.json", {"claudeAiOauth": {"accessToken": "x", "refreshToken": "r"}}),
                     ("/.claude.json", {"oauthAccount": {"accountUuid": f"u{n}"}})):
            with open(c + f, "w") as h:
                json.dump(x, h)
        for f, x in (("live", f"{used} {now + 3600} 10 {now + 180000} {now}"), ("used", f"{used} {now}")):
            with open(os.path.join(b.home, f"{f}.{n}"), "w") as h:
                h.write(x)
        with open(os.path.join(b.home, f"used.{n}.retry"), "w") as h:
            h.write(f"{now + 900}\n0\n")

    def calls():
        try:
            with open(os.path.join(home, "calls"), encoding="utf-8") as f:
                return [json.loads(x) for x in f]
        except OSError:
            return []
    panes = lambda: len(b.api("/api/sessions")["sessions"])
    try:
        ok("the board starts", b.start(), b.said()[-700:] if os.path.exists(b.log) else "")
        eq("looked up first", {k: v for k, v in b.api("/api/conversation?id=" + sid(1)).items() if k != "at"},
           {"id": sid(1), "dir": "~/Projects/app one", "first": "paint the boat"})
        ok("unknown: said, nothing starts", "no saved Claude Code conversation" in b.api("/api/new", {"resume": sid(9)}).get("error", ""))
        ok("malformed: said, nothing starts", "is not a conversation ID" in b.api("/api/new", {"resume": sid(1) + "'; touch x"}).get("error", ""))
        r = b.api("/api/new", {"resume": sid(1), "prompt": "say \"hi\" & it's $HOME"})
        ok("reopened", r.get("ok") and sid(1) in r["done"], r)
        ok("Claude has it", until(calls, 20), b.said()[-700:])
        c = (calls() or [{}])[0]
        eq("the ID as an argument of its own, the prompt whole", c.get("args"), ["--resume", sid(1), "say \"hi\" & it's $HOME"])
        eq("on the account with room, in its folder, in that window", (c.get("n"), os.path.normcase(c.get("cwd", "")), c.get("pane")), ("2", os.path.normcase(d), r.get("id")))
        with open(os.path.join(pj, sid(1) + ".jsonl"), encoding="utf-8") as f:
            eq("handed over to that account", [json.loads(l)["accountUuid"] for l in f if "session-owner" in l][-1], "u2")
        ok("listed", until(lambda: panes() == 1, 15), b.api("/api/sessions")["sessions"])
        again = b.api("/api/new", {"resume": sid(1)})
        ok("open already: refused, naming its window", "already open in" in again.get("error", "") and again.get("show") == r["id"], again)
        card = {"i": 0, "do": "new", "dir": "~/Projects/app one", "resume": sid(1), "prompt": "", "cop": {"why": "", "user": ""}}
        out = b.api("/api/copilot/batch", {"cards": [card]})
        ok("an approved card for it too", out and "already open in" in out[0].get("error", "") and out[0].get("show") == r["id"], out)
        chrome = next((p for p in (os.path.join(os.environ.get(v, ""), *x) for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")
                                   for x in (("Google", "Chrome", "Application", "chrome.exe"), ("Microsoft", "Edge", "Application", "msedge.exe")))
                       if os.path.isfile(p)), None)
        if chrome and shutil.which("node"):
            g = subprocess.run(["node", os.path.join(REPO, "tests", "resume", "page.mjs"), f"http://127.0.0.1:{b.port}"], capture_output=True,
                               text=True, encoding="utf-8", timeout=100, env={**os.environ, "HOME": TMP, "CHROME": chrome, "BATON_TEST_TOKEN": b.token(),
                                                                              "FOUND": sid(2), "OPEN": sid(1), "PANE": r["id"]})
            ok("the page", g.returncode == 0 and g.stdout.count("PASS") > 8, [l for l in g.stdout.splitlines() if "PASS" not in l] + [g.stderr[-600:]])
        else:
            print("not run: the page (no Chrome or Edge, or no node)")
        out = b.api("/api/copilot/batch", {"cards": [{**card, "resume": sid(2)}]})
        ok("a card reopens one with no prompt", out and "reopened conversation " + sid(2) in out[0].get("done", ""), out)
        ok("…with nothing sent", until(lambda: len(calls()) == 2, 20) and calls()[1]["args"] == ["--resume", sid(2)], calls())
        ok("no errors in its log", "Traceback" not in b.said(), b.said()[-900:])
        ok("no window but the two", len(calls()) == 2 and until(lambda: panes() == 2, 10))
    finally:
        b.end()


# Claude Code at its limit: claude.exe is the launcher's own child, as the real one is, and this is what it does. Started on
# account 1: refused, with two helper agents, one of them at work; it says "busy" and draws no status line. Resumed: idle, and
# what is typed is kept
LIMITED = r'''
import json, os, sys, time
sys.stdout.reconfigure(encoding="utf-8")
a, cfg, pid, home = sys.argv[1:], os.environ["CLAUDE_CONFIG_DIR"], os.getppid(), os.environ["USERPROFILE"]
i = a.index("--resume" if "--resume" in a else "--session-id"); sid, n = a[i + 1], cfg[-1]
now = lambda: time.strftime("%Y-%m-%dT%H:%M:%S.", time.gmtime()) + "%03dZ" % (time.time() % 1 * 1000)
def log(**k):
    with open(home + "/calls", "a", encoding="utf-8") as f: f.write(json.dumps({"n": n, "sid": sid, "t": time.time(), **k}) + "\n")
def put(path, *rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f: f.writelines(json.dumps({"timestamp": now(), **r}, separators=(",", ":")) + "\n" for r in rows)
log(args=a[i:])
with open(cfg + f"/sessions/{pid}.json", "w") as f:
    json.dump({"pid": pid, "sessionId": sid, "startedAt": int(time.time() * 1000), "kind": "interactive", "status": "busy" if a[i] != "--resume" else "idle"}, f)
t = cfg + "/projects/p/" + sid
if a[i] != "--resume":
    time.sleep(1)
    tool = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash"}]}}
    put(t + "/subagents/agent-1.jsonl", tool); put(t + "/subagents/agent-2.jsonl", tool, {"type": "assistant", "message": {"content": [{"type": "text", "text": "done"}]}})
    put(t + ".jsonl", {"type": "user", "cwd": os.getcwd(), "message": {"content": "go"}}, {"type": "api-request"},
        {"type": "assistant", "error": "rate_limit", "quotaLimits": {"rateLimitType": "five_hour", "resetsAt": int(time.time()) + 7200},
         "message": {"content": [{"type": "text", "text": "You've hit your 5-hour limit"}]}},
        {"type": "system", "subtype": "informational", "content": "Usage limit reached · set to continue automatically at 12:30pm"})
import msvcrt
box = ""
while True:                                       # an input box: keys show in it, C-u empties it, Enter sends
    print("\x1b[2J\x1b[H● hello from the stand-in\n\n" + "─" * 150 + "\n❯ " + "\n  ".join(box[i:i + 146] for i in range(0, len(box) or 1, 146))
          + "\n" + "─" * 150 + "\n  ? for shortcuts", end="", flush=True)
    keys = msvcrt.getwch()
    while msvcrt.kbhit() and len(keys) < 40: keys += msvcrt.getwch()       # drawn as it comes in, as Claude does
    for k in keys:
        if k == "\r":
            if box: log(typed=box)
            box = ""
        elif k == "\x15": box = ""
        elif k.isprintable(): box += k
'''
SHIM = r'''class P { static int Main() { var c = System.Environment.CommandLine; int i = c[0] == '"' ? c.IndexOf('"', 1) + 1 : c.IndexOf(' ');
  var p = System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(@"PY", "-X utf8 \"FAKE\"" + (i < 0 ? "" : c.Substring(i))) { UseShellExecute = false });
  p.WaitForExit(); return p.ExitCode; } }'''


def test_limit():
    """two sessions refused at account 1's limit while a helper agent works, one in a window on the current launcher and one in a
    window started before it knew of this: with no room the list says why; once account 2 has room both move, and the list
    says so soon. No status line is drawn here, so the account can only come from the process"""
    csc = r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
    if not os.path.isfile(csc):
        return print("not run: limit (no C# compiler for the stand-in)")
    home, d = os.path.join(TMP, "limit home"), os.path.join(TMP, "limit home", "Projects", "app")
    os.makedirs(d); os.makedirs(os.path.join(home, ".claude", "projects"))
    x = os.path.join(TMP, "limited"); os.makedirs(x)
    for f, t in (("fake.py", LIMITED), ("s.cs", SHIM.replace("PY", sys.executable).replace("FAKE", os.path.join(x, "fake.py").replace("\\", "\\\\")))):
        with open(os.path.join(x, f), "w", encoding="utf-8") as h:
            h.write(t)
    c = subprocess.run([csc, "/nologo", "/out:" + os.path.join(x, "claude.exe"), os.path.join(x, "s.cs")], capture_output=True, text=True)
    old = os.path.join(TMP, "old", "bin")                          # the launcher as it was: no rule for "busy", no auto file
    shutil.copytree(BIN, old, ignore=shutil.ignore_patterns("sketch", "voice", "__pycache__", "tokenbaton-board*", "page"))
    with open(os.path.join(old, "tokenbaton_win.py"), encoding="utf-8") as f:
        t = f.read()
    was = t
    t = t.replace('"waiting", "busy") or', '"waiting") or').replace("self.auto = self.auto or auto_file(take=True)", "").replace("        auto_file(take=True) ", "        pass ")
    ok("the old launcher", c.returncode == 0 and len(was) - len(t) > 60, c.stdout)
    with open(os.path.join(old, "tokenbaton_win.py"), "w", encoding="utf-8") as f:
        f.write(t)
    sh = os.path.join(x, "launch")
    with open(sh, "w", newline="\n") as f:                         # "old" as the prompt starts that one
        f.write(f"#!/usr/bin/env bash\nexport TOKENBATON_CLAUDE='{x}/claude.exe' TOKENBATON_PROFILES=2 TOKENBATON_USAGE_URL=http://127.0.0.1:9/ TOKENBATON_LIMIT_AGENTS_S=10\n"
                f"b='{BIN}'; [[ \"${{!#}}\" == old ]] && b='{old}'\nexec \"$(cygpath -m \"$b\")/win/tokenbaton\" \"$@\"\n".replace("\\claude", "/claude"))
    b = Board("t4", USERPROFILE=home, HOME=home, TOKENBATON_TEST_LAUNCH=sh.replace("\\", "/"), TOKENBATON_PROFILES="2", TOKENBATON_TEST_LIMIT="1",
              TOKENBATON_USAGE_URL="http://127.0.0.1:9/", TOKENBATON_LIMIT_AGENTS_S="10", TOKENBATON_LIMIT_GRACE_S="6", TOKENBATON_LIMIT_RETRY_S="8", TOKENBATON_LOGIN_NUDGE_S="2")

    def acct(n, used):
        now, c = int(time.time()), os.path.join(home, f".claude-{n}")
        os.makedirs(c, exist_ok=True)
        for f, v in ((c + "/.credentials.json", '{"claudeAiOauth":{"accessToken":"x","refreshToken":"r"}}'), (c + "/.claude.json", '{"oauthAccount":{"accountUuid":"u%d"}}' % n),
                     (f"{b.home}/live.{n}", f"{used} {now + 7200} 10 {now + 180000} {now}"), (f"{b.home}/used.{n}", f"{used} {now}"), (f"{b.home}/used.{n}.retry", f"{now + 900}\n0\n")):
            with open(f, "w") as h:
                h.write(v)
    acct(1, 100), acct(2, 100)

    def calls(sid=None, **k):
        try:
            with open(os.path.join(home, "calls"), encoding="utf-8") as f:
                return [c for c in map(json.loads, f) if sid in (None, c["sid"]) and all(x in c for x in k)]
        except OSError:
            return []
    listed = lambda: {s["id"]: s for s in b.api("/api/sessions")["sessions"]}
    try:
        ok("the board starts", b.start(), b.said()[-700:] if os.path.exists(b.log) else "")
        ids = [b.api("/api/new", {"dir": d, "account": "1", "prompt": p}).get("id") for p in ("new", "old")]
        ok("both started on account 1", until(lambda: len(calls()) == 2, 25) and all(c["n"] == "1" for c in calls()), calls())
        sid = {c["args"][2]: c["sid"] for c in calls()}
        ok("the list has their account, with no status line drawn", until(lambda: [listed().get(i, {}).get("acct") for i in ids] == ["account 1"] * 2, 10), listed())
        say = lambda: [listed().get(i, {}).get("limit", "") for i in ids]
        ok("while a helper agent works: said, not moved", until(lambda: all("5-hour limit" in x and "1 helper agent has finished" in x for x in say()), 12), say())
        ok("no account with room: said why", until(lambda: all("no other account has room" in x for x in say()), 30), say())
        ok("…and nothing was ended", len(calls()) == 2, calls())
        ok("…in the copilot's notices too", "no account has room" in b.said(), b.said()[-500:])
        acct(2, 5); t0 = time.time()
        moved = lambda p: [c for c in calls(sid[p], args=1) if c["n"] == "2"]
        ok("account 2 has room: the window moves itself", until(lambda: moved("new"), 25), calls())
        ok("baton moves the one in the older window", until(lambda: moved("old"), 40), (calls(), b.said()[-900:]))
        eq("the same conversations", [moved(p)[0]["args"][:2] if moved(p) else None for p in ("new", "old")], [["--resume", sid["new"]], ["--resume", sid["old"]]])
        ok("told that helper agents were stopped", "helper agents" in (moved("new") or [{"args": [""]}])[0]["args"][-1], moved("new"))
        ok("the list shows account 2", until(lambda: [listed().get(i, {}).get("acct") for i in ids] == ["account 2"] * 2, 10), [(s["acct"], s["state"]) for s in listed().values()])
        seen = time.time() - max(c["t"] for p in ("new", "old") for c in moved(p)[:1] or [{"t": 0}])
        ok("…soon after the switch", seen < 12, seen)
        ok("…and no limit any more", until(lambda: say() == ["", ""], 12), say())
        ok("the older window's is told as well", until(lambda: any("helper agents" in c["typed"].lower() for c in calls(sid["old"], typed=1)), 25), (b.screen(ids[1])[-700:], b.said()[-300:]))
        ok("no errors in its log", "Traceback" not in b.said(), b.said()[-900:])
    finally:
        b.end()


# Claude Code's input box, as far as ending it goes: keys edit it, Enter submits, /exit ends it after a moment. A first word of
# its prompt says how it behaves: "asks" puts a question instead of ending
BOXED = r'''
import json, msvcrt, os, subprocess, sys, time
here, a = os.path.dirname(os.path.abspath(__file__)), sys.argv[1:]
if os.path.basename(sys.executable) != "claude.exe":
    sys.exit(subprocess.call([here + "/claude.exe", os.path.abspath(__file__), *a], env={**os.environ, "PYTHONHOME": sys.base_prefix}))
sys.stdout.reconfigure(encoding="utf-8")
cfg, i = os.environ["CLAUDE_CONFIG_DIR"], a.index("--resume" if "--resume" in a else "--session-id")
def note(**k):
    with open(os.environ["USERPROFILE"] + "/calls", "a", encoding="utf-8") as f:
        f.write(json.dumps({"pane": os.environ.get("TMUX_PANE"), **k}) + "\n")
note(start=a[i:])
os.makedirs(cfg + "/sessions", exist_ok=True)
with open(cfg + f"/sessions/{os.getpid()}.json", "w") as f:
    json.dump({"pid": os.getpid(), "sessionId": a[i + 1], "startedAt": int(time.time() * 1000), "kind": "interactive", "status": "idle"}, f)
box, rule = "", "─" * 60
def draw(extra="  ? for shortcuts"):
    print("\x1b[2J\x1b[H● hello from the stand-in\n\n" + rule + "\n❯ " + (box or "\x1b[2mfix the tests\x1b[0m") + "\n" + rule + "\n" + extra, end="", flush=True)
draw()
while True:
    c = msvcrt.getwch()
    if c in "\r\n":
        if not box:
            continue
        note(typed=box)
        if box == "/exit" and "asks" in a:
            print("\x1b[2J\x1b[HA job is still running. Do you want to exit anyway?\n\n❯ 1. Exit\n  2. Stay\n\nEnter to select · Esc to cancel", end="", flush=True)
            time.sleep(300)
        if box == "/exit":
            draw("  /exit      Exit the CLI"); time.sleep(1)
            print("\n\nResume this session with:\nclaude --resume " + a[i + 1])
            sys.exit(0)
        box = ""
    elif c in "\x00\xe0":
        msvcrt.getwch(); continue
    elif c == "\x15":
        box = ""
    elif c == "\b":
        box = box[:-1]
    elif c.isprintable():
        box += c
    draw()
'''


def test_exit():
    """sessions ended from their cards, with the real launcher: the owner's click is enough in a folder with work left in it,
    the session is really gone afterwards with its window, and the folder is as it was. Then Run now, in a browser"""
    home, d = os.path.join(TMP, "exit home"), os.path.join(TMP, "exit home", "Projects", "app")
    exe = os.path.dirname(stand_in())
    fake, sh, now = os.path.join(exe, "boxed.py"), os.path.join(exe, "launch-boxed"), int(time.time())
    os.makedirs(d); os.makedirs(os.path.join(home, ".claude", "projects"))
    with open(fake, "w", encoding="utf-8") as f:
        f.write(BOXED)
    with open(sh, "w", newline="\n") as f:
        f.write(f"#!/usr/bin/env bash\nexport TOKENBATON_CLAUDE='{fake}' TOKENBATON_PROFILES=1 TOKENBATON_USAGE_URL=http://127.0.0.1:9/\n"
                f"exec '{BIN.replace(chr(92), '/')}/win/tokenbaton' \"$@\"\n")
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", d, *a], check=True, capture_output=True, text=True).stdout
    git("init", "-q", "-b", "main"); git("remote", "add", "origin", "https://github.com/x/y.git")
    for i in range(3):
        git("commit", "-q", "--allow-empty", "-m", str(i))
    for f in ("draft.txt", "notes.txt"):
        with open(os.path.join(d, f), "w") as h:
            h.write("mine")
    b = Board("t5", USERPROFILE=home, HOME=home, TOKENBATON_TEST_LAUNCH=sh.replace("\\", "/"), TOKENBATON_PROFILES="1", TOKENBATON_USAGE_URL="http://127.0.0.1:9/",
              TOKENBATON_EXIT_END_S="8")
    c = os.path.join(home, ".claude-1"); os.makedirs(c)
    for f, x in (("/.credentials.json", {"claudeAiOauth": {"accessToken": "x", "refreshToken": "r"}}), ("/.claude.json", {"oauthAccount": {"accountUuid": "u1"}})):
        with open(c + f, "w") as h:
            json.dump(x, h)
    with open(os.path.join(b.home, "live.1"), "w") as h:
        h.write(f"5 {now + 3600} 10 {now + 180000} {now}")

    def calls(pane, k="typed"):
        try:
            with open(os.path.join(home, "calls"), encoding="utf-8") as f:
                return [x[k] for x in map(json.loads, f) if x["pane"] == pane and k in x]
        except OSError:
            return []
    listed = lambda: {s["id"]: s for s in b.api("/api/sessions")["sessions"]}
    windows = lambda: subprocess.run([sys.executable, "-X", "utf8", os.path.join(BIN, "panehost.py"), "-L", b.sock, "list-panes", "-a", "-F", "#{pane_id}"],
                                     env=b.env, capture_output=True, text=True).stdout.split()
    tree = lambda: (sorted(os.listdir(d)), git("log", "--oneline", "--all"), git("status", "--porcelain"), git("branch"))
    LEFT = "3 commits not on GitHub, 2 files not committed; everything stays in the folder"
    try:
        ok("the board starts", b.start(), b.said()[-700:] if os.path.exists(b.log) else "")
        ids = [b.api("/api/new", {"dir": d, "name": f"s{i}", **({"prompt": "asks"} if i == 3 else {})}).get("id") for i in range(5)]
        ok("five sessions, your move", until(lambda: [listed().get(i, {}).get("state") for i in ids] == ["idle"] * 5, 30), (ids, listed(), b.said()[-500:]))
        was = tree()
        r = b.api("/api/exit", {"id": ids[0]})
        ok("without a click: the strict check", r.get("error", "").startswith("not ending it: untracked files") and "3 unpushed commits" in r["error"] and not calls(ids[0]), r)
        t0 = time.time(); r = b.api("/api/exit", {"id": ids[0], "click": True})
        ok("the click ends it and says what stays", r.get("done", "").startswith("ended · " + LEFT + " · conversation "), r)
        ok("…with /exit, once", calls(ids[0]) == ["/exit"], calls(ids[0]))
        ok("…tokenbaton's prompt answered: not continued, no window left", len(calls(ids[0], "start")) == 1 and ids[0] not in windows() and ids[0] not in listed(), (calls(ids[0], "start"), windows()))
        ok("…soon", time.time() - t0 < 12, time.time() - t0)
        b.api("/api/input", {"id": ids[1], "keys": [{"text": "half typed"}]})
        ok("text in the box", until(lambda: "half typed" in b.screen(ids[1]), 5), b.screen(ids[1]))
        r = b.api("/api/exit", {"id": ids[1], "click": True})
        ok("typed text: refused and left there", r.get("error") == "not ending it: its input box has text" and "half typed" in b.screen(ids[1]) and not calls(ids[1]), r)
        r = b.api("/api/copilot/batch", {"cards": [{"i": 0, "do": "exit", "to": ids[2], "card": {"do": "exit", "to": ids[2]}}, {"i": 1, "do": "exit", "to": ids[3], "card": {"do": "exit", "to": ids[3]}}]})
        r = {x["i"]: x for x in r}
        ok("Approve all ends the one that can", r[0].get("done", "").startswith("ended · " + LEFT) and ids[2] not in windows(), r)
        ok("the one that asks first: said, not answered, still there", "asking something first" in r[1].get("error", "") and "2. Stay" in b.screen(ids[3]) and ids[3] in windows(), (r, b.screen(ids[3])[-300:]))
        eq("files, commits, branches as they were", tree(), was)

        # Run now: cards counting down, as an automatic update leaves them
        chrome = next((p for p in (os.path.join(os.environ.get(v, ""), *x) for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")
                                   for x in (("Google", "Chrome", "Application", "chrome.exe"), ("Microsoft", "Edge", "Application", "msedge.exe")))
                       if os.path.isfile(p)), None)
        if not chrome or not shutil.which("node"):
            return print("not run: the Run now page (no Chrome or Edge, or no node)")
        to, cop = ids[4], os.path.join(b.home, "copilot")
        with open(os.path.join(cop, "log.jsonl"), "a", encoding="utf-8") as lg:
            wakes = []
            lg.write(json.dumps({"t": time.time() - 1, "ev": "turn", "msg": "m", "answer": "a", "actions": [
                {"do": "exit", "to": ids[1], "why": "its work is done", "cid": "ex.0", "blocked": "3 unpushed commits"}]}) + "\n")      # as before 2026-12-30
            for k, t in enumerate(("panel", "twice", "all one", "all two", "phone", "undo me", "all three")):
                t0, c = time.time() + k / 100, {"do": "send", "to": to, "text": t, "why": "why " + t, "key": f"rn-{k}", "cid": f"rn{k}.0"}
                lg.write(json.dumps({"t": t0, "ev": "turn", "msg": "m", "answer": "a", "actions": [c]}) + "\n")
                wakes.append({"id": k + 1, "t": t0, "kind": "learned", "events": [], "lines": ["- 10:00 learned approval"], "text": "**Learned approval**", "error": "",
                              "actions": [{**c, "auto": "queued", "due": time.time() + 900, "aa": {"decision": "approve", "rule": "classifier", "reason": "test", "due": 0}}]})
        with open(os.path.join(cop, "auto-feed.json"), "w", encoding="utf-8") as f:
            json.dump({"seq": len(wakes), "v": 1, "wakes": wakes}, f)
        g = subprocess.run(["node", os.path.join(REPO, "tests", "runnow", "page.mjs"), f"http://127.0.0.1:{b.port}"], capture_output=True,
                           text=True, encoding="utf-8", timeout=150, env={**os.environ, "HOME": TMP, "CHROME": chrome, "BATON_TEST_TOKEN": b.token(), "PANE": to, "EXIT": ids[1], "SHOTS": os.environ.get("RUNNOW_SHOTS", "")})
        ok("the page", g.returncode == 0 and g.stdout.count("PASS") > 10, [l[:600] for l in g.stdout.splitlines() if "PASS" not in l] + [g.stderr[-600:]])
        import collections
        ran = collections.Counter(calls(to))
        eq("each was typed into the session once, the undone one never", {t: ran[t] for t in ("panel", "twice", "all one", "all two", "all three", "phone", "undo me")},
           {"panel": 1, "twice": 1, "all one": 1, "all two": 1, "all three": 1, "phone": 1, "undo me": 0})
        import sqlite3
        db = sqlite3.connect(os.path.join(b.home, "baton-decisions.db"))
        rows = {json.loads(x).get("text"): (s, w) for x, s, w in db.execute("select body, status, decided_by from items where kind = 'card'")}
        db.close()
        eq("the store: approved by the owner", [rows.get(t) for t in ("panel", "twice", "all one", "all two", "phone")], [("executed", "owner")] * 5)
        ok("no errors in its log", "Traceback" not in b.said(), b.said()[-900:])
    finally:
        b.end()


def test_board():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    home, d = os.path.join(TMP, "board"), os.path.join(TMP, "My Projects", "app one")
    os.makedirs(home); os.makedirs(os.path.join(d, ".git", "logs"))
    for f, x in (("HEAD", "ref: refs/heads/main\n"), ("index", "")):
        with open(os.path.join(d, ".git", f), "w") as h:
            h.write(x)
    env = {**os.environ, "TOKENBATON_HOME": home, "TOKENBATON_BOARD_TEST": "1", "TOKENBATON_TMUX_SOCKET": "t2",
           "TOKENBATON_TEST_LAUNCH": stand_in(), "TOKENBATON_BOARD_AUTOLABEL": "0", "TOKENBATON_TRACK_GH": "0", "TOKENBATON_ASKS_LOOP": "0",
           "BATON_STT_AUTOFETCH": "0", "TOKENBATON_TEST_PROJECTS": os.path.dirname(d), "TOKENBATON_PROJECTS": os.path.dirname(d),
           "TOKENBATON_BOARD_NAME": "Test PC", "TOKENBATON_BOARD_COLOR": "#ff9f1c", "USERPROFILE": TMP, "HOME": TMP}
    log = os.path.join(TMP, "board.log")

    def run():
        with open(log, "a", encoding="utf-8") as f:
            return subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(BIN, "tokenbaton-board-web"), "--port", str(port)],
                                    env=env, stdout=f, stderr=f)

    def said():
        with open(log, encoding="utf-8") as f:
            return f.read()

    def api(path, body=None):
        with open(os.path.join(home, "board-web.token")) as f:
            tok = f.read().strip()
        r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", None if body is None else json.dumps(body).encode(),
                                   {"Cookie": "bt=" + tok, "X-Board": "1", "Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=20) as x:
            return json.load(x)

    def up():
        try:
            return api("/api/accounts")
        except OSError:
            return None

    def state():
        ss = api("/api/sessions")["sessions"]
        return ss[0]["state"] if ss else ""
    b = run()
    try:
        ok("the board starts", until(up, 30), said()[-700:])
        eq("its name", api("/api/sessions").get("machine"), {"name": "Test PC", "color": "#ff9f1c"})
        eq("projects", [(p["name"], p["branch"]) for p in api("/api/projects")["projects"]], [("app one", "main")])
        r = api("/api/new", {"dir": d, "name": "first"})
        ok("a session starts", r.get("ok"), r)
        ok("it is listed, waiting for you", until(lambda: state() == "idle", 15), api("/api/sessions")["sessions"])
        s0 = api("/api/sessions")["sessions"][0]
        eq("label and folder", (s0["label"], s0["dir"]), ("first", "app one"))
        api("/api/input", {"id": r["id"], "keys": [{"text": "go"}, {"key": "Enter"}]})
        ok("working", until(lambda: state() == "busy", 6), state())
        ok("your move again", until(lambda: state() == "idle", 10), state())
        b.terminate(); b.wait(10)
        b = run()
        ok("restarted", until(up, 30), said()[-700:])
        ok("the session outlived the board", until(lambda: state() == "idle", 10), state())
        ok("no errors in its log", "Traceback" not in said(), said()[-900:])
    finally:
        b.terminate()
        subprocess.run([sys.executable, os.path.join(BIN, "panehost.py"), "-L", "t2", "kill-server"], env=env, capture_output=True)


CODEX = r'''using System; using System.IO; using System.Text; using System.Threading;
class P { static int Main(string[] a) { var home = Environment.GetEnvironmentVariable("CODEX_HOME"); Console.OutputEncoding = new UTF8Encoding(false);
  if (Array.IndexOf(a, "-m") >= 0) { Console.WriteLine("error: model 'nope' is not supported here"); return 1; }
  var o = Environment.GetEnvironmentVariable("FAKE_CODEX_OUT"); File.WriteAllText(o, a[a.Length - 1], new UTF8Encoding(false)); File.WriteAllText(o + ".home", home);
  var d = Path.Combine(home, "sessions", DateTime.Now.ToString("yyyy"), DateTime.Now.ToString("MM"), DateTime.Now.ToString("dd")); Directory.CreateDirectory(d);
  using (var f = new StreamWriter(new FileStream(Path.Combine(d, "rollout-x-00000003-aaaa-7000-8000-00000000000c.jsonl"), FileMode.Create, FileAccess.Write, FileShare.ReadWrite))) { f.WriteLine("{\"type\":\"session_meta\",\"payload\":{\"id\":\"00000003-aaaa-7000-8000-00000000000c\"}}"); f.Flush(); Console.WriteLine("  >_ OpenAI Codex"); Thread.Sleep(300000); } return 0; } }'''


def test_codex():
    """Codex from the board: the whole prompt arrives, the board knows its conversation, and a program that ends at once is said to
    have ended, with its own words, instead of "started" """
    home, d = os.path.join(TMP, "codex home"), os.path.join(TMP, "codex home", "Projects", "app"); os.makedirs(d); ch = os.path.join(home, ".codex"); os.makedirs(ch)
    with open(os.path.join(ch, "auth.json"), "w") as f:            # a login only by its shape
        json.dump({"tokens": {"account_id": "test", "refresh_token": "none", "access_token": "none", "id_token": ""}}, f)
    csc = r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
    if not os.path.isfile(csc):
        return print("not run: codex (no C# compiler for the stand-in)")
    x = os.path.join(TMP, "codex exe"); os.makedirs(x)
    with open(os.path.join(x, "c.cs"), "w", encoding="utf-8") as f:
        f.write(CODEX)
    c = subprocess.run([csc, "/nologo", "/out:" + os.path.join(x, "codex.exe"), os.path.join(x, "c.cs")], capture_output=True, text=True)
    ok("the stand-in", c.returncode == 0, c.stdout)
    out = os.path.join(TMP, "codex-args.json")
    b = Board("t6", USERPROFILE=home, HOME=home, TOKENBATON_TEST_LAUNCH="", PATH=x + os.pathsep + os.environ["PATH"], FAKE_CODEX_OUT=out)
    p = "first line, \"double\" and 'single'\n\n- $HOME `x` 100 %\nlast: äöü"
    try:
        ok("board for Codex", b.start(), b.said()[-500:])
        r = b.api("/api/new", {"dir": d, "name": "codex one", "harness": "codex", "prompt": p})
        ok("Codex starts", r.get("ok") and r.get("harness") == "codex", r)
        with open(out, encoding="utf-8", newline="") as f, open(out + ".home") as g:
            got, at = f.read(), g.read()
        eq("its prompt, every line of it", got, p)
        ok("on the account's own home, not on links", os.path.normcase(os.path.normpath(at)) == os.path.normcase(ch), at)
        ok("it is in the list", until(lambda: [s for s in b.api("/api/sessions")["sessions"] if s["id"] == r["id"] and s["harness"] == "codex"], 15), b.api("/api/sessions"))
        t0 = time.time(); q = b.api("/api/new", {"dir": d, "name": "codex two", "harness": "codex", "model": "nope", "prompt": "x"})
        ok("one that ends at once isn't called started, and says why", not q.get("ok") and "ended at once" in str(q.get("error")) and "'nope' is not supported" in str(q.get("error")), q)
        ok("…soon", time.time() - t0 < 12, time.time() - t0)
        ok("…and leaves no empty window", not b.screen("%2"), b.screen("%2"))
        ok("…nor a session in the list, from the next scan on", until(lambda: [s["id"] for s in b.api("/api/sessions")["sessions"]] == [r["id"]], 5), [(s["id"], s["state"]) for s in b.api("/api/sessions")["sessions"]])
        code = f"import importlib.machinery as m, importlib.util as u, sys; sys.path.insert(0, r'{BIN}'); l = m.SourceFileLoader('b', r'{os.path.join(BIN, 'tokenbaton-board')}'); b = u.module_from_spec(u.spec_from_loader('b', l)); l.exec_module(b); import winproc; c = [p for p in winproc.snapshot(True)[0] if winproc.name(p) == 'codex' and winproc.environ(p).get('FAKE_CODEX_OUT') == r'{out}']; print(b.codex_proc_info(str(c[0]))['path'])"
        got = subprocess.run([sys.executable, "-X", "utf8", "-c", code], capture_output=True, text=True, encoding="utf-8")
        ok("its conversation is known", "00000003-aaaa-7000-8000-00000000000c.jsonl" in got.stdout, got.stdout + got.stderr[-400:])
        ok("no errors in the board's log", "Traceback" not in b.said(), b.said()[-700:])
    finally:
        b.end()


if __name__ == "__main__":
    if sys.platform != "win32":
        sys.exit("Windows only")
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.time()
    stand_in()                                                        # two of them use it
    tests = [test_vt, test_keys, test_proc, test_stop, test_panes, test_move, test_board, test_resume, test_limit, test_exit, test_codex]
    tests = [t for t in tests if not sys.argv[1:] or t.__name__[5:] in sys.argv[1:]]
    try:
        with ThreadPoolExecutor(len(tests)) as ex:                   # they share nothing
            for t, f in [(t, ex.submit(t)) for t in tests]:
                try:
                    f.result()
                except Exception as e:
                    import traceback
                    traceback.print_exception(e)
                    ok(t.__name__, False, repr(e))
    finally:
        time.sleep(0.5)
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"{passed} passed, {failed} failed ({time.time() - t0:.0f} s)")
    sys.exit(bool(failed))
