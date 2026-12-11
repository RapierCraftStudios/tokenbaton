#!/usr/bin/env bash
# Done goals stay done, end to end on a test instance of its own (unit tokenbaton-board-test-goaldone, port 7527 or the
# next free one, tmux -L baton-test-goaldone, state in ~/.cache/tokenbaton-board-test-goaldone): spawn/retry/reassign
# on a done goal refused through /api/goal/act, its tray cards expired, goal_done twice a no-op with its queued cards
# cancelled, task_status on a done goal through a copilot turn (stand-in CLI), no respawn after 2 "already live"
# sessions, and /api/sessions p95 with goals and goal cards seeded vs none. Python only: runs here at nice 19.
#   tests/goaldone/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-goaldone TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-goaldone"
export TOKENBATON_TEST_TMUX=baton-test-goaldone TOKENBATON_TEST_OWNER="${TOKENBATON_TEST_OWNER:-goaldone e2e $$ in $(basename "$PWD")}" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_COP_FAKE="$PWD/tests/tray/fake-cop.py"
PORT="${GOALDONE_PORT:-7527}" H="$TOKENBATON_TEST_HOME"
[[ "$PORT" =~ ^(7461|7462|7464|7465|7467|7468|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1' EXIT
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
nice -n19 ionice -c3 python3 tests/goaldone/e2e.py "$BASE" "$H" "$@"; rc=$?
echo; [[ $rc == 0 ]] && echo "goaldone e2e: all passed" || echo "goaldone e2e: failed"
exit $rc
