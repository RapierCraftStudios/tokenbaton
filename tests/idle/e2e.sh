#!/usr/bin/env bash
# What an open baton page draws while nothing on it changes, on a test instance of its own (unit
# tokenbaton-board-test-idle, port 7496, tmux -L baton-test-idle), seeded with 40 stand-in sessions (tests/perf/seed.py).
# The browser runs on the test runner at nice 19 / idle I/O.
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
timeout 1500 tests/on-runner env SECS="${SECS:-10}" ONLY="${ONLY:-}" TRY="${TRY:-}" STRACE="${STRACE:-strace}" CHROME_ARGS="${CHROME_ARGS:-}" nice -n19 ionice -c3 node tests/idle/e2e.mjs "$URL" "$@"
