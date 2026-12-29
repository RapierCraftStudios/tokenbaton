#!/usr/bin/env bash
# idle steering vs cards waiting on the owner, end to end, on a test instance of its own (unit
# tokenbaton-board-test-idlecards, port 7497, tmux -L baton-test-idlecards, state in ~/.cache/tokenbaton-board-test-idlecards),
# every wait scaled down (scale 0.02: 3 min -> 3.6 s, the 10-min repeat -> 12 s, card_wait 60 min -> 72 s, card_stale
# 5 min -> 6 s) and a stand-in copilot (tests/stream/fake-claude.py) that answers an IDLE wake with two send cards per
# session. 'steer' is off, so every card waits on the owner.
#   A and B idle: one IDLE wake names them; while their cards wait, no further IDLE wake for either (past 2 repeats),
#     and one combined line 'N sessions idle, all have cards waiting for you' instead
#   A's cards dismissed in the tray: A wakes again; B (cards still waiting) does not
#   B 60 min (scaled) past its cards with no click: wakes again
#   the page: ⚡ badge shows count and the oldest card's wait, the panel line says it (tests/idle-cards/page.mjs,
#   headless Chromium on the test runner at nice 19 unless LOCAL=1)
# The instance and its tmux server are removed at the end.
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-idlecards TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-idlecards"
export TOKENBATON_TEST_TMUX=baton-test-idlecards TOKENBATON_TEST_OWNER="${TOKENBATON_TEST_OWNER:-idle cards e2e}" TOKENBATON_TEST_HOURS=1
PORT="${IDLECARDS_PORT:-7497}" H="$TOKENBATON_TEST_HOME" S=baton-test-idlecards
O="$(mktemp -d /tmp/idlecards-e2e-XXXXXX)"
PORT="$(free_port "$PORT")"
URL="$(TOKENBATON_COP_FAKE="$PWD/tests/stream/fake-claude.py" FAKE_DELAY=0.001 bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
trap 'bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
fails=0
ok() { if eval "$1"; then echo "PASS $2"; else echo "FAIL $2"; fails=$((fails+1)); fi; }
api() { curl -s -H "Cookie: bt=$(cat "$H/board-web.token")" -H "X-Board: 1" -H "Content-Type: application/json" "$BASE$1" ${2:+--data-binary "$2"}; }
for i in $(seq 1 20); do api /api/copilot/auto >/dev/null 2>&1 && break; sleep 0.5; done
own() { python3 - "$H/test-own-panes.json" "$1" <<'PY'
import json, sys
f, p = sys.argv[1:]
try: own = set(json.load(open(f)))
except (OSError, ValueError): own = set()
own.add(p); json.dump(sorted(own), open(f, "w"))
PY
}
new() { local p; p="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -e "FAKE_SID=$2" -e "FAKE_OUT=$O/$1" "python3 $PWD/tests/decisions/fake-idle.py")"; own "$p"; echo "$p"; }
# wakes <regex>: how many wake turns have a line matching it
wakes() { api /api/copilot/auto | python3 -c '
import json, re, sys
print(sum(1 for w in json.load(sys.stdin)["wakes"] if any(re.search(sys.argv[1], l) for l in w.get("lines", []))))' "$1"; }
pending() { api /api/sessions >/dev/null; api /api/decisions | python3 -c '
import json, sys
d = json.load(sys.stdin); d = d.get("decisions", d)
print(" ".join(i["id"] for i in d.get("items", []) if i.get("to") == sys.argv[1] and i.get("kind") == "approval"))' "$1"; }
api /api/copilot/auto/settings '{"scale": 0.02, "quiet_from": "", "quiet_to": "", "wake": true, "paused": false, "classes": {"steer": false}}' >/dev/null

A="$(new a 11111111-2222-4333-8444-0000000002a1)"; B="$(new b 11111111-2222-4333-8444-0000000002b1)"
echo "   sessions A=$A B=$B (steer off)"
for i in $(seq 1 60); do (( $(wakes "IDLE \\d+m: $A") >= 1 && $(wakes "IDLE \\d+m: $B") >= 1 )) && [[ -n "$(pending "$A")" && -n "$(pending "$B")" ]] && break; sleep 0.5; done
ok '(( $(wakes "IDLE \\d+m: $A") == 1 && $(wakes "IDLE \\d+m: $B") == 1 ))' "A and B: an IDLE wake each ($((i / 2)) s)"
ok '[[ -n "$(pending "$A")" && -n "$(pending "$B")" ]]' "their cards wait in the tray (A: $(pending "$A"); B: $(pending "$B"))"
T0="$(api /api/decisions | python3 -c '
import json, sys
d = json.load(sys.stdin); d = d.get("decisions", d)
print(int(max(i.get("turn") or i["t"] for i in d["items"] if i.get("to") == sys.argv[1] and i.get("kind") == "approval")))' "$B")"
sleep 28                                         # > 2 idle repeats (12 s each)
ok '(( $(wakes "IDLE \\d+m: $A") == 1 && $(wakes "IDLE \\d+m: $B") == 1 ))' "28 s (2+ repeats) later: no new IDLE wake while their cards wait (A $(wakes "IDLE \\d+m: $A"), B $(wakes "IDLE \\d+m: $B"))"
ok '(( $(wakes "2 sessions idle, all have cards waiting for you") == 1 ))' "one combined line instead ($(wakes "sessions idle, all have cards waiting for you"))"
api /api/copilot/auto | python3 -c 'import json,sys; [print("   ", l) for w in json.load(sys.stdin)["wakes"] for l in w.get("lines", []) if "all have cards" in l]'

for id in $(pending "$A"); do api /api/decisions "{\"op\": \"dismiss\", \"id\": \"$id\"}" >/dev/null; done
ok '[[ -z "$(pending "$A")" ]]' "A's cards dismissed"
for i in $(seq 1 30); do (( $(wakes "IDLE \\d+m: $A") >= 2 )) && break; sleep 0.5; done
ok '(( $(wakes "IDLE \\d+m: $A") == 2 ))' "A wakes again after the dismiss ($((i / 2)) s)"
ok '(( $(wakes "IDLE \\d+m: $B") == 1 ))' "B (cards still waiting) does not"
# B's newest card is from T0; card_wait scaled is 72 s
while (( $(date +%s) - T0 < 68 )); do api /api/sessions >/dev/null; sleep 2; done
ok '(( $(wakes "IDLE \\d+m: $B") == 1 ))' "B still held just before 60 min (scaled) past its card"
for i in $(seq 1 40); do api /api/sessions >/dev/null; (( $(wakes "IDLE \\d+m: $B") >= 2 )) && break; sleep 0.5; done
ok '(( $(wakes "IDLE \\d+m: $B") == 2 ))' "B 60 min (scaled) past its card, no click: wakes again ($(( $(date +%s) - T0 )) s after its card)"
# the page, last (a slow the test runner run must not eat into B's 60 min): B's cards are still unclicked past card_stale
TOK="$(cat "$H/board-web.token")"
if [[ "${LOCAL:-0}" == 1 ]]; then
  BATON_TEST_TOKEN="$TOK" nice -n19 node tests/idle-cards/page.mjs "$BASE" > "$O/page.log" 2>&1 && rc=0 || rc=$?
else
  timeout 300 tests/on-runner env BATON_TEST_TOKEN="$TOK" node tests/idle-cards/page.mjs "$BASE" > "$O/page.log" 2>&1 && rc=0 || rc=$?
fi
sed 's/^/   /' "$O/page.log"
ok '[[ $rc == 0 ]]' "page checks"
echo; [[ $fails -eq 0 ]] && echo "all passed" || echo "$fails failed"
exit $((fails > 0))
