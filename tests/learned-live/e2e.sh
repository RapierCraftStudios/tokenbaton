#!/usr/bin/env bash
# Learned approvals the way live runs them (regression for 2026-12-11 19:28 .. 12-12 11:00, when no learned card ran on
# live): baton started as a systemd unit (bin/tokenbaton-board-test: the same bin/tokenbaton-board-web main(), learner
# and auto-loop threads as tokenbaton-board-web.service), live-shaped settings (the real 60 s undo window, no scale;
# quiet hours set but not now; live's standing classes), a class promoted from history on disk, and the copilot's real
# cards that live held ('merged to staging', "don't merge it yet", 'off origin/staging'). Asserts each runs by itself
# after its undo window and the journal has the sweep's tick line and the run line; a real merge to main stays.
# About 3 min. Runs here at nice 19 (no browser).   tests/learned-live/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-learnlive TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-learnlive"
export TOKENBATON_TEST_TMUX=baton-test-learnlive TOKENBATON_TEST_OWNER="${TOKENBATON_TEST_OWNER:-learned-live e2e $$ in $(basename "$PWD")}" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_COP_FAKE="$PWD/tests/learned/fake-cop.py" TOKENBATON_TEST_LAUNCH="$PWD/tests/sessionflow/fake-launch.sh"
export LEARN_PROMPT_DUMP="$TOKENBATON_TEST_HOME/last-prompt.txt"
PORT="${LEARNLIVE_PORT:-7553}" H="$TOKENBATON_TEST_HOME"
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
nice -n19 ionice -c3 python3 tests/learned-live/e2e.py "$BASE" "$H" "$TOKENBATON_TEST_UNIT"; rc=$?
echo; [[ $rc == 0 ]] && echo "learned-live e2e: all passed" || echo "learned-live e2e: failed"
exit $rc
