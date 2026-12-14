#!/usr/bin/env bash
# Start session with a harness, account and model, end to end on a test instance of its own (unit
# tokenbaton-board-test-newsess, tmux -L baton-test-newsess, state in ~/.cache/tokenbaton-board-test-newsess).
# Codex is a stand-in: a `codex` on PATH (never run) and a login in a temp folder (TOKENBATON_CODEX_HOME1, a fake
# token, no real account); Claude accounts 1 and 2 have meters. The instance runs here; the browser
# (tests/newsession/page.mjs) on Legion at nice 19 (LOCAL=1: here at nice 19). tests/sessionflow/fake-launch.sh stands in for
# `tokenbaton`, recording the arguments baton typed. The browser part is tests/newsession/page.mjs.
#   tests/newsession/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
ROOT="$PWD" I=newsess
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="newsession e2e $$" TOKENBATON_TEST_HOURS=1 TOKENBATON_BOARD_AUTOLABEL=0
export TOKENBATON_TEST_LAUNCH="$ROOT/tests/sessionflow/fake-launch.sh"
PORT="${NEWSESS_PORT:-7487}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
O="$(mktemp -d "$HOME/.cache/newsess-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; tmux -L "$S" kill-server 2>/dev/null; rm -rf "$O"' EXIT
mkdir -p "$O/projects/app" "$O/bin" "$O/codex/sessions" "$H"
printf '#!/bin/sh\necho "stand-in codex: never run" >&2; exit 1\n' > "$O/bin/codex"; chmod +x "$O/bin/codex"
python3 - "$O/codex/auth.json" <<'PY'
import base64, json, sys
b = lambda o: base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip("=")
json.dump({"auth_mode": "chatgpt", "tokens": {"id_token": "x." + b({"email": "dev@example.com"}) + ".y", "access_token": "TEST",
           "refresh_token": "TEST", "account_id": "acct-test"}}, open(sys.argv[1], "w"))
PY
mkdir -p "$O/pi"                     # pi with no logins: not offered here (tests/pi-sessions.py covers pi)
export PATH="$O/bin:$PATH" TOKENBATON_CODEX_HOME1="$O/codex" TOKENBATON_PI_HOME1="$O/pi" TOKENBATON_TEST_PROJECTS="$O/projects"
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}"
for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 40); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
NOW=$(date +%s)                     # after start (it sets up the test home): two Claude accounts with known meters
rm -f "$H"/live.*
echo "40 $((NOW+3600)) 70 $((NOW+86400)) $NOW" > "$H/live.1"
echo "10 $((NOW+3600)) 20 $((NOW+86400)) $NOW" > "$H/live.2"
fails=0
ok() { if eval "$1"; then echo "PASS  $2"; else echo "FAIL  $2"; fails=$((fails+1)); fi; }
api() { curl -s -H "Cookie: bt=$TOK" -H "X-Board: 1" -H "Content-Type: application/json" "$BASE$1" ${2:+--data-binary "$2"}; }

# the server side, without a browser
C="$(api "/api/commands?dir=$O/projects/app&harness=codex" | jq -r '[.commands[].name] | join(",")')"
ok '[[ "$C" == model,permissions,review,new,* && "$C" != *usage* ]]' "harness=codex: Codex's own slash commands ($C)"
C2="$(api "/api/commands?dir=$O/projects/app" | jq -r '[.commands[].name] | join(",")')"
ok '[[ "$C2" == *usage* ]]' "no harness: Claude's, as before"
R="$(api /api/new "$(jq -nc --arg d "$O/projects/app" '{dir:$d, tmux:"test", harness:"codex", model:"no good!"}')")"
ok '[[ "$(jq -r .ok <<<"$R")" != true ]]' "a bad model is refused ($(jq -r '.error // .ok' <<<"$R"))"
ok '[[ "$(tmux -L "$S" list-windows -a 2>/dev/null | wc -l)" -le 1 ]]' "…before any window opens"
R="$(api /api/new "$(jq -nc --arg d "$O/projects/app" '{dir:$d, tmux:"test", account:"codex:3"}')")"
ok '[[ "$(jq -r .ok <<<"$R")" != true && "$(jq -r .error <<<"$R")" == *"codex:3 is not logged in"* ]]' "an account that is not logged in is refused with the reason ($(jq -r '.error // .ok' <<<"$R"))"

# the browser
LOG="$O/page.log"
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env DIR="$O/projects/app" BATON_TEST_TOKEN="$TOK" node tests/newsession/page.mjs "$BASE" > "$LOG" 2>&1; rc=$?
else timeout 500 legion-run env DIR="$O/projects/app" BATON_TEST_TOKEN="$TOK" node tests/newsession/page.mjs "$BASE" > "$LOG" 2>&1; rc=$?; fi
grep -E '^(PASS|FAIL)' "$LOG"; grep -vE '^(PASS|FAIL|START:|SHOTB64:)' "$LOG" | head -5
ok '[[ $rc == 0 ]]' "page checks"
P1="$(grep '^START:codex:' "$LOG" | cut -d: -f3)" P2="$(grep '^START:claude:' "$LOG" | cut -d: -f3)"
argv() { for i in $(seq 1 40); do [[ -s "$H/launched/${1#%}.json" ]] && break; sleep 0.25; done; jq -c .argv "$H/launched/${1#%}.json" 2>/dev/null; }
A1="$(argv "$P1")" A2="$(argv "$P2")"
ok '[[ "$A1" == "[\"codex:1\",\"--model\",\"gpt-6.1-sol\",\"hello codex\"]" ]]' "Codex start typed: tokenbaton codex:1 --model gpt-6.1-sol 'hello codex' ($A1)"
ok '[[ "$A2" == "[\"2\",\"hello claude\"]" ]]' "Claude start typed: tokenbaton 2 'hello claude', as before ($A2)"
echo; [[ $fails == 0 ]] && echo "all passed" || echo "$fails FAILED"
exit $((fails > 0))
