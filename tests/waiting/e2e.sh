#!/usr/bin/env bash
# The Waiting list in a real browser, on a test instance of its own (unit tokenbaton-board-test-waiting, tmux -L
# baton-test-waiting, state in ~/.cache/tokenbaton-board-test-waiting) with twelve stand-in sessions (tests/waiting/seed.py).
# The browser (tests/waiting/e2e.mjs: 1440, then 360 and 390 px) runs on the test runner at nice 19; LOCAL=1 runs it here at nice 19.
#   tests/waiting/e2e.sh        (WAITING_PORT=<port>; SHOTS=<dir> with LOCAL=1 keeps screenshots)
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
I=waiting
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="waiting e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_COP_FAKE="$PWD/tests/tray/fake-cop.py"      # no real copilot turn
# only this run's own browser gets in: a page left open on the test runner since an earlier run would sign itself in (tailnet trust) and save its old tabs here
export TOKENBATON_BOARD_UNTRUSTED="$(tests/on-runner --peer)"
PORT="${WAITING_PORT:-7547}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
PORT="$(free_port "$PORT")"
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; tmux -L "$S" kill-server 2>/dev/null' EXIT
BASE="${URL%%/?t=*}"
for i in $(seq 1 120); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
TOK="$(cat "$H/board-web.token")"
nice -n19 python3 tests/waiting/seed.py "$H" "$S" "$BASE" "$TOK" >/dev/null || { echo "FAIL seeding"; exit 1; }
for i in $(seq 1 60); do
  n="$(curl -s -H "Cookie: bt=$TOK" "$BASE/api/sessions" | python3 -c 'import json,sys; print(sum(1 for s in json.load(sys.stdin)["sessions"] if s["label"]))' 2>/dev/null)"
  [[ "${n:-0}" -ge 12 ]] && break; sleep 0.5
done
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 node tests/waiting/e2e.mjs "$URL" ${SHOTS:+"$SHOTS"}; rc=$?
else timeout 300 tests/on-runner nice -n19 node tests/waiting/e2e.mjs "$URL"; rc=$?; fi
echo; [[ $rc == 0 ]] && echo "waiting e2e: all passed" || echo "waiting e2e: failed"
exit $rc
