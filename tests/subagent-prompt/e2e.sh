#!/usr/bin/env bash
# a background sub-agent's permission prompt, end to end, on a test instance of its own (unit
# tokenbaton-board-test-subprompt, port 7498, tmux -L baton-test-subprompt): the stand-in session (fake.py) shows
# 'Bash command · from the general-purpose agent … Do you want to proceed?' while its hook file says idle.
#   /api/sessions: 'ask' (needs you, not 'waiting on its own job'), ask_from general-purpose, its 3 options, an
#   empty reply box (not '1. Yes'); a key pressed from baton reaches that pane. The instance is removed at the end.
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-subprompt TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-subprompt"
export TOKENBATON_TEST_TMUX=baton-test-subprompt TOKENBATON_TEST_OWNER="${TOKENBATON_TEST_OWNER:-subagent prompt e2e}" TOKENBATON_TEST_HOURS=1
PORT="${SUBPROMPT_PORT:-7498}" H="$TOKENBATON_TEST_HOME" S=baton-test-subprompt
O="$(mktemp -d /tmp/subprompt-e2e-XXXXXX)"
PORT="$(free_port "$PORT")"
URL="$(bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
trap 'bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
fails=0
ok() { if eval "$1"; then echo "PASS $2"; else echo "FAIL $2"; fails=$((fails+1)); fi; }
api() { curl -s -H "Cookie: bt=$(cat "$H/board-web.token")" -H "X-Board: 1" -H "Content-Type: application/json" -H "Origin: $BASE" "$BASE$1" ${2:+--data-binary "$2"}; }
for i in $(seq 1 30); do api /api/sessions >/dev/null 2>&1 && break; sleep 0.5; done
P="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -e "TOKENBATON_HOME=$H" -e "FAKE_OUT=$O/keys" "python3 $PWD/tests/subagent-prompt/fake.py")"
python3 - "$H/test-own-panes.json" "$P" <<'PY'
import json, sys
f, p = sys.argv[1:]
try: own = set(json.load(open(f)))
except (OSError, ValueError): own = set()
own.add(p); json.dump(sorted(own), open(f, "w"))
PY
sess() { api /api/sessions | python3 -c '
import json, sys
s = next((x for x in json.load(sys.stdin)["sessions"] if x["id"] == sys.argv[1]), None)
print(json.dumps(s and {k: s[k] for k in ("state", "ask_from", "options", "draft", "job")}))' "$P"; }
for i in $(seq 1 40); do [[ "$(sess)" == *'"ask"'* ]] && break; sleep 0.5; done
J="$(sess)"; echo "   $P: $J"
ok '[[ "$J" == *"\"state\": \"ask\""* ]]' "the sub-agent's prompt: needs you, though the hook says idle"
ok '[[ "$J" == *"\"ask_from\": \"general-purpose\""* ]]' "raised by the general-purpose agent"
ok '[[ "$J" == *"[\"1\", \"Yes\"]"* && "$J" == *"[\"3\", \"No\"]"* ]]' "its options are parsed"
ok '[[ "$J" == *"\"draft\": \"\""* ]]' "the reply box is empty, not '1. Yes'"
ok '[[ "$J" == *"\"job\": \"\""* ]]' "not 'waiting on its own job'"
api /api/key "{\"id\": \"$P\", \"key\": \"1\"}" > "$O/key.json"
for i in $(seq 1 20); do [[ -s "$O/keys" ]] && break; sleep 0.25; done
ok '[[ "$(cat "$O/keys" 2>/dev/null)" == "[\"1\"]" ]]' "pressing 1 from baton reaches the prompt ($(cat "$O/key.json") / $(cat "$O/keys" 2>/dev/null))"
echo; [[ $fails -eq 0 ]] && echo "all passed" || echo "$fails failed"
exit $((fails > 0))
