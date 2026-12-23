#!/usr/bin/env bash
# On a phone no session is left under the New button at the end of the list, and the tab chips are 44 px: page.mjs at 390, 360
# and 1440 px on a test instance of its own (unit tokenbaton-board-test-phonetargets, port 7903, tmux -L
# baton-test-phonetargets) with 22 stand-in sessions. The browser runs on Legion at nice 19 / idle I/O; LOCAL=1 runs it here.
#   tests/phonetargets/e2e.sh [shotdir]
set -uo pipefail
cd "$(dirname "$0")/../.."
I=phonetargets
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="phonetargets e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0
PORT="${PHONETARGETS_PORT:-7903}" H="$TOKENBATON_TEST_HOME"
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/phonetargets-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}" TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
nice -n19 python3 tests/perf/seed.py "$H" "$TOKENBATON_TEST_TMUX" "$BASE" "$TOK" 22 >/dev/null || { echo "seeding failed"; exit 1; }
R=(env BATON_TEST_TOKEN="$TOK" nice -n19 ionice -c3 node tests/phonetargets/page.mjs "$BASE")
[[ "${LOCAL:-0}" == 1 ]] || R=(timeout 400 legion-run "${R[@]}")
"${R[@]}" > "$O/log" 2>&1; rc=$?
grep -av '^SHOTB64:' "$O/log"
if [[ -n "${1:-}" ]]; then
  mkdir -p "$1"
  node -e 'import("./tests/tray/lib.mjs").then(m => process.stdout.write(m.DECODE))' > "$O/decode.py"
  python3 "$O/decode.py" "$O/log" "$1" phone-targets
fi
exit $rc
