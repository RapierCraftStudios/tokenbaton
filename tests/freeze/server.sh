#!/usr/bin/env bash
# the test baton the freeze runs load: an instance of its own with 29 stand-in sessions, 12 of them working (output streaming)
#   server.sh start | stop      start prints the sign-in URL
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
N="freeze${FREEZE_SUFFIX:-}"      # a second one beside it (the page before a change): its own FREEZE_SUFFIX and FREEZE_PORT, run from its own checkout
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$N TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$N" TOKENBATON_TEST_TMUX=baton-test-$N
export TOKENBATON_TEST_OWNER="$N" TOKENBATON_TEST_HOURS=6 TOKENBATON_TEST_LOCK="$HOME/.cache/tokenbaton-board-test-$N.lock" TOKENBATON_TEST_FRONT=7477 TOKENBATON_TEST_HTTPS_PORT=7478
export TOKENBATON_COP_FAKE="$PWD/tests/stream/fake-claude.py" FAKE_DELAY=0.02 TOKENBATON_BOARD_AUTOLABEL=0
PORT="${FREEZE_PORT:-7476}" H="$TOKENBATON_TEST_HOME" S=$TOKENBATON_TEST_TMUX
[ "$1" = stop ] && exec bin/tokenbaton-board-test stop
PORT="$(free_port "$PORT")"
URL="$(bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$(cat "$H/board-web.token")" "$BASE/api/ws" && break; sleep 0.5; done
python3 tests/perf/seed.py "$H" "$S" "$BASE" "$(cat "$H/board-web.token")" 29 > "$H/ids.json"
python3 - "$H/ids.json" "$S" "$PWD" <<'PY'
import json, subprocess, sys
ids = list(json.load(open(sys.argv[1])).values())
for n, p in enumerate(ids[:12]):                       # these 12 work: same pane, another program in it
    subprocess.run(["tmux", "-L", sys.argv[2], "respawn-pane", "-k", "-t", p, f"nice -n19 python3 {sys.argv[3]}/tests/freeze/stream-pane.py {n}"], check=True)
PY
echo "$URL"
