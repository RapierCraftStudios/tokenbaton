#!/usr/bin/env bash
# "Approve all recommended" after a restart cut an earlier one short (owner 2026-12-22 13:33: "approving all recomended is
# just not working": a restart 6 s after an approve-all left 7 cards claimed as running; every later approve-all got
# "already run", ran nothing, and the cards came back 20 s later). On a test instance of its own (unit
# tokenbaton-board-test-cut, a free port from 7587, tmux -L baton-test-cut), at desktop width and at 390 px:
# the tray holds two 'new' cards, two sends and two questions; one of each kind of card is left 'running' by a restart;
# one click on Approve all (tests/decisions/cut-page.mjs, headless Chromium, on Legion unless LOCAL=1) runs them all,
# once, and the tray stays empty. A third 'new' card, cut short too, is retracted first: it leaves the tray and never runs. tests/decisions/cut-e2e.py drives it.
#   tests/decisions/cut-e2e.sh [1400|390]     one width; without it both, at the same time, each on its own instance
#   CUT_BIN=<another checkout>/bin            test that code instead (the bug, on the code before the fix)
set -uo pipefail
cd "$(dirname "$0")/../.."
if [[ -z "${1:-}" ]]; then
  O="$(mktemp -d)"; "$0" 1400 > "$O/a" 2>&1 & a=$!; "$0" 390 > "$O/b" 2>&1 & b=$!
  wait $a; ra=$?; wait $b; rb=$?; cat "$O/a" "$O/b"; rm -rf "$O"; exit $((ra || rb))
fi
W="$1" BIN="${CUT_BIN:-bin}" N="cut$1${CUT_BIN:+-other}"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$N TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$N"
export TOKENBATON_TEST_TMUX=baton-test-$N TOKENBATON_TEST_OWNER="${TOKENBATON_TEST_OWNER:-decisions cut e2e}" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_COP_FAKE="$PWD/tests/tray/fake-cop.py" TOKENBATON_TEST_LAUNCH="$PWD/tests/sessionflow/fake-launch.sh" FAKE_DELAY=0.001
PORT=$((7587 + (W == 390 ? 1 : 0) ${CUT_BIN:++ 3})); while ss -ltn | grep -q ":$PORT "; do PORT=$((PORT+10)); done
TR="$HOME/.claude/projects/-baton-test-$N"       # the stand-in session's transcript, where baton looks for one
trap 'nice -n19 "$BIN/tokenbaton-board-test" stop >/dev/null 2>&1; rm -rf "$TR"' EXIT
URL="$(nice -n19 "$BIN/tokenbaton-board-test" start --port "$PORT" | tail -1)" || { echo "FAIL could not start the test instance"; exit 1; }
echo "   instance on port $PORT"
nice -n19 python3 tests/decisions/cut-e2e.py "${URL%%/?t=*}" "$TOKENBATON_TEST_HOME" "$TOKENBATON_TEST_UNIT" "$TR" "$W"; rc=$?
[[ $rc == 0 ]] && echo "cut e2e: all passed" || echo "cut e2e: failed"
exit $rc
