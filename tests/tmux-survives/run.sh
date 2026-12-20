#!/usr/bin/env bash
# A logout or desktop crash can't kill the agent sessions (incident 2026-12-20 08:04 IST: the KDE session ended, the
# tmux server lived in its scope, ~60 sessions died, then 'new' cards failed with "no tmux session '0'").
# Scratch tmux sockets (-L tbtest-PID-X), a scratch copy of bin/tmux/tokenbaton-tmux.service (a template, one instance
# per socket, ExecStart = this checkout) and fake "desktop" scopes (systemd-run --user --scope). Never touches the
# default socket or the real unit.
#   A  control: a server started from inside the fake desktop scope dies with it, and so does its pane (the incident)
#   B  the unit's server: started by `tokenbaton-tmux ensure` from inside the fake desktop scope, it lives in a scope
#      of its own (tokenbaton-tmux-server-SOCK.scope; tmux makes every pane PartOf= it); stopping the scope leaves server and pane alive; so do `systemctl stop` and `restart` of the unit
#   C  a server already on the socket: starting the unit does nothing (same pid, one server, unit active)
#   D  baton: tmux_ensure('0') with no server starts it through the unit (not under the caller), session '0' exists,
#      a second call changes nothing; with no unit installed it falls back to a transient user scope; another
#      missing session name is refused
#   nice -n19 ionice -c3 tests/tmux-survives/run.sh
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
ID=tbtest-$$
UNITDIR=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
fails=0
ok() { echo "ok   $1"; }
bad() { echo "FAIL $1${2:+  ($2)}"; fails=$((fails + 1)); }
check() { if eval "$2"; then ok "$1"; else bad "$1" "${3:-}"; fi; }
sock() { echo "$ID-$1"; }
spid() { tmux -L "$(sock "$1")" display-message -p '#{pid}' 2>/dev/null; }
cg() { sed -n 's/^0:://p' "/proc/$1/cgroup" 2>/dev/null; }
alive() { [ -n "$1" ] && kill -0 "$1" 2>/dev/null; }
nservers() { pgrep -u "$(id -u)" -f -- "tmux -L $(sock "$1") " | wc -l; }      # no client runs when it is asked

cleanup() {
    for x in A B C D E; do tmux -L "$(sock $x)" kill-server 2>/dev/null; rm -f "/tmp/tmux-$(id -u)/$(sock $x)"; done   # scratch sockets only
    systemctl --user stop "$ID-desk-*.scope" "$ID-tmux-*.service" 2>/dev/null   # E's fallback scope ends with its server
    rm -f "$UNITDIR/$ID"-tmux-?.service; systemctl --user daemon-reload
    rm -rf "${TB_HOME:-/nonexistent-x}"
}
trap cleanup EXIT

# scratch copies of the real unit, one per socket (not a template: template instances get a slice of their own that
# is stopped, killing all in it, when the last instance stops; the real unit sits in app.slice like these)
mkunit() {
    sed -e "s|^ExecStart=.*|ExecStart=$ROOT/bin/tokenbaton-tmux start|" \
        -e "s|^\[Service\]|[Service]\nEnvironment=TOKENBATON_TMUX_SOCKET=$(sock "$1")|" \
        -e "/^\[Install\]/,\$d" "$ROOT/bin/tmux/tokenbaton-tmux.service" >"$UNITDIR/$ID-tmux-$1.service"
}
for x in B C D; do mkunit $x; done
systemctl --user daemon-reload

desk() {   # desk NAME CMD: run CMD inside a fake desktop scope that stays up until stopped
    local m; m=$(mktemp -u)
    systemd-run --user --scope --quiet --unit "$ID-desk-$1" -- bash -c "$2; touch $m; exec sleep 600" >/dev/null 2>&1 &
    for _ in $(seq 100); do [ -e "$m" ] && break; sleep 0.1; done; rm -f "$m"
}
pane() { tmux -L "$(sock "$1")" list-panes -a -F '#{pane_pid}' | tail -1; }

echo "== A: control, a server inside the desktop scope"
desk A "tmux -L $(sock A) -f /dev/null new-session -d -s 0 'sleep 9999'"
pa=$(spid A); ppa=$(pane A)
check "A server runs in the fake desktop scope" '[[ "$(cg "$pa")" == *"$ID-desk-A.scope" ]]' "$(cg "$pa")"
systemctl --user stop "$ID-desk-A.scope"; sleep 1
check "A desktop scope stopped: the server died" '! alive "$pa"'
check "A ... and its pane died (the incident)" '! alive "$ppa"'

