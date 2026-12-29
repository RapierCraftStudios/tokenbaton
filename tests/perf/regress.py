#!/usr/bin/env python3
"""What tests/perf/regress.sh runs on the browser's machine. Two test batons side by side:
  A  as it runs live: an open page's idle frames and the server's CPU meanwhile, reply sizes, a scan's CPU, then a restart
     with a tmux so slow that anything waiting for the first scan shows
  B  soak: one scan after another while prompts keep changing and a client polls, so a minute holds the scans of many (live
     scans every 2 s); the main process's own memory (RssAnon, not its children's) must stay level once warm"""
import gzip, json, os, re, shutil, signal, statistics, subprocess, sys, tempfile, threading, time, urllib.request

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
BIN = os.path.realpath(os.environ.get("BIN") or os.path.join(ROOT, "bin"))
taken = lambda p: bool(subprocess.run(["ss", "-ltnH", f"sport = :{p}"], capture_output=True, text=True).stdout.strip())
PORT = int(os.environ.get("PORT") or next(p for p in range(7462, 7999, 10) if not taken(p) and not taken(p + 1)))      # tests/delta uses 7462 too
REF_MS = 41.0
N, HZ = 30, os.sysconf("SC_CLK_TCK")
WARM_S, SOAK_S = 20, 40

# name: (limit, "max" or "min", unit)    # measured on the test runner, 2026-12-22 (main at 12a7c4b, runs alone and three at a time)
BUDGET = {
    "scan CPU": (110, "max", "ms a scan with the reply made from it, tmux's share included"),        # 75-77 (163-165 before panes were kept between scans)
    "server CPU, one idle page": (42, "max", "% of a core"),                                         # 19-30
    "reply, whole": (750, "max", "kB"),                                                              # 666
    "reply, whole, gzip": (34, "max", "kB"),                                                         # 28
    "reply, first of a page, gzip": (7, "max", "kB"),                                                # 5.5
    "reply, a poll with nothing new": (3, "max", "kB"),                                              # 0.1-1.5
    "idle frames": (2, "max", "a second"),                                                           # 0.2-0.3
    "idle main-thread frames": (3, "max", "a second"),                                               # 0.4-0.5
    "first answer after a restart": (7, "max", "s, with a tmux that takes 8 s a look"),              # 0.9-3.8
    "sessions in it": (N, "min", ""),
    "scans in the soak": (100, "min", "or it proves nothing"),                                       # 178-494
    "memory when warm": (130, "max", "MB, the main process's own"),                                  # 90-94
    "memory growth": (3, "max", "MB per 100 scans once warm (~54 MB an hour live)"),                 # 0.1-1.9
}


class Baton:
    def __init__(self, port, **env):
        self.port, self.sock, self.home, self.p = port, f"baton-regress-{port}", tempfile.mkdtemp(prefix="baton-regress-"), None
        self.env = {**os.environ, "TOKENBATON_HOME": self.home, "TOKENBATON_BOARD_TEST": "1", "TOKENBATON_TMUX_SOCKET": self.sock, "TOKENBATON_BOARD_AUTOLABEL": "0",
                    "TOKENBATON_COP_FAKE": ROOT + "/tests/stream/fake-claude.py", "TOKENBATON_ASKS_LOOP": "0", "TOKENBATON_TRACK_GH": "0", "BATON_STT_AUTOFETCH": "0", **env}
        self.env.pop("TMUX", None), self.env.pop("TMUX_PANE", None)
        self.base = f"http://127.0.0.1:{port}"
        if taken(port):
            os.rmdir(self.home)
            raise SystemExit(f"port {port} is taken")
        try:
            self.setup()
        except BaseException:
            self.close()
            raise

    def setup(self):
        os.makedirs(self.home + "/panes")
        self.tmux("kill-server", check=False)
        self.tmux("-f", "/dev/null", "new-session", "-d", "-s", "test", "-x", "200", "-y", "50")
        self.tmux("set-environment", "-g", "TOKENBATON_HOME", self.home)
        subprocess.run([sys.executable, ROOT + "/tests/delta/seed.py", self.home], check=True, env=self.env)
        self.start()
        self.get("/api/sessions")
        self.panes = json.loads(subprocess.run([sys.executable, HERE + "/seed.py", self.home, self.sock, self.base, self.token(), str(N)],
                                               check=True, capture_output=True, text=True, env=self.env).stdout)
        self.asks = [p for i, p in enumerate(self.panes.values()) if i % 5 == 0]        # seed.py's prompts on screen

    def tmux(self, *a, check=True):
        return subprocess.run(["tmux", "-L", self.sock, *a], check=check, capture_output=True, text=True, env=self.env).stdout.strip()

    def token(self):
        return open(self.home + "/board-web.token").read().strip()

    def start(self, **env):
        self.log = open(self.home + "/server.log", "ab")
        self.p = subprocess.Popen([sys.executable, BIN + "/tokenbaton-board-web", "--bind", "127.0.0.1", "--port", str(self.port)],
                                  stdout=self.log, stderr=self.log, env={**self.env, **env}, start_new_session=True)

    def get(self, path, wait=40, gz=True, timeout=30):
        """(body as sent, headers), asked again until the server is there"""
        end = time.time() + wait
        while True:
            try:
                rq = urllib.request.Request(self.base + path, headers={"Cookie": f"bt={self.token()}", **({"Accept-Encoding": "gzip"} if gz else {})})
                with urllib.request.urlopen(rq, timeout=timeout) as r:
                    return r.read(), r.headers
            except OSError:
                if self.p.poll() is not None:
                    raise RuntimeError("the server stopped: " + open(self.home + "/server.log", errors="replace").read()[-600:].strip())
                if time.time() > end:
                    raise
                time.sleep(0.05)

    def rescan(self):
        """a scan now, waited for: "not archived" for a session that isn't changes nothing and looks again"""
        rq = urllib.request.Request(self.base + "/api/archive", data=json.dumps({"id": self.asks[0], "on": False}).encode(), headers={
            "Content-Type": "application/json", "X-Board": "1", "Cookie": f"bt={self.token()}", "Origin": self.base})
        urllib.request.urlopen(rq, timeout=30).read()

    def change(self, k):
        """three prompts now ask about another command: one of 8, so a cache that is bounded can fill during warm-up"""
        for j in range(3):
            self.tmux("send-keys", "-t", self.asks[(k + j) % len(self.asks)], f"CMD make step-{(k + j) % 8}", "Enter")

    def stop(self):
        if self.p and self.p.poll() is None:
            os.killpg(self.p.pid, signal.SIGTERM)
            self.p.wait(20)

    def close(self):
        self.stop()
        self.tmux("kill-server", check=False)
        shutil.rmtree(self.home, ignore_errors=True)


