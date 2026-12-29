#!/usr/bin/env bash
# Per-project copilots end to end, on a test instance of its own (unit tokenbaton-board-test-projcop, port 7463, tmux -L
# baton-test-projcop, state in ~/.cache/tokenbaton-board-test-projcop): two idle stand-in sessions, "lanes" inside a
# project folder and "other" outside it, and the stand-in copilot (tests/tray/fake-cop.py). The browser
# (tests/projcop/page.mjs) runs on the test runner at nice 19 (LOCAL=1: here at nice 19), desktop 1440 then phone 390.
# SHOT=<dir> keeps its screenshots.   tests/projcop/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
I="${PROJCOP_INSTANCE:-projcop}"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="projcop e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_COP_FAKE="$PWD/tests/tray/fake-cop.py" TOKENBATON_BOARD_AUTOLABEL=0
PORT="${PROJCOP_PORT:-7463}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
port_taken "$PORT" && { echo "port $PORT is taken (another test?); PROJCOP_PORT=<port> to use another" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/projcop-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; tmux -L "$S" kill-server 2>/dev/null; rm -rf "$O"' EXIT
export TOKENBATON_TEST_PROJECTS="$O"                 # the picker lists this folder's folders, not the real ~/Projects
rm -rf "$H/copilot"                                   # a clean copilot state every run (test home only)
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}"
for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
mkdir -p "$O/Proj/app" "$O/other" "$O/Closed/src" "$O/Closed-wt/lane" "$O/.hidden" "$O/alterlab-herald-crm-audit-very-long-folder-name"   # Closed: no session, no tab
PANES=(); k=0
for dir in Proj/app other; do
  k=$((k+1))
  p="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -c "$O/$dir" -e "FAKE_SID=11111111-2222-4333-8444-0000000d0$k" -e "FAKE_OUT=$O/typed$k" "python3 $PWD/tests/decisions/fake-idle.py")"
  [[ "$p" == %* ]] || { echo "FAIL no pane id for $dir"; exit 1; }; PANES+=("$p")
done
python3 -c 'import json,sys; json.dump(sys.argv[2:], open(sys.argv[1], "w"))' "$H/test-own-panes.json" "${PANES[@]}"
k=0
for name in lanes other; do
  p="${PANES[$k]}"; k=$((k+1))
  for i in $(seq 1 120); do
    r="$(curl -s -H "Cookie: bt=$TOK" -H 'X-Board: 1' -H 'Content-Type: application/json' -d "{\"id\":\"$p\",\"label\":\"$name\"}" "$BASE/api/meta")"
    grep -q '"error"' <<<"$r" || break; sleep 0.5
  done
  grep -q '"error"' <<<"$r" && { echo "FAIL labelling $p: $r"; exit 1; }
done
RULE="~${O#$HOME}/Proj"
CFG="$(python3 -c 'import json,sys; print(json.dumps({"p": sys.argv[2:], "rule": sys.argv[1], "closed": sys.argv[1].rsplit("/", 1)[0] + "/Closed"}))' "$RULE" "${PANES[@]}")"
echo "   page against $BASE (panes ${PANES[*]}, project $RULE)"
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env CFG="$CFG" BATON_TEST_TOKEN="$TOK" node "${PAGE:-tests/projcop/page.mjs}" "$BASE" > "$O/page.log" 2>&1; rc=$?
else timeout 500 tests/on-runner env CFG="$CFG" BATON_TEST_TOKEN="$TOK" node "${PAGE:-tests/projcop/page.mjs}" "$BASE" > "$O/page.log" 2>&1; rc=$?; fi
{ grep -v '^SHOTB64:' "$O/page.log" || true; } | sed 's/^/   /'
if [[ -n "${SHOT:-}" ]]; then mkdir -p "$SHOT"; python3 - "$O/page.log" "$SHOT" <<'PY'
import base64, re, sys
d = {}
for l in open(sys.argv[1], errors="replace"):
    m = re.match(r"SHOTB64:([\w-]+):([A-Za-z0-9+/=]+)", l.strip())
    if m: d[m[1]] = d.get(m[1], "") + m[2]
for k, v in d.items(): open(f"{sys.argv[2]}/{k}.png", "wb").write(base64.b64decode(v))
print("   wrote", len(d), "shots to", sys.argv[2])
PY
fi
[[ "${BEFORE:-0}" == 1 ]] && exit 0
# the approved card reached the project's session; nothing reached the session outside the project
if grep -q "e2e proj one" "$O/typed1" 2>/dev/null; then echo "   PASS  the approved project card reached lanes"; else echo "   FAIL  the approved project card reached lanes: $(head -c 300 "$O/typed1" 2>/dev/null)"; rc=1; fi
for w in dt ph; do n="$(grep -c "restart the production API $w" "$O/typed1" 2>/dev/null)"
  if [[ "$n" == 1 ]]; then echo "   PASS  the production card the owner approved reached lanes once ($w), the dismissed one never"; else echo "   FAIL  production card ($w): lanes got it ${n:-0} times"; rc=1; fi; done
if ! grep -q "e2e" "$O/typed2" 2>/dev/null; then echo "   PASS  nothing from the project copilot reached the session outside it"; else echo "   FAIL  other received: $(head -c 300 "$O/typed2")"; rc=1; fi
echo; [[ $rc == 0 ]] && echo "projcop e2e: all passed" || echo "projcop e2e: failed"
exit $rc
