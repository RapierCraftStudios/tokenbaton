"""baton on native Windows: the terminal emulator, the process reader, the pane host, the stand-ins for tmux and /proc, and
the board itself with a stand-in for Claude Code. A throwaway home and port: no network, no account, nothing in the real
~/.claude or ~/.tokenbaton.   py -3 tests/winboard.py [vt keys proc panes move board resume]   (needs Git for Windows and pywinpty)"""
import json, os, shutil, socket, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(REPO, "bin")
TMP = tempfile.mkdtemp(prefix="winboard-")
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


if __name__ == "__main__":
    if sys.platform != "win32":
        sys.exit("Windows only")
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.time()
    stand_in()                                                        # two of them use it
    tests = [test_vt, test_keys, test_proc, test_panes, test_move, test_board, test_resume]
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
