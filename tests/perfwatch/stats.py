#!/usr/bin/env python3
"""baton's perf record (bin/tokenbaton-perf and its glue in tokenbaton-board-web): rolling percentiles, sparklines,
aborted replies, the over-budget wake, restarts, and the cost per request.   python3 tests/perfwatch/stats.py"""
import importlib.machinery, importlib.util, json, os, sys, tempfile, time

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-perf-test-")    # never the real state dir
os.environ.pop("TOKENBATON_BOARD_TEST", None)
HERE = os.path.dirname(os.path.realpath(__file__))
BIN = os.path.join(HERE, "..", "..", "bin")


def load(name, file):
    L = importlib.machinery.SourceFileLoader(name, os.path.join(BIN, file))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, L))
    L.exec_module(m)
    return m


P = load("bperf", "tokenbaton-perf")
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


# percentiles (nearest rank)
xs = list(range(1, 101))
check("p50 of 1..100 is 50", P.pct(xs, 50) == 50, P.pct(xs, 50))
check("p95 of 1..100 is 95", P.pct(xs, 95) == 95, P.pct(xs, 95))
check("p95 of one sample is that sample", P.pct([7], 95) == 7)
check("no samples, no percentile", P.pct([], 95) is None)

# a rolling window on a fake clock
now = [1000.0]
pf = P.Perf(clock=lambda: now[0])
for i in range(100):
    pf.add("/api/sessions", float(i + 1), t=now[0] - 250 + i)      # 100 samples spread over 250..151 s ago
st = pf.stats("/api/sessions")
check("stats over the window", st == {"n": 100, "p50": 50.0, "p95": 95.0, "max": 100.0}, st)
check("a shorter span sees only its samples", pf.stats("/api/sessions", span=160)["n"] == 10, pf.stats("/api/sessions", span=160))
now[0] += 100                                                         # 50 of them are now older than 5 min
check("old samples leave the window", pf.stats("/api/sessions")["n"] == 50, pf.stats("/api/sessions"))
check("an endpoint never asked has n=0", pf.stats("/api/nothing")["n"] == 0)

# sparkline: one point per 10 s, oldest first
pf2 = P.Perf(clock=lambda: 500.0)
pf2.add("/api/x", 30.0, t=495.0)          # newest bucket
pf2.add("/api/x", 10.0, t=200.5)          # oldest bucket (299.5 s ago)
sp = pf2.spark("/api/x")
check("sparkline has 30 points", len(sp) == 30, len(sp))
check("sparkline: newest last, oldest first, gaps empty", sp[-1] == 30.0 and sp[0] == 10.0 and sp[1:-1] == [None] * 28, sp)

# aborts
pf2.abort("/api/sessions", t=490.0); pf2.abort("/api/sessions", t=100.0)
rep = pf2.report()
check("aborts in the window are counted, older ones not", rep["aborts"]["n"] == 1 and rep["aborts"]["by"] == {"/api/sessions": 1}, rep["aborts"])
check("abort sparkline puts it in the newest bucket", rep["aborts"]["spark"][-1] == 1 and sum(rep["aborts"]["spark"]) == 1, rep["aborts"]["spark"])
check("report lists asked endpoints with a sparkline", set(rep["endpoints"]) == {"/api/x"} and len(rep["endpoints"]["/api/x"]["spark"]) == 30)

# a burst can't grow memory, nor can odd paths
pf3 = P.Perf(cap=50)
for i in range(500):
    pf3.add("/api/a", 1.0)
check("samples per endpoint are capped", pf3.stats("/api/a")["n"] == 50)
for i in range(200):
    pf3.add(f"/api/k{i}", 1.0)
check("distinct endpoints are capped", len(pf3.keys()) <= P.MAX_KEYS + 1, len(pf3.keys()))

# endpoint keys
check("streams are not timed", P.endpoint("/api/term") is None and P.endpoint("/api/copilot/live") is None
      and P.endpoint("/api/copilot") is None and P.endpoint("/stt/x.onnx") is None)
check("api paths are their own key", P.endpoint("/api/sessions") == "/api/sessions" and P.endpoint("/api/work/fd") == "/api/work/fd")
check("odd api paths fold into /api/other", P.endpoint("/api/" + "x" * 60) == "/api/other" and P.endpoint("/api/A%20B") == "/api/other")
check("files are grouped", P.endpoint("/") == "page" and P.endpoint("/sketch/vendor/a.js") == "/sketch/*" and P.endpoint("/r/abc/x") == "/r/*")

# over budget for 2 min straight wakes once; back under budget re-arms
b = P.Budget(budget=200, hold=120)
seq = [(0, 300), (60, 250), (110, 400), (120, 300), (130, 300), (140, 150), (150, 300), (269, 300), (270, 300), (280, 300)]
fired = [t for t, p in seq if b.update(p, t)]
check("budget wake fires after 2 min over, once, and again only after a dip", fired == [120, 270], fired)
b2 = P.Budget(budget=200, hold=120)
check("no data never wakes", not any(b2.update(None, t) for t in range(0, 400, 10)))
b3 = P.Budget(budget=200, hold=120)
check("a short spike doesn't wake", not any(b3.update(p, t) for t, p in [(0, 900), (10, 900), (20, 100), (30, 900), (140, 900)]))

