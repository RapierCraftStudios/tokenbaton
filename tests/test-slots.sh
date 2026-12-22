#!/usr/bin/env bash
# tokenbaton-board-test: at most TOKENBATON_TEST_MAX test servers at once, all of it in batontests.slice. systemd, tmux and
# baton itself are stand-ins: nothing real is started.   tests/test-slots.sh
set -uo pipefail
cd "$(dirname "$0")/.."
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/bin" "$T/home/.cache" "$T/home/.tokenbaton" "$T/units"
cp bin/tokenbaton-board-test "$T/bin/"
printf '#!/bin/sh\necho "http://x/?t=y"\n' > "$T/bin/tokenbaton-board-web"
printf '#!/bin/sh\nexit 0\n' > "$T/bin/tmux"
cat > "$T/bin/systemctl" <<S
#!/bin/bash
case "\$2" in
  list-units) for u in "$T"/units/*; do [ -e "\$u" ] && echo "\$(basename "\$u") loaded active running x"; done ;;
  stop) rm -f "$T/units/\${3%.service}.service" ;;
  is-active) [ -e "$T/units/\${4%.service}.service" ] ;;
esac
S
cat > "$T/bin/systemd-run" <<S
#!/bin/bash
echo "\$*" >> "$T/runs"
u=; for a in "\$@"; do case "\$a" in --unit=*) u="\${a#--unit=}" ;; esac; done
[ -n "\$u" ] && { touch "$T/units/\$u.service"; exit 0; }
while [ "\$1" != -- ]; do shift; done; shift
exec "\$@"
S
chmod +x "$T"/bin/*
export HOME="$T/home" PATH="$T/bin:$PATH" TOKENBATON_HOME="$T/home/.tokenbaton"; unset TMUX_PANE
fails=0
ok() { if eval "$1"; then echo "ok   $2"; else echo "FAIL $2"; fails=1; fi; }
n() { ls "$T/units" | wc -l; }
st() {   # st NAME [start|stop]
  env TOKENBATON_TEST_UNIT="tokenbaton-board-test-$1" TOKENBATON_TEST_HOME="$T/home/.cache/t-$1" TOKENBATON_TEST_TMUX="bt-$1" \
    TOKENBATON_TEST_OWNER="$1" TOKENBATON_TEST_WAIT="${W:-0}" "$T/bin/tokenbaton-board-test" "${2:-start}" 2>&1
}
st a >/dev/null; ra=$?; st b >/dev/null; rb=$?; st c >/dev/null; rc=$?
ok '[ $ra$rb$rc = 000 ] && [ "$(n)" = 3 ]' "three test servers start"
E="$(st d)"; rc=$?
ok '[ $rc = 2 ] && [ "$(n)" = 3 ] && [[ "$E" == *"3 test servers"*"board-test-a"* ]]' "a fourth is refused, and told which run"
ok '[ ! -d "$T/home/.cache/t-d" ] && [ ! -e "$T/home/.cache/tokenbaton-board-test-d.lock" ]' "... and leaves nothing behind"
st b >/dev/null; rb=$?
ok '[ $rb = 0 ] && [ "$(n)" = 3 ]' "one that runs may be started again: its own place"
sed -i 's/^expires=.*/expires=1/' "$T/home/.cache/tokenbaton-board-test-c.lock"; st e >/dev/null; rc=$?; st e stop >/dev/null
ok '[ $rc = 0 ]' "one left running past its hold takes no place"
sed -i "s/^expires=.*/expires=$(( $(date +%s) + 999 ))/" "$T/home/.cache/tokenbaton-board-test-c.lock"
( sleep 2; st a stop >/dev/null ) & W=30 st d >/dev/null; rc=$?; wait
ok '[ $rc = 0 ] && [ -e "$T/units/tokenbaton-board-test-d.service" ]' "one that waits gets the place another leaves"
for i in b c d; do st $i stop >/dev/null; done
for i in 1 2 3 4 5 6; do st "p$i" >/dev/null & done; wait
ok '[ "$(n)" = 3 ]' "six started at the same moment: three get in ($(n))"
ok '! grep -v -- "--slice=batontests.slice" "$T/runs"' "server and tmux both start in batontests.slice"
ok '[ "$("$T/bin/tokenbaton-board-test" run echo hi)" = hi ] && tail -1 "$T/runs" | grep -q -- "--slice=batontests.slice -- echo hi"' "run <command> goes there too"
TOKENBATON_TEST_MAX=0 "$T/bin/tokenbaton-board-test" slots >/dev/null 2>&1; rc=$?
ok '[ $rc = 1 ]' "a limit of 0 is refused"
echo; [ $fails = 0 ] && echo "all passed" || { echo FAILED; exit 1; }