def cpu(pid):
    """seconds of CPU a process and its finished children have used"""
    f = open(f"/proc/{pid}/stat").read().rsplit(") ", 1)[1].split()
    return sum(map(int, f[11:15])) / HZ


def rss(pid):
    return int(re.search(r"RssAnon:\s+(\d+)", open(f"/proc/{pid}/status").read())[1]) / 1024


# A scan and the reply made from it, in a process of its own: CPU of the process, the tmux clients it starts and the tmux server.
# Next to each scan runs a fixed piece of work, and the scan is given in what that costs on a quiet the test runner (REF_MS): the same
# scan takes a fifth more CPU time when the machine's other threads are busy
SCAN = """
import importlib.machinery, importlib.util, json, os, subprocess, sys, time
L = importlib.machinery.SourceFileLoader("bw", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
asks, tp = json.loads(sys.argv[2]), int(m.board.tmux("display-message", "-p", "#{pid}"))
import re, resource, statistics
srv = lambda: sum(map(int, open(f"/proc/{tp}/stat").read().rsplit(") ", 1)[1].split()[11:13])) / os.sysconf("SC_CLK_TCK")
own = lambda: sum(u.ru_utime + u.ru_stime for u in map(resource.getrusage, (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)))
text, rx = "the nightly census came back four percent short so it was run again " * 400, re.compile(r"(?:short|again|\\d+%) (?:so|the)", re.I)
def ref():
    a = own()
    for _ in range(12): rx.findall(text); json.loads(json.dumps(text.split()))
    return own() - a
rows, refs, tm, low = [], [], 0, lambda x: statistics.quantiles(x, n=4)[0]        # the quieter samples
for k in range(24):
    for j in range(3):
        m.board.tmux("send-keys", "-t", asks[(k + j) % len(asks)], f"CMD make step-{(k + j) % 8}", "Enter")
    time.sleep(0.15)
    q, a = srv(), own(); ss = m._rescan(); m._body_build(); c = own() - a; q = srv() - q
    if k >= 4: rows.append(c); tm += q; refs.append(ref())        # the first ones fill caches
print(json.dumps({"ms": (low(rows) + tm / len(rows)) * 1000, "ref": low(refs) * 1000, "sessions": len(ss)}))
"""


def scan_cpu(b):
    r = subprocess.run([sys.executable, "-c", SCAN, BIN + "/tokenbaton-board-web", json.dumps(b.asks)], capture_output=True, text=True, env=b.env)
    if r.returncode:
        raise RuntimeError(r.stderr[-2000:])
    d = json.loads(r.stdout.splitlines()[-1])
    assert d["sessions"] >= N, d
    return d["ms"], d["ref"]


