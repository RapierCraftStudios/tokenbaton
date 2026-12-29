#!/usr/bin/env bash
# Sketch frames after a network drop, end to end (tests/sketch/drop.mjs): a test instance of its own on this machine
# (unit tokenbaton-board-test-skdrop, port 7781), the browsers on the test runner at nice 19 (LOCAL=1 runs them here, niced).
#   tests/sketch/drop.sh [--report]
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
I="${SKDROP_INSTANCE:-skdrop}" PORT="${SKDROP_PORT:-7781}"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="sketch drop $$" TOKENBATON_TEST_HOURS=1 TOKENBATON_BOARD_AUTOLABEL=0
PORT="$(free_port "$PORT")"
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)"
trap 'bin/tokenbaton-board-test stop >/dev/null 2>&1' EXIT
TOKENBATON_HOME="$TOKENBATON_TEST_HOME" python3 tests/sketch/seed.py >/dev/null
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$(cat "$TOKENBATON_TEST_HOME/board-web.token" 2>/dev/null)" "${URL%%/?t=*}/api/sessions" && break; sleep 0.5; done
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 node tests/sketch/drop.mjs "$URL" "$@"
else timeout 200 tests/on-runner nice -n19 node tests/sketch/drop.mjs "$URL" "$@"; fi
