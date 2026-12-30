#!/usr/bin/env bash
# Two test batons on this machine: a hub and a machine linked to it (bin/machines.py), a scratch keeper, and a stand-in Claude
# (tests/sendq/fake-claude.py) on the linked one. tests/machines/e2e.py does the asking; then the page, desktop and 390 px
# (page.mjs, on the test runner; LOCAL=1: here at nice 19; NOPAGE=1: not at all). SHOT=<dir> keeps its screenshots.
#   tests/machines/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
O="$(mktemp -d "$HOME/.cache/machines-e2e-XXXXXX")"
export TOKENBATON_OWNER_SOCK="$O/keeper.sock" PEER=100.64.0.7 CTL="$O/ctl.json" OUT="$O/out.log" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_ASKS_LOOP=0 TOKENBATON_COP_FAKE="$PWD/tests/tray/fake-cop.py"
export HUB_HOME="$HOME/.cache/tokenbaton-board-test-machhub" FAR_HOME="$HOME/.cache/tokenbaton-board-test-machfar" FAR_TMUX=baton-test-machfar
export FAR_LOGINS="$O/logins-far"; mkdir -p "$O/logins-hub" "$FAR_LOGINS"      # stand-in account logins: never this machine's real ones
board() {   # hub|far, then what tokenbaton-board-test takes
  local w=$1; shift
  TOKENBATON_TEST_UNIT=tokenbaton-board-test-mach$w TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-mach$w" TOKENBATON_TEST_TMUX=baton-test-mach$w \
    TOKENBATON_TEST_LOGINS="$O/logins-$w" TOKENBATON_TEST_OWNER="machines $w $$" TOKENBATON_TEST_LINK_PEER="$([[ $w == far ]] && echo $PEER)" nice -n19 bin/tokenbaton-board-test "$@"
}
KP=""
trap '[[ -n "$KP" ]] && kill "$KP" 2>/dev/null; board hub stop >/dev/null 2>&1; board far stop >/dev/null 2>&1; rm -rf "$O"' EXIT
# one device is paired already, so the owner here is a browser with its cookie, and nobody counts as root
export BO="$(printf 'machines-e2e-%s' $$ | sha256sum | cut -c1-43)"
echo "{\"devices\": {\"d1\": {\"h\": \"$(printf %s "$BO" | sha256sum | cut -d' ' -f1)\", \"ua\": \"Test browser\", \"ip\": \"100.64.0.2\", \"t\": 1, \"by\": \"root\", \"seen\": 0}}, \"machines\": {}}" > "$O/keeper.json"
nice -n19 python3 bin/tokenbaton-owner keeper --state "$O/keeper.json" 2> "$O/keeper.log" &
KP=$!
python3 tests/machines/e2e.py soon
HP="$(free_port 7557)"; HUB="$(board hub start --port "$HP" | tail -1)" || { echo "FAIL could not start the hub"; exit 1; }
FP="$(free_port 7567)"; FAR="$(board far start --port "$FP" | tail -1)" || { echo "FAIL could not start the machine"; exit 1; }
export HUB="${HUB%%/?t=*}" FAR="${FAR%%/?t=*}"
for b in "$HUB $HUB_HOME" "$FAR $FAR_HOME"; do read -r u h <<<"$b"
  for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$(cat "$h/board-web.token" 2>/dev/null)" "$u/api/sessions" && break; sleep 0.5; done
done
echo '{"state": "ask"}' > "$CTL"
export FAR_PANE="$(tmux -L "$FAR_TMUX" new-window -d -P -F '#{pane_id}' -t test -c "$PWD" "env FAKE_CTL=$CTL FAKE_OUT=$OUT python3 $PWD/tests/sendq/fake-claude.py")"
echo "[\"$FAR_PANE\"]" > "$FAR_HOME/test-own-panes.json"
rc=0
part() { nice -n19 python3 tests/machines/e2e.py "$1" || rc=1; }
part link
if [[ "${NOPAGE:-0}" != 1 ]]; then
  echo '{"state": "ask"}' > "$CTL"; : > "$OUT"; TOK="$(cat "$HUB_HOME/board-web.token")"
  # the page answers the prompt; then the session is idle and takes what is typed
  (for i in $(seq 1 400); do grep -q PROMPTKEY "$OUT" && { echo '{"state": "idle"}' > "$CTL"; break; }; sleep 0.5; done) &
  if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env BATON_TEST_TOKEN="$TOK" BO="$BO" node tests/machines/page.mjs "$HUB" > "$O/page.log" 2>&1 || rc=1
  else timeout 400 tests/on-runner env BATON_TEST_TOKEN="$TOK" BO="$BO" node tests/machines/page.mjs "$HUB" > "$O/page.log" 2>&1 || rc=1; fi
  { grep -av '^SHOTB64:' "$O/page.log" || true; } | sed 's/^/   /'
  grep -qx "SUBMIT typed in a tile" "$OUT" && echo "ok   what the page typed arrived there" || { echo "FAIL what the page typed never arrived"; sed 's/^/     /' "$OUT"; rc=1; }
  if [[ -n "${SHOT:-}" ]]; then mkdir -p "$SHOT"; node -e 'import("./tests/tray/lib.mjs").then(m => process.stdout.write(m.DECODE))' > "$O/dec.py" && python3 "$O/dec.py" "$O/page.log" "$SHOT" machines; fi
  echo '{"state": "idle"}' > "$CTL"
fi
part echo
part logins
systemctl --user stop tokenbaton-board-test-machfar      # its baton only: its tmux and session keep running
part off
part renew
# started again on the same state, as a restart is (tokenbaton-board-test start would wipe it)
systemd-run --user --unit=tokenbaton-board-test-machfar --collect --quiet --slice=batontests.slice -E TOKENBATON_HOME="$FAR_HOME" -E TOKENBATON_BOARD_TEST=1 \
  -E TOKENBATON_TMUX_SOCKET="$FAR_TMUX" -E PATH="$PATH" -E TOKENBATON_OWNER_SOCK="$FAR_HOME/no-keeper.sock" -E TOKENBATON_TEST_LINK_PEER="$PEER" -E TOKENBATON_TEST_LOGINS="$FAR_LOGINS" \
  -E TOKENBATON_BOARD_AUTOLABEL=0 -E TOKENBATON_ASKS_LOOP=0 -E TOKENBATON_COP_FAKE="$TOKENBATON_COP_FAKE" "$PWD/bin/tokenbaton-board-web" --port "$FP"
part back
part leave
for w in hub far; do
  journalctl --user -u tokenbaton-board-test-mach$w --since "-15min" --no-pager 2>/dev/null | grep -A6 -E "Traceback|machines: |hub link: " && { echo "FAIL errors in the $w's journal"; rc=1; }
done
[[ $rc == 0 ]] && echo "ALL PASSED" || echo "SOME FAILED"
exit $rc
