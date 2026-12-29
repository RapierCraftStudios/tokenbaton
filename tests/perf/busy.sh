#!/usr/bin/env bash
# /api/sessions stays inside its 200 ms budget while everything it must never wait on is busy, and a client that
# takes its reply in slowly is counted as that client's, not baton's (2026-12-16: the live p95 read 3-173 s for half
# an hour while load was 3; the request threads sat in sendall to the the test runner desktop app, whose link drained ~50 kB/s).
# The real server (Srv + H) on a loopback port of its own, in this process; no tmux, no systemd, no network. Held busy
# the whole time: a slow fake gh holding the tracker locks, a 4 s type_wait (page_send's typing), learner sweeps, and a
# slow scan + build holding the sessions cache lock. Meanwhile 8 stalled readers at a time ask for an 8 MB reply and
# never read it. A normal client polls 120 times: its p95, and the server's own /api/sessions p95, stay under 200 ms;
# the stalls show up as a slow client (and in the copilot's PERF line), and are cut after TOKENBATON_SEND_STALL_S.
#   tests/perf/busy.sh          (runs at nice 19 / idle I/O)
set -euo pipefail
cd "$(dirname "$0")/../.."
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
exec nice -n19 ionice -c3 env TOKENBATON_HOME="$T/home" TOKENBATON_COPILOT_HOME="$T/copilot" TOKENBATON_BOARD_TEST=1 \
  TOKENBATON_TMUX_SOCKET=perf-busy-none TOKENBATON_SEND_STALL_S=2 TOKENBATON_SEND_MAX_S=3 python3 - <<'PY'
import gzip, http.client, importlib.machinery, importlib.util, json, os, socket, threading, time, types
L = importlib.machinery.SourceFileLoader("bw", "bin/tokenbaton-board-web")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
fails = []
ok = lambda c, msg: (print(("PASS " if c else "FAIL ") + msg), c or fails.append(msg))
stop = threading.Event()

# the shared reply: 8 MB that won't compress for a client that asks for it plain (more than any socket buffer holds),
# a small gzip one for the polling client
big = json.dumps({"sessions": [], "pad": os.urandom(4 << 20).hex()}).encode()
m._body = {"raw": big, "gz": gzip.compress(b'{"sessions": [], "now": 1}'), "etag": 'W/"busy"', "t": time.time()}
m._body_ready.set()

# ── everything the request must never wait on, held busy ──
def slow_scan():
    time.sleep(2.0)
    return []
m.board.scan = slow_scan                                  # the background scan: slow
def slow_build():
    with m._lock:                                         # ...and the build holding the cache lock while it works
        time.sleep(1.5)
    return False
m._body_build = slow_build

def fake_gh(args, timeout=30):
    time.sleep(5)                                         # a gh call that hangs (missing PRs, a slow API)
    raise RuntimeError("gh: Could not resolve to a PullRequest with the number of 1.")
m._tgh_call = fake_gh
def gh_poller():
    while not stop.is_set():
        with m._tgh_lock, m._track_lock:                  # the tracker poller's locks, held across the gh call
            try: m._tgh_call(["api", "graphql"])
            except RuntimeError: pass

def slow_type(s, text, enter, hold=False, **_):
    time.sleep(4)                                         # typing into a pane that is slow to echo
m.type_text = slow_type
sess = types.SimpleNamespace(id="%9", state="idle", harness="claude")
def typist():
    while not stop.is_set():
        try: m.type_wait("%9", "hello", True, s=sess)
        except Exception: pass

def learner():
    while not stop.is_set():
        try: m.learn_sweep()
        except Exception: pass
        time.sleep(0.5)

srv = m.Srv(("127.0.0.1", 0), m.H); srv.daemon_threads = True
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
tok = m.token()
for f in (gh_poller, typist, learner):
    threading.Thread(target=f, daemon=True).start()
m._ensure_builder(); m._scan_kick.set()

# ── 8 stalled readers at a time: ask for the 8 MB reply, never read it ──
def staller():
    while not stop.is_set():
        c = socket.socket(); c.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        c.connect(("127.0.0.1", port))
        c.sendall(f"GET /api/sessions HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nCookie: bt={tok}\r\n\r\n".encode())
        stop.wait(8)                                      # well past the server's limits (2 s still, 3 s in all); never read
        c.close()

stallers = [threading.Thread(target=staller, daemon=True) for _ in range(8)]
for t in stallers: t.start()
time.sleep(1.0)

# ── a normal client polls ──
ms = []
for i in range(120):
    t0 = time.perf_counter()
    h = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    h.request("GET", "/api/sessions", headers={"Cookie": f"bt={tok}", "Accept-Encoding": "gzip"})
    r = h.getresponse(); body = r.read(); h.close()
    ms.append((time.perf_counter() - t0) * 1000)
    if r.status != 200: print("status", r.status)
    time.sleep(0.05)
ms.sort(); p95 = ms[int(len(ms) * 0.95) - 1]
ok(p95 < 200, f"a polling client's /api/sessions p95 is {p95:.0f} ms with gh, typing, the learner and the scan held busy (budget 200)")
time.sleep(5)                                             # let the first stalls hit the server's limits
now = time.time()
st = m.PERF.stats("/api/sessions", now)
ok(st["n"] >= 128, f"the stalled requests were counted too ({st['n']} requests)")
ok((st["p95"] or 0) < 200, f"the server's own /api/sessions p95 is {st['p95']} ms: a slow client's drain isn't baton's time")
sc = m.PERF.slow_clients(now)
ok("127.0.0.1" in sc and sc["127.0.0.1"]["max"] >= 1000, f"the stalls show as a slow client: {sc.get('127.0.0.1')}")
ab = m.PERF.aborts(now)
ok(any(k == "/api/sessions" for _, k in ab), f"a client that wouldn't take its reply in was cut ({len(ab)} aborted replies)")
ok(sc.get("127.0.0.1", {}).get("max", 1e9) < 3000 + 2500, f"…by the server, not by the client hanging up at 8 s (longest drain {sc.get('127.0.0.1', {}).get('max')} ms; limit 3 s + one 2 s send)")
line = m.perf_copilot_line()
ok("slow clients" in line and "127.0.0.1" in line and "over the" not in line, f"the copilot's line names the client, not baton: {line}")
dr = m.PERF.stats("drain", now)
ok((dr["max"] or 0) >= 1000, f"drain time kept apart: {dr}")
stop.set()
print("perf busy: all passed" if not fails else f"perf busy: {len(fails)} failed")
import sys; sys.stdout.flush(); os._exit(1 if fails else 0)
PY
