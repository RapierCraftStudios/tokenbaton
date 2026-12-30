"""tokenbaton on native Windows: bin/tokenbaton, tokenbaton-profile and tokenbaton-exec in one Python program.

Those three are bash and read /proc and Unix signals. This does the same job with the same state files
($TOKENBATON_HOME/live.N, used.N, switches.jsonl ...) and shares tokenbaton-ctl for accounts and usage.
The launcher starts claude.exe itself, so it knows its pid and session record directly.

  tokenbaton [N] [claude args...]
  tokenbaton --pick [--json] [--not N,N]
  tokenbaton status | keepalive|prime [--dry-run|--install|--uninstall] | login <N>|--new
  tokenbaton exec [claude args...]      (tokenbaton-exec)
  tokenbaton install-shims [DIR]        (default ~/.local/bin)

baton is bin/board_win.py (tokenbaton board). Codex runs here too (cmd_codex). Not here: the pi harness.
"""
import ctypes
import datetime
import filecmp
import glob
import importlib.machinery
import importlib.util
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid

BIN = os.path.dirname(os.path.realpath(__file__))
if BIN not in sys.path:
    sys.path.insert(0, BIN)
import limitstop


def _load_ctl():
    loader = importlib.machinery.SourceFileLoader("tokenbaton_ctl", os.path.join(BIN, "tokenbaton-ctl"))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    sys.dont_write_bytecode = True      # else a tokenbaton-ctlc lands next to it
    loader.exec_module(mod)
    return mod


ctl = _load_ctl()
HOME, ACC, COUNT = ctl.HOME, ctl.ACC, ctl.COUNT
BASE = os.path.join(HOME, ".claude")


def env_int(name, default):
    try:
        return int(os.environ.get(name) or default)
    except ValueError:
        return default


SWITCH_AT = env_int("TOKENBATON_SWITCH_AT", 99)
MIN_ROOM = env_int("TOKENBATON_MIN_ROOM", 5)
GOOD_AT = env_int("TOKENBATON_GOOD_AT", 80)
WAIT_MIN = env_int("TOKENBATON_WAIT_MIN", 120)
WAIT_MAX = env_int("TOKENBATON_WAIT_MAX", 900)
CHECK = env_int("TOKENBATON_CHECK_EVERY", 5)
TICK = env_int("TOKENBATON_WATCH_EVERY", 2)
POLL, POLL_LOW = 60, 180
TASKS_MSG = ("tokenbaton moved this conversation to another account because the last one reached its usage limit "
             "or its login ended. Background tasks and helper agents that were still running were stopped. Check how far "
             "they got, let the agents that weren't done carry on from there (send each a message) or restart what is "
             "still needed, and continue.")

# What every profile shares with ~/.claude (as tokenbaton-profile).
SHARED = ("projects", "file-history", "history.jsonl", "settings.json", "CLAUDE.md", "commands", "agents",
          "skills", "plugins", "plans", "keybindings.json")
RELINK = ("settings.json", "keybindings.json", "CLAUDE.md")


def say(msg):
    print(msg, file=sys.stderr, flush=True)


