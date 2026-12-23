#!/usr/bin/env bash
# The usage endpoint is asked once for everyone: the windows' own check (bin/tokenbaton) and `tokenbaton prime` share one
# answer, one lock and one back-off per account, obey Retry-After, and figures keep the time they were read.
# 2026-12-17..23: 1,211 of about 8,800 prime checks were refused with HTTP 429; on 23 Dec only on the two
# accounts sessions were using, whose windows asked every minute.
# A stand-in endpoint on 127.0.0.1 counts the requests; scratch HOME, no real account.
#   tests/usage-backoff.sh
set -uo pipefail
cd "$(dirname "$0")/.."
. tests/port.sh
T="$(mktemp -d)"; SRV=""
trap '[[ -n "$SRV" ]] && kill "$SRV" 2>/dev/null; rm -rf "$T"' EXIT
mkdir -p "$T/home" "$T/acc" "$T/srv"
PORT="$(free_port 7890)"
cat > "$T/srv.py" <<'PY'
import http.server, os, sys
d = sys.argv[2]
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        n = self.path.rsplit("/", 1)[1]
        with open(os.path.join(d, "hits." + n), "a") as f: f.write("x\n")
        code, after, body = 200, "", b""
        try: code, after = (open(os.path.join(d, "refuse." + n)).read().split() + [""])[:2]
        except OSError: body = open(os.path.join(d, n + ".json"), "rb").read()
        self.send_response(int(code))
        if after: self.send_header("Retry-After", after)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
