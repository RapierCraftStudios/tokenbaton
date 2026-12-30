#!/usr/bin/env bash
# safe temp cleanup end to end, on a test instance of its own (unit tokenbaton-board-test-tc, port 7476, tmux -L
# baton-test-tc, state in ~/.cache/tokenbaton-board-test-tc): stand-in sessions stop on the real prompt's layout and
# record which key they get, or that Claude Code's own countdown ran out first. All start together.
#   A safe cleanup, new wording, 0:25 left: gets 1 from baton after the 8 s window, before the block
#   F the same in the old wording (no countdown)
#   G new wording with 0:18 left: still before the block (seen late, the window shrinks; a cold instance on a loaded
#     machine can take 10 s to see a prompt at all, so less than this would test the machine: tempclean-baton.sh has 0:06)
#   N new wording on a command with no rm: no key, no audit line
#   B rm + git push never gets a key; the audit says why
#   C a queued cleanup undone through the API never gets a key
#   D with the switch off nothing is pressed
# PAGE=1 adds the copilot panel in Chromium on the test runner; PAGE=only runs just that part (beside a full run: see TC_NAME).
# Every check reads the server's own API and audit log. The instance and its tmux server are removed at the end.
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
I="${TC_NAME:-tc}"       # a second run at the same time: its own name and port (TC_NAME=tcp TC_PORT=7477)
export TOKENBATON_TEST_UNIT="tokenbaton-board-test-$I" TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX="baton-test-$I" TOKENBATON_TEST_OWNER="tempclean e2e" TOKENBATON_TEST_HOURS=1
PORT="${TC_PORT:-7476}" H="$TOKENBATON_TEST_HOME" S="baton-test-$I"
O="$(mktemp -d /tmp/tc-e2e-XXXXXX)"
PORT="$(free_port "$PORT")"
URL="$(bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
trap 'bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
fails=0
ok() { if eval "$1"; then echo "PASS $2"; else echo "FAIL $2"; fails=$((fails+1)); fi; }
api() { curl -s -H "Cookie: bt=$(cat "$H/board-web.token")" -H "X-Board: 1" -H "Content-Type: application/json" "$BASE$1" ${2:+--data-binary "$2"}; }
for i in $(seq 1 20); do api /api/copilot/auto >/dev/null 2>&1 && break; sleep 0.5; done
own() { python3 - "$H/test-own-panes.json" "$1" <<'PY'
import json, sys
f, p = sys.argv[1:]
try: own = set(json.load(open(f)))
except (OSError, ValueError): own = set()
own.add(p); json.dump(sorted(own), open(f, "w"))
PY
}
new() {   # new <name> <command> <sid> [old|new] [seconds left]: a stand-in session, owned by the test instance; prints its pane id
  local p
  p="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -e "FAKE_CMD=$2" -e "FAKE_SID=$3" -e "FAKE_OUT=$O/$1" -e "FAKE_STYLE=${4:-new}" -e "FAKE_LEFT=${5:-112}" \
       "python3 $PWD/tests/tempclean/fake-prompt.py")"
  own "$p"; date +%s.%N > "$O/$1.t0"; echo "$p"
}
key() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["key"])' "$O/$1" 2>/dev/null || echo none; }
waited() { python3 -c 'import json,sys; print(round(json.load(open(sys.argv[1]))["t"] - float(open(sys.argv[2]).read()), 1))' "$O/$1" "$O/$1.t0"; }
entry() {   # entry <pane> <field>: from the newest cleanup entry for that pane
  api /api/copilot/auto | python3 -c '
import json, sys
p, f = sys.argv[1:]
ws = [w for w in json.load(sys.stdin)["wakes"] if w.get("kind") == "tempclean" and w["actions"][0]["to"] == p]
w = ws[-1] if ws else None
print("" if not w else w["id"] if f == "id" else w["actions"][0].get(f, ""))' "$1" "$2"; }
audit() { python3 - "$H/copilot/autoapprove.jsonl" "$1" "$2" <<'PY'
import json, sys
f, pane, ev = sys.argv[1:]
rows = [json.loads(l) for l in open(f)] if __import__("os").path.exists(f) else []
r = [x for x in rows if x.get("type") == "safe temp cleanup" and x.get("to") == pane and x.get("ev") == ev]
print(json.dumps(r[-1]) if r else "")
PY
}
SAFE='legion-run bash -lc "rm -rf /tmp/dec-shots; node tests/decisions/e2e.mjs http://x --shots /tmp/dec-shots/p2 | tail -1"'
UNSAFE='rm -rf /tmp/dec-shots && git push origin main'
UNDO='timeout 300 ssh legion '"'"'wsl.exe -d forge-runner -u dev -- bash -lc "rm -rf /tmp/trk-shots && mkdir -p /tmp/trk-shots"'"'"''

if [[ "${PAGE:-0}" != only ]]; then
NORM='for i in 1 2; do git log origin/develop --format=%H -1 --grep="#$i"; done; echo a command that removes nothing'
sid() { echo "11111111-2222-4333-8444-00000000000$1"; }
C="$(new c "$UNDO" "$(sid c)")"
A="$(new a "$SAFE" "$(sid a)" new 25)"
F="$(new f "$SAFE" "$(sid f)" old)"
G="$(new g "$SAFE" "$(sid 6)" new 18)"
B="$(new b "$UNSAFE" "$(sid b)")"
N="$(new n "$NORM" "$(sid 7)")"
echo "   sessions: A=$A (safe, 0:25) F=$F (safe, old wording) G=$G (safe, 0:18) B=$B (rm + git push) C=$C (to undo) N=$N (no rm)"
for i in $(seq 1 100); do [[ "$(entry "$C" auto)" == queued ]] && break; sleep 0.2; done
wid="$(entry "$C" id)"
ok '[[ -n "$wid" && "$(api /api/copilot/auto/undo "{\"wake\": $wid, \"i\": 0}")" == *true* ]]' "C: queued, undone through the API"
for i in $(seq 1 40); do [[ -f "$O/a" && -f "$O/f" && -f "$O/g" ]] && break; sleep 1; done
sleep 1
when() { python3 -c 'import json,sys; a,t=sys.argv[1:]; print(round(json.loads(a)["t"]-float(open(t).read()),1) if a else "-")' "$(audit "$1" "$2")" "$O/$3.t0"; }
for x in "a $A" "f $F" "g $G"; do set -- $x; echo "   $1: queued at $(when "$2" decide "$1") s, key $(key "$1") at $(waited "$1") s, logged at $(when "$2" run "$1") s after the prompt appeared"; done
ok '[[ "$(key a)" == 1 ]] && python3 -c "import sys; sys.exit(not 7 <= $(waited a) < 25)"' "A: new wording, 0:25 left: baton pressed 1 after the 8 s window, before the block"
ok '[[ "$(key f)" == 1 ]] && python3 -c "import sys; sys.exit(not 7 <= $(waited f) < 25)"' "F: old wording: baton pressed 1 after the 8 s window"
ok '[[ "$(key g)" == 1 ]] && python3 -c "import sys; sys.exit(not $(waited g) < 18)"' "G: 0:18 left: pressed 1 before the block"
ok '[[ "$(entry "$A" auto)" == done ]]' "A: its card reads done in the copilot feed"
ok '[[ "$(audit "$A" run)" == *"pressed 1"* && "$(audit "$A" run)" == *"legion:/tmp/dec-shots"* && "$(audit "$A" run)" == *"$(sid a)"* ]]' "A: audit run line has the result, the reason and the session"
sleep 10
ok '[[ "$(key b)" == none ]]' "B: rm + git push: no key pressed"
ok '[[ -z "$(entry "$B" auto)" && "$(audit "$B" decide)" == *"git push"* ]]' "B: never queued; audit says 'git push'"
ok '[[ "$(key c)" == none && "$(entry "$C" auto)" == undone ]]' "C: undone: no key pressed"
ok '[[ "$(audit "$C" undone)" == *"/tmp/trk-shots"* ]]' "C: audit has the undo with the command"
ok '[[ "$(key n)" == none && -z "$(entry "$N" auto)" && -z "$(audit "$N" decide)" ]]' "N: no rm in the command: left alone, nothing logged"
api /api/copilot/auto/settings '{"classes": {"tempclean": false}}' >/dev/null
D="$(new d "$SAFE" 11111111-2222-4333-8444-00000000000d)"
for i in $(seq 1 30); do [[ -n "$(audit "$D" decide)" ]] && break; sleep 1; done; sleep 12      # past the 8 s window
ok '[[ "$(key d)" == none && -z "$(entry "$D" auto)" ]]' "D: switched off: nothing queued or pressed"
ok '[[ "$(audit "$D" decide)" == *"switched off"* ]]' "D: audit says it's switched off"
api /api/copilot/auto/settings '{"classes": {"tempclean": true}}' >/dev/null
ok '[[ "$(api /api/copilot/auto | python3 -c "import json,sys; print(json.load(sys.stdin)[\"settings\"][\"classes\"][\"tempclean\"])")" == True ]]' "switch back on through the API"
fi
if [[ "${PAGE:-0}" != 0 ]]; then      # the copilot panel in headless Chromium on the test runner (screenshots in the runner's /tmp/tc-shots)
  ( timeout 240 tests/on-runner env BATON_TEST_TOKEN="$(cat "$H/board-web.token")" node tests/tempclean/page-e2e.mjs "$BASE" /tmp/tc-shots \
      > "$O/page.log" 2>&1 && echo 0 > "$O/page.rc" || echo 1 > "$O/page.rc" ) &
  for i in $(seq 1 150); do grep -q READY "$O/page.log" 2>/dev/null && break; [[ -f "$O/page.rc" ]] && break; sleep 1; done
  E="$(new e "$SAFE" 11111111-2222-4333-8444-00000000000e)"
  wait
  grep -v READY "$O/page.log" | sed 's/^/   /'
  ok '[[ "$(cat "$O/page.rc")" == 0 && "$(key e)" == 1 ]]' "page: the copilot panel shows the cleanup live, then pressed (desktop and 360 px)"
fi
echo; [[ $fails -eq 0 ]] && echo "all passed" || echo "$fails failed"
exit $((fails > 0))
