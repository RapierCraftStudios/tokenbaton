#!/usr/bin/env python3
"""The board's terminals on Windows: ConPTY panes that outlive the board, answering the tmux commands baton uses.

  panehost.py serve [-L NAME]            hold the panes (started by the board, or by `ensure`)
  panehost.py ensure [-L NAME]           start it unless it runs
  panehost.py [-L NAME] COMMAND ...      one tmux command, e.g. list-panes -a, capture-pane -p -t %1, kill-server

One process per NAME ("default" without -L), reached over a named pipe with a key only this user can read
($TOKENBATON_HOME/panehost.key). Not tmux: windows have one pane, nothing attaches, and only what baton asks for is here.
The shell is Git Bash ($BATON_SHELL overrides it), because baton types bash commands. Needs pywinpty.
Test: tests/winboard.py."""
import hashlib, json, os, re, secrets, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from multiprocessing import AuthenticationError
from multiprocessing.connection import Client, Listener
import winproc

ACC = os.environ.get("TOKENBATON_HOME") or os.path.join(os.path.expanduser("~"), ".tokenbaton")
KEY_F = os.path.join(ACC, "panehost.key")
SIZE = (160, 48)                          # a window no panel holds
SHELLS = {"bash", "sh", "zsh", "fish", "dash"}
QUIET = {"conhost", "OpenConsole", "winpty-agent"}
MARKS = re.compile(r"^(TMUX|TMUX_PANE|BATON_TMUX|CLAUDECODE|CLAUDE_CODE_.*|CLAUDE_CONFIG_DIR|CLAUDE_PID|CLAUDE_EFFORT|AI_AGENT|"
                   r"TOKENBATON_(?!HOME$).*|SHLVL|MSYS.*|MINGW_.*|CHERE_INVOKING|PWD|OLDPWD|TERM_PROGRAM.*|WT_.*|GIT_EDITOR|NO_COLOR)$")


def address(name):
    """one pipe per name and state folder, so a second board with its own $TOKENBATON_HOME has its own panes"""
    home = hashlib.sha256(os.path.normcase(os.path.abspath(ACC)).replace("/", "\\").encode()).hexdigest()[:12]
    return rf"\\.\pipe\baton-panes-{home}-{re.sub(r'[^A-Za-z0-9_.-]', '_', name)}"


def key():
    try:
        with open(KEY_F, "rb") as f:
            k = f.read().strip()
        if len(k) >= 32:
            return k
    except OSError:
        pass
    os.makedirs(ACC, exist_ok=True)
    tmp = f"{KEY_F}.{os.getpid()}"
    with open(tmp, "wb") as f:
        f.write(secrets.token_hex(32).encode())
    try:
        os.rename(tmp, KEY_F)             # fails when another process made it first: that one counts
    except OSError:
        os.unlink(tmp)
    with open(KEY_F, "rb") as f:
        return f.read().strip()


# ── asking ──────────────────────────────────────────────────────────────────
_conns = threading.local()


def call(args, stdin="", name="default"):
    """(returncode, stdout, stderr) of a tmux command, over a connection this thread keeps"""
    msg = json.dumps({"args": [str(a) for a in args], "stdin": stdin}).encode("utf-8", "surrogatepass")
    pool = _conns.__dict__.setdefault("c", {})
    for fresh in (False, True):
        c = pool.pop(name, None)
        try:
            if c is None:
                c, fresh = Client(address(name), authkey=key()), True
            c.send_bytes(msg)
            r = json.loads(c.recv_bytes())
            pool[name] = c
            return r["rc"], r["out"], r["err"]
        except (OSError, EOFError, ValueError, AuthenticationError) as ex:
            if c is not None:
                try:
                    c.close()
                except OSError:
                    pass
            # a kept connection to a host that has gone: once more. A new one that failed: no host
            if fresh:
                return 1, "", f"no server running on {name} ({ex.__class__.__name__})\n"
    return 1, "", "no server running\n"


