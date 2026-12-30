#!/usr/bin/env bash
# the header's counts end to end, on a test instance of its own (unit tokenbaton-board-test-counts, port 7491,
# tmux -L baton-test-counts, state in ~/.cache/tokenbaton-board-test-counts). The browser runs on the test runner
# (tests/on-runner, nice 19 there); LOCAL=1 runs it here at nice 19.   tests/counts/e2e.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
node tests/counts/unit.mjs
I="${COUNTS_INSTANCE:-counts}"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="counts e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
PORT="${COUNTS_PORT:-7491}" H="$TOKENBATON_TEST_HOME"
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
PORT="$(free_port "$PORT")"
URL="$(bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
trap 'bin/tokenbaton-board-test stop >/dev/null 2>&1' EXIT
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$(cat "$H/board-web.token")" "$BASE/api/sessions" && break; sleep 0.5; done
fails=0
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 node tests/counts/e2e.mjs "$URL" || fails=1
else timeout 300 tests/on-runner env SHOT="${SHOT:-}" node tests/counts/e2e.mjs "$URL" || fails=1; fi
echo; [[ $fails == 0 ]] && echo "counts e2e: all passed" || { echo "counts e2e: failed"; exit 1; }
