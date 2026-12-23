#!/usr/bin/env bash
# The page baseline in a browser, at 390 px and 1440 px: a report page that is too wide fits a phone, nothing moves on a
# desktop, opted-out pages and designs in frames stay as they were made, a new page from the template (page.mjs).
# A test instance of its own (unit tokenbaton-board-test-pagebaseline, port 7617), bin/tokenbaton-reports and python's
# http.server on scratch pages under ~/.cache, removed at the end. The browsers run on Legion, at idle priority (LOCAL=1: here).
set -uo pipefail
cd "$(dirname "$0")/../.."
I=pagebaseline
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="pagebaseline $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0
free() { local p=$1; while ss -ltn | grep -q ":$p "; do p=$((p+1)); done; echo "$p"; }
W="$(mktemp -d "$HOME/.cache/baton-pagebaseline.XXXXXX")" PIDS=()
trap 'kill "${PIDS[@]}" 2>/dev/null; nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$W"' EXIT
export TOKENBATON_REPORTS="$W/reports"; mkdir -p "$W/reports/new"
python3 tests/pagebaseline/make_pages.py "$W/reports"
bin/page/install.sh files >/dev/null; cp "$W/reports/_page/template.html" "$W/reports/new/index.html"
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$(free 7617)" | tail -1)" || { echo "FAIL  could not start"; exit 1; }
BASE="${URL%%/?t=*}" HOST0="$(sed -E 's#^https?://([^:/]+).*#\1#' <<< "$URL")" TOK="$(cat "$TOKENBATON_TEST_HOME/board-web.token")"
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
P1="$(free "$(( 7700 + RANDOM % 100 ))")" P2="$(free "$(( 7800 + RANDOM % 100 ))")"
nice -n19 python3 -I bin/tokenbaton-reports "$P1" --bind "$HOST0" --directory "$W/reports" >/dev/null 2>&1 & PIDS+=($!)
nice -n19 python3 -I -m http.server "$P2" --bind "$HOST0" --directory "$W/reports" >/dev/null 2>&1 & PIDS+=($!)
KEY="$(TOKENBATON_HOME="$TOKENBATON_TEST_HOME" python3 -c '
import importlib.machinery as m, importlib.util as u
L = m.SourceFileLoader("bw", "bin/tokenbaton-board-web"); b = u.module_from_spec(u.spec_from_loader("bw", L)); L.exec_module(b); print(b.rkey())')"
rc=0 RUNS=()
[[ "${LOCAL:-0}" == 1 ]] || legion-run --sync-only
for w in 390 1440; do                                    # side by side: a browser each, and neither changes what the other reads
  c=(nice -n19 ionice -c3 env W=$w BATON_TEST_TOKEN="$TOK" node tests/pagebaseline/page.mjs "$BASE" "http://$HOST0:$P1" "http://$HOST0:$P2" "$KEY")
  if [[ "${LOCAL:-0}" == 1 ]]; then "${c[@]}"; else timeout 300 legion-run --no-sync "${c[@]}"; fi > "$W/$w.log" 2>&1 & RUNS+=($!)
done
for p in "${RUNS[@]}"; do wait "$p" || rc=1; done
for w in 390 1440; do echo "── $w px"; grep -v '^SHOTB64:' "$W/$w.log"; done
[[ $rc == 0 ]] && echo "page baseline: all passed" || echo "page baseline: failed"
exit $rc
