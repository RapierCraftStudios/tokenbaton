#!/usr/bin/env bash
# A baton restart in the middle of a delivery loses nothing (baton-bugs-2026-12-22 #2): copilot messages queued, and in
# the turn that carries them, through a clean stop (SIGTERM, server and its copilot process together as systemd does it),
# a SIGTERM the turn outlives, and a kill -9; then the same with the owner's page open at 1400 and 390 px (headless
# Chromium): its message line goes from "on its way" to "delivered", never "failed". Its own server (loopback, port 7496), state folder
# and tmux socket, all gone at the end. Best on the test runner:
#   tests/on-runner tests/restart/e2e.sh        NOPAGE=1: without the browser
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
PORT="${RESTART_PORT:-7496}" S="baton-test-restart-$$"
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
port_taken "$PORT" && { echo "port $PORT is taken; RESTART_PORT=<port> to use another" >&2; exit 2; }
mkdir -p "$HOME/.cache"; O="$(mktemp -d "$HOME/.cache/restart-XXXXXX")"
trap 'tmux -L "$S" kill-server 2>/dev/null; rm -rf "$O"' EXIT
trap 'exit 143' TERM INT
mkdir -p "$O/Alpha" "$O/Beta" "$O/prompts" "$O/home/panes"
# the stand-in copilot: keeps every prompt it is given; while $O/slow exists, a prompt with a copilot's MESSAGE takes that many seconds
cat > "$O/cop" <<X
#!/usr/bin/env bash
f="\$(mktemp "$O/prompts/XXXXXXXX")"; cat > "\$f"
if grep -q "MESSAGE from the" "\$f" && [[ -s "$O/slow" ]]; then touch "$O/started"; sleep "\$(cat "$O/slow")"; fi
exec python3 "$PWD/tests/tray/fake-cop.py" "\$@" < "\$f"
X
chmod +x "$O/cop"
TOKENBATON_HOME="$O/home" tmux -L "$S" -f /dev/null new-session -d -s test -x 200 -y 50 -c "$O" || { echo "FAIL no tmux"; exit 1; }
export TOKENBATON_HOME="$O/home" TOKENBATON_BOARD_TEST=1 TOKENBATON_TMUX_SOCKET="$S" TOKENBATON_COP_FAKE="$O/cop" \
  TOKENBATON_TEST_PROJECTS="$O" TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_STOP_S=8
python3 -u tests/restart/e2e.py "$PORT" "$O"; rc=$?
[[ $rc == 0 ]] || { echo "--- server log"; tail -40 "$O/server.log"; }
exit $rc
