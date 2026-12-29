"""Lets the board (written for Linux and tmux) run natively on Windows. Imported first by tokenbaton-board; does nothing
elsewhere.

What it stands in for, in this process only:
  tmux            subprocess calls to `tmux` go to bin/panehost.py, over a kept connection instead of a new process
  /proc           the files the board reads there, answered from bin/winproc.py
  signals         os.kill: on Windows signal 0 is Ctrl+C and anything else ends the process, so "is it alive?" is asked
                  another way, TERM and KILL end it, and the rest are refused
  paths           "/" everywhere ("C:/Users/me/x"), which Windows takes and the board's and the page's path rules expect
  scripts         files with a #! line start through Git Bash, or this Python with these stand-ins; nice and ionice become
                  a priority class
Not here: messages between sessions and owner pairing (Unix sockets that say who is calling)."""
import sys

WIN = sys.platform == "win32"


def install():
    import builtins, errno, hashlib, importlib.util, io, ntpath, os, re, signal, subprocess, time, types
    import panehost, winproc

    # ── modules and names Windows' Python lacks ──
    def stub(name, **kw):
        if name not in sys.modules:
            try:
                __import__(name)
            except ImportError:
                m = sys.modules[name] = types.ModuleType(name)
                m.__dict__.update(kw)
    sys.modules.pop("curses", None)
    stub("curses", error=type("error", (Exception,), {}))

    def flock(f, op):
        import msvcrt
        fd = f if isinstance(f, int) else f.fileno()
        at = os.lseek(fd, 0, os.SEEK_CUR)
        try:
            while True:
                os.lseek(fd, 0x7FFFFFF0, os.SEEK_SET)              # a byte past any content: locking must not block reading
                try:
                    msvcrt.locking(fd, msvcrt.LK_UNLCK if op & 8 else msvcrt.LK_NBLCK, 1)
                    return
                except OSError:
                    if op & 8:
                        return
                    if op & 4:
                        raise BlockingIOError(errno.EWOULDBLOCK, "locked") from None
                    time.sleep(0.02)
        finally:
            os.lseek(fd, at, os.SEEK_SET)
    stub("fcntl", flock=flock, LOCK_SH=1, LOCK_EX=2, LOCK_NB=4, LOCK_UN=8)
    os.getuid = os.geteuid = lambda: 1000
    os.sysconf = lambda k: {"SC_CLK_TCK": 100, "SC_PAGE_SIZE": 4096}.get(k, -1)
    os.getloadavg = lambda: (0.0, 0.0, 0.0)
    for n, v in (("SIGKILL", 9), ("SIGUSR1", 10), ("SIGUSR2", 12), ("SIGHUP", 1)):
        if not hasattr(signal, n):
            setattr(signal, n, v)

    def kill(pid, sig):
        if not winproc.alive(pid):
            raise ProcessLookupError(errno.ESRCH, "no such process")
        if sig == 0:
            return
        if sig not in (signal.SIGTERM, signal.SIGKILL):
            raise OSError(errno.ENOSYS, "Windows has no such signal")
        if not winproc.terminate(pid):
            raise PermissionError(errno.EPERM, "may not end it")
    os.kill = kill

    # ── paths ──
    fwd = lambda f: lambda *a, **k: _fwd(f(*a, **k))

    def _fwd(p):
        return p.replace("\\", "/") if isinstance(p, str) else p
    # from a copy of the module: its functions call each other and count on backslashes in between
    spec = importlib.util.spec_from_file_location("_ntpath", ntpath.__file__)
    nt0 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nt0)
    for n in ("join", "realpath", "abspath", "normpath", "expanduser", "relpath", "commonpath"):
        setattr(ntpath, n, fwd(getattr(nt0, n)))
    os.getcwd = fwd(os.getcwd)
    os.sep = ntpath.sep = "/"
    replace0 = os.replace

    def replace(a, b, **k):
        for i in range(40):                       # a reader has it open for a moment: Windows refuses, Linux wouldn't
            try:
                return replace0(a, b, **k)
            except PermissionError:
                if i == 39:
                    raise
                time.sleep(0.01 + i * 0.002)
    os.replace = replace

    # ── /proc ──
    P = re.compile(r"/proc/(\d+)(?:/task/\d+)?(?:/(\w+))?(?:/(\d+))?")

    def missing(p):
        return FileNotFoundError(errno.ENOENT, "no such process", p)

    def argv(pid):
        a = winproc.argv(pid)
        for i, x in enumerate(a):                 # the launcher by the name the board looks for: python tokenbaton ARGS
            if x.replace("\\", "/").endswith("/tokenbaton_win.py"):
                return [a[0], x[:-len("_win.py")], *a[i + 1:]]
        return a

    def read(p):
        if p == "/proc/stat":
            return f"btime {int(winproc.boot())}\n".encode()
        if p == "/proc/uptime":
            return f"{time.time() - winproc.boot():.2f} 0\n".encode()
        if p in ("/proc/net/tcp", "/proc/net/tcp6"):
            return tcp() if p.endswith("tcp") else b"\n"
        m = P.fullmatch(p)
        if not m or m[3]:
            raise missing(p)
        pid, what = int(m[1]), m[2]
        if pid not in winproc.snapshot()[0]:
            raise missing(p)
        if what == "comm":
            return winproc.name(pid).encode() + b"\n"
        if what == "cmdline":
            return b"".join(x.encode("utf-8", "replace") + b"\0" for x in argv(pid))
        if what == "environ":
            return b"".join(f"{k}={v}".encode("utf-8", "replace") + b"\0" for k, v in winproc.environ(pid).items())
        if what == "children":
            return " ".join(map(str, winproc.children(pid))).encode()
        if what == "stat":
            t = int((winproc.created(pid) - int(winproc.boot())) * 100)
            return f"{pid} ({winproc.name(pid)}) S {winproc.parent(pid)} {'0 ' * 17}{t} 0 0\n".encode()
        raise missing(p)

    def tcp():
        """IPv4 connections as /proc/net/tcp lists them; the inode is the pid that holds the socket"""
        import ctypes
        f, n = ctypes.windll.iphlpapi.GetExtendedTcpTable, ctypes.c_ulong(0)
        f(None, ctypes.byref(n), False, 2, 5, 0)
        buf = ctypes.create_string_buffer(n.value + 4096)
        n.value += 4096
        out = ["header"]
        if f(buf, ctypes.byref(n), False, 2, 5, 0) == 0:
            for i in range(int.from_bytes(buf.raw[:4], "little")):
                r = buf.raw[4 + i * 24:28 + i * 24]
                port = lambda b: int.from_bytes(b[:2], "big")
                out.append(f"0: {r[4:8][::-1].hex()}:{port(r[8:12]):04X} {r[12:16][::-1].hex()}:{port(r[16:20]):04X} 01 0 0 0 1000 0 "
                           f"{int.from_bytes(r[20:24], 'little')}")
        return "\n".join(out).encode()

    is_proc = lambda p: isinstance(p, str) and p.startswith("/proc")
    open0, listdir0, readlink0, exists0, isdir0 = builtins.open, os.listdir, os.readlink, ntpath.exists, ntpath.isdir

    def open_(file, mode="r", *a, **k):
        if is_proc(file):
            b = read(file)
            return io.BytesIO(b) if "b" in mode else io.StringIO(b.decode("utf-8", "replace"))
        return open0(file, mode, *a, **k)

    def listdir(p="."):
        if not is_proc(p):
            return listdir0(p)
        if p == "/proc":
            return [str(x) for x in winproc.snapshot()[0]]
        m = re.fullmatch(r"/proc/(\d+)/(task|fd)", p)
        if not m or int(m[1]) not in winproc.snapshot()[0]:
            raise missing(p)
        return [m[1]] if m[2] == "task" else ["0"]

    def readlink(p, *a, **k):
        if not is_proc(p):
            return readlink0(p, *a, **k)
        m = re.fullmatch(r"/proc/(\d+)/fd/0", p)
        if not m:
            raise missing(p)
        return f"socket:[{m[1]}]"

    def exists(p):
        return bool((m := P.fullmatch(p)) and winproc.alive(m[1])) if is_proc(p) else exists0(p)
    builtins.open, os.listdir, os.readlink, ntpath.exists = open_, listdir, readlink, exists
    ntpath.isdir = lambda p: exists(p) if is_proc(p) else isdir0(p)

    # ── programs ──
    Popen0, HERE = subprocess.Popen, os.path.dirname(os.path.realpath(__file__))
    LAUNCH = {"tokenbaton": [], "tokenbaton-profile": ["--profile"], "tokenbaton-exec": ["exec"]}

    def shorten(a):
        """a command line holds 32,767 characters there and the copilot's instructions alone are longer: Claude Code reads
        them from a file as well. Named by their content, so there is one per version of the text"""
        if len(subprocess.list2cmdline(a)) < 30000:
            return a
        d, out = panehost.ACC + "/prompts", list(a)
        for i, x in enumerate(a[:-1]):
            if x in ("--append-system-prompt", "--system-prompt") and len(a[i + 1]) > 2000:
                b = a[i + 1].encode("utf-8", "replace")
                f = _fwd(f"{d}/{hashlib.sha256(b).hexdigest()[:20]}.md")
                if not exists0(f):
                    os.makedirs(d, exist_ok=True)
                    tmp = f"{f}.{os.getpid()}-{time.monotonic_ns()}"
                    with open0(tmp, "wb") as h:
                        h.write(b)
                    replace(tmp, f)
                out[i], out[i + 1] = x + "-file", f
        return out

    def program(a):
        """(arguments Windows can start, creation flags)"""
        a, fl = [os.fspath(x) for x in a], 0
        while a and a[0] in ("nice", "ionice"):
            fl = subprocess.IDLE_PRIORITY_CLASS
            a.pop(0)
            while a and a[0].startswith("-"):
                a = a[2:] if a[0] in ("-n", "-c") else a[1:]
        if not a:
            return a, fl
        base = ntpath.basename(a[0])
        if base in LAUNCH and _fwd(ntpath.dirname(a[0])).endswith(("/bin", "/win")):
            return shorten([sys.executable, "-X", "utf8", HERE + "/tokenbaton_win.py", *LAUNCH[base], *a[1:]]), fl
        if a[0] == "python3":
            return [sys.executable, "-X", "utf8", *a[1:]], fl
        if a[0] in ("bash", "sh"):
            return [panehost.shell(), *a[1:]], fl
        if "/" in _fwd(a[0]) and "." not in base and os.path.isfile(a[0]):
            with open0(a[0], "rb") as f:
                top = f.readline(120)
            if top.startswith(b"#!"):
                return ([sys.executable, "-X", "utf8", HERE + "/winhost.py"] if b"python" in top else [panehost.shell()]) + a, fl
        return a, fl

    class Popen(Popen0):
        def __init__(self, args, *pos, **kw):
            self._tmux = None
            if isinstance(args, (list, tuple)) and args and args[0] == "tmux":
                self._tmux, self.args = kw, args
                self.stdin = self.stdout = self.stderr = None
                self.pid, self._child_created = 0, False
                self.returncode = None
                self._text = bool(kw.get("text") or kw.get("encoding") or kw.get("universal_newlines"))
                self._pipe = {k: kw.get(k) == subprocess.PIPE for k in ("stdout", "stderr")}
                if kw.get("stdin") != subprocess.PIPE:
                    self._ask("")
                return
            kw.pop("start_new_session", None)
            kw.pop("preexec_fn", None)
            if isinstance(args, (list, tuple)):
                args, fl = program(args)
                kw["creationflags"] = kw.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW | fl
            super().__init__(args, *pos, **kw)

        def _ask(self, stdin):
            a, name = list(self.args[1:]), "default"
            if len(a) > 1 and a[0] == "-L":
                name, a = a[1], a[2:]
            rc, out, err = panehost.call(a, stdin, name)
            e = (lambda s: s) if self._text else (lambda s: s.encode("utf-8", "replace"))
            self.returncode = rc
            self._out = e(out) if self._pipe["stdout"] else None, e(err) if self._pipe["stderr"] else None

        def communicate(self, input=None, timeout=None):
            if self._tmux is None:
                return super().communicate(input, timeout)
            if self.returncode is None:
                self._ask(input if isinstance(input, str) else (input or b"").decode("utf-8", "replace"))
            return self._out

        def kill(self):                       # what it started too: the launcher waits for Claude there, it doesn't become it
            if self._tmux is None and super().poll() is None:
                for p in winproc.tree(self.pid)[::-1]:
                    winproc.terminate(p)
                super().kill()
        terminate = kill

        def poll(self):
            return self.returncode if self._tmux is not None else super().poll()

        def wait(self, timeout=None):
            return self.returncode if self._tmux is not None else super().wait(timeout)

        def __exit__(self, *a):
            return None if self._tmux is not None else super().__exit__(*a)

        def __del__(self, *a, **k):
            if self.__dict__.get("_tmux") is None and "_child_created" in self.__dict__:
                super().__del__(*a, **k)
    subprocess.Popen = Popen


if WIN and not getattr(sys, "_winhost", False):
    sys._winhost = True
    install()

if __name__ == "__main__":                        # winhost.py SCRIPT ARGS: one of the board's own scripts, with all this in place
    import os, runpy
    sys.argv = sys.argv[1:]
    sys.path[0] = os.path.dirname(os.path.realpath(sys.argv[0]))
    runpy.run_path(sys.argv[0], run_name="__main__")
