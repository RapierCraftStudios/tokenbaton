#!/usr/bin/env bash
# The Decisions tray, server side, on a test instance of its own (unit tokenbaton-board-test-tray, port 7507, tmux -L
# baton-test-tray, state in ~/.cache/tokenbaton-board-test-tray). Three idle stand-in sessions and one in state "ask",
# a seeded copilot log and questions file (tests/tray/seed.py); checks /api/sessions .decisions, /api/decisions actions,
# approve through /api/copilot/batch, answer through /api/copilot/question, supersede, snooze, the ETag and the speed of
# /api/sessions with 40 items vs none. Python only, no browser: runs here at nice 19.   tests/tray/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-tray TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-tray"
export TOKENBATON_TEST_TMUX=baton-test-tray TOKENBATON_TEST_OWNER="${TOKENBATON_TEST_OWNER:-tray e2e $$ in $(basename "$PWD")}" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_COP_FAKE="$PWD/tests/tray/fake-cop.py"
PORT="${TRAY_PORT:-7507}" H="$TOKENBATON_TEST_HOME"
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/tray-e2e-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
up=
for attempt in 1 2 3 4; do
  while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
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
nice -n19 ionice -c3 python3 tests/tray/e2e.py "$BASE" "$H" baton-test-tray "$O"; rc=$?
echo; [[ $rc == 0 ]] && echo "tray e2e: all passed" || echo "tray e2e: failed"
exit $rc
