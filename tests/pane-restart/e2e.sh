#!/usr/bin/env bash
# tmux restarts while baton's page is open, on a computer (1440) and a phone (390): a test instance of its own (unit
# tokenbaton-board-test-panerestart, tmux -L baton-test-panerestart). A stand-in session "old one" (%1) holds a ledger line,
# a tracker and an unsent draft; the page prints READY-RESTART; the test tmux server is killed and a new one started, whose
# stand-in session "new one" is %1 again. Everything of the old one must read as gone and nothing may reach the new one.
# The browser runs on Legion at idle priority (LOCAL=1: here at nice 19). SHOT=<dir> keeps screenshots.   tests/pane-restart/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
I=panerestart
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="panerestart $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_COP_FAKE="$PWD/tests/tray/fake-cop.py" TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_TRACK_GH=0
PORT="${PORT:-7547}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/panerestart-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}"
for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
TOK="$(cat "$H/board-web.token")"
session() {      # session <name> <sid>: a stand-in session in the tmux server running now, named once baton sees it
  P="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -c "$O" -e "FAKE_SID=$2" -e "FAKE_OUT=$O/typed-$1" "python3 $PWD/tests/decisions/fake-idle.py")"
  echo "[\"$P\"]" > "$H/test-own-panes.json"
  for i in $(seq 1 60); do
    r="$(curl -s -H "Cookie: bt=$TOK" -H 'X-Board: 1' -H 'Content-Type: application/json' -d "{\"id\":\"$P\",\"label\":\"$1 one\"}" "$BASE/api/meta")"
    grep -q '"error"' <<<"$r" || return 0; sleep 0.5
  done; echo "FAIL labelling $P: $r"; exit 1
}
session old 11111111-2222-4333-8444-0000000e0001; OLD=$P
TOKENBATON_HOME="$H" nice -n19 python3 - "$OLD" <<'PY' || { echo "FAIL seeding"; exit 1; }
import importlib.machinery, importlib.util, json, sys
L = importlib.machinery.SourceFileLoader("bw", "bin/tokenbaton-board-web")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
pid = sys.argv[1]
m.track_apply("```baton-action\n" + json.dumps({"do": "track", "id": "k1", "title": "the old job", "status": "on track", "note": "running", "links": {"sessions": [pid]}}) + "\n```")
m.askstore.capture(m.ASKS, "finish the old job", {"kind": "session", "pid": pid, "name": "old one"}, pid)
PY
if [[ "${LOCAL:-0}" == 1 ]]; then R=(nice -n19 ionice -c3); else R=(legion-run); fi
timeout 200 "${R[@]}" env OLD="$OLD" BATON_TEST_TOKEN="$TOK" node tests/pane-restart/page.mjs "$BASE" > "$O/page.log" 2>&1 & PG=$!
for i in $(seq 1 240); do grep -q READY-RESTART "$O/page.log" && break; kill -0 $PG 2>/dev/null || break; sleep 0.5; done
if grep -q READY-RESTART "$O/page.log"; then
  s0="$(cat "$H/baton-tmux-server.json")"
  tmux -L "$S" kill-server; sleep 1.2
  TOKENBATON_HOME="$H" systemd-run --user --scope --quiet --collect --slice=batontests.slice tmux -L "$S" -f /dev/null new-session -d -s test -x 200 -y 50 -c "$HOME"
  tmux -L "$S" set-environment -g TOKENBATON_HOME "$H"
  for i in $(seq 1 60); do [[ "$(cat "$H/baton-tmux-server.json")" != "$s0" ]] && break; sleep 0.5; done
  session new 11111111-2222-4333-8444-0000000e0002
  [[ "$P" == "$OLD" ]] && echo "   PASS  the new session has the old one's pane id ($P)" || { echo "   FAIL  pane id $P, not $OLD: the test proves nothing"; X=1; }
fi
wait $PG; rc=$?
{ grep -v '^SHOTB64:' "$O/page.log" || true; } | sed 's/^/   /'
if [[ -n "${SHOT:-}" ]]; then mkdir -p "$SHOT"; node -e 'import(process.cwd() + "/tests/tray/lib.mjs").then(m => console.log(m.DECODE))' | python3 - "$O/page.log" "$SHOT" pane-restart; fi
if [[ -s "$O/typed-new" ]]; then echo "   FAIL  something was typed into the new session: $(head -c 300 "$O/typed-new")"; X=1; else echo "   PASS  nothing was typed into the new session"; fi
[[ $rc == 0 && -z "${X:-}" ]] && echo "pane restart: all passed" || { echo "pane restart: failed"; exit 1; }
