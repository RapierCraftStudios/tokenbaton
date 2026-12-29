#!/usr/bin/env bash
# A terminal tile's scrollback across reconnects, end to end, on a test instance of its own (unit
# tokenbaton-board-test-rcn, port 7531, tmux -L baton-test-rcn, state in ~/.cache/tokenbaton-board-test-rcn).
# A stand-in session whose tmux history keeps growing (tests/reconnect/fake-session.py) is shown in a tile in headless
# Chromium, desktop and 390 px; tests/reconnect/e2e.mjs cuts a reply short, drops the network, and asks for a baton
# restart (this script restarts the unit when it prints RESTART-NOW). Here: /api/scrollback with have missing,
# undefined, garbage and valid all answer 200, and the instance's journal shows no traceback.
# The browser runs on the test runner at nice 19 (tests/on-runner; LOCAL=1 runs it here, niced).
#   tests/reconnect/e2e.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
I="${RCN_INSTANCE:-rcn}"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="reconnect e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
PORT="${RCN_PORT:-7531}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I UNIT=$TOKENBATON_TEST_UNIT
SINCE="$(date '+%Y-%m-%d %H:%M:%S')"
PORT="$(free_port "$PORT")"
URL="$(bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
LOG="$(mktemp)"
trap 'bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -f "$LOG"' EXIT
CK="Cookie: bt=$(cat "$H/board-web.token")"
for i in $(seq 1 30); do curl -sf -o /dev/null -H "$CK" "$BASE/api/sessions" && break; sleep 0.5; done
tmux -L "$S" set -g history-limit 50000
PANE="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -c "$PWD" "python3 $PWD/tests/reconnect/fake-session.py")"
python3 - "$H/test-own-panes.json" "$PANE" <<'PY'
import json, sys
f, pane = sys.argv[1:]
try: own = set(json.load(open(f)))
except (OSError, ValueError): own = set()
json.dump(sorted(own | {pane}), open(f, "w"))
PY
echo "session $PANE"
fails=0
# the server end: any `have` answers 200
for i in $(seq 1 30); do [[ "$(tmux -L "$S" display -p -t "$PANE" '#{history_size}')" -gt 900 ]] && break; sleep 0.3; done
P="$(python3 -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1]))' "$PANE")"
for q in "" "&have=" "&have=undefined" "&have=NaN" "&have=12abc" "&have=0" "&have=100" "&have=-1"; do
  out="$(curl -s -w ' %{http_code}' -H "$CK" "$BASE/api/scrollback?id=$P$q")"; code="${out##* }"
  if [[ "$code" == 200 ]] && python3 -c 'import json,sys; j=json.loads(sys.argv[1]); assert isinstance(j["hs"], int)' "${out% *}"; then echo "PASS  scrollback${q:-  (no have)} -> 200 with hs"
  else echo "FAIL  scrollback${q:-  (no have)} -> $code  · ${out:0:200}"; fails=1; fi
done
# the browser end
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 node tests/reconnect/e2e.mjs "$URL" "$PANE" >"$LOG" 2>&1 & BR=$!
else timeout 400 tests/on-runner nice -n19 node tests/reconnect/e2e.mjs "$URL" "$PANE" >"$LOG" 2>&1 & BR=$!; fi
seen=0
while kill -0 "$BR" 2>/dev/null; do
  n="$(grep -c '^RESTART-NOW' "$LOG" || true)"
  if (( n > seen )); then seen=$n; sleep 0.5; systemctl --user restart "$UNIT"; echo "   (restarted $UNIT)"; fi
  sleep 0.3
done
wait "$BR" || fails=1
grep -v '^RESTART-NOW' "$LOG" || true
if journalctl --user -u "$UNIT" --since "$SINCE" --no-pager -q | grep -E 'Traceback|ValueError'; then echo "FAIL  the instance logged a traceback"; fails=1
else echo "PASS  no traceback in the instance's journal"; fi
[[ $fails == 0 ]] || exit 1