def ensure(name="default", wait=15):
    """'' once a host answers, else why not"""
    if call(["display-message", "-p", "#{pid}"], name=name)[0] == 0:
        return ""
    log = open(os.path.join(ACC, f"panehost-{name}.log"), "a", encoding="utf-8")
    flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    cmd = [sys.executable, "-X", "utf8", os.path.join(HERE, "panehost.py"), "serve", "-L", name]
    with log:
        for extra in (subprocess.CREATE_BREAKAWAY_FROM_JOB, 0):       # out of a terminal's job, where the job allows it
            try:
                p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=flags | extra,
                                     cwd=os.path.expanduser("~"), close_fds=True)
                break
            except PermissionError:
                continue
        else:
            return "Windows refused to start the pane host"
    end = time.time() + wait
    while time.time() < end:
        if call(["display-message", "-p", "#{pid}"], name=name)[0] == 0:
            return ""
        if p.poll() is not None and p.returncode:
            return f"the pane host ended at once, see {log.name}"
        time.sleep(0.1)
    return "the pane host didn't answer"


# ── keys ────────────────────────────────────────────────────────────────────
CURSOR = {"Up": "A", "Down": "B", "Right": "C", "Left": "D", "Home": "H", "End": "F"}
TILDE = {"IC": 2, "Insert": 2, "DC": 3, "Delete": 3, "PPage": 5, "PageUp": 5, "PgUp": 5, "NPage": 6, "PageDown": 6, "PgDn": 6,
         "F5": 15, "F6": 17, "F7": 18, "F8": 19, "F9": 20, "F10": 21, "F11": 23, "F12": 24}
FN = {"F1": "P", "F2": "Q", "F3": "R", "F4": "S"}
PLAIN = {"Enter": "\r", "Escape": "\x1b", "Tab": "\t", "Space": " ", "BSpace": "\x7f"}


def keycode(k, app=False):
    """what a tmux key name sends, or None when it is no key name (tmux then types it as text)"""
    mods, base = "", k
    while len(base) > 2 and base[1] == "-" and base[0] in "CMS":
        mods += base[0]; base = base[2:]
    if base == "BTab":
        return "\x1b[Z"
    m = 1 + ("S" in mods) + 2 * ("M" in mods) + 4 * ("C" in mods)
    if base in CURSOR:
        return f"\x1b[1;{m}{CURSOR[base]}" if m > 1 else ("\x1bO" if app else "\x1b[") + CURSOR[base]
    if base in TILDE:
        return f"\x1b[{TILDE[base]}{f';{m}' if m > 1 else ''}~"
    if base in FN:
        return f"\x1b[1;{m}{FN[base]}" if m > 1 else "\x1bO" + FN[base]
    if base == "Tab" and "S" in mods:
        return "\x1b[Z"
    if base == "Enter" and mods:
        return "\x1b\r" if "M" in mods or "S" in mods else "\n"
    s = PLAIN.get(base, base if len(base) == 1 else None)
    if s is None or not mods and base not in PLAIN and len(base) != 1:
        return None
    if "S" in mods and len(base) == 1:
        s = s.upper()
    if "C" in mods:
        c = s.upper()
        if base == "BSpace":
            s = "\x08"
        elif c == "?":
            s = "\x7f"
        elif c == " " or "@" <= c <= "_":
            s = chr(ord(c) & 0x1F)
    return ("\x1b" if "M" in mods else "") + s


