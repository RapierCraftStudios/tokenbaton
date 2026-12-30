"""Processes on Windows, for baton: who runs, under whom, with which command line, environment and folder. ctypes only.

What the board reads from /proc on Linux comes from here (bin/winhost.py). Another user's or a protected process gives
empty answers, never an exception."""
import ctypes, ctypes.wintypes as w, threading, time

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
ntdll = ctypes.WinDLL("ntdll")
VOIDP, SIZE = ctypes.c_void_p, ctypes.c_size_t
k32.OpenProcess.restype, k32.OpenProcess.argtypes = w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]
k32.CloseHandle.argtypes = [w.HANDLE]
k32.CreateToolhelp32Snapshot.restype, k32.CreateToolhelp32Snapshot.argtypes = w.HANDLE, [w.DWORD, w.DWORD]
k32.ReadProcessMemory.argtypes = [w.HANDLE, VOIDP, VOIDP, SIZE, ctypes.POINTER(SIZE)]
k32.TerminateProcess.argtypes = [w.HANDLE, w.UINT]
k32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
k32.GetProcessTimes.argtypes = [w.HANDLE] + [ctypes.POINTER(w.FILETIME)] * 4
k32.GetTickCount64.restype = ctypes.c_ulonglong
ntdll.NtQueryInformationProcess.argtypes = [w.HANDLE, ctypes.c_int, VOIDP, w.ULONG, VOIDP]

QUERY, READ, TERMINATE, SYNC = 0x1000, 0x0410, 0x0001, 0x00100000


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", w.DWORD), ("cntUsage", w.DWORD), ("pid", w.DWORD), ("heap", SIZE), ("module", w.DWORD),
                ("threads", w.DWORD), ("ppid", w.DWORD), ("pri", w.LONG), ("flags", w.DWORD), ("exe", w.WCHAR * 260)]


k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]

_lock, _snap, _info = threading.Lock(), [0.0, {}, {}], {}
SNAP_S = 0.25                              # one walk of the process list serves every question asked within this long


def snapshot(fresh=False):
    """({pid: (ppid, name without .exe)}, {ppid: [pid]})"""
    with _lock:
        if not fresh and time.monotonic() - _snap[0] < SNAP_S:
            return _snap[1], _snap[2]
        procs, kids = {}, {}
        h = k32.CreateToolhelp32Snapshot(2, 0)
        try:
            e = PROCESSENTRY32W(); e.dwSize = ctypes.sizeof(e)
            ok = k32.Process32FirstW(h, ctypes.byref(e))
            while ok:
                name = e.exe[:-4] if e.exe.lower().endswith(".exe") else e.exe
                procs[e.pid] = (e.ppid, name)
                kids.setdefault(e.ppid, []).append(e.pid)
                ok = k32.Process32NextW(h, ctypes.byref(e))
        finally:
            k32.CloseHandle(h)
        _adopt(procs, kids)
        _snap[:] = [time.monotonic(), procs, kids]
        for p in [p for p in _info if p not in procs]:
            _info.pop(p, None)
        return procs, kids


_marks = {}                                # (pid, ppid, name) of an orphan -> (its pane, the pane host's pid), or None


MSYS = {"bash", "sh", "env", "dash", "zsh", "fish"}


def _mark(p):
    env = environ(p)
    host = env.get("BATON_TMUX", "").split(",")
    return (env["TMUX_PANE"], int(host[1])) if len(host) == 3 and host[1].isdigit() and "TMUX_PANE" in env else None


def _adopt(procs, kids):
    """Git Bash starts a program from a copy of itself that ends at once, so the program's parent is gone. One that carries
    a baton pane's marks (bin/panehost.py) goes back under that pane's shell"""
    orphans, seen = [], set()
    for p, (pp, nm) in procs.items():
        if pp in procs or p < 8:
            continue
        k = (p, pp, nm)
        seen.add(k)
        if k not in _marks:
            m = _mark(p)
            if not m and nm in MSYS:             # its own environment isn't readable: what it runs carries the marks
                m = next((x for c in kids.get(p, []) if (x := _mark(c))), None)
            if not m and time.time() - created(p) < 30:
                continue                           # just started: it may not show yet
            _marks[k] = m
        if _marks[k]:
            orphans.append((p, pp, nm, *_marks[k]))
    for k in [k for k in _marks if k not in seen]:
        _marks.pop(k)
    for p, pp, nm, pane, host in orphans:
        root = next((c for c in kids.get(host, []) if environ(c).get("TMUX_PANE") == pane), None)
        if root and root != p:
            procs[p] = (root, nm)
            kids[pp].remove(p)
            kids.setdefault(root, []).append(p)


class _Open:
    def __init__(self, pid, access):
        self.h = k32.OpenProcess(access, False, int(pid))

    def __enter__(self):
        return self.h

    def __exit__(self, *a):
        if self.h:
            k32.CloseHandle(self.h)


def created(pid):
    """when it started (epoch seconds), 0.0 when it can't be read"""
    with _Open(pid, QUERY) as h:
        if not h:
            return 0.0
        t = [w.FILETIME() for _ in range(4)]
        if not k32.GetProcessTimes(h, *[ctypes.byref(x) for x in t]):
            return 0.0
        return ((t[0].dwHighDateTime << 32) + t[0].dwLowDateTime) / 1e7 - 11644473600


