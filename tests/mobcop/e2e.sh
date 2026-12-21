#!/usr/bin/env bash
# The copilot on a phone keeps itself (owner 2026-12-21 20:43: "copilot is not persisted on the mobile site"): at 390x844,
# touch, mobile UA, the panel open or closed, the copilot on show (main or a project's), its conversation, where it was
# scrolled and the unsent draft all survive a reload, a background-and-resume (visibilitychange, freeze/resume, pagehide
# + bfcache back), a terminal tab switch and opening a session; on resume the conversation comes again from the server
# (turns that arrived meanwhile show). Then a desktop pass: unchanged. page.mjs, on a test instance of its own (unit
# tokenbaton-board-test-mobcop, port 7557) with the stand-in copilot tests/tray/fake-cop.py, two project copilots.
# The browser runs on Legion via legion-run (LOCAL=1: here at nice 19).
#   MODE=before ROOT=<export of an older tree> tests/mobcop/e2e.sh     the old page's behaviour, reported only
set -uo pipefail
HERE="$(cd "$(dirname "$0")/../.." && pwd)"
MODE="${MODE:-after}" ROOT="${ROOT:-$HERE}"
cd "$ROOT"
I=mobcop$MODE
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="mobcop $$ in $(basename "$HERE")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_COP_FAKE="$HERE/tests/mobcop/fake-cop.py" TOKENBATON_BOARD_AUTOLABEL=0
PORT="${MOBCOP_PORT:-7557}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/mobcop-XXXXXX")"
trap 'cd "$ROOT"; nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; tmux -L "$S" kill-server 2>/dev/null; rm -rf "$O"' EXIT
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
export TOKENBATON_TEST_PROJECTS="$O"
rm -rf "$H/copilot"                                   # a clean copilot state every run (test home only)
mkdir -p "$O/ssb" "$O/tax"
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}"
for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
# one idle stand-in session, so a tile can be opened on the phone
p="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -c "$O/ssb" -e "FAKE_SID=11111111-2222-4333-8444-0000000e0001" -e "FAKE_OUT=$O/typed1" "python3 $HERE/tests/decisions/fake-idle.py")"
[[ "$p" == %* ]] || { echo "FAIL no pane id"; exit 1; }
python3 -c 'import json,sys; json.dump(sys.argv[2:], open(sys.argv[1], "w"))' "$H/test-own-panes.json" "$p"
for i in $(seq 1 120); do
  r="$(curl -s -H "Cookie: bt=$TOK" -H 'X-Board: 1' -H 'Content-Type: application/json' -d "{\"id\":\"$p\",\"label\":\"lane\"}" "$BASE/api/meta")"
  grep -q '"error"' <<<"$r" || break; sleep 0.5
done
CFG="$(python3 -c 'import json,sys; print(json.dumps({"p": sys.argv[1], "rules": sys.argv[2:]}))' "$p" "~${O#$HOME}/ssb" "~${O#$HOME}/tax")"
echo "   page against $BASE ($MODE)"
cd "$HERE"
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env MODE="$MODE" DBG="${DBG:-}" CFG="$CFG" BATON_TEST_TOKEN="$TOK" node "${PAGE:-tests/mobcop/page.mjs}" "$BASE" > "$O/page.log" 2>&1; rc=$?
else timeout 600 legion-run env MODE="$MODE" DBG="${DBG:-}" CFG="$CFG" BATON_TEST_TOKEN="$TOK" node "${PAGE:-tests/mobcop/page.mjs}" "$BASE" > "$O/page.log" 2>&1; rc=$?; fi
{ grep -v '^SHOTB64:' "$O/page.log" || true; } | sed 's/^/   /'
if [[ -n "${SHOT:-}" ]]; then mkdir -p "$SHOT"; python3 - "$O/page.log" "$SHOT" "$MODE" <<'PY'
import base64, re, sys
d = {}
for l in open(sys.argv[1], errors="replace"):
    m = re.match(r"SHOTB64:([\w-]+):([A-Za-z0-9+/=]+)", l.strip())
    if m: d[m[1]] = d.get(m[1], "") + m[2]
for k, v in d.items(): open(f"{sys.argv[2]}/{sys.argv[3]}-{k}.png", "wb").write(base64.b64decode(v)); print("   wrote", f"{sys.argv[2]}/{sys.argv[3]}-{k}.png")
PY
fi
echo; [[ $rc == 0 ]] && echo "mobile copilot persistence: all passed" || echo "mobile copilot persistence: failed"
exit $rc
