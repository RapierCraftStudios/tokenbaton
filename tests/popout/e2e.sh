#!/usr/bin/env bash
# baton pop-out windows end to end, on a test instance of its own (unit tokenbaton-board-test-popout, port 7494,
# tmux -L baton-test-popout, state in ~/.cache/tokenbaton-board-test-popout), seeded with 10 stand-in sessions
# (tests/perf/seed.py) and the stand-in copilot. Then tests/popout/e2e.mjs drives headless Chromium (browser
# fallback: window.open). The browser runs on the test runner at nice 19 / idle I/O (tests/on-runner); LOCAL=1 runs it here, niced.
#   tests/popout/e2e.sh        POPOUT_PORT=7494 to move it
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-popout TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-popout"
export TOKENBATON_TEST_TMUX=baton-test-popout TOKENBATON_TEST_OWNER="popout e2e" TOKENBATON_TEST_HOURS=1
export TOKENBATON_TEST_LOCK="$HOME/.cache/tokenbaton-board-test-popout.lock" TOKENBATON_TEST_FRONT=7495 TOKENBATON_TEST_HTTPS_PORT=7496
export TOKENBATON_COP_FAKE="$PWD/tests/stream/fake-claude.py" FAKE_DELAY=0.02
export TOKENBATON_BOARD_AUTOLABEL=0
PORT="${POPOUT_PORT:-7494}" H="$TOKENBATON_TEST_HOME" S=baton-test-popout
[[ "$PORT" =~ ^(7461|7465|7471|7462|7482|7483)$ ]] && { echo "port $PORT belongs to someone else" >&2; exit 2; }
trap 'bin/tokenbaton-board-test stop >/dev/null 2>&1' EXIT
PORT="$(free_port "$PORT")"
URL="$(bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$(cat "$H/board-web.token")" "$BASE/api/ws" && break; sleep 0.5; done
IDS="$(python3 tests/perf/seed.py "$H" "$S" "$BASE" "$(cat "$H/board-web.token")" 10)"
export POPOUT_IDS="$IDS"
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 node "tests/popout/${POPOUT_SCRIPT:-e2e.mjs}" "$URL"
else timeout 600 tests/on-runner env POPOUT_IDS="$IDS" NOJOB="${NOJOB:-}" nice -n19 ionice -c3 node "tests/popout/${POPOUT_SCRIPT:-e2e.mjs}" "$URL"; fi
