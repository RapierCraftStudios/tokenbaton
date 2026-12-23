#!/usr/bin/env bash
# A taken port is always seen as taken: tests/port.sh, tokenbaton-board-test's own refusal, and that every suite uses them.
#   tests/port-check.sh        (a few seconds; one listener on 127.0.0.1, no server is started)
set -uo pipefail
cd "$(dirname "$0")/.."
. tests/port.sh
fails=0
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; fails=$((fails+1)); fi; }
O="$(mktemp -d "$HOME/.cache/port-check-XXXXXX")" L=""
trap '[[ -n "$L" ]] && kill "$L" 2>/dev/null; rm -rf "$O"' EXIT
python3 -I -c '
import socket, sys, time
s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(); open(sys.argv[1], "w").write(str(s.getsockname()[1])); time.sleep(120)' "$O/port" & L=$!
for i in $(seq 1 50); do [[ -s "$O/port" ]] && break; sleep 0.1; done
P="$(cat "$O/port")"

n=0; for i in $(seq 1 300); do port_taken "$P" && n=$((n+1)); done
ok "a taken port reads as taken, 300 times of 300 ($n)" '[[ $n == 300 ]]'
F="$(free_port "$P")"
ok "free_port goes past it ($P -> $F)" '[[ "$F" -gt "$P" ]] && ! port_taken "$F"'
ok "free_port keeps a free port" '[[ "$(free_port "$F")" == "$F" ]]'
ok "free_port never gives the real baton's port" '[[ ! "$(free_port 7461)" =~ ^(7461|7465|7471)$ ]]'

# the starter refuses, and leaves nothing behind: no unit, no hold
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-portcheck TOKENBATON_TEST_HOME="$O/home" TOKENBATON_TEST_TMUX=baton-test-portcheck
export TOKENBATON_TEST_OWNER="port check $$" TOKENBATON_TEST_LOCK="$O/lock"
out="$(nice -n19 bin/tokenbaton-board-test start --port "$P" 2>&1)"; rc=$?
ok "tokenbaton-board-test start refuses a taken port, and says so (exit $rc: $out)" '[[ $rc == 2 && "$out" == *"port $P is taken"* ]]'
ok "...and leaves no server and no hold" '! systemctl --user is-active --quiet "$TOKENBATON_TEST_UNIT" && [[ ! -e "$O/lock" ]]'
if [[ $rc == 0 ]]; then nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; fi

bad="$(grep -rnE '\bss -[a-zA-Z]+.*\| *grep -[a-zA-Z]*q' tests --include='*.sh' | grep -v '^tests/port')"
ok "no suite asks ss through grep -q ${bad:+($bad)}" '[[ -z "$bad" ]]'
miss=""
for f in $(grep -rlE 'tokenbaton-board-test"? start|tokenbaton-board-web"? .*--port' tests --include='*.sh' | grep -vE '^tests/(port-check|test-slots)\.sh$'); do grep -qE '\b(port_taken|free_port)\b' "$f" || miss+=" $f"; done
ok "every suite that starts a test baton looks for a free port first${miss:+ (not:$miss)}" '[[ -z "$miss" ]]'
echo; [[ $fails == 0 ]] && echo "port check: all passed" || echo "port check: $fails failed"
exit $((fails > 0))