# ── panes ───────────────────────────────────────────────────────────────────
def shell():
    s = os.environ.get("BATON_SHELL")
    if s:
        return s
    git = [os.path.join(os.environ.get(v, ""), "Git") for v in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")]
    git.append(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Git"))
    for g in git:
        p = os.path.join(g, "usr", "bin", "bash.exe")
        if os.path.isfile(p):
            return p
    raise CmdError("no Git Bash found: install Git for Windows, or set BATON_SHELL")


class CmdError(Exception):
    pass


class Pane:
    def __init__(self, host, num, session, index, cwd, name, size):
        import winpty
        from vt import Screen
        self.id, self.session, self.index, self.name, self.start = f"%{num}", session, index, name, cwd
        self.lock, self.wlock, self.dead = threading.RLock(), threading.Lock(), False
        self.active, self.made, self._cwd = time.time(), time.time(), (0.0, cwd)
        self.replies = []
        self.scr = Screen(*size, reply=self.replies.append)
        self.pty = winpty.PTY(*size, backend=winpty.Backend.ConPTY)
        env = {k: v for k, v in os.environ.items() if not MARKS.match(k)}
        env.update(TMUX_PANE=self.id, BATON_TMUX=f"{host.sock},{os.getpid()},0", TERM="xterm-256color", COLORTERM="truecolor",
                   MSYSTEM="MINGW64", CHERE_INVOKING="1", TOKENBATON_HOME=ACC, BATON_PYTHON=sys.executable.replace("\\", "/"))
        sh, root = shell(), os.path.dirname(os.path.dirname(os.path.dirname(shell())))
        if winproc_base(sh) in SHELLS:                           # what Git's /etc/profile would add, without running it
            env["PATH"] = os.pathsep.join([os.path.join(root, "mingw64", "bin"), os.path.join(root, "usr", "bin"), env.get("PATH", "")])
        rc = os.path.join(HERE, "win", "panerc.sh").replace("\\", "/")
        self.pty.spawn(sh, cmdline=f' --rcfile "{rc}" -i' if winproc_base(sh) in SHELLS else None, cwd=cwd,
                       env="\0".join(f"{k}={v}" for k, v in env.items()) + "\0")
        self.pid = self.pty.pid
        self.host = host
        threading.Thread(target=self.reader, name=f"pane {self.id}", daemon=True).start()

    def reader(self):
        try:
            while True:
                s = self.pty.read(blocking=True)
                if not s:
                    if not self.pty.isalive():
                        break
                    time.sleep(0.01)
                    continue
                with self.lock:
                    try:
                        self.scr.feed(s)
                    except Exception as ex:                      # one odd sequence must not end the pane
                        print(f"{self.id}: {ex!r} in {s[:80]!r}", file=sys.stderr, flush=True)
                    self.active = time.time()
                    out, self.replies[:] = "".join(self.replies), []
                if out:
                    self.write(out)
        except Exception as ex:
            if self.pty.isalive():
                print(f"{self.id}: reading stopped: {ex!r}", file=sys.stderr, flush=True)
        self.dead = True
        self.host.drop(self)

    def write(self, s):
        with self.wlock:
            for i in range(0, len(s), 2048):
                self.pty.write(s[i:i + 2048])

    def resize(self, w, h):
        with self.lock:
            if (w, h) != (self.scr.cols, self.scr.rows):
                self.pty.set_size(w, h)
                self.scr.resize(w, h)
                self.active = time.time()

    def settled(self, wait=8.0):
        """until the shell has shown its prompt: keys typed before that would be echoed twice"""
        end = time.time() + wait
        while time.time() < end and not self.dead:
            with self.lock:
                quiet = time.time() - self.active > 0.15 and any(self.scr.line(r) for r in self.scr.lines)
            if quiet:
                return
            time.sleep(0.03)

    def foreground(self):
        """(pid, name) of what runs in front: the newest thing the shell started, past the shells in between"""
        p, nm = self.pid, winproc_base(shell())
        for _ in range(8):
            ks = [k for k in winproc.children(p) if winproc.name(k) not in QUIET]
            if not ks:
                break
            p = max(ks, key=winproc.created)
            nm = winproc.name(p)
            if nm not in SHELLS:
                break
        return p, nm

    def cwd(self):
        t, d = self._cwd
        if time.time() - t < 2:
            return d
        p, nm = self.foreground()
        if nm in SHELLS:                                         # Git Bash says where it is in its title only
            m = re.search(r"/([a-zA-Z])(/.*|)$", self.scr.title)
            d = f"{m[1].upper()}:{m[2] or '/'}".replace("/", "\\") if m else d
            if not os.path.isdir(d):
                d = self.start
        else:
            d = winproc.cwd(p) or d
        d = d.replace("\\", "/")
        self._cwd = (time.time(), d)
        return d

    def kill(self):
        for p in [self.pid, *winproc.tree(self.pid)][::-1]:
            winproc.terminate(p)
        self.dead = True
        self.host.drop(self)


def winproc_base(p):
    b = os.path.basename(p)
    return b[:-4] if b.lower().endswith(".exe") else b


class Host:
    def __init__(self, name):
        self.name, self.sock, self.start = name, f"winpanes/{name}", int(time.time())
        self.lock, self.panes, self.sessions, self.bufs, self.opts, self.n = threading.RLock(), {}, {"0"}, {}, {}, 0
        self.stop = threading.Event()

    def drop(self, p):
        with self.lock:
            self.panes.pop(p.id, None)

    def all(self):
        with self.lock:
            return sorted(self.panes.values(), key=lambda p: (p.session, p.index))

    def pane(self, t):
        with self.lock:
            if t and t.startswith("%"):
                if t in self.panes:
                    return self.panes[t]
                raise CmdError(f"can't find pane: {t}")
            ps = self.all()
            s, _, win = (t or "").partition(":")
            for p in ps:
                if (not s or p.session == s) and (not win or win.split(".")[0] in (str(p.index), p.name)):
                    return p
        raise CmdError(f"can't find window: {t}" if t else "no current pane")

    def fmt(self, f, p=None, session=None):
        def one(m):
            b, k = m[1], m[2]
            v = self.var(k, p, session)
            return v.rstrip("/").rsplit("/", 1)[-1] or v if b else v
        return re.sub(r"#\{(b:)?([a-z_@-]+)\}", one, f)

    def var(self, k, p, session):
        if k == "pid":
            return str(os.getpid())
        if k == "start_time":
            return str(self.start)
        if k == "socket_path":
            return self.sock
        if k == "session_name":
            return p.session if p else session or "0"
        if not p:
            return ""
        s = p.scr
        v = {"pane_id": lambda: p.id, "pane_pid": lambda: p.pid, "pane_index": lambda: 0, "window_index": lambda: p.index,
             "window_id": lambda: "@" + p.id[1:], "window_name": lambda: p.name or p.foreground()[1], "window_panes": lambda: 1,
             "pane_width": lambda: s.cols, "window_width": lambda: s.cols, "pane_height": lambda: s.rows,
             "window_height": lambda: s.rows, "cursor_x": lambda: s.x, "cursor_y": lambda: s.y,
             "history_size": lambda: len(s.history), "alternate_on": lambda: int(s.alt), "mouse_sgr_flag": lambda: int(s.mouse),
             "pane_in_mode": lambda: 0, "pane_dead": lambda: int(p.dead), "window_activity": lambda: int(p.active),
             "pane_current_path": p.cwd, "pane_current_command": lambda: p.foreground()[1], "pane_title": lambda: s.title}.get(k)
        return str(v()) if v else ""

    # ── commands ──
    def run(self, args, stdin=""):
        out, cmds, cur = [], [], []
        for a in args:
            if a == ";":
                cmds.append(cur); cur = []
            elif a.endswith("\\;"):
                cur.append(a[:-2] + ";")
            elif a.endswith(";"):
                cur.append(a[:-1]); cmds.append(cur); cur = []
            else:
                cur.append(a)
        for c in [*cmds, cur]:
            if not c:
                continue
            f = getattr(self, "do_" + ALIAS.get(c[0], c[0]).replace("-", "_"), None)
            try:
                if not f:
                    raise CmdError(f"unknown command: {c[0]}")
                o, rest = opts(c[1:], FLAGS.get(ALIAS.get(c[0], c[0]), ""))
                r = f(o, rest, stdin)
                if r:
                    out.append(r if r.endswith("\n") else r + "\n")
            except CmdError as ex:
                return 1, "".join(out), f"{ex}\n"
        return 0, "".join(out), ""

    def do_list_sessions(self, o, a, _):
        return "\n".join(self.fmt(o.get("F", "#{session_name}"), session=s) for s in sorted(self.sessions))

    def do_new_session(self, o, a, _):
        self.sessions.add(o.get("s", "0"))

    def do_list_panes(self, o, a, _):
        ps = self.all() if "a" in o else [self.pane(o.get("t"))]
        return "\n".join(self.locked(p, o.get("F", "#{pane_id} #{pane_current_path}")) for p in ps)

    def locked(self, p, f):
        if "current" in f or "window_name" in f:                 # looked up before the lock: they walk the process list
            p.cwd()
        with p.lock:
            return self.fmt(f, p)

    def do_list_clients(self, o, a, _):
        return ""

    def do_display_message(self, o, a, _):
        f = a[0] if a else o.get("F", "")
        if "t" not in o and not self.panes:
            return self.fmt(f) + "\n"
        return self.locked(self.pane(o.get("t")), f) + "\n"

    def do_capture_pane(self, o, a, _):
        p = self.pane(o.get("t"))
        n = lambda k: None if k not in o else "-" if o[k] == "-" else int(o[k])
        with p.lock:
            return p.scr.capture(n("S"), n("E"), "e" in o, "J" in o)

    def do_send_keys(self, o, a, _):
        p = self.pane(o.get("t"))
        app = 1 in p.scr.modes
        if "l" in o:
            s = " ".join(a) if len(a) > 1 else "".join(a)
            keys = [s.replace("\n", "\r")]
        else:
            keys = [c if (c := keycode(k, app)) is not None else k for k in a]
        n = max(1, min(int(o.get("N", 1)), 10000))
        for k in keys * n if len(keys) == 1 and len(keys[0]) > 1 and keys[0][0] == "\x1b" else ["".join(keys) * n]:
            if k:
                p.write(k)

    def do_load_buffer(self, o, a, stdin):
        self.bufs[o.get("b", "")] = stdin

    def do_delete_buffer(self, o, a, _):
        self.bufs.pop(o.get("b", ""), None)

    def do_paste_buffer(self, o, a, _):
        p, b = self.pane(o.get("t")), o.get("b", "")
        if b not in self.bufs:
            raise CmdError(f"no buffer {b}")
        s = self.bufs.pop(b) if "d" in o else self.bufs[b]
        s = s.replace("\r\n", "\n").replace("\n", "\r")
        p.write(f"\x1b[200~{s.replace(chr(27), '')}\x1b[201~" if "p" in o and 2004 in p.scr.modes else s)

    def do_new_window(self, o, a, _):
        s = o.get("t", "0").split(":")[0] or "0"
        if s not in self.sessions:
            raise CmdError(f"can't find session: {s}")
        d = o.get("c") or os.path.expanduser("~")
        if not os.path.isdir(d):
            raise CmdError(f"no such folder: {d}")
        with self.lock:
            used = {p.index for p in self.panes.values() if p.session == s}
            self.n += 1
            p = Pane(self, self.n, s, next(i for i in range(len(used) + 1) if i not in used), os.path.abspath(d), o.get("n", ""), SIZE)
            self.panes[p.id] = p
        p.settled()
        return self.locked(p, o.get("F", "#{session_name}:#{window_index}.0")) if "P" in o else ""

    def do_resize_window(self, o, a, _):
        p = self.pane(o.get("t"))
        w, h = (SIZE if "A" in o else (p.scr.cols, p.scr.rows))
        p.resize(max(2, min(500, int(o.get("x", w)))), max(2, min(300, int(o.get("y", h)))))

    def do_kill_pane(self, o, a, _):
        self.pane(o.get("t")).kill()

    do_kill_window = do_kill_pane

    def do_rename_window(self, o, a, _):
        self.pane(o.get("t")).name = a[0] if a else ""

    def do_set_option(self, o, a, _):
        if len(a) > 1 and "u" not in o:
            self.opts[a[0]] = a[1]

    def do_show_options(self, o, a, _):
        return self.opts.get(a[0], "") if a else ""

    def do_select_window(self, o, a, _):                          # nothing attaches, so there is nothing to bring forward
        self.pane(o.get("t"))

    do_select_pane = do_switch_client = do_select_window

    def do_bind_key(self, o, a, _):
        return ""

    def do_kill_server(self, o, a, _):
        for p in self.all():
            p.kill()
        self.stop.set()

    def serve_one(self, c):
        try:
            while True:
                m = json.loads(c.recv_bytes().decode("utf-8", "surrogatepass"))
                try:
                    rc, out, err = self.run(m["args"], m.get("stdin") or "")
                except Exception as ex:
                    print(f"{m['args'][:3]}: {ex!r}", file=sys.stderr, flush=True)
                    rc, out, err = 1, "", f"{ex}\n"
                c.send_bytes(json.dumps({"rc": rc, "out": out, "err": err}).encode("utf-8", "surrogatepass"))
        except (OSError, EOFError, ValueError):
            pass
        finally:
            c.close()

    def serve(self):
        import winpty                                            # missing: said at once, not at the first window
        srv = Listener(address(self.name), authkey=key(), backlog=16)

        def loop():
            while True:
                try:
                    c = srv.accept()
                except (OSError, EOFError, AuthenticationError) as ex:
                    print("accept:", repr(ex), file=sys.stderr, flush=True)
                    time.sleep(0.05)
                    continue
                threading.Thread(target=self.serve_one, args=(c,), daemon=True).start()
        for _ in range(3):
            threading.Thread(target=loop, daemon=True).start()
        print(f"{time.strftime('%F %T')} pane host {self.name} pid {os.getpid()}", flush=True)
        self.stop.wait()
        time.sleep(0.2)                                          # the answer to kill-server goes out first
        os._exit(0)


ALIAS = {"display": "display-message", "set": "set-option", "show": "show-options", "bind": "bind-key", "ls": "list-sessions",
         "lsp": "list-panes", "send": "send-keys", "neww": "new-window", "new": "new-session"}
FLAGS = {"list-sessions": "F", "list-panes": "Ft", "list-clients": "Ft", "display-message": "tcF", "capture-pane": "tSEb",
         "send-keys": "tN", "load-buffer": "b", "delete-buffer": "b", "paste-buffer": "bt", "new-window": "Ftcn",
         "new-session": "sxycnF", "resize-window": "txy", "kill-window": "t", "kill-pane": "t", "rename-window": "t",
         "set-option": "t", "show-options": "t", "select-window": "t", "select-pane": "t", "switch-client": "tc", "bind-key": "T"}


def opts(a, valued):
    """({flag: value or ''}, the rest), read as getopt does: -gqv, -t%1, "--" ends them, and so does the first word"""
    o, i = {}, 0
    while i < len(a) and len(a[i]) > 1 and a[i][0] == "-":
        if a[i] == "--":
            i += 1
            break
        for j, ch in enumerate(a[i][1:], 1):
            if ch in valued:
                v = a[i][j + 1:]
                if not v:
                    i += 1
                    if i >= len(a):
                        raise CmdError(f"-{ch} needs a value")
                    v = a[i]
                o[ch] = v
                break
            o[ch] = ""
        i += 1
    return o, a[i:]


def main(a):
    name, verb = "default", ""
    if a and a[0] in ("serve", "ensure"):
        verb, a = a[0], a[1:]
    if len(a) > 1 and a[0] == "-L":
        name, a = a[1], a[2:]
    if verb == "serve":
        Host(name).serve()
    elif verb == "ensure":
        sys.exit(ensure(name) or 0)
    elif not a:
        sys.exit(__doc__)
    else:
        rc, out, err = call(a, sys.stdin.read() if "load-buffer" in a else "", name)
        sys.stdout.write(out); sys.stderr.write(err)
        sys.exit(rc)


if __name__ == "__main__":
    main(sys.argv[1:])