echo "== B: the unit's server outlives the desktop"
desk B "TOKENBATON_TMUX_SOCKET=$(sock B) TOKENBATON_TMUX_UNIT=$ID-tmux-B.service $ROOT/bin/tokenbaton-tmux ensure; tmux -L $(sock B) new-window -d 'sleep 9999'"
pb=$(spid B); ppb=$(pane B)
check "B server started by ensure from inside the desktop scope" 'alive "$pb"'
check "B ... lives in a scope of its own, not the desktop's or the unit's" '[[ "$(cg "$pb")" == */tokenbaton-tmux-server-$(sock B).scope ]]' "$(cg "$pb")"
psc=$(cg "$ppb"); psc=${psc##*/}
check "B ... its pane in a tmux-spawn scope PartOf= that scope (what decides the panes' fate)" \
    '[[ "$psc" == tmux-spawn-*.scope ]] && [ "$(systemctl --user show -p PartOf --value "$psc")" = "tokenbaton-tmux-server-$(sock B).scope" ]' "$psc"
systemctl --user stop "$ID-desk-B.scope"; sleep 1
check "B desktop scope stopped: server alive" 'alive "$pb"'
check "B desktop scope stopped: pane alive" 'alive "$ppb"'
systemctl --user stop "$ID-tmux-B.service"; sleep 1
check "B systemctl stop of the unit: server and pane alive" 'alive "$pb" && alive "$ppb"'
systemctl --user restart "$ID-tmux-B.service"; sleep 0.5
check "B restart: same server, one server, unit active" '[ "$(spid B)" = "$pb" ] && [ "$(nservers B)" = 1 ] && systemctl --user -q is-active "$ID-tmux-B.service"' "pid $(spid B) vs $pb, $(nservers B) servers"
check "B restart logged 'leaving it alone'" 'journalctl --user -u "$ID-tmux-B.service" --since "-2min" --no-pager -q | grep -q "leaving it alone"'
systemctl --user daemon-reload
check "B daemon-reload: server and pane alive" 'alive "$pb" && alive "$ppb"'

echo "== C: a server already on the socket is left alone"
desk C "tmux -L $(sock C) -f /dev/null new-session -d -s 0 'sleep 9999'"
pc=$(spid C)
systemctl --user start "$ID-tmux-C.service"; sleep 0.5
check "C unit started: the same server, still in the desktop scope, no second server" \
    '[ "$(spid C)" = "$pc" ] && [[ "$(cg "$pc")" == *"$ID-desk-C.scope" ]] && [ "$(nservers C)" = 1 ]' "pid $(spid C) vs $pc, $(nservers C)"
check "C unit active, journal says it left the server alone and warns it is exposed" \
    'systemctl --user -q is-active "$ID-tmux-C.service" && journalctl --user -u "$ID-tmux-C.service" --since "-2min" --no-pager -q | grep -q "WARNING: that server is in .*ends every pane"'
check "C status reports EXPOSED" 'TOKENBATON_TMUX_SOCKET=$(sock C) "$ROOT/bin/tokenbaton-tmux" status | grep -q EXPOSED'

echo "== D: baton starts tmux through the unit when it is missing"
TB_HOME=$(mktemp -d); export TB_HOME
out=$(TOKENBATON_HOME=$TB_HOME TOKENBATON_TMUX_SOCKET=$(sock D) TOKENBATON_TMUX_UNIT=$ID-tmux-D.service \
      TOKENBATON_BOARD_AUTOLABEL=0 TMUX= python3 - "$ROOT" <<'EOF' 2>&1
import importlib.machinery, importlib.util, os, sys, subprocess
L = importlib.machinery.SourceFileLoader("bw", os.path.join(sys.argv[1], "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
print("SOCK0", repr(bw.board.socket_path()))
print("E1", repr(bw.tmux_ensure("0")))
pid = bw.board.tmux("display-message", "-p", "#{pid}").strip()
print("PID1", pid)
print("SOCK1", bw.board.socket_path())
print("E2", repr(bw.tmux_ensure("0")))
print("PID2", bw.board.tmux("display-message", "-p", "#{pid}").strip())
print("EX", repr(bw.tmux_ensure("work")))
EOF
)
pd=$(sed -n 's/^PID1 //p' <<<"$out")
check "D tmux_ensure('0') with no server: no error" 'grep -qx "E1 '"''"'" <<<"$out"' "$out"
check "D ... the server runs in its own scope, not under the caller" '[[ "$(cg "$pd")" == */tokenbaton-tmux-server-$(sock D).scope ]]' "$(cg "$pd") / $out"
check "D ... started by the unit (its journal says so)" 'journalctl --user -u "$ID-tmux-D.service" --since "-2min" --no-pager -q | grep -q "started a tmux server"'
check "D ... session '0' exists" 'tmux -L "$(sock D)" has-session -t =0'
check "D second call: no error, same server" 'grep -qx "E2 '"''"'" <<<"$out" && grep -qx "PID2 $pd" <<<"$out"' "$out"
check "D the socket path is learned once the server is up (not cached empty)" 'grep -q "^SOCK1 /.*$(sock D)" <<<"$out"' "$out"
check "D another missing session name is refused, not created" 'grep -q "^EX .no tmux session '"'work'"'" <<<"$out"' "$out"
out=$(TOKENBATON_TMUX_SOCKET=$(sock E) TOKENBATON_TMUX_UNIT=$ID-none.service "$ROOT/bin/tokenbaton-tmux" ensure 2>&1)
pe=$(spid E)
check "D no unit installed: falls back to the same transient user scope" '[[ "$(cg "$pe")" == */tokenbaton-tmux-server-$(sock E).scope ]]' "$(cg "$pe") / $out"
tmux -L "$(sock E)" kill-server 2>/dev/null

echo
[ $fails = 0 ] && echo "all passed" || echo "$fails failed"
exit $((fails > 0))
