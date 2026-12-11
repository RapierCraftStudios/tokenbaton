#!/usr/bin/env bash
# Learned approvals end to end on a test instance of its own (unit tokenbaton-board-test-learned, port 7547 or the next
# free one, tmux -L baton-test-learned, state in ~/.cache/tokenbaton-board-test-learned): a class promoted from seeded
# history plus one more answer (note), a user turn's card auto-approved as learned (60 s window, scaled down), the tray
# sweep taking it with a note and baton running it, a page claim keeping the sweep off, never-learnable cards staying,
# undo / dismiss demoting at once, revoke and allow, STANDING APPROVALS in the snapshot, and (perf) /api/sessions p95
# with a large learned history seeded. Claude is tests/sessionflow/fake-launch.sh. Runs here at nice 19.
#   tests/learned/e2e.sh [perf]
set -uo pipefail
cd "$(dirname "$0")/../.."
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-learned TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-learned"
export TOKENBATON_TEST_TMUX=baton-test-learned TOKENBATON_TEST_OWNER="${TOKENBATON_TEST_OWNER:-learned e2e $$ in $(basename "$PWD")}" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_COP_FAKE="$PWD/tests/learned/fake-cop.py" TOKENBATON_TEST_LAUNCH="$PWD/tests/sessionflow/fake-launch.sh"
export LEARN_PROMPT_DUMP="$TOKENBATON_TEST_HOME/last-prompt.txt"
PORT="${LEARNED_PORT:-7547}" H="$TOKENBATON_TEST_HOME"
[[ "$PORT" =~ ^(7461|7462|7464|7465|7467|7468|7471|7497|7537)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1' EXIT
up=
for attempt in 1 2 3 4; do
  while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
  [[ "$PORT" =~ ^(7461|7462|7464|7467|7468|7497|7537)$ ]] && { PORT=$((PORT+10)); continue; }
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
nice -n19 ionice -c3 python3 tests/learned/e2e.py "$BASE" "$H" "$@"; rc=$?
echo; [[ $rc == 0 ]] && echo "learned e2e: all passed" || echo "learned e2e: failed"
exit $rc