PY
python3 -I "$T/srv.py" "$PORT" "$T/srv" & SRV=$!
for i in $(seq 1 50); do port_taken "$PORT" && break; sleep 0.1; done
export HOME="$T/home" TOKENBATON_HOME="$T/acc" TOKENBATON_PROFILES=1 TOKENBATON_USAGE_URL="http://127.0.0.1:$PORT/{n}"
export TOKENBATON_CLAUDE=/bin/false no_proxy=127.0.0.1
unset CLAUDE_CONFIG_DIR TMUX_PANE
fails=0
ok() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; echo "$OUT" | sed 's/^/     | /'; tail -n +1 "$T"/acc/used.* 2>/dev/null | sed 's/^/     | /'; fails=$((fails + 1)); fi; }
hits() { if [[ -e "$T/srv/hits.1" ]]; then wc -l < "$T/srv/hits.1"; else echo 0; fi; }
reset() { rm -rf "$T"/acc/* "$T"/srv/hits.1 "$T"/srv/refuse.1; now="$(date +%s)"; }
prime() { OUT="$(bin/tokenbaton-ctl prime 2>&1)"; }
pick() { OUT="$(bin/tokenbaton --pick 2>&1)"; }
age() { python3 -I - "$T/acc" "$1" <<'PY'    # make the shared answer $1 seconds old
import os, sys, time
d, s = sys.argv[1], int(sys.argv[2])
for f in ("used.1", "used.1.win"):
    p = os.path.join(d, f); w = open(p).read().split(); w[-1] = str(int(time.time()) - s)
    open(p, "w").write(" ".join(w) + "\n"); os.utime(p, (time.time() - s,) * 2)
PY
}
usage() { echo "{\"five_hour\":{\"utilization\":$1,\"resets_at\":\"2099-01-01T00:00:00.5+00:00\"},\"seven_day\":{\"utilization\":20,\"resets_at\":\"2099-01-05T00:00:00Z\"},\"limits\":[{\"percent\":$2,\"scope\":{}},{\"percent\":97,\"scope\":{\"model\":\"m\"}}]}" > "$T/srv/1.json"; }
mkdir -p "$HOME/.claude-1"
echo "{\"claudeAiOauth\":{\"accessToken\":\"SECRET\",\"refreshToken\":\"R\",\"expiresAt\":$(( ($(date +%s) + 7200) * 1000 )),\"refreshTokenExpiresAt\":$(( ($(date +%s) + 90000) * 1000 ))}}" > "$HOME/.claude-1/.credentials.json"

# ── one answer for everyone ──
reset; usage 10 30; pick
ok "a window's check asks once and keeps both windows' figures" '[[ $(hits) == 1 && $OUT == 1 && $(cut -d" " -f1 "$T/acc/used.1") == 30 && $(cut -d" " -f1,3 "$T/acc/used.1.win") == "10 20" ]]'
prime
ok "prime takes that answer instead of asking again" '[[ $(hits) == 1 && $OUT == *"5h 10%"*"ok, windows running"* ]]'
rm "$T/acc/live.1"; age 200; prime
ok "...and writes live.N with the time it was read, not now" '[[ $(hits) == 1 ]] && (( $(cut -d" " -f5 "$T/acc/live.1") <= now - 199 ))'
echo "55 4102444800 20 4102444800 $(date +%s)" > "$T/acc/live.1"; prime
ok "a newer status-line figure in live.N stays" '[[ $(cut -d" " -f1 "$T/acc/live.1") == 55 ]]'
reset; prime; pick
ok "a window takes prime's answer, counted the same way" '[[ $(hits) == 1 && $OUT == 1 && $(cut -d" " -f1 "$T/acc/used.1") == 30 ]]'
age 241; prime
ok "an answer over 4 minutes old is asked for again" '[[ $(hits) == 2 ]]'

# ── how often a window asks ──
reset; usage 10 30; pick; age 100; pick
ok "an account with room is not asked about again within 3 minutes" '[[ $(hits) == 1 ]]'
age 185; pick
ok "...and is after that" '[[ $(hits) == 2 ]]'
reset; usage 85 85; pick; age 65; pick
ok "an account at 80% or more is asked about every minute, as before" '[[ $(hits) == 2 ]]'

# ── refused ──
reset; usage 10 30; pick; age 200; echo 429 > "$T/srv/refuse.1"; pick
due="$(head -1 "$T/acc/used.1.retry")"
ok "a 429 without Retry-After waits 5 minutes and keeps the figure and its age" '(( due >= now + 295 && due <= now + 310 )) && (( $(cut -d" " -f2 "$T/acc/used.1") <= now - 199 ))'
age 300; prime; prime; pick
ok "prime and windows leave the account alone meanwhile, and prime says how old the figures are" '[[ $(hits) == 2 ]]; n=$?; prime; [[ $n == 0 && $(hits) == 2 && $OUT == *"backing off"*"last figures 5 min old"* ]]'
printf '%s\n1\n' "$(( now - 1 ))" > "$T/acc/used.1.retry"; prime
due="$(head -1 "$T/acc/used.1.retry")"
ok "a second 429 in a row, whoever got the first, waits 10 minutes" '[[ $(hits) == 3 && $OUT == *"HTTP 429"* ]] && (( due >= now + 595 && due <= now + 615 ))'
printf '%s\n7\n' "$(( now - 1 ))" > "$T/acc/used.1.retry"; pick; due="$(head -1 "$T/acc/used.1.retry")"
ok "never more than 15 minutes of its own" '(( due >= now + 895 && due <= now + 915 ))'
for who in prime pick; do
  reset; echo "429 1200" > "$T/srv/refuse.1"; $who; due="$(head -1 "$T/acc/used.1.retry")"
  ok "$who obeys Retry-After" '[[ $(hits) == 1 ]] && (( due >= now + 1195 && due <= now + 1215 ))'
done
reset; echo "429 0" > "$T/srv/refuse.1"; prime; due="$(head -1 "$T/acc/used.1.retry")"
ok "Retry-After: 0 does not mean ask at once" '(( due >= now + 295 ))'
echo $(( now + 200 )) > "$T/acc/used.1.retry"; prime
ok "a back-off written by a window from before this change holds for prime" '[[ $(hits) == 1 && $OUT == *"backing off"* ]]'
rm "$T/srv/refuse.1"; echo $(( now - 1 )) > "$T/acc/used.1.retry"; prime
ok "a good answer ends the back-off" '[[ $(hits) == 2 && ! -e "$T/acc/used.1.retry" ]]'

# ── the lock ──
reset; mkdir "$T/acc/used.1.lock"; ( sleep 1; echo "7 4102444800 8 4102444800 $(date +%s)" > "$T/acc/used.1.win"; rmdir "$T/acc/used.1.lock" ) & w=$!; prime; wait "$w"
ok "prime waits for a check that is running and takes its answer" '[[ $(hits) == 0 && $OUT == *"5h 7%"* ]]'
reset; mkdir "$T/acc/used.1.lock"; touch -d "-2 minutes" "$T/acc/used.1.lock"; prime
ok "a lock left behind is cleared" '[[ $(hits) == 1 && ! -e "$T/acc/used.1.lock" ]]'
ok "no token is ever printed" '[[ $OUT != *SECRET* ]]'
echo; [[ $fails == 0 ]] && echo "usage back-off: all passed" || echo "usage back-off: $fails failed"
exit $((fails > 0))
