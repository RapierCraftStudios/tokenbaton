#!/usr/bin/env bash
# the perf readout end to end, on a test instance of its own (unit tokenbaton-board-test-pw, port 7488, tmux -L baton-test-pw,
# state in ~/.cache/tokenbaton-board-test-pw): the top bar shows the readout, a slow /api/sessions (injected through the
# test-only GET /api/perf?delay=) turns it amber, its panel has the sparklines and the page's own numbers.
# The browser runs on the test runner at nice 19 (tests/on-runner; LOCAL=1 runs it here, niced). Screenshots: --shots <dir here>.
#   tests/perfwatch/e2e.sh [--shots <dir>]
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
I="${PW_INSTANCE:-pw}"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="perfwatch e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
PORT="${PW_PORT:-7488}" H="$TOKENBATON_TEST_HOME"
SHOTS=""; [[ "${1:-}" == --shots ]] && SHOTS="$2"
PORT="$(free_port "$PORT")"
URL="$(bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
trap 'bin/tokenbaton-board-test stop >/dev/null 2>&1' EXIT
fails=0
ok() { if eval "$1"; then echo "PASS  $2"; else echo "FAIL  $2"; fails=$((fails+1)); fi; }
CK="Cookie: bt=$(cat "$H/board-web.token" 2>/dev/null)"
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$(cat "$H/board-web.token" 2>/dev/null)" "$BASE/api/sessions" && break; sleep 0.5; done
CK="Cookie: bt=$(cat "$H/board-web.token")"
export ANSWERED_UP="$(curl -sf -H "$CK" "$BASE/api/perf" | python3 -c 'import json,sys; print(json.load(sys.stdin)["starts"]["up"])')"      # how old the instance was when it first answered
J="$(curl -sf -H "$CK" "$BASE/api/perf")"
ok 'python3 -c "import json,sys; r=json.loads(sys.argv[1]); assert r[\"test\"] and \"/api/sessions\" in r[\"endpoints\"] and r[\"starts\"][\"today\"]>=1 and len(r[\"load\"])==3" "$J"' "/api/perf answers with timings, load and starts"

OUT="$(mktemp)"
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 node tests/perfwatch/e2e.mjs "$URL" > "$OUT" || fails=$((fails+1))
else timeout 300 tests/on-runner env ANSWERED_UP="$ANSWERED_UP" nice -n19 node tests/perfwatch/e2e.mjs "$URL" > "$OUT" || fails=$((fails+1)); fi
grep -v '^SHOT ' "$OUT" || true
if [[ -n "$SHOTS" ]]; then mkdir -p "$SHOTS"
  grep '^SHOT ' "$OUT" | while read -r _ n b; do base64 -d <<< "$b" > "$SHOTS/$n.png"; echo "shot $SHOTS/$n.png"; done; fi
rm -f "$OUT"
echo; [[ $fails == 0 ]] && echo "perfwatch e2e: all passed" || { echo "perfwatch e2e: $fails failed"; exit 1; }
