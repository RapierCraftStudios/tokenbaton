#!/usr/bin/env bash
# A planned restart of the tmux server, end to end on a scratch socket: baton (a test instance of its own) runs on a
# server that a logout can kill (as after 2026-12-20); a systemd-run timer, launched from inside one of its panes,
# kills that server and restarts the unit (a scratch copy of tokenbaton-tmux.service).
#   - the timer outlives the pane it was launched from; the new server is in its own scope, session '0' exists
#   - baton, not restarted, sees the new server's panes and opens a session in it
#   - trackers, tasks, ledger lines and tiles of the old %1 say it is gone; none of them is about the new %1
#   - names, groups and archived flags of the old server's panes are not put on the new panes with the same ids
# Never touches the default socket, the real unit or the real baton.   nice -n19 ionice -c3 tests/tmux-restart/run.sh
set -u
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
. "$ROOT/tests/port.sh"
ID=tbrestart-$$ PORT="$(free_port "${PORT:-7497}")"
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
mkdir -p "$H/copilot"
python3 - "$ROOT" "$H" <<'PY'
import importlib.machinery, importlib.util, json, os, sys, time
root, h, t = sys.argv[1], sys.argv[2], time.time()
w = lambda f, d: json.dump(d, open(os.path.join(h, f), "w"))
w("copilot/trackers.json", {"seq": 1, "trackers": [{"id": "k1", "title": "a job", "stages": [], "stage": "", "status": "on track", "eta": "", "note": "", "since": t,
  "upd": t, "upd_by": "copilot", "links": {"sessions": ["%1"], "tasks": [], "watches": [], "prs": [], "runs": [], "urls": []}, "hist": []}], "pending": []})
w("baton-ws.json", {"ws": {"tabs": [{"id": "t1", "name": "Main", "slots": [{"pin": "%1", "cur": "%1"}]}], "tab": "t1"}, "t": t, "dev": "d"})
L = importlib.machinery.SourceFileLoader("asks", root + "/bin/tokenbaton-asks")
A = importlib.util.module_from_spec(importlib.util.spec_from_loader("asks", L)); L.exec_module(A)
A.capture(A.Ledger(h + "/copilot/asks.json"), "finish the job", {"kind": "session", "pid": "%1", "name": "old one"}, "%1")
PY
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
left() { python3 - "$H" <<'PY'
import json, re, sys
h = sys.argv[1]
j = lambda f: json.load(open(f"{h}/{f}"))
k = j("copilot/trackers.json")["trackers"][0]
print("tracker", k["links"]["sessions"], "| note", k["note"], "| ledger", [x["holder"] for x in j("copilot/asks.json")["lines"]],
      "| tiles", [s["pin"] for t in j("baton-ws.json")["ws"]["tabs"] for s in t["slots"]], "| server", j("baton-tmux-server.json")["srv"])
PY
}
check "the tracker's session is the old server's, and its note says it is gone" 'left | grep -qE "tracker ..%1@[0-9]+.. \| note its session %1@[0-9]+ .*is gone"' "$(left)"
check "the ledger line and the tile too" 'left | grep -qE "ledger ..%1@[1-9][0-9]+.. \| tiles ..%1@[1-9][0-9]+.."' "$(left)"
check "the record names the new server" 'left | grep -q ":$n$"' "$(left)"
check "baton was not restarted" '[ "$(systemctl --user show -p MainPID --value $ID-baton)" = "$bpid" ]'
echo; [ $fails = 0 ] && echo "all passed" || { echo "$fails failed"; journalctl --user -u "$ID-baton" --no-pager -n 30; }
exit $((fails > 0))