# restarts
sf = os.path.join(os.environ["TOKENBATON_HOME"], "starts.json")
t0 = time.time()
json.dump([t0 - 3 * 86400, t0 - 3600, t0 - 1200], open(sf, "w"))
starts = P.record_start(sf, t0)
check("a start is recorded and old ones dropped", len(starts) == 3 and json.load(open(sf)) == starts, starts)
sm = P.starts_summary(starts, t0)
check("starts: up since the last, 2 in 30 min", sm["up"] == 0 and sm["last30"] == 2, sm)
check("starts today counts from local midnight", P.starts_summary([t0 - 86400 * 1.5], t0)["today"] == 0)
check("an unreadable record is empty", P.load_starts(os.path.join(os.environ["TOKENBATON_HOME"], "none.json")) == [])

# the copilot line
ln = P.perf_line({"p95": 180.4}, 0, 48.2, {"up": 400, "today": 3, "last30": 3})
check("copilot line", ln == "PERF: /api/sessions p95 180 ms, 0 aborts in 5 min, load 48, restarted 3x in 30 min", ln)
ln = P.perf_line({"p95": 412.0}, 1, 3.0, {"up": 7300, "today": 1, "last30": 0})
check("copilot line says over budget, and uptime", "(over the 200 ms budget)" in ln and "1 abort in" in ln and "up 2h01m" in ln, ln)

# test instances: /proc read, only board-web processes with TOKENBATON_BOARD_TEST=1
pr = tempfile.mkdtemp(prefix="baton-perf-proc-")
for pid, cmd, env in [("11", b"python3\0/x/bin/tokenbaton-board-web\0--port\0007478", b"A=1\0TOKENBATON_BOARD_TEST=1\0"),
                      ("12", b"python3\0/x/bin/tokenbaton-board-web\0", b"A=1\0"),
                      ("13", b"vim\0", b"TOKENBATON_BOARD_TEST=1\0"), ("14", b"python3\0tokenbaton-board-web", b"TOKENBATON_BOARD_TEST=1")]:
    os.makedirs(f"{pr}/{pid}"); open(f"{pr}/{pid}/cmdline", "wb").write(cmd); open(f"{pr}/{pid}/environ", "wb").write(env)
check("test instances counted from /proc, not itself", P.test_instances(pr, me=14) == 1, P.test_instances(pr, me=14))

# cost per request: well under 1 ms (the add itself is a few microseconds)
pf4 = P.Perf()
n = 50000
t = time.perf_counter()
for i in range(n):
    pf4.add("/api/sessions", 1.0)
us = (time.perf_counter() - t) / n * 1e6
check(f"recording a request costs {us:.1f} µs (< 50)", us < 50)

# the glue in baton: requests timed, hung-up replies counted, streams skipped, the wake line and the snapshot line
bw = load("bw", "tokenbaton-board-web")


class FakeH:
    def __init__(self, path):
        self.path, self._perf_ab = path, False


def ok_reply(self):
    time.sleep(0.003)


def hung_up(self):
    w = bw._AbortWatch(type("W", (), {"write": lambda s, b: (_ for _ in ()).throw(BrokenPipeError())})(), self)
    try:
        w.write(b"x")
    except BrokenPipeError:
        pass                                   # swallowed, like snapshot_reply does


bw._perf_req(ok_reply)(FakeH("/api/sessions?x=1"))
st = bw.PERF.stats("/api/sessions")
check("a request is timed under its path", st["n"] == 1 and st["p50"] >= 3, st)
bw._perf_req(hung_up)(FakeH("/api/sessions"))
check("a reply the client hung up on counts as an abort, even when swallowed", len(bw.PERF.aborts()) == 1, bw.PERF.aborts())
bw._perf_req(hung_up)(FakeH("/api/term?ids=%1"))
check("a stream closing is not an abort, nor timed", len(bw.PERF.aborts()) == 1 and bw.PERF.stats("/api/term")["n"] == 0)
check("the handler class is wrapped", getattr(bw.H.do_GET, "__wrapped__", None) is not None and bw.H.setup is bw._perf_setup)
walks = []
_ti = bw.bperf.test_instances
bw.bperf.test_instances = lambda *a: walks.append(1) or 2
bw._perf_cache.update(t=0.0, r=None, tests=(0.0, 0))
r = bw.perf_report()
check("/api/perf never walks /proc on a request (on live that walk held the reply 2-4 s)", not walks, walks)
check("the background scan fills the test count the report shows", bw.perf_tests_scan() == 2 and bw.perf_tests() == 2 and len(walks) == 1)
bw.bperf.test_instances = _ti
r = bw.perf_report()
check("/api/perf report has the numbers the page shows", all(k in r for k in ("endpoints", "aborts", "load", "starts", "sessions", "tests", "recent", "budget"))
      and r["recent"]["aborts"] == 1, list(r))
evs, lines = bw.auto_lines([{"t": time.time(), "kind": "perf", "id": "", "label": "", "p95": 340.0, "line": bw.perf_copilot_line()}],
                           bw.auto_settings())
check("an over-budget wake has its own line", len(lines) == 1 and "baton itself is slow" in lines[0] and "340 ms" in lines[0]
      and "PERF: /api/sessions p95" in lines[0], lines)
check("the copilot line comes from the live record", bw.perf_copilot_line().startswith("PERF: /api/sessions p95 "))

print("\nperf record: " + ("all passed" if not fails else f"{fails} failed"))
sys.exit(1 if fails else 0)
