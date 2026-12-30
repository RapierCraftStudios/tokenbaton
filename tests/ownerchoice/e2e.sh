#!/usr/bin/env bash
# A session ends its turn with a choice for the owner in plain text: its project copilot is woken at once, in quiet hours
# too, and the Decisions tray shows the choice at 390 px and on desktop until the owner replies. A test instance of its own
# (unit tokenbaton-board-test-choice, port 7527, tmux -L baton-test-choice) with stand-in sessions and a stand-in copilot;
# the browser runs on the test runner (tests/on-runner, nice 19 and ionice idle; LOCAL=1: here).   tests/ownerchoice/e2e.sh [shotdir]
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
# the wait for another suite on the runner comes first: later it would run into this one's own time limits
[[ "${LOCAL:-0}" == 1 || "${PAGE:-1}" == 0 ]] || tests/on-runner --sync-only || { echo "FAIL no turn on the test runner"; exit 75; }
N=choice
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$N TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$N"
export TOKENBATON_TEST_TMUX=baton-test-$N TOKENBATON_TEST_OWNER="owner choice e2e $$" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_COP_FAKE="$PWD/tests/ownerchoice/fake-cop.py"
PORT=7527; PORT="$(free_port "$PORT")"
TR="$HOME/.claude/projects/-baton-test-$N"       # the stand-in sessions' transcripts, where baton looks for them
O="$(mktemp -d "$HOME/.cache/ownerchoice-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$TR" "$O"' EXIT
nice -n19 bin/tokenbaton-board-test start --port "$PORT" > "$O/start" || { echo "FAIL could not start the test instance"; exit 1; }
URL="$(tail -1 "$O/start")"
echo "   instance on port $PORT"
nice -n19 ionice -c3 python3 tests/ownerchoice/e2e.py "${URL%%/?t=*}" "$TOKENBATON_TEST_HOME" "$TOKENBATON_TEST_TMUX" "$TR" "$O" "${1:-}"; rc=$?
[[ $rc == 0 ]] && echo "owner choice e2e: all passed" || echo "owner choice e2e: failed"
exit $rc
