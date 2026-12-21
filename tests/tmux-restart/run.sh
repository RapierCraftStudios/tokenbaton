#!/usr/bin/env bash
# A planned restart of the tmux server, end to end on a scratch socket: baton (a test instance of its own) runs on a
# server that a logout can kill (as after 2026-12-20); a systemd-run timer, launched from inside one of its panes,
# kills that server and restarts the unit (a scratch copy of tokenbaton-tmux.service).
#   - the timer outlives the pane it was launched from; the new server is in its own scope, session '0' exists
#   - baton, not restarted, sees the new server's panes and opens a session in it
#   - names, groups and archived flags of the old server's panes are not put on the new panes with the same ids
# Never touches the default socket, the real unit or the real baton.   nice -n19 ionice -c3 tests/tmux-restart/run.sh
set -u
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
ID=tbrestart-$$ PORT=${PORT:-7497}
UNITDIR=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
H=$(mktemp -d) fails=0
T() { tmux -L "$ID" "$@"; }
check() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1${3:+  ($3)}"; fails=$((fails + 1)); fi; }
cleanup() {
    systemctl --user stop "$ID-baton.service" "$ID-fire.timer" "$ID-fire.service" 2>/dev/null
    T kill-server 2>/dev/null; rm -f "/tmp/tmux-$(id -u)/$ID" "$UNITDIR/$ID-tmux.service"
    systemctl --user daemon-reload; rm -rf "$H"
}
trap cleanup EXIT
sed -e "s|^ExecStart=.*|ExecStart=$ROOT/bin/tokenbaton-tmux start|" -e "/^\[Install\]/,\$d" \
    -e "s|^\[Service\]|[Service]\nEnvironment=TOKENBATON_TMUX_SOCKET=$ID|" \
    "$ROOT/bin/tmux/tokenbaton-tmux.service" >"$UNITDIR/$ID-tmux.service"
systemctl --user daemon-reload

env -u TMUX tmux -L "$ID" -f /dev/null new-session -d -s 0 -c "$HOME"
T new-window -d -t 0: ; T new-window -d -t 0:
systemctl --user start "$ID-tmux.service"            # active, server left alone: the state the real one is in
old=$(T display-message -p '#{pid}')
mkdir -p "$H/panes"; printf '#!/bin/sh\nexec sleep 9999\n' >"$H/fake"; chmod +x "$H/fake"
echo '{"panes": {"%1": {"label": "old one", "group": "old group", "archived": true}, "%2": {"label": "old two"}}}' >"$H/board-web.json"
systemd-run --user --quiet --collect --unit "$ID-baton" -E TOKENBATON_HOME="$H" -E TOKENBATON_BOARD_TEST=1 \
    -E TOKENBATON_TMUX_SOCKET="$ID" -E TOKENBATON_TMUX_UNIT="$ID-tmux.service" -E TOKENBATON_TEST_LAUNCH="$H/fake" \
    -E TOKENBATON_BOARD_AUTOLABEL=0 -E TOKENBATON_TRACK_GH=0 -E TOKENBATON_ASKS_LOOP=0 -E BATON_STT_AUTOFETCH=0 -E PATH="$PATH" \
    "$ROOT/bin/tokenbaton-board-web" --bind 127.0.0.1 --port "$PORT"
meta() { python3 -c 'import json,sys; m=json.load(open(sys.argv[1])); print(m.get("server",""), json.dumps(m["panes"],sort_keys=True))' "$H/board-web.json"; }
for _ in $(seq 60); do meta | grep -q '^[0-9]' && break; sleep 0.5; done
check "first look: the names there are kept" 'meta | grep -q "$old .*old one"' "$(meta)"
bpid=$(systemctl --user show -p MainPID --value "$ID-baton")

T send-keys -t %0 "systemd-run --user --collect --unit=$ID-fire --on-active=3 --timer-property=AccuracySec=1s sh -c 'tmux -L $ID kill-server; sleep 3; systemctl --user restart $ID-tmux.service'" Enter
sleep 2; check "the restart is scheduled and the server still runs" 'systemctl --user -q is-active $ID-fire.timer && kill -0 $old'
for _ in $(seq 40); do n=$(T display-message -p '#{pid}' 2>/dev/null); [ -n "$n" ] && [ "$n" != "$old" ] && break; sleep 0.5; done
check "a new server runs" '[ -n "$n" ] && [ "$n" != "$old" ]' "$n vs $old"
check "... in a scope of its own, with session 0" 'TOKENBATON_TMUX_SOCKET=$ID "$ROOT/bin/tokenbaton-tmux" status | grep -q ^safe && T has-session -t =0'
check "the old server is gone" '! kill -0 $old 2>/dev/null'

tok=$(cat "$H/board-web.token")
r=$(curl -s -m 30 -H "X-Board: 1" -H "Cookie: bt=$tok" "http://127.0.0.1:$PORT/api/new" \
    -d '{"dir": "~/Projects", "prompt": "x", "name": "restored", "tmux": "0"}')
new=$(sed -n 's/.*"id": *"\(%[0-9]*\)".*/\1/p' <<<"$r")
check "baton opens a session in the new server" 'T list-panes -a -F "#{pane_id}" | grep -qx -- "$new"' "$r"
check "... with a pane id the old server had used" '[ "$new" = %1 ]' "$new"
check "... its own name, not archived, no old group" 'meta | grep -qF "{\"%1\": {\"auto\": false, \"label\": \"restored\"}}"' "$(meta)"
check "the old names are kept aside" 'grep -q "old two" "$H/board-web.prev.json"'
check "baton was not restarted" '[ "$(systemctl --user show -p MainPID --value $ID-baton)" = "$bpid" ]'
echo; [ $fails = 0 ] && echo "all passed" || { echo "$fails failed"; journalctl --user -u "$ID-baton" --no-pager -n 30; }
exit $((fails > 0))
