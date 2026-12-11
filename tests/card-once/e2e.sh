#!/usr/bin/env bash
# a card runs once, end to end, on a test instance of its own (unit tokenbaton-board-test-once, port 7557 or the next
# free one, tmux -L baton-test-once, state in ~/.cache/tokenbaton-board-test-once). Claude is
# tests/sessionflow/fake-launch.sh, the copilot tests/card-once/fake-cop.py. tests/card-once/e2e.py:
#   API: one 'new' card asked to run at once by approve-all from two pages, the tray and a click: one session;
#        one 'send' card sent 5 times at once: typed once; a later click returns the first result
#   pages: two real browser pages click the tray's Approve on one 'new' card at the same moment: one session
#          (tests/card-once/page.mjs, headless Chromium on Legion at nice 19, unless LOCAL=1)
#   auto vs click: a steer card from an automatic update runs by itself at its due time while two clicks race it:
#                  typed once
#   tests/card-once/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-once TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-once"
export TOKENBATON_TEST_TMUX=baton-test-once TOKENBATON_TEST_OWNER="${TOKENBATON_TEST_OWNER:-card-once e2e $$}" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_COP_FAKE="$PWD/tests/card-once/fake-cop.py" TOKENBATON_TEST_LAUNCH="$PWD/tests/sessionflow/fake-launch.sh" FAKE_DELAY=0.001
PORT="${ONCE_PORT:-7557}" H="$TOKENBATON_TEST_HOME"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1' EXIT
up=
for attempt in 1 2 3 4; do
  while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
  [[ "$PORT" =~ ^(7461|7462|7464|7465|7467|7468|7471|7497|7537)$ ]] && { PORT=$((PORT+10)); continue; }
  URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start the test instance"; exit 1; }
  for i in $(seq 1 80); do
    ss -ltnp 2>/dev/null | grep ":$PORT " | grep -q "pid=$(systemctl --user show -p MainPID --value "$TOKENBATON_TEST_UNIT")," && { up=1; break; }
    systemctl --user is-active --quiet "$TOKENBATON_TEST_UNIT" || break; sleep 0.5
  done
  [[ -n "$up" ]] && break; PORT=$((PORT+10))
done
[[ -n "$up" ]] || { echo "FAIL the test instance never held a port"; exit 1; }
BASE="${URL%%/?t=*}"; echo "   instance on port $PORT"
for i in $(seq 1 30); do [[ -s "$H/board-web.token" ]] && break; sleep 0.5; done
nice -n19 ionice -c3 python3 tests/card-once/e2e.py "$BASE" "$H"; rc=$?
echo; [[ $rc == 0 ]] && echo "card-once e2e: all passed" || echo "card-once e2e: failed"
exit $rc
