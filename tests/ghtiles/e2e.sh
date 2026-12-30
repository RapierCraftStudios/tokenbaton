#!/usr/bin/env bash
# GitHub tiles end to end, on a test instance of its own (unit tokenbaton-board-test-ght, port 7479, tmux -L
# baton-test-ght, state in ~/.cache/tokenbaton-board-test-ght), its GitHub replies from synthetic recordings
# (tests/ghtiles/make_fixtures.py; TOKENBATON_GHT_FIXTURES, every call logged). The browser runs on the test runner (tests/on-runner;
# LOCAL=1 runs it here, niced); a tiny control server here switches the recorded state (running → failed), reads the
# call log and makes the tracker poller's auto-open.
#   tests/ghtiles/e2e.sh [--shots <dir on the browser's machine>]
# GHT_FIXDIR=<dir of recorded replies> GHT_RUN=<target> GHT_PR=<target>: another set (e.g. a real repo's, recorded with
# tests/ghtiles/record.py and kept out of the repo) for screenshots only: SHOTS_ONLY=1.
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
I="${GHT_INSTANCE:-ght}"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="ghtiles e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_TRACK_GH=0 TOKENBATON_GHT_EVERY=3 TOKENBATON_GHT_IDLE=20
PORT="${GHT_PORT:-7479}" H="$TOKENBATON_TEST_HOME"
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
W="$(mktemp -d "$HOME/.cache/baton-ght-e2e.XXXXXX")"
nice -n19 python3 tests/ghtiles/make_fixtures.py "$W/fx" >/dev/null
mkdir -p "$W/live"
if [[ -n "${GHT_FIXDIR:-}" ]]; then cp "$GHT_FIXDIR"/*.json "$W/live/"; else cp "$W/fx/running/"* "$W/live/"; fi
export TOKENBATON_GHT_FIXTURES="$W/live"
# a report with GitHub links (served by the instance under /r/<key>/: a sandboxed frame)
export TOKENBATON_REPORTS="$W/reports"; mkdir -p "$W/reports/ghlinks"
cat > "$W/reports/ghlinks/index.html" <<'HTML'
<!doctype html><html><head><meta name="viewport" content="width=device-width"><title>links</title>
<style>body{font:16px sans-serif;margin:16px} a{display:block;padding:12px 0}</style></head><body>
<h1 id="h">Release notes</h1>
<a id="iss" href="https://github.com/acme/shop/issues/81">issue 81</a>
<a id="job" href="https://github.com/acme/shop/actions/runs/7001/job/900003">the deploy job</a>
<a id="cmt" href="https://github.com/acme/shop/commit/5be4c2d0a1f3e9b8c7d6e5f4a3b2c1d0e9f8a7b6">a commit</a>
<a id="root" href="https://github.com/acme/shop" target="_blank">the repo</a>
<a id="own" href="https://github.com/acme/shop/pull/88">handled by the page itself</a>
<script>document.getElementById("own").addEventListener("click", e => { e.preventDefault(); document.body.dataset.own = "yes"; });
addEventListener("click", e => { if (e.target.closest("#root")) { e.preventDefault(); document.body.dataset.root = e.defaultPrevented ? "stayed" : ""; } });</script>
</body></html>
HTML
printf '<html><head>plain text, not a page\n' > "$W/reports/ghlinks/x.txt"
PORT="$(free_port "$PORT")"
URL="$(bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
RKEY="$(TOKENBATON_HOME="$H" python3 -c '
import importlib.machinery as m, importlib.util as u
L = m.SourceFileLoader("bw", "bin/tokenbaton-board-web"); b = u.module_from_spec(u.spec_from_loader("bw", L)); L.exec_module(b); print(b.rkey())' 2>/dev/null)"
CP="$(( 7600 + RANDOM % 300 ))" SECRET="$(head -c 18 /dev/urandom | base64 | tr -d '/+=')" HOST="$(sed -E 's#^https?://([^:/]+).*#\1#' <<< "$BASE")"
GW="$W" GH_HOME="$H" CTL_SECRET="$SECRET" python3 - "$HOST" "$CP" <<'PY' & CTLPID=$!
import hmac, json, os, shutil, subprocess, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
W, H, SECRET = os.environ["GW"], os.environ["GH_HOME"], os.environ["CTL_SECRET"]
class C(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def out(self, code, body):
        b = body.encode(); self.send_response(code); self.send_header("Content-Length", str(len(b))); self.send_header("Access-Control-Allow-Origin", "*"); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        if not hmac.compare_digest(self.headers.get("X-Ctl", ""), SECRET): return self.out(403, "no")
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        live = os.path.join(W, "live")
        if self.path == "/state":                       # the recorded GitHub moves on: running → failed / success
            src = os.path.join(W, "fx", req["s"])
            for f in os.listdir(src): shutil.copy(os.path.join(src, f), live)
            return self.out(200, "ok")
        if self.path == "/calls":                       # the instance's GitHub calls so far (and clear the log)
            f = os.path.join(live, "calls.log")
            try: t = open(f).read()
            except OSError: t = ""
            if req.get("clear"): open(f, "w").close()
            return self.out(200, json.dumps([l.split(" ", 1)[1] for l in t.splitlines() if " " in l]))
        if self.path == "/announce":                    # what the tracker poller does when a linked run starts
            code = ("import importlib.machinery as M, importlib.util as U, sys; L = M.SourceFileLoader('bw', 'bin/tokenbaton-board-web'); "
                    "m = U.module_from_spec(U.spec_from_loader('bw', L)); L.exec_module(m); "
                    f"print(m.ght_announce({req['target']!r}, {req.get('why', 'started')!r}, {req.get('pids', [])!r}, {req.get('dir', '')!r}, {req.get('title', '')!r}, {req.get('once', '')!r}))")
            r = subprocess.run([sys.executable, "-c", code], env={**os.environ, "TOKENBATON_HOME": H, "TOKENBATON_BOARD_TEST": "1", "TOKENBATON_TMUX_SOCKET": "ght-ctl-none"},
                               capture_output=True, text=True)
            return self.out(200 if r.returncode == 0 else 500, r.stdout + r.stderr[-400:])
        self.out(404, "?")
ThreadingHTTPServer((sys.argv[1], int(sys.argv[2])), C).serve_forever()
PY
trap 'kill $CTLPID 2>/dev/null; bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$W"' EXIT
fails=0
for i in $(seq 1 40); do curl -sf -o /dev/null -H "Cookie: bt=$(cat "$H/board-web.token")" "$BASE/api/sessions" && break; sleep 0.5; done
ok() { if eval "$1"; then echo "PASS  $2"; else echo "FAIL  $2"; fails=$((fails+1)); fi; }
rp="$(curl -s "$BASE/r/$RKEY/ghlinks/")"
ok '[[ "$rp" == *"<head><script>/* baton: a GitHub link"* && "$rp" == *"<h1 id=\"h\">Release notes"* ]]' "a report page gets baton's GitHub-link script right after <head>"
tx="$(curl -s "$BASE/r/$RKEY/ghlinks/x.txt")"
ok '[[ "$tx" == "<html><head>plain text"* && "$tx" != *"baton-report"* ]]' "only HTML pages get it"
CK="Cookie: bt=$(cat "$H/board-web.token")"
if [[ -z "${GHT_FIXDIR:-}" ]]; then
  # /api/sessions: a tile polling doesn't change its ETag (GitHub views ride on their own route)
  e1="$(curl -s -D - -o /dev/null -H "$CK" "$BASE/api/sessions" | tr -d '\r' | awk -F': ' 'tolower($1)=="etag"{print $2}')"
  for k in 1 2 3; do curl -s -o /dev/null -H "$CK" "$BASE/api/gh?target=acme/shop%23run/7001"; done
  sleep 3
  e2="$(curl -s -D - -o /dev/null -H "$CK" "$BASE/api/sessions" | tr -d '\r' | awk -F': ' 'tolower($1)=="etag"{print $2}')"
  ok '[[ -n "$e1" && "$e1" == "$e2" ]]' "/api/sessions keeps its ETag while a GitHub view is polled ($e1 / $e2)"
  ok '[[ "$(curl -s -o /dev/null -w "%{http_code}" -H "$CK" "$BASE/api/gh?target=javascript:x")" == 400 ]]' "a bad target is refused"
  # p95 of /api/sessions with 3 GitHub views polling vs none (same instance, interleaved)
  P="$(BASE="$BASE" CK="$CK" nice -n19 python3 - <<'PY'
import http.client, os, threading, time, urllib.parse
u = urllib.parse.urlparse(os.environ["BASE"]); hd = {"Cookie": os.environ["CK"].split(": ", 1)[1]}
def get(path):
    c = http.client.HTTPConnection(u.hostname, u.port, timeout=10); c.request("GET", path, headers=hd); r = c.getresponse(); r.read(); c.close()
def p95(n=150):
    ts = []
    for _ in range(n):
        t = time.perf_counter(); get("/api/sessions"); ts.append((time.perf_counter() - t) * 1000)
    ts.sort(); return ts[int(len(ts) * .95)]
import subprocess, sys
off = p95()
# three tiles' worth of /api/gh, each asked every second (pages ask every 5 s) with the version it has, in a process of its own
poll = subprocess.Popen([sys.executable, "-c", """
import http.client, json, os, time, urllib.parse
u = urllib.parse.urlparse(os.environ["BASE"]); hd = {"Cookie": os.environ["CK"].split(": ", 1)[1]}; v = {}
while True:
    for t in ("acme/shop%23run/7001", "acme/shop%23pr/88", "acme/shop%23run/7002"):
        c = http.client.HTTPConnection(u.hostname, u.port, timeout=10); c.request("GET", f"/api/gh?target={t}&v={v.get(t, 0)}", headers=hd)
        j = json.loads(c.getresponse().read() or b"{}"); c.close(); v[t] = j.get("ver", 0)
    time.sleep(1)
"""], env=os.environ)
time.sleep(2)
on = p95(); poll.kill(); off2 = p95()
print(f"{min(off, off2):.2f} {on:.2f}")
PY
)"
  read -r OFF ON <<< "$P"
  ok 'python3 -c "import sys; sys.exit(0 if $ON <= $OFF * 1.15 + 2 else 1)"' "/api/sessions p95 with GitHub views polling: ${ON} ms vs ${OFF} ms without (budget off*1.15+2)"
  curl -s -o /dev/null -X POST -H "X-Ctl: $SECRET" -d '{"clear": 1}' "http://$HOST:$CP/calls"
fi
E=(env GHT_CTL="http://$HOST:$CP" GHT_CTL_SECRET="$SECRET" GHT_RUN="${GHT_RUN:-acme/shop#run/7001}" GHT_PR="${GHT_PR:-acme/shop#pr/88}" SHOTS_ONLY="${SHOTS_ONLY:-}" GHT_ISSUE="${GHT_ISSUE:-}" GHT_MORE="${GHT_MORE:-}" GHT_RKEY="$RKEY")
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 "${E[@]}" node tests/ghtiles/e2e.mjs "$URL" "$@" || fails=$((fails+1))
else timeout 600 tests/on-runner "${E[@]}" node tests/ghtiles/e2e.mjs "$URL" "$@" || fails=$((fails+1)); fi
echo; [[ $fails == 0 ]] && echo "ghtiles e2e: all passed" || { echo "ghtiles e2e: $fails failed"; exit 1; }
