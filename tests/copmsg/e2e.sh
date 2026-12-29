#!/usr/bin/env bash
# Copilot-to-copilot messages end to end: main and two project copilots on the stand-in CLI message each other through
# real wake turns, both ways; refusals reach the sender as FAILED. Its own server (loopback, port 7499), state folder
# and tmux socket, all gone at the end; no browser, no systemd unit, no accounts. Best on the test runner:
#   tests/on-runner tests/copmsg/e2e.sh        (here: nice -n19 tests/copmsg/e2e.sh)
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
PORT="${COPMSG_PORT:-7499}" S="baton-test-copmsg-$$"
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
port_taken "$PORT" && { echo "port $PORT is taken; COPMSG_PORT=<port> to use another" >&2; exit 2; }
mkdir -p "$HOME/.cache"; O="$(mktemp -d "$HOME/.cache/copmsg-XXXXXX")" H="" PID=""
H="$O/home"
trap '[[ -n "$PID" ]] && kill "$PID" 2>/dev/null; tmux -L "$S" kill-server 2>/dev/null; wait 2>/dev/null; rm -rf "$O"' EXIT
trap 'exit 143' TERM INT
mkdir -p "$O/Alpha" "$O/Beta" "$O/prompts" "$H/panes"
# the stand-in copilot, keeping every prompt it is given: what each copilot really read
printf '#!/usr/bin/env bash\ntee "$(mktemp "%s/prompts/XXXXXXXX")" | python3 "%s/tests/tray/fake-cop.py" "$@"\n' "$O" "$PWD" > "$O/cop"
chmod +x "$O/cop"
TOKENBATON_HOME="$H" tmux -L "$S" -f /dev/null new-session -d -s test -x 200 -y 50 -c "$O" || { echo "FAIL no tmux"; exit 1; }
env TOKENBATON_HOME="$H" TOKENBATON_BOARD_TEST=1 TOKENBATON_TMUX_SOCKET="$S" TOKENBATON_COP_FAKE="$O/cop" \
  TOKENBATON_TEST_PROJECTS="$O" TOKENBATON_BOARD_AUTOLABEL=0 bin/tokenbaton-board-web --bind 127.0.0.1 --port "$PORT" > "$O/server.log" 2>&1 &
PID=$!
BASE="http://127.0.0.1:$PORT" up=""
# a light call, not the page: a first GET / compresses it, slow on a busy box, and a cut-off one starts over
for i in $(seq 1 60); do
  curl -sf -m 5 -o /dev/null -H "Cookie: bt=$(cat "$H/board-web.token" 2>/dev/null)" "$BASE/api/copilot/auto" && { up=1; break; }
  kill -0 "$PID" 2>/dev/null || break; sleep 0.5
done
[[ -n "$up" ]] || { echo "FAIL the test server did not answer at $BASE"; tail -20 "$O/server.log"; exit 1; }
python3 -u tests/copmsg/e2e.py "$BASE" "$H" "$O"; rc=$?
[[ $rc == 0 ]] || { echo "--- server log"; tail -20 "$O/server.log"; }
exit $rc
