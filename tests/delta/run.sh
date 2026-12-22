#!/usr/bin/env bash
# Runs ON the browser's machine (Legion): a test baton of its own (127.0.0.1:7462, tmux -L baton-test-delta, state in a temp
# dir) seeded to the real one's size, then the given browser script; a RESTART line it prints restarts the instance.
#   tests/delta/run.sh <script.mjs> [args]        BIN=<another checkout's bin> PORT=7462
set -euo pipefail
cd "$(dirname "$0")/../.."
PORT="${PORT:-7462}" BIN="${BIN:-$PWD/bin}" S="baton-test-delta-$PORT" H="$(mktemp -d /tmp/baton-delta-XXXXXX)" SP=""
export TOKENBATON_HOME="$H" TOKENBATON_BOARD_TEST=1 TOKENBATON_TMUX_SOCKET="$S" TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_COP_FAKE="$PWD/tests/stream/fake-claude.py" \
  TOKENBATON_ASKS_LOOP=0 TOKENBATON_TRACK_GH=0 BATON_STT_AUTOFETCH=0
unset TMUX TMUX_PANE || true
ss -ltn | grep -q "127.0.0.1:$PORT " && { echo "port $PORT is taken"; exit 2; }
stop() { [[ -n "$SP" ]] && { kill "$SP" 2>/dev/null || true; wait "$SP" 2>/dev/null || true; }; SP=""; }
trap 'stop; tmux -L "$S" kill-server 2>/dev/null || true; rm -rf "$H"' EXIT
start() { python3 "$BIN/tokenbaton-board-web" --bind 127.0.0.1 --port "$PORT" >>"$H/server.log" 2>&1 & SP=$!; }
mkdir -p "$H/panes"; tmux -L "$S" kill-server 2>/dev/null || true
tmux -L "$S" -f /dev/null new-session -d -s test -x 200 -y 50; tmux -L "$S" set-environment -g TOKENBATON_HOME "$H"
python3 tests/delta/seed.py "$H"; start
URL="$(python3 "$BIN/tokenbaton-board-web" --url --bind 127.0.0.1 --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$(cat "$H/board-web.token" 2>/dev/null)" "$BASE/api/sessions" && break; sleep 0.25; done
python3 tests/perf/seed.py "$H" "$S" "$BASE" "$(cat "$H/board-web.token")" 30 >/dev/null || { tail -20 "$H/server.log"; exit 1; }
OUT="$H/out"; : > "$OUT"; n=0
nice -n19 node "$1" "$URL" "${@:2}" >"$OUT" 2>&1 & B=$!
while kill -0 "$B" 2>/dev/null; do
  k="$(grep -c '^RESTART' "$OUT" || true)"; if (( k > n )); then n=$k; stop; sleep 1; start; fi; sleep 0.2
done
rc=0; wait "$B" || rc=$?
cat "$OUT"
if grep -nE 'Traceback|delta store:' "$H/server.log"; then grep -A25 Traceback "$H/server.log" | head -40; echo "FAIL the server logged an error"; rc=1; else echo "ok   no error in the server's log"; fi
exit $rc
