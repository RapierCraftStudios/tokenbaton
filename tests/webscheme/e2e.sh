#!/usr/bin/env bash
# A page in a web tile (and the phone's page sheet) is readable whatever it says about colours: only "color-scheme: light
# dark", nothing at all, a light or a dark background of its own. In baton's black and light themes, at
# 390 px and 1440 px (page.mjs reads the contrast from screenshots).
# A test instance of its own (unit tokenbaton-board-test-webscheme, port 7617); scratch reports under ~/.cache, removed
# at the end. One browser per width, side by side, on the test runner at idle priority (LOCAL=1: here at nice 19).
#   ROOT=<export of an older tree> tests/webscheme/e2e.sh     the same checks against that tree's baton
#   REPORT=<folder under ~/reports>: a real report too (copied)      SHOT=<dir>: a screenshot of every case
set -uo pipefail
HERE="$(cd "$(dirname "$0")/../.." && pwd)"
. "$HERE/tests/port.sh"
cd "${ROOT:-$HERE}"
I=webscheme
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="webscheme $$ in $(basename "$HERE")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0
PORT="${WEBSCHEME_PORT:-7617}"
PORT="$(free_port "$PORT")"
W="$(mktemp -d "$HOME/.cache/baton-webscheme.XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$W"' EXIT
mk() { mkdir -p "$W/reports/$1"; echo "<!doctype html><html lang=en><meta charset=utf-8><title>$1</title><style>$2</style><h1>$1</h1><p style='font-size:22px'>Some text to read, in the page's own colours or the browser's.</p></html>" > "$W/reports/$1/index.html"; }
mk light-dark ':root{color-scheme:light dark}'
mk no-scheme ''
mk own-light 'body{background:#fff8e0;color:#222}'
mk own-dark 'body{background:#102030;color:#eee}'
[[ -n "${REPORT:-}" ]] && cp -r "$HOME/reports/$REPORT" "$W/reports/real"
export TOKENBATON_REPORTS="$W/reports"
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL  could not start"; exit 1; }
BASE="${URL%%/?t=*}" TOK="$(cat "$TOKENBATON_TEST_HOME/board-web.token")"
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
KEY="$(TOKENBATON_HOME="$TOKENBATON_TEST_HOME" python3 -c '
import importlib.machinery as m, importlib.util as u
L = m.SourceFileLoader("bw", "bin/tokenbaton-board-web"); b = u.module_from_spec(u.spec_from_loader("bw", L)); L.exec_module(b); print(b.rkey())')"
cd "$HERE"; rc=0
[[ "${LOCAL:-0}" == 1 ]] || tests/on-runner --sync-only
run() { local c=(nice -n19 ionice -c3 env W="$1" SHOT="${SHOT:+1}" BATON_TEST_TOKEN="$TOK" node tests/webscheme/page.mjs "$BASE" "/r/$KEY/" ${REPORT:+real})
  if [[ "${LOCAL:-0}" == 1 ]]; then "${c[@]}"; else timeout 200 tests/on-runner --no-sync "${c[@]}"; fi > "$W/$1.log" 2>&1; }
declare -A P; for w in 390 1440; do run $w & P[$w]=$!; done
for w in 390 1440; do wait ${P[$w]} || rc=1; echo "── $w px"; grep -v '^SHOTB64' "$W/$w.log"
  if [[ -n "${SHOT:-}" ]]; then mkdir -p "$SHOT"; python3 -c '
import base64, re, sys
d = {}
for l in open(sys.argv[1], errors="replace"):
    m = re.match(r"SHOTB64:([\w-]+):([A-Za-z0-9+/=]+)", l.strip())
    if m: d[m[1]] = d.get(m[1], "") + m[2]
for k, v in d.items(): open(f"{sys.argv[2]}/{k}.png", "wb").write(base64.b64decode(v))
print(f"   wrote {len(d)} screenshots to {sys.argv[2]}")' "$W/$w.log" "$SHOT"; fi; done
[[ $rc == 0 ]] && echo "web tile colour schemes: all passed" || echo "web tile colour schemes: failed"
exit $rc
