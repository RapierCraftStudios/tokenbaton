#!/usr/bin/env bash
# What an open baton page draws while nothing on it changes, on a test instance of its own (unit
# tokenbaton-board-test-idle, port 7496, tmux -L baton-test-idle), seeded with 40 stand-in sessions (tests/perf/seed.py).
# The browser runs on Legion at nice 19 / idle I/O (WIN=1: Edge on its Windows side, idle priority class).
#   tests/idle/e2e.sh [--out <dir on the browser's machine>] [--no-budget] [--sources]
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-idle TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-idle"
export TOKENBATON_TEST_TMUX=baton-test-idle TOKENBATON_TEST_OWNER="idle e2e" TOKENBATON_TEST_HOURS=1
export TOKENBATON_TEST_LOCK="$HOME/.cache/tokenbaton-board-test-idle.lock" TOKENBATON_TEST_FRONT=7497 TOKENBATON_TEST_HTTPS_PORT=7498
export TOKENBATON_COP_FAKE="$PWD/tests/stream/fake-claude.py" FAKE_DELAY="${FAKE_DELAY:-0.02}" TOKENBATON_BOARD_AUTOLABEL=0
PORT="${IDLE_PORT:-7496}" H="$TOKENBATON_TEST_HOME"
PORT="$(free_port "$PORT")"
URL="$(bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
trap 'bin/tokenbaton-board-test stop >/dev/null 2>&1' EXIT
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$(cat "$H/board-web.token")" "$BASE/api/ws" && break; sleep 0.5; done
nice -n19 python3 tests/perf/seed.py "$H" "$TOKENBATON_TEST_TMUX" "$BASE" "$(cat "$H/board-web.token")" 40 >/dev/null
if [[ "${WIN:-0}" == 1 ]]; then      # Edge on Legion's Windows side, its real GPU: the bytes sent to the GPU process are only countable there
  ssh legion 'if not exist baton-idle mkdir baton-idle' 2>/dev/null; scp -q tests/idle/e2e.mjs legion:baton-idle/e2e.mjs 2>/dev/null
  timeout 1500 ssh legion "cd baton-idle && set SECS=${SECS:-10}&& set ONLY=${ONLY:-}&& set TRY=${TRY:-}&& set CHROME=C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe&& start /low /b /wait node e2e.mjs $URL $*" 2>&1 | tr -d '\r'
else timeout 1500 legion-run env SECS="${SECS:-10}" ONLY="${ONLY:-}" TRY="${TRY:-}" STRACE="${STRACE:-strace}" CHROME_ARGS="${CHROME_ARGS:-}" nice -n19 ionice -c3 node tests/idle/e2e.mjs "$URL" "$@"
fi
