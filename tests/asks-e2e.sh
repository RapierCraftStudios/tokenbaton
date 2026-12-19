#!/usr/bin/env bash
# the owner-asks ledger in a real browser: a test instance of its own (unit tokenbaton-board-test-asks), seeded by
# tests/asks-seed, then tests/asks-e2e.mjs on Legion via legion-run (LOCAL=1: here at nice 19). SHOT=<dir> keeps shots.
set -uo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-asks TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-asks"
export TOKENBATON_TEST_TMUX=baton-test-asks TOKENBATON_TEST_OWNER="asks $$ in $(basename "$HERE")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_COP_FAKE="$HERE/tests/tray/fake-cop.py" TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_ASKS_LOOP=0
PORT="${ASKS_PORT:-7547}" H="$TOKENBATON_TEST_HOME"
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/asks-e2e-XXXXXX")"
trap 'cd "$HERE"; nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}"
for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
TOK="$(cat "$H/board-web.token")"
TOKENBATON_HOME="$H" nice -n19 python3 tests/asks-seed 40 >/dev/null || { echo "seeding failed"; exit 1; }
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env BATON_TEST_TOKEN="$TOK" node tests/asks-e2e.mjs "$BASE" > "$O/page.log" 2>&1; rc=$?
else timeout 400 legion-run env BATON_TEST_TOKEN="$TOK" node tests/asks-e2e.mjs "$BASE" > "$O/page.log" 2>&1; rc=$?; fi
{ grep -av '^SHOTB64:' "$O/page.log" || true; } | sed 's/^/   /'
if [[ -n "${SHOT:-}" ]]; then mkdir -p "$SHOT"; node -e 'import("./tests/tray/lib.mjs").then(m => process.stdout.write(m.DECODE))' > "$O/dec.py" && python3 "$O/dec.py" "$O/page.log" "$SHOT" asks && ls "$SHOT"; fi
exit $rc
