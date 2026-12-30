#!/usr/bin/env bash
# Typing straight into a session's terminal tile, end to end, on a test instance of its own (unit
# tokenbaton-board-test-typ, port 7494, tmux -L baton-test-typ, state in ~/.cache/tokenbaton-board-test-typ).
# A stand-in session with Claude Code's input box (tests/typing/fake-tui.py; TYPE_REAL=1: a real Claude session) gets
# a phrase typed key by key in headless Chromium, with two more baton tabs open in the same browser (TYPE_TABS=n), then
# the test sits through several polls and checks the text is in the pane, on the tile, and showed within the budget.
# The browser runs on the test runner at nice 19 (tests/on-runner; LOCAL=1 runs it here, niced).
#   tests/typing/e2e.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
I="${TYPE_INSTANCE:-typ}"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="typing e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
PORT="${TYPE_PORT:-7494}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
PORT="$(free_port "$PORT")"
URL="$(bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
trap 'bin/tokenbaton-board-test stop >/dev/null 2>&1' EXIT
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$(cat "$H/board-web.token")" "$BASE/api/state" && break; sleep 0.5; done
if [[ "${TYPE_REAL:-0}" == 1 ]]; then
  PANE="$(curl -s -H "Cookie: bt=$(cat "$H/board-web.token")" -H "X-Board: 1" -X POST \
    -d "{\"dir\": \"$PWD\", \"tmux\": \"test\", \"name\": \"typing\"}" "$BASE/api/new" | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')"
  for i in $(seq 1 60); do tmux -L "$S" capture-pane -p -t "$PANE" | grep -q "❯" && break; sleep 0.5; done
else
  PANE="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -c "$PWD" "python3 $PWD/tests/typing/fake-tui.py")"
  python3 - "$H/test-own-panes.json" "$PANE" <<'PY'
import json, sys
f, pane = sys.argv[1:]
try: own = set(json.load(open(f)))
except (OSError, ValueError): own = set()
json.dump(sorted(own | {pane}), open(f, "w"))
PY
fi
echo "session $PANE"
fails=0
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 env TYPE_TABS="${TYPE_TABS:-2}" node tests/typing/e2e.mjs "$URL" "$PANE" || fails=1
else timeout 300 tests/on-runner env TYPE_TABS="${TYPE_TABS:-2}" nice -n19 node tests/typing/e2e.mjs "$URL" "$PANE" || fails=1; fi
[[ $fails == 0 ]] || exit 1