def log(msg):
    """The watcher shares the terminal with Claude's screen, so it never prints there."""
    try:
        with open(os.path.join(ACC, "go.log"), "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), msg))
    except OSError:
        pass


# ---------------------------------------------------------------- accounts

def logged_in(n):
    return ctl.usable(ctl.read_oauth(n), time.time()) and not ctl.refused(n)


def live(n):
    v = ctl.ints(os.path.join(ACC, "live.%d" % n))
    return v if len(v) == 5 else None


def usage(n):
    """The higher of the status line's figure and the usage endpoint's, or None if unknown."""
    now, seen, passed = time.time(), None, 0
    v = live(n)
    if v:
        p5, r5, p7, r7, _ = v
        seen = max(p5 if r5 > now else 0, p7 if r7 > now else 0)
        passed = max([r for r in (r5, r7) if r <= now] or [0])
    path = os.path.join(ACC, "used.%d" % n)
    old = ctl.ints(path)
    ctl.fetch_usage(n, POLL_LOW if old and old[0] < GOOD_AT else POLL)
    got = ctl.ints(path)
    polled = got[0] if len(got) == 2 and now - got[1] < 600 and got[1] >= passed else None
    return max((x for x in (seen, polled) if x is not None), default=None)


def has_room(n, u):
    if SWITCH_AT <= 0:
        return True
    v = live(n)
    if v and v[3] > time.time() and v[2] >= SWITCH_AT:
        return False
    return u is None or u <= SWITCH_AT - MIN_ROOM


def urgency(n):
    """Weekly quota at risk: unused percent per hour left before the weekly reset (x1000)."""
    v, now = live(n), time.time()
    if v and v[3] > now:
        return int((100 - min(v[2], 100)) * 3600000 / max(v[3] - now, 900))
    return 100 * 1000 // 168


def ranked(skip=()):
    """Logged-in profiles with room, best first. Checked in parallel."""
    rows, lock = [], threading.Lock()

    def one(n):
        if not logged_in(n):
            return
        u = usage(n)
        if has_room(n, u):
            with lock:
                rows.append((0 if (u or 0) < GOOD_AT else 1, -urgency(n), u or 0, n))
    ts = [threading.Thread(target=one, args=(n,), daemon=True) for n in range(1, COUNT + 1) if n not in skip]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return [r[3] for r in sorted(rows)]


def next_reset():
    now, best = time.time(), 0
    for n in range(1, COUNT + 1):
        v = live(n)
        for p, r in ((v[0], v[1]), (v[2], v[3])) if v else ():
            if p > SWITCH_AT - MIN_ROOM and r > now and (not best or r < best):
                best = r
    return best


# ---------------------------------------------------------------- profiles

def is_link(p):
    """A symlink or a junction (os.path.islink misses junctions)."""
    try:
        os.readlink(p)
        return True
    except (OSError, ValueError):
        return False


def link(src, dst):
    isdir = os.path.isdir(src)
    try:
        os.symlink(src, dst, target_is_directory=isdir)
        return
    except OSError as e:
        if isdir:       # a junction needs no privilege
            import _winapi
            _winapi.CreateJunction(src, dst)
            return
        raise SystemExit("tokenbaton: can't link %s (%s).\nTurn on Developer Mode (Settings > System > For developers) "
                         "so Windows allows file symlinks, then try again." % (dst, e.strerror or e))


def relink(n, item, src, dst):
    """A tool replaced the link by a copy: the newer one wins, the older is kept as a backup."""
    bk = os.path.join(ACC, "relink-backup")
    os.makedirs(bk, exist_ok=True)
    when = time.strftime("%Y%m%d-%H%M%S")
    if not filecmp.cmp(src, dst, shallow=False):
        if os.path.getmtime(dst) > os.path.getmtime(src):
            shutil.copy2(src, os.path.join(bk, "%s.shared.%s" % (item, when)))
            shutil.copy2(dst, src)
            say("tokenbaton-profile: merged newer %s into shared %s" % (dst, src))
        else:
            shutil.copy2(dst, os.path.join(bk, "%s.claude-%d.%s" % (item, n, when)))
            say("tokenbaton-profile: kept shared %s; older %s backed up" % (src, dst))
    aside = "%s.%d.old" % (dst, os.getpid())
    os.replace(dst, aside)
    try:
        link(src, dst)
    except BaseException:
        os.replace(aside, dst)
        raise
    os.unlink(aside)


def share_sessions(d):
    s, base = os.path.join(d, "sessions"), os.path.join(BASE, "sessions")
    if not os.path.isdir(d) or is_link(s):
        return
    if os.path.isdir(s):
        try:
            for name in os.listdir(s):
                if not os.path.exists(os.path.join(base, name)):
                    os.rename(os.path.join(s, name), os.path.join(base, name))
            os.rmdir(s)
        except OSError:
            return          # in use: next launch
    link(base, s)


def prepare(n):
    """Make profile n's folder and its links to ~/.claude; returns the folder."""
    os.makedirs(os.path.join(BASE, "sessions"), exist_ok=True)
    d = ctl.pdir(n)
    os.makedirs(d, exist_ok=True)
    for i in set(range(1, COUNT + 1)) | {n}:
        share_sessions(ctl.pdir(i))
    for item in SHARED:
        src, dst = os.path.join(BASE, item), os.path.join(d, item)
        if not os.path.exists(src) or is_link(dst):
            continue
        if os.path.isfile(dst) and item in RELINK:
            relink(n, item, src, dst)
        elif os.path.exists(dst):
            say("tokenbaton-profile: %s exists and is not a link; not sharing it" % dst)
        else:
            link(src, dst)
    if not os.environ.get("TOKENBATON_NO_STATE"):
        ctl.put(os.path.join(ACC, "current"), "%d\n" % n)
    say("tokenbaton-profile: account %d (%s)" % (n, d))
    return d


def claude_cmd():
    c = ctl.claude_bin()
    return [sys.executable, "-X", "utf8", c] if c.endswith(".py") else [c]


def profile_env(n):
    return dict(os.environ, CLAUDE_CONFIG_DIR=ctl.pdir(n), TOKENBATON_HOME=ACC)


def wait_quietly(proc):
    """Wait for a child that shares the console. Ctrl+C is the child's to handle. (A handler, not SIG_IGN, which
    the child would inherit.)"""
    old = signal.signal(signal.SIGINT, lambda *_: None)
    try:
        while True:
            try:
                return proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
    finally:
        signal.signal(signal.SIGINT, old)


def run_profile(n, args):
    prepare(n)
    return wait_quietly(subprocess.Popen(claude_cmd() + args, env=profile_env(n)))


# ------------------------------------------------------------- transcripts

def transcript(sid):
    fs = glob.glob(os.path.join(glob.escape(BASE), "projects", "*", glob.escape(sid) + ".jsonl")) if sid else []
    return max(fs, key=os.path.getmtime) if fs else None


def resolve_session(sid, since):
    """The saved conversation for an ID. A window moved by /resume can still carry the ID it was launched with: then
    the newest transcript with entries written under that ID, among those modified after `since` (epoch s)."""
    if not sid:
        return None
    if transcript(sid):
        return sid
    needle, found = ('"session_id":"%s"' % sid).encode(), []
    for f in glob.glob(os.path.join(glob.escape(BASE), "projects", "*", "*.jsonl")):
        try:
            m = os.path.getmtime(f)
            if m >= since - 5:
                with open(f, "rb") as fh:
                    if any(needle in line for line in fh):
                        found.append((m, f))
        except OSError:
            pass
    return os.path.basename(max(found)[1])[:-6] if found else None


def last_reply(path):
    """The last assistant entry near the end of a transcript, or {}."""
    try:
        with open(path, "rb") as f:
            size = f.seek(0, 2)
            f.seek(max(0, size - (4 << 20)))
            lines = f.read().splitlines()[-300:]
    except (OSError, TypeError):
        return {}
    for line in reversed(lines):
        if b'"type":"assistant"' in line:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("type") == "assistant":
                return d
    return {}


def refusal(sid, started):
    """'rate_limit' / 'authentication_failed' if the last reply was refused for that by the Claude that started at
    `started` (epoch ms), and the limit hasn't reset since; else None."""
    d = last_reply(transcript(sid))
    err = d.get("error")
    if err not in ("rate_limit", "authentication_failed"):
        return None
    try:
        ts = datetime.datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp()
        reset = (d.get("quotaLimits") or {}).get("resetsAt")
        if ts * 1000 < started or (err == "rate_limit" and reset and reset <= time.time()):
            return None
    except (KeyError, ValueError, TypeError, AttributeError):
        return None
    return err


def resume_from(args):
    """--resume-from FILE, as baton starts a window that reopens a conversation: the ID in that file as --resume's argument.
    The file is used once."""
    if "--resume-from" not in args[:2]:             # after an account number at most: later it is part of a prompt
        return args
    i = args.index("--resume-from")
    try:
        with open(args[i + 1], encoding="utf-8") as f:
            sid = f.read(100).strip()
        os.unlink(args[i + 1])
    except (OSError, IndexError):
        raise SystemExit("tokenbaton: nothing to reopen here any more; use tokenbaton --resume <conversation ID>")
    if not re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", sid):
        raise SystemExit("tokenbaton: that is not a conversation ID")
    return args[:i] + ["--resume", sid] + args[i + 2:]


def claim_session(n, sid):
    """Record profile n's account as the conversation's owner, so Claude Code doesn't stop at "This session belongs
    to another account" (see claim_session in bin/tokenbaton)."""
    path = transcript(sid)
    try:
        with open(os.path.join(ctl.pdir(n), ".claude.json"), encoding="utf-8") as f:
            acct = json.load(f).get("oauthAccount") or {}
        if not path or not acct.get("accountUuid"):
            return
        last = None
        with open(path, "rb") as f:
            for line in f:
                if b'"session-owner"' in line:
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    if d.get("type") == "session-owner":
                        last = d
        if last is None or last.get("accountUuid") == acct["accountUuid"]:
            return
        rec = {"type": "session-owner", "accountUuid": acct["accountUuid"], "via": "login", "sessionId": sid}
        if acct.get("organizationUuid"):
            rec["organizationUuid"] = acct["organizationUuid"]
        with open(path, "ab") as f:
            f.write((json.dumps(rec, separators=(",", ":")) + "\n").encode())
    except (OSError, ValueError):
        pass


# ----------------------------------------------------------------- console

class Console:
    """Claude is ended without a chance to put the terminal back, so its modes are saved and restored here."""
    # leave the alternate screen; mouse, focus, bracketed-paste and synchronized-output modes off; keyboard protocols
    # off; colours reset; cursor shown
    RESET = ("\x1b[?1049l\x1b[?1000l\x1b[?1002l\x1b[?1003l\x1b[?1006l\x1b[?1004l\x1b[?2004l\x1b[?2026l"
             "\x1b[<u\x1b[>4;0m\x1b[0m\x1b[?25h")

    def __init__(self):
        self.modes = []
        k = self.k = ctypes.WinDLL("kernel32")
        k.GetStdHandle.restype = ctypes.c_void_p
        for std in (-10, -11):
            h, m = ctypes.c_void_p(k.GetStdHandle(std)), ctypes.c_uint32()
            if k.GetConsoleMode(h, ctypes.byref(m)):
                self.modes.append((std, h, m.value))

    def restore(self, killed):
        for std, h, m in self.modes:
            if std == -11 and killed:
                self.k.SetConsoleMode(h, m | 4)          # so the sequences below are obeyed
                sys.stdout.write(self.RESET + "\r\n")
                sys.stdout.flush()
            if std == -10 and killed:
                self.k.FlushConsoleInputBuffer(h)
            self.k.SetConsoleMode(h, m)


def ask(prompt, timeout=None):
    """A line from the user; None after `timeout` seconds. EOFError at the end of input."""
    sys.stderr.write(prompt)
    sys.stderr.flush()
    if timeout is None or not sys.stdin.isatty():
        line = sys.stdin.readline()
        if not line:
            raise EOFError
        return line.strip()
    import msvcrt
    buf, end = "", time.time() + timeout
    while time.time() < end:
        if not msvcrt.kbhit():
            time.sleep(0.1)
            continue
        c = msvcrt.getwch()
        if c == "\x03":
            raise KeyboardInterrupt
        if c in "\r\n":
            sys.stderr.write("\n")
            return buf.strip()
        if c in "\x00\xe0":
            msvcrt.getwch()                              # an arrow or function key
        elif c == "\b":
            if buf:
                buf = buf[:-1]
                sys.stderr.write("\b \b")
        elif c.isprintable():
            buf += c
            sys.stderr.write(c)
        sys.stderr.flush()
    return None


# ------------------------------------------------------------------ window

class Window:
    def __init__(self):
        self.t0 = time.time()
        self.profile = 1
        self.sid = None            # the conversation this window is in
        self.started = 0           # epoch ms the newest Claude started
        self.auto = None           # (usage or "login", status) once the watcher has closed Claude

    # -- the watcher: a thread, alive only while Claude runs

    def record(self, proc):
        """Claude's own live session record, or {}."""
        try:
            with open(os.path.join(BASE, "sessions", "%d.json" % proc.pid), encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return {}
        if d.get("pid", proc.pid) != proc.pid or (d.get("startedAt") or 0) < self.launched * 1000 - 5000:
            return {}              # left by an earlier process that had this pid
        self.sid = d.get("sessionId") or self.sid
        self.started = d.get("startedAt") or self.started
        return d

    def reason(self, status):
        """Why this conversation should move now: a usage percent, "login", or None."""
        n = self.profile
        if status == "busy":        # its turn is over (stopped() says so) and was refused, whatever the usage figures say
            return 100
        why = refusal(self.sid, self.started)
        if why == "authentication_failed":
            ctl.put(os.path.join(ACC, "login-dead.%d" % n), "%d\n" % time.time())
            return "login"
        if status == "idle" and not logged_in(n):
            return "login"
        # "waiting" is an open dialog: only the usage-limit one may be closed, never a question or permission prompt
        if status == "waiting" and why != "rate_limit":
            return None
        u = usage(n)
        if u is not None and u >= SWITCH_AT:
            return u
        return 100 if why == "rate_limit" else None

    def stopped(self):
        """Claude says "busy", but only its helper agents still run: the conversation was refused at the limit, and
        those agents have had their time (the rule is in bin/limitstop.py)."""
        s = limitstop.look(transcript(self.sid), self.started / 1000)
        return bool(s and s["go"])

    def watch(self, proc, stop):
        check = 0
        while not stop.wait(TICK):
            try:
                status = self.record(proc).get("status")
                if SWITCH_AT <= 0 or status not in ("idle", "shell", "waiting", "busy") or time.time() < check:
                    continue
                check = time.time() + CHECK
                if status == "busy" and not self.stopped():
                    continue
                sid, why = self.sid, self.reason(status)
                if why is None or not ranked((self.profile,)):
                    continue
                # those checks can take seconds: don't end a turn that began meanwhile
                if self.record(proc).get("status") != status or self.sid != sid or stop.is_set():
                    continue
                if status == "busy" and not self.stopped():
                    continue
                self.auto = (why, "agents" if status == "busy" else status)
                end_tree(proc)
                return
            except Exception as e:      # a watcher that dies would turn auto-switch off without a word
                log("watcher: %s: %s" % (type(e).__name__, e))

    # -- running Claude

    def launch(self, args):
        n = self.profile
        for i, a in enumerate(args):
            if a in ("-r", "--resume") and i + 1 < len(args) and not args[i + 1].startswith("-"):
                claim_session(n, args[i + 1])
            elif a.startswith("--resume="):
                claim_session(n, a[9:])
        prepare(n)
        line = {"statusLine": {"type": "command", "command": statusline_cmd()}}
        env = profile_env(n)
        if os.environ.get("TMUX_PANE") and os.environ.get("TOKENBATON_BOARD", "1") != "0":
            # in a baton pane (bin/panehost.py): tokenbaton-hook tells the board whether it works or waits for you
            hook = "TOKENBATON_HOME='%s' '%s' " % tuple(p.replace("\\", "/") for p in (ACC, os.path.join(BIN, "tokenbaton-hook")))
            line["hooks"] = {ev: [{"hooks": [{"type": "command", "command": hook + ev}]}] for ev in
                             ("Stop", "Notification", "UserPromptSubmit", "PostToolUse", "SessionEnd")}
            if os.environ.get("TOKENBATON_ALTSCREEN") != "1":     # the normal screen keeps real scrollback
                env["CLAUDE_CODE_DISABLE_ALTERNATE_SCREEN"] = "1"
        console, stop, self.auto = Console(), threading.Event(), None
        auto_file(take=True)        # one left by a window that had this pid
        self.launched = time.time()
        proc = subprocess.Popen(claude_cmd() + ["--settings", json.dumps(line)] + args, env=env)
        t = threading.Thread(target=self.watch, args=(proc, stop), daemon=True)
        t.start()
        rc = wait_quietly(proc)
        stop.set()
        t.join(30)
        self.auto = self.auto or auto_file(take=True)
        if self.auto:
            try:                    # an ended Claude can't remove its own record
                os.unlink(os.path.join(BASE, "sessions", "%d.json" % proc.pid))
            except OSError:
                pass
        console.restore(bool(self.auto))
        return rc

    def wait_room(self, name):
        """No account has room: look again after a while, or as soon as a reset passes. False: quit."""
        delay = WAIT_MIN
        while True:
            now, d, r = time.time(), delay, next_reset()
            if r:
                d = min(d, r + 20 - now)
            d = max(d, 10)
            a = ask("\r\x1b[Ktokenbaton: waiting for an account with room for %s; next check %s · [Enter] check now, "
                    "q to quit: " % (name, time.strftime("%H:%M", time.localtime(now + d))), d)
            if a and a.startswith("q"):
                return None
            best = ranked()
            if best:
                say("")
                return best[0]
            delay = min(delay * 2 + random.randrange(30), WAIT_MAX)

    def run(self, args):
        args = resume_from(args)
        if args and args[0].isdigit() and 1 <= int(args[0]) <= COUNT:
            self.profile = int(args.pop(0))
        else:
            best = ranked() if os.environ.get("TOKENBATON_START") != "last" else []
            self.profile = best[0] if best else ctl.current() or 1
        if not 1 <= self.profile <= COUNT:
            self.profile = 1
        if not logged_in(self.profile):
            best = ranked((self.profile,))
            if best:
                say("tokenbaton: account %d isn't logged in (tokenbaton login %d); starting on account %d" % (
                    self.profile, self.profile, best[0]))
                self.profile = best[0]
        chosen = any(a in ("-c", "--continue", "-r", "--resume", "--session-id")
                     or a.startswith(("--resume=", "--session-id=")) for a in args)
        if not chosen:
            self.sid = str(uuid.uuid4())
            args = ["--session-id", self.sid] + args
        self.launch(args)
        while True:
            sid = resolve_session(self.sid, (self.started / 1000) or self.t0)
            name, auto, waited = (sid or "")[:8], self.auto, 0
            say("")
            if auto:
                why, status = auto
                if why == "login":
                    say("tokenbaton: account %d's login has ended (tokenbaton login %d); switching %s automatically"
                        % (self.profile, self.profile, name))
                else:
                    say("tokenbaton: account %d is at %d%% usage; switching %s automatically" % (
                        self.profile, why, name))
            else:
                why, status = None, ""
                if ask("tokenbaton: [Enter] continue %s on next account, q to quit: " % name).startswith("q"):
                    return 0
            best = ranked((self.profile,))
            if best:
                to = best[0]
            else:
                say("tokenbaton: no other logged-in profile with usage below %d%%" % (SWITCH_AT - MIN_ROOM))
                t = time.time()
                to = self.wait_room(name)
                waited = int(time.time() - t)
                if to is None:
                    return 0
            row = {"t": int(time.time()), "sid": sid or "", "from": str(self.profile), "to": str(to),
                   "auto": bool(auto), "was": status, "window": os.getpid(), "waited": waited}
            if why == "login":
                row["why"] = "login"
            try:
                with open(os.path.join(ACC, "switches.jsonl"), "a", encoding="utf-8") as f:
                    f.write(json.dumps(row, separators=(",", ":")) + "\n")
            except OSError:
                pass
            self.profile = to
            if not sid:             # nothing was said yet: --continue would grab some other conversation here
                self.sid = str(uuid.uuid4())
                self.launch(["--session-id", self.sid])
                continue
            self.sid = sid
            args = ["--resume", sid]
            if auto and status in ("shell", "agents"):
                args.append(TASKS_MSG)
            elif auto and last_reply(transcript(sid)).get("error") in ("rate_limit", "authentication_failed"):
                args.append("continue")
            self.launch(args)


def auto_file(take=False):
    """baton ended this window's Claude to move it (limit_move in bin/tokenbaton-board-web), and left why in
    go.<this pid>.auto: "<account> <percent or login> <status>", as in bin/tokenbaton. (usage or "login", status) or None"""
    path = os.path.join(ACC, "go.%d.auto" % os.getpid())
    try:
        with open(path, encoding="utf-8") as f:
            _, why, status = f.read().split()
        if take:
            os.unlink(path)
        return ("login" if why == "login" else int(why)), status
    except (OSError, ValueError):
        return None


def end_tree(proc):
    """End Claude and what it started. Windows can't ask a console program to stop politely, which is why this
    only ever happens between turns, with the transcript already on disk."""
    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if proc.poll() is None:
        try:
            proc.kill()
        except OSError:
            pass


def statusline_cmd():
    """Claude Code runs this in Git Bash, or PowerShell without it: forward slashes suit both. A quoted program needs
    PowerShell's & and bash rejects that, so a path with spaces is given in its short form instead."""
    def plain(p):
        if " " in p:
            buf = ctypes.create_unicode_buffer(1024)
            if ctypes.windll.kernel32.GetShortPathNameW(p, buf, 1024):
                p = buf.value
        return p.replace("\\", "/")
    return "%s -X utf8 -IS '%s'" % (plain(sys.executable), plain(os.path.join(BIN, "tokenbaton-statusline")))


# ---------------------------------------------------------------- commands

def cmd_pick(args):
    skip = ()
    if "--not" in args[:-1]:
        skip = tuple(int(x) for x in args[args.index("--not") + 1].split(",") if x.isdigit())
    best = ranked(skip)
    if "--json" in args:
        print(json.dumps({"account": best[0], "usage": usage(best[0])} if best else
                         {"account": None, "next_reset": next_reset()}, separators=(",", ":")))
    elif best:
        print(best[0])
    else:
        say("tokenbaton: no logged-in account has room")
    return 0 if best else 1


def cmd_exec(args):
    global SWITCH_AT
    best = ranked()
    if not best and SWITCH_AT != 99:
        say("tokenbaton-exec: every account is past TOKENBATON_SWITCH_AT=%d; trying up to 99%%" % SWITCH_AT)
        SWITCH_AT = 99
        best = ranked()
    env = dict(os.environ)
    if best:
        env = profile_env(best[0])
    elif os.environ.get("TOKENBATON_FALLBACK_DEFAULT") == "1":
        say("tokenbaton-exec: no account has room; running on the default profile (TOKENBATON_FALLBACK_DEFAULT=1)")
    else:
        # the shape callers already read as a usage limit, so they hold until the reset
        t = time.gmtime(next_reset() or time.time() + 3600)
        say("tokenbaton: You've hit your usage limit on every account · resets %d:%02d%s (UTC)" % (
            t.tm_hour % 12 or 12, t.tm_min, "am" if t.tm_hour < 12 else "pm"))
        return 1
    return wait_quietly(subprocess.Popen(claude_cmd() + args, env=env))


def load_bin(name):
    """one of the programs in bin/ as a module"""
    l = importlib.machinery.SourceFileLoader(name.replace("-", "_"), os.path.join(os.path.dirname(os.path.realpath(__file__)), name))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(l.name, l))
    l.exec_module(m)
    return m


def codex_exe():
    """Codex's own program. npm puts a .cmd in front of it: cmd.exe would cut a prompt at its first line break, and the
    process has to be called codex for baton to know it"""
    p = shutil.which(os.environ.get("TOKENBATON_CODEX_BIN") or "codex")
    if not p or p.lower().endswith(".exe"):
        return p
    pkg = os.path.join(os.path.dirname(os.path.realpath(p)), "node_modules", "@openai", "codex")
    for pat in ("node_modules/@openai/codex-win32-*/vendor/*/bin/codex.exe", "node_modules/@openai/codex-win32-*/vendor/*/codex/codex.exe",
                "vendor/*/bin/codex.exe", "vendor/*/codex/codex.exe"):
        for f in sorted(glob.glob(os.path.join(glob.escape(pkg), pat))):
            return f
    return None


def cmd_codex(which, rest):
    """tokenbaton codex[:N] [--model M] [--resume ID] [prompt...]: Codex in this terminal, on that account or the best one
    with room, in its bypass mode, as bin/tokenbaton-agent does elsewhere. Two things differ on Windows. It runs on the
    account's own home, not on one of links: SQLite would keep its journal beside the link, and a second Codex could then
    damage the shared databases. And it gets no hook or brief of baton's: they are about messages between sessions, which
    don't exist here."""
    agent = load_bin("tokenbaton-agent")
    H, words, model, resume, i = agent.H, [], None, None, 0
    while i < len(rest):
        if rest[i] in ("--model", "-m") and i + 1 < len(rest):
            model = rest[i + 1]; i += 2
        elif rest[i] in ("--resume", "-r") and i + 1 < len(rest):
            resume = rest[i + 1]; i += 2
        else:
            words.append(rest[i]); i += 1
    exe = codex_exe()
    if not exe:
        say("tokenbaton: Codex is not installed here (npm install -g @openai/codex)")
        return 127
    if ":" in which:
        acct = H.account(which)
    else:
        best = H.ranked("codex")
        acct = best[0] if best else H.account("codex:1")
        if not best and acct and acct.logged_in:
            say("tokenbaton: no Codex account has room; starting on codex:1")
    if not acct or not acct.logged_in:
        say("tokenbaton: %s is not logged in: run  codex login" % (acct.id if acct else which))
        return 1
    say("tokenbaton: %s, bypass mode: no approvals, no sandbox" % acct.id)
    prompt = " ".join(words).strip()
    argv = [exe, *(["resume", resume] if resume else []), *agent.CODEX_FLAGS, *(["-m", model] if model else []), *([prompt] if prompt else [])]
    if len(subprocess.list2cmdline(argv)) > 32000:
        say("tokenbaton: the prompt is too long for a Windows command line (about 32,000 characters at most)")
        return 1
    env, pkg = dict(os.environ, CODEX_HOME=acct.home), exe.replace("\\", "/").split("/node_modules/@openai/codex/")[0]
    if pkg != exe.replace("\\", "/"):                                     # what npm's starter tells it
        env.update(CODEX_MANAGED_BY_NPM="1", CODEX_MANAGED_PACKAGE_ROOT=os.path.join(pkg, "node_modules", "@openai", "codex"))
        tools = os.path.join(os.path.dirname(os.path.dirname(exe)), "codex-path")
        if os.path.isdir(tools):
            env["PATH"] = tools + os.pathsep + env.get("PATH", "")
    return wait_quietly(subprocess.Popen(argv, env=env))


def cmd_timer(acc, cmd):
    """What the scheduled task runs, under pythonw: the command with no window, its output in the log."""
    with open(os.path.join(acc, "timer.json"), encoding="utf-8") as f:
        env = dict(os.environ, **json.load(f))
    py = os.path.join(os.path.dirname(sys.executable), "python.exe")
    with open(os.path.join(acc, cmd + ".log"), "ab") as out:
        return subprocess.call([py, "-X", "utf8", os.path.realpath(__file__), cmd], env=env, stdout=out, stderr=out,
                               stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)


def cmd_shims(args):
    d = os.path.abspath(args[0]) if args else os.path.join(HOME, ".local", "bin")
    os.makedirs(d, exist_ok=True)
    for name, sub in (("tokenbaton", ""), ("tokenbaton-exec", " exec"), ("baton", " board")):
        path = os.path.join(d, name + ".cmd")
        with open(path, "w", encoding="utf-8", newline="\r\n") as f:
            f.write('@"%s" -X utf8 "%s"%s %%*\n' % (sys.executable, os.path.realpath(__file__), sub))
        print("wrote " + path)
    if os.path.normcase(d) not in (os.path.normcase(p.rstrip("\\/")) for p in os.environ["PATH"].split(os.pathsep)):
        print("%s is not on your PATH yet; add it to run tokenbaton by name" % d)
    return 0


def main(args):
    cmd, rest = (args[0], args[1:]) if args else ("", [])
    if cmd == "--timer":            # its state folder is an argument, not ACC
        return cmd_timer(rest[0], rest[1])
    os.makedirs(ACC, exist_ok=True)
    if cmd == "board":
        import board_win
        return board_win.main(rest)
    if cmd == "codex" or cmd.startswith("codex:"):
        return cmd_codex(cmd, rest)
    if cmd in ("pi", "rewatch") or cmd.startswith("pi:") or "--harness" in args[:2]:
        say("tokenbaton: '%s' isn't available on native Windows; use WSL for it" % cmd)
        return 2
    if cmd in ("status", "keepalive", "prime", "login"):
        return ctl.main(["tokenbaton"] + args)
    if cmd == "--pick":
        return cmd_pick(rest)
    if cmd == "exec":
        return cmd_exec(rest)
    if cmd == "install-shims":
        return cmd_shims(rest)
    if cmd == "--profile":
        return run_profile(int(rest[0]), rest[1:])
    for f in glob.glob(os.path.join(glob.escape(ACC), "*.tmp")):       # left by an interrupted write
        try:
            if time.time() - os.path.getmtime(f) > 600:
                os.unlink(f)
        except OSError:
            pass
    try:
        return Window().run(args)
    except (EOFError, KeyboardInterrupt):
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
