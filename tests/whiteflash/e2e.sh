#!/usr/bin/env bash
# A page tile (and the phone's page sheet) is never a white block while its page loads: at 390 px and 1440 px, in the
# black and the light theme, every frame the browser draws is checked (page.mjs). Pages that answer late come from pages.py.
# A test instance of its own (unit tokenbaton-board-test-whiteflash, port 7607); scratch reports under ~/.cache, removed
# at the end. The browsers run on Legion, at idle priority (LOCAL=1: here at nice 19).
#   ROOT=<export of an older tree> tests/whiteflash/e2e.sh     the same checks against that tree's baton
set -uo pipefail
HERE="$(cd "$(dirname "$0")/../.." && pwd)"
cd "${ROOT:-$HERE}"
I=whiteflash
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="whiteflash $$ in $(basename "$HERE")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0
PORT="${WHITEFLASH_PORT:-7607}"
while ss -ltn | grep -q ":$PORT "; do PORT=$((PORT+10)); done
W="$(mktemp -d "$HOME/.cache/baton-whiteflash.XXXXXX")" PAGESPID=
trap 'kill $PAGESPID 2>/dev/null; nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$W"' EXIT
mkdir -p "$W/reports/shot"
export TOKENBATON_REPORTS="$W/reports"
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL  could not start"; exit 1; }
BASE="${URL%%/?t=*}" HOST0="$(sed -E 's#^https?://([^:/]+).*#\1#' <<< "$URL")" TOK="$(cat "$TOKENBATON_TEST_HOME/board-web.token")"
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
PP="$(( 7700 + RANDOM % 200 ))"; while ss -ltn | grep -q ":$PP "; do PP=$((PP+1)); done
nice -n19 python3 "$HERE/tests/whiteflash/pages.py" "$HOST0" "$PP" & PAGESPID=$!
echo "<!doctype html><html><head><title>Report</title><style>html{background:#103050}</style></head><body><img src='http://$HOST0:$PP/img'></body></html>" > "$W/reports/shot/index.html"
KEY="$(TOKENBATON_HOME="$TOKENBATON_TEST_HOME" python3 -c '
import importlib.machinery as m, importlib.util as u
L = m.SourceFileLoader("bw", "bin/tokenbaton-board-web"); b = u.module_from_spec(u.spec_from_loader("bw", L)); L.exec_module(b); print(b.rkey())')"
cd "$HERE"; rc=0
[[ "${LOCAL:-0}" == 1 ]] || legion-run --sync-only
for w in 390 1440; do
  c=(nice -n19 ionice -c3 env W=$w BATON_TEST_TOKEN="$TOK" node tests/whiteflash/page.mjs "$BASE" "http://$HOST0:$PP" "/r/$KEY/shot/")
  echo "── $w px"
  if [[ "${LOCAL:-0}" == 1 ]]; then "${c[@]}" || rc=1; else timeout 300 legion-run --no-sync "${c[@]}" || rc=1; fi
done
[[ $rc == 0 ]] && echo "white flash: all passed" || echo "white flash: failed"
exit $rc
