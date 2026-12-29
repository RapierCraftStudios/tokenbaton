#!/usr/bin/env bash
# An unconfirmed held send holds up nothing, in a real browser (desktop and 390 px), on a test instance of its own (unit
# tokenbaton-board-test-sendqstuck, port 7567, tmux -L baton-test-sendqstuck). The stand-in Claude shows a prompt (a send
# is held), then takes no keys (tried twice, NOT SENT), then works again: new sends go straight in, Send now sends the
# stuck one. The browser runs on the test runner; LOCAL=1 runs it here at nice 19.   tests/sendq/stuck.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
I=sendqstuck
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="sendq stuck $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0
PORT="${SENDQ_PORT:-7567}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/sendqstuck-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
PORT="$(free_port "$PORT")"
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}" TOK="$(cat "$H/board-web.token")" CTL="$O/ctl.json" OUT="$O/out.log" fails=0
ok() { if eval "$2"; then echo "PASS  $1"; else echo "FAIL  $1"; fails=$((fails+1)); fi; }
ctl() { printf '{"state": "%s"}' "$1" > "$CTL.tmp" && mv "$CTL.tmp" "$CTL"; }
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
ctl ask
PANE="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -c "$PWD" "env FAKE_CTL=$CTL FAKE_OUT=$OUT python3 $PWD/tests/sendq/fake-claude.py")"
python3 - "$H/test-own-panes.json" "$PANE" <<'PY'
import json, sys
f, pane = sys.argv[1:]
try: own = set(json.load(open(f)))
except (OSError, ValueError): own = set()
json.dump(sorted(own | {pane}), open(f, "w"))
PY
# state, then each held send as text:stuck
state() { curl -s -H "Cookie: bt=$TOK" "$BASE/api/sessions" | python3 -c 'import json,sys
s = [x for x in json.load(sys.stdin)["sessions"] if x["id"] == sys.argv[1]]
print(s[0]["state"], *[x["text"] + ":" + str(x["stuck"]) for x in s[0].get("sendq") or []]) if s else print("none")' "$PANE" 2>/dev/null; }
for i in $(seq 1 60); do [[ "$(state)" == ask* ]] && break; sleep 0.5; done
curl -s -o /dev/null -H "Cookie: bt=$TOK" -H "X-Board: 1" -H "Origin: $BASE" -H "Content-Type: application/json" \
  -d "{\"id\": \"$PANE\", \"text\": \"never arrives\", \"queue\": 1}" "$BASE/api/send"
for i in $(seq 1 20); do [[ "$(state)" == *"never arrives"* ]] && break; sleep 0.1; done     # the reply doesn't wait for the next look at the panes
ok "a send to a session on a prompt is held" '[[ "$(state)" == "ask never arrives:False" ]]'
ctl deaf
for i in $(seq 1 40); do [[ "$(state)" == *"never arrives:True" ]] && break; sleep 0.5; done
ok "its text never arrives: tried again, then marked, nothing submitted" '[[ "$(state)" == *"never arrives:True" ]] && ! grep -q SUBMIT "$OUT" 2>/dev/null'
ctl idle; sleep 1
R=(node tests/sendq/page.mjs "$URL" "$PANE" stuck "never arrives")
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 "${R[@]}"; else timeout 300 tests/on-runner nice -n19 "${R[@]}"; fi || fails=$((fails+1))
ok "each went in once: the new ones first, the stuck one by Send now" \
  '[[ "$(cat "$OUT")" == $'"'"'SUBMIT past the stuck one @1500\nSUBMIT past the stuck one @390\nSUBMIT never arrives'"'"' ]]'
[[ $fails == 0 ]] || { echo "   state: $(state)"; sed 's/^/   /' "$OUT"; }
echo; [[ $fails == 0 ]] && echo "sendq stuck: all passed" || echo "sendq stuck: FAILED ($fails)"
exit $((fails > 0))