def run_a(R):
    b = Baton(PORT)
    try:
        # ── the page sits open: what it draws, and what the server spends on it ──
        url = f"{b.base}/?t={b.token()}"
        w = subprocess.Popen(["node", HERE + "/regress-idle.mjs", url], stdout=subprocess.PIPE, text=True)
        for l in w.stdout:
            if l.startswith("START"):
                c0, t0 = cpu(b.p.pid), time.time()
            elif l.startswith("END"):
                R["server CPU, one idle page"] = (cpu(b.p.pid) - c0) / (time.time() - t0) * 100
            elif l.startswith("{"):
                d = json.loads(l)
                R["idle frames"], R["idle main-thread frames"] = d["frames"], d["main"]
            else:
                print("  page:", l.rstrip())
        if w.wait():
            raise RuntimeError("the idle page check failed")
        # ── what a page is sent ──
        raw, _ = b.get("/api/sessions", gz=False)
        assert len(json.loads(raw)["sessions"]) >= N
        R["reply, whole"] = len(raw) / 1024
        R["reply, whole, gzip"] = len(b.get("/api/sessions")[0]) / 1024
        text, h = b.get("/api/sessions?d=1")
        full = json.loads(gzip.decompress(text) if h.get("Content-Encoding") == "gzip" else text)
        R["reply, first of a page, gzip"] = len(text) / 1024
        time.sleep(3)
        R["reply, a poll with nothing new"] = len(b.get(f"/api/sessions?d=1&e={full['e']}&v={full['v']}", gz=False)[0]) / 1024
        R["_scan"] = ms, ref = scan_cpu(b)
        R["scan CPU"] = ms * REF_MS / ref
        # ── a restart: tmux takes 8 s a look, so an answer before that came from the kept snapshot ──
        time.sleep(1)
        b.stop()
        fake = b.home + "/slow"
        os.makedirs(fake)
        with open(fake + "/tmux", "w") as f:
            f.write(f'#!/bin/sh\ncase "$*" in *list-panes*|*capture-pane*) sleep 8;; esac\nexec {shutil.which("tmux")} "$@"\n')
        os.chmod(fake + "/tmux", 0o755)
        t0 = time.time()
        b.start(PATH=fake + ":" + b.env["PATH"])
        try:
            text, h = b.get("/api/sessions?d=1", wait=8, timeout=8)
            got = json.loads(gzip.decompress(text) if h.get("Content-Encoding") == "gzip" else text)
        except OSError:                                   # still nothing: over the limit, which is all there is to know
            got = {"sessions": []}
        R["first answer after a restart"] = time.time() - t0
        R["sessions in it"] = len(got["sessions"])
    finally:
        b.close()


def run_b(R):
    b = Baton(PORT + 1)
    try:
        t0, k, rows, e, v = time.time(), 0, [], "", 0
        while (t := time.time() - t0) < WARM_S + SOAK_S:
            b.change(k)
            k += 1
            body = json.loads(b.get(f"/api/sessions?d=1&e={e}&v={v}", gz=False)[0])
            e, v = body["e"], body["v"]
            if k % 5 == 0:
                b.get("/api/sessions")
            b.rescan()
            b.rescan()
            rows.append((t, rss(b.p.pid), 2 * k))
        st = json.loads(b.get("/api/perf", gz=False)[0])["endpoints"]
        R["scans in the soak"] = st["/api/sessions·snapshot"]["n"]
        mid = lambda lo, hi, i=1: statistics.median(x[i] for x in rows if lo <= x[0] < hi)
        R["memory when warm"] = mid(WARM_S, WARM_S + 8)
        end = WARM_S + SOAK_S - 8, WARM_S + SOAK_S + 1
        R["memory growth"] = (mid(*end) - R["memory when warm"]) / (mid(*end, 2) - mid(WARM_S, WARM_S + 8, 2)) * 100
        R["_rss"] = [round(x[1]) for x in rows[::15]]
        bad = [l for l in open(b.home + "/server.log", errors="replace") if "Traceback" in l or "delta store:" in l]
        if bad:
            raise RuntimeError("the server logged errors: " + bad[0])
    finally:
        b.close()


def main():
    R, errs, t0 = {}, [], time.time()

    def go(f):
        try:
            f(R)
        except BaseException as ex:            # noqa: BLE001  the other half still reports
            errs.append(f"{f.__name__}: {ex!r}")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    th = [threading.Thread(target=go, args=(f,)) for f in (run_a, run_b)]
    [t.start() for t in th]
    [t.join() for t in th]
    fails = len(errs)
    for k, v in R.items():
        if k.startswith("_"):
            continue
        lim = BUDGET.get(k)
        bad = lim and not (v >= lim[0] if lim[1] == "min" else v <= lim[0])
        fails += bool(bad) and "--no-budget" not in sys.argv
        print(("FAIL " if bad else "ok   " if lim else "     ") + f"{k:32} {v:8.1f}" + (f"  {'at least' if lim[1] == 'min' else 'at most'} {lim[0]} {lim[2]}" if lim else ""))
    for k in BUDGET:
        if k not in R:
            fails += 1
            print(f"FAIL {k:32} not measured")
    for x in errs:
        print("FAIL", x)
    if "--json" in sys.argv:
        print(json.dumps(R))
    print(f"\nperf regress: {'all within budget' if not fails else f'{fails} failed'} ({time.time() - t0:.0f} s)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
