#!/usr/bin/env bash
# A report that embeds its own pages in sandboxed iframes (sandbox="", an email gallery), in a real baton web tile, on a
# desktop and at 390 px: every nested page is drawn, and a page from another origin still can't frame a report.
# A test instance of its own (unit tokenbaton-board-test-webtile, port 7547); scratch reports under ~/.cache, removed at
# the end. The browser runs on the test runner (LOCAL=1: here at nice 19); desktop, phone and the outside page run side by side.
#   REPORT=<folder under ~/reports> tests/webtile/e2e.sh    also check a real report (copied into the scratch folder)
#   PROBE=1: print what the browser says about each frame (console errors)      SHOT=<dir>: screenshots
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
I=webtile
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="webtile $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0
PORT="${WEBTILE_PORT:-7547}" H="$TOKENBATON_TEST_HOME"
PORT="$(free_port "$PORT")"
W="$(mktemp -d "$HOME/.cache/baton-webtile.XXXXXX")" OUTPID=
trap 'kill $OUTPID 2>/dev/null; nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$W"' EXIT
python3 tests/webtile/fixture.py "$W/reports/gallery"
[[ -n "${REPORT:-}" ]] && cp -r "$HOME/reports/$REPORT" "$W/reports/real"
export TOKENBATON_REPORTS="$W/reports"
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL  could not start"; exit 1; }
BASE="${URL%%/?t=*}" HOST0="$(sed -E 's#^https?://([^:/]+).*#\1#' <<< "$URL")"
for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
KEY="$(TOKENBATON_HOME="$H" python3 -c '
import importlib.machinery as m, importlib.util as u
L = m.SourceFileLoader("bw", "bin/tokenbaton-board-web"); b = u.module_from_spec(u.spec_from_loader("bw", L)); L.exec_module(b); print(b.rkey())')"
R="$BASE/r/$KEY" rc=0
ok() { if eval "$1"; then echo "PASS  $2"; else echo "FAIL  $2"; rc=1; fi; }
H1="$(curl -s -D - -o "$W/page" "$R/gallery/")"; H2="$(curl -s -D - -o /dev/null "$R/gallery/messages/a.html")"
[[ -n "${PROBE:-}" ]] && { echo "--- page"; echo "$H1"; echo "--- messages/a.html"; echo "$H2"; }
for h in H1 H2; do ok '[[ "${!h}" == *"sandbox allow-scripts"* && "${!h}" != *allow-same-origin* && "${!h}" == *"frame-ancestors '"'self'"'"* ]]' "$h: a report page is sandboxed, framable by baton only"; done
NK="$(grep -oE 'var K="[0-9a-f]{20}"' "$W/page" | grep -oE '[0-9a-f]{20}')"
if [[ -n "$NK" ]]; then
  H3="$(curl -s -D - -o "$W/nested" "$R-$NK/gallery/messages/a.html")"
  ok '[[ "$H3" == *" 200"* && "$H3" == *"sandbox allow-scripts"* && "$H3" != *allow-same-origin* ]]' "a nested page is still sandboxed"
  ok '[[ "$(curl -s -o /dev/null -w "%{http_code}" "$R-00000000000000000000/gallery/")" == 404 ]]' "a wrong nested key gets nothing"
  ok '[[ "$(curl -s -o /dev/null -w "%{http_code}" --path-as-is "$R-$NK/../../board-web.token")" == 404 ]]' "no way out of the reports folder with it"
else ok false "the page knows the key for its nested pages"; fi
# another origin (the same machine, another port) that knows a report's whole address and frames it
OP="$(( 7600 + RANDOM % 300 ))"; mkdir -p "$W/outside"
echo "<!doctype html><title>outside</title><iframe id=a src='$R/gallery/'></iframe><iframe id=b src='$R/gallery/messages/a.html'></iframe>" > "$W/outside/index.html"
nice -n19 python3 -I -m http.server "$OP" --bind "$HOST0" --directory "$W/outside" >/dev/null 2>&1 & OUTPID=$!
run() { local c=(env MODE="$1" PROBE="${PROBE:-}" REAL="${REPORT:+1}" SHOT="${SHOT:+1}" node tests/webtile/page.mjs "$URL" "$R" "http://$HOST0:$OP/")
  if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 "${c[@]}"; else timeout 120 tests/on-runner --no-sync "${c[@]}"; fi > "$W/$1.log" 2>&1; }
[[ "${LOCAL:-0}" == 1 ]] || tests/on-runner --sync-only
declare -A P; for m in desktop phone outside; do run $m & P[$m]=$!; done
for m in desktop phone outside; do wait ${P[$m]} || rc=1; echo "── $m"; grep -v '^SHOTB64' "$W/$m.log"
  if [[ -n "${SHOT:-}" ]]; then mkdir -p "$SHOT"; while IFS=: read -r _ n b; do base64 -d <<< "$b" > "$SHOT/$n.png"; echo "   wrote $SHOT/$n.png"; done < <(grep '^SHOTB64' "$W/$m.log"); fi; done
[[ $rc == 0 ]] && echo "web tile frames: all passed" || echo "web tile frames: failed"
exit $rc
