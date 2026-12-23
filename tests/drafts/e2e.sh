#!/usr/bin/env bash
# A text sent from a reply box never comes back into it, end to end, at 390 px and 1440 px (reported 2026-12-23): two
# windows of one browser, one of them frozen, a voice send, a card, a reload; and an unsent draft stays. On a test instance
# of its own (unit tokenbaton-board-test-drafts, port 7617, tmux -L baton-test-drafts) with stand-in Claudes
# (tests/sendbox/fake-box.py). The browser (page.mjs) runs on Legion; LOCAL=1 runs it here at nice 19.   tests/drafts/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
I="${DRAFTS_INSTANCE:-drafts}"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="drafts e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0
PORT="${DRAFTS_PORT:-7617}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/drafts-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}" TOK="$(cat "$H/board-web.token")" fails=0
ok() { if eval "$2"; then echo "PASS  $1"; else echo "FAIL  $1"; fails=$((fails+1)); fi; }
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
CFG="$(python3 tests/drafts/seed.py "$H" "$S" "$O")" || { echo "seeding failed"; exit 1; }
for i in $(seq 1 40); do [[ "$(curl -s -H "Cookie: bt=$TOK" "$BASE/api/decisions" | python3 -c 'import json,sys; print(json.load(sys.stdin)["n"])' 2>/dev/null)" == 2 ]] && break; sleep 0.5; done
R=(node tests/drafts/page.mjs "$BASE")
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env CFG="$CFG" BATON_TEST_TOKEN="$TOK" "${R[@]}" > "$O/page.log" 2>&1; rc=$?
else timeout 200 legion-run env CFG="$CFG" BATON_TEST_TOKEN="$TOK" nice -n19 ionice -c3 "${R[@]}" > "$O/page.log" 2>&1; rc=$?; fi
sed 's/^/   /' "$O/page.log"
ok "page checks" '[[ $rc == 0 ]]'
for w in 390 1440; do
  WANT="$(printf 'SUBMIT "%s"\n' "first @$w" "second @$w" "by voice @$w" "by card @$w")"
  ok "@$w: the session got each text once, and never the unsent draft" '[[ "$(cat "$O/$w.out")" == "$WANT" ]]'
  [[ "$(cat "$O/$w.out")" == "$WANT" ]] || cat "$O/$w.out"
done
echo; [[ $fails == 0 ]] && echo "drafts e2e: all passed" || echo "drafts e2e: FAILED ($fails)"
exit $((fails > 0))