def alive(pid):
    with _Open(pid, SYNC) as h:
        if h:
            return k32.WaitForSingleObject(h, 0) == 258
    return int(pid) in snapshot(True)[0]           # another user's: not ours to open, but it runs


def children(pid):
    """its children. Windows keeps a dead parent's number and hands it out again: a child older than its parent isn't one"""
    ks = snapshot()[1].get(int(pid), [])
    if not ks:
        return []
    t = created(pid)
    return [k for k in ks if k != int(pid) and (not t or not (c := created(k)) or c >= t - 0.05)]


def parent(pid):
    p = snapshot()[0].get(int(pid), (0, ""))[0]
    return p if p and int(pid) in children(p) else 0


def name(pid):
    return snapshot()[0].get(int(pid), (0, ""))[1]


def tree(pid):
    """every process below pid, nearest first"""
    out, todo = [], [int(pid)]
    while todo:
        for k in children(todo.pop(0)):
            if k not in out:
                out.append(k); todo.append(k)
    return out


def terminate(pid):
    with _Open(pid, TERMINATE) as h:
        return bool(h and k32.TerminateProcess(h, 1))


def _mem(h, addr, n):
    buf, got = ctypes.create_string_buffer(n), SIZE()
    return buf.raw[:got.value] if k32.ReadProcessMemory(h, addr, buf, n, ctypes.byref(got)) else b""


def _ptr(h, addr):
    return int.from_bytes(_mem(h, addr, 8), "little")


def _params(h):
    pbi = (VOIDP * 6)()
    if ntdll.NtQueryInformationProcess(h, 0, pbi, ctypes.sizeof(pbi), None) or not pbi[1]:
        return 0
    return _ptr(h, pbi[1] + 0x20)                   # PEB.ProcessParameters (64-bit)


def _ustr(h, addr):
    n = int.from_bytes(_mem(h, addr, 2), "little")
    return _mem(h, _ptr(h, addr + 8), n).decode("utf-16-le", "replace") if n else ""


def _split(line):
    f = ctypes.windll.shell32.CommandLineToArgvW
    f.restype, f.argtypes = ctypes.POINTER(w.LPWSTR), [w.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    n = ctypes.c_int()
    a = f(line, ctypes.byref(n)) if line.strip() else None
    if not a:
        return []
    try:
        return [a[i] for i in range(n.value)]
    finally:
        k32.LocalFree.argtypes = [VOIDP]
        k32.LocalFree(ctypes.cast(a, VOIDP))


def _fixed(pid):
    """(argv, environ): read once per process, since neither changes in a way that matters here"""
    pid = int(pid)
    t = created(pid)
    c = _info.get(pid)
    if c and c[0] == t:
        return c[1], c[2]
    argv, env = [], {}
    with _Open(pid, READ) as h:
        p = _params(h) if h else 0
        if p:
            argv = _split(_ustr(h, p + 0x70))
            n = min(int.from_bytes(_mem(h, p + 0x3F0, 8), "little"), 1 << 20)     # EnvironmentSize
            for x in _mem(h, _ptr(h, p + 0x80), n).decode("utf-16-le", "replace").split("\0"):
                k, eq, v = x.partition("=")
                if eq and k:
                    env[k] = v
    if argv and env:                                 # a process seen as it starts has neither yet: asked again
        _info[pid] = (t, argv, env)
    return argv, env


def argv(pid):
    return _fixed(pid)[0]


def environ(pid):
    return _fixed(pid)[1]


def cwd(pid):
    with _Open(pid, READ) as h:
        p = _params(h) if h else 0
        s = _ustr(h, p + 0x38) if p else ""
    return s.rstrip("\\") + ("\\" if len(s) == 3 else "") if s else ""


class _UNIQUE(ctypes.Structure):
    _fields_ = [("pid", w.DWORD), ("start", w.FILETIME)]


class _RMINFO(ctypes.Structure):
    _fields_ = [("p", _UNIQUE), ("app", w.WCHAR * 256), ("service", w.WCHAR * 64), ("type", ctypes.c_int), ("status", w.ULONG),
                ("session", w.DWORD), ("restartable", w.BOOL)]


def holders(path):
    """the processes that have this file open, as Windows' Restart Manager knows them; empty when it can't say"""
    try:
        rm = ctypes.WinDLL("rstrtmgr")
        ses, key = w.DWORD(), ctypes.create_unicode_buffer(33)
        if rm.RmStartSession(ctypes.byref(ses), 0, key):
            return set()
        try:
            f = (w.LPCWSTR * 1)(path.replace("/", "\\"))
            if rm.RmRegisterResources(ses, 1, f, 0, None, 0, None):
                return set()
            need, n, why, arr = w.UINT(), w.UINT(16), w.DWORD(), (_RMINFO * 16)()
            if rm.RmGetList(ses, ctypes.byref(need), ctypes.byref(n), arr, ctypes.byref(why)):
                return set()
            return {arr[i].p.pid for i in range(n.value)}
        finally:
            rm.RmEndSession(ses)
    except OSError:
        return set()


def boot():
    return time.time() - k32.GetTickCount64() / 1000
