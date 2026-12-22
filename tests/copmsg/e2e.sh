#!/usr/bin/env bash
# Copilot-to-copilot messages end to end on a test instance of its own (unit tokenbaton-board-test-copmsg, port 7499):
# main and two project copilots on the stand-in CLI message each other through real wake turns, both ways; refusals
# reach the sender as FAILED. No browser, no session is touched.   tests/copmsg/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
I=copmsg PORT="${COPMSG_PORT:-7499}"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="copmsg e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
ss -ltn 2>/dev/null | grep -q ":$PORT " && { echo "port $PORT is taken; COPMSG_PORT=<port> to use another" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/copmsg-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; tmux -L "baton-test-$I" kill-server 2>/dev/null; rm -rf "$O"' EXIT
mkdir -p "$O/Alpha" "$O/Beta" "$O/prompts"
export TOKENBATON_TEST_PROJECTS="$O"
# the stand-in copilot, keeping every prompt it is given: what each copilot really read
printf '#!/usr/bin/env bash\ntee "$(mktemp "%s/prompts/XXXXXXXX")" | python3 "%s/tests/tray/fake-cop.py" "$@"\n' "$O" "$PWD" > "$O/cop"
chmod +x "$O/cop"; export TOKENBATON_COP_FAKE="$O/cop"
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}" up=""
for i in $(seq 1 40); do curl -sf -m 2 -o /dev/null "$BASE/" && { up=1; break; }; sleep 0.5; done
[[ -n "$up" ]] || { echo "FAIL the test instance did not answer at $BASE"; exit 1; }
nice -n19 python3 tests/copmsg/e2e.py "$BASE" "$TOKENBATON_TEST_HOME" "$O"
