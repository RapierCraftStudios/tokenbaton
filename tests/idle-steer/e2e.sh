#!/usr/bin/env bash
# idle steering end to end, on a test instance of its own (unit tokenbaton-board-test-idle, port 7478, tmux -L
# baton-test-idle, state in ~/.cache/tokenbaton-board-test-idle), every wait scaled down (scale 0.02: 3 min -> 3.6 s,
# 10 min -> 12 s, the 60 s undo -> 1.2 s, 5 min -> 6 s) and a stand-in copilot (tests/stream/fake-claude.py) that
# answers an IDLE wake with a steer card and a merge card for each idle session.
#   A idle in 'your move' with 'steer' on: an IDLE wake names it; the steer card reaches its pane once, the merge
#     card waits for the owner
#   B idle with 'steer' off: woken too, but nothing reaches its pane
#   the server counts the unclicked cards after card_stale; the page shows the badge (tests/idle-steer/page.mjs,
#   headless Chromium, on the test runner unless LOCAL=1)
# The instance and its tmux server are removed at the end.
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-idle TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-idle"
export TOKENBATON_TEST_TMUX=baton-test-idle TOKENBATON_TEST_OWNER="${TOKENBATON_TEST_OWNER:-idle steer e2e}" TOKENBATON_TEST_HOURS=1
PORT="${IDLE_PORT:-7478}" H="$TOKENBATON_TEST_HOME" S=baton-test-idle
O="$(mktemp -d /tmp/idle-e2e-XXXXXX)"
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
card() {   # card <pane> <text prefix> <field>: from the newest wake that has a card for that pane
  api /api/copilot/auto | python3 -c '
import json, sys
p, pre, f = sys.argv[1:]
cs = [c for w in json.load(sys.stdin)["wakes"] for c in w.get("actions", []) if c.get("to") == p and c.get("text", "").startswith(pre)]
print(cs[-1].get(f, "") if cs else "")' "$1" "$2" "$3"; }
woke() { api /api/copilot/auto | python3 -c '
import json, sys
print(any("IDLE " in l and sys.argv[1] in l for w in json.load(sys.stdin)["wakes"] for l in w.get("lines", [])))' "$1"; }
api /api/copilot/auto/settings '{"scale": 0.02, "quiet_from": "", "quiet_to": "", "wake": true, "paused": false, "classes": {"steer": true}}' >/dev/null

A="$(new a 11111111-2222-4333-8444-0000000001a1)"
echo "   session A=$A (steer on)"
for i in $(seq 1 40); do [[ "$(card "$A" "STEER-E2E %" auto)" == done ]] && break; sleep 0.5; done
ok '[[ "$(woke "$A")" == True ]]' "A: an IDLE wake named it ($((i / 2)) s)"
ok '[[ "$(card "$A" "STEER-E2E %" auto)" == done ]]' "A: its steer card ran by itself after the undo window"
sleep 1
ok '[[ "$(grep -c "^STEER-E2E $A run the next step$" "$O/a" 2>/dev/null)" == 1 ]]' "A: the steer message reached its pane, once"
ok '[[ "$(card "$A" "STEER-E2E then" auto)" == "needs you" && "$(card "$A" "STEER-E2E then" why_not)" == *merge* ]]' "A: the merge card waits for the owner ($(card "$A" "STEER-E2E then" why_not))"
ok '! grep -q "merge" "$O/a"' "A: no merge text reached the pane"
tmux -L "$S" kill-pane -t "$A"

api /api/copilot/auto/settings '{"classes": {"steer": false}}' >/dev/null
B="$(new b 11111111-2222-4333-8444-0000000001b1)"
echo "   session B=$B (steer off)"
for i in $(seq 1 40); do [[ "$(woke "$B")" == True && -n "$(card "$B" "STEER-E2E %" auto)" ]] && break; sleep 0.5; done
ok '[[ "$(woke "$B")" == True ]]' "B: woken too"
ok '[[ "$(card "$B" "STEER-E2E %" auto)" == "needs you" ]]' "B: steer off: its card waits ($(card "$B" "STEER-E2E %" why_not))"
sleep 3
ok '[[ ! -s "$O/b" ]]' "B: nothing reached its pane"

for i in $(seq 1 30); do n="$(api /api/sessions | python3 -c 'import json,sys; print(json.load(sys.stdin)["copauto"].get("stale", 0))')"; (( n >= 1 )) && break; sleep 0.5; done
ok '(( n >= 1 ))' "the poll stamp counts cards unclicked past card_stale ($n)"
TOK="$(cat "$H/board-web.token")"
if [[ "${LOCAL:-0}" == 1 ]]; then
  BATON_TEST_TOKEN="$TOK" nice -n19 node tests/idle-steer/page.mjs "$BASE" > "$O/page.log" 2>&1 && rc=0 || rc=$?
else
  timeout 300 tests/on-runner env BATON_TEST_TOKEN="$TOK" node tests/idle-steer/page.mjs "$BASE" > "$O/page.log" 2>&1 && rc=0 || rc=$?
fi
sed 's/^/   /' "$O/page.log"
ok '[[ $rc == 0 ]]' "page checks"
echo; [[ $fails -eq 0 ]] && echo "all passed" || echo "$fails failed"
exit $((fails > 0))
