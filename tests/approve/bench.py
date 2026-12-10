#!/usr/bin/env python3
"""approve latency, against a TEST instance only (tokenbaton-board-test), never the real baton (:7461/:7465).
   python3 tests/approve/bench.py http://<host>:<port>/?t=<token> --tmux <its tmux socket> [--n 10]
Approving a copilot "send" card is POST /api/send with a cop record. For each send this times the reply (what the
card waits for), and when the text has actually arrived in the pane (tmux capture of the test server)."""
import http.cookiejar, json, statistics, subprocess, sys, time, urllib.request
from urllib.parse import urlparse

base = sys.argv[1]
if any(f":{p}" in base for p in (7461, 7465)):
    sys.exit("give a test instance's address, never the real baton")
arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
SOCK, N = arg("--tmux", ""), int(arg("--n", 10))
if not SOCK or SOCK == "default":
    sys.exit("--tmux: the test instance's own tmux socket")
u = urlparse(base)
root = f"{u.scheme}://{u.netloc}"
jar = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
op.open(base).read()                                    # sign in (sets the cookie)


def api(path, body=None):
    req = urllib.request.Request(root + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "X-Board": "1", "Origin": root})
    return json.loads(op.open(req, timeout=30).read() or b"{}")


ids = [s["id"] for s in api("/api/sessions")["sessions"]]
pid = ids[0]
reply, landed = [], []
for i in range(N):
    mark = f"bench{int(time.time() * 1000) % 10**8}x{i}"
    t = time.time()
    api("/api/send", {"id": pid, "text": f"echo {mark}", "cop": {"why": "bench", "user": "bench"}})
    reply.append((time.time() - t) * 1000)
    while time.time() - t < 15:
        if mark in subprocess.run(["tmux", "-L", SOCK, "capture-pane", "-p", "-t", pid], capture_output=True, text=True).stdout:
            break
        time.sleep(0.01)
    landed.append((time.time() - t) * 1000)
    time.sleep(0.5)
f = lambda xs: f"median {statistics.median(xs):.0f} ms, max {max(xs):.0f} ms"
print(f"sessions {len(ids)}  sends {N}")
print(f"reply (card can update): {f(reply)}")
print(f"text in the pane:        {f(landed)}")
