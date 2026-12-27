#!/usr/bin/env bash
# The production approval card on the page (page.mjs): 390 px with touch and 1440 px, each in Chromium and in WebKit, every run on
# a test instance of its own (units tokenbaton-board-test-prodact-*) whose GitHub is made up (hub.py) and moved on by ctl.py. The
# browsers run on Legion at nice 19 / idle I/O, three at a time (the owner's limit), and never reach github.com.
# ONLY="phone-webkit desktop-chromium" picks runs; LOCAL=1 runs the browsers here; V=1 shows every check.
#   tests/prodact/e2e.sh [shotdir]
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
export TOKENBATON_TEST_HOURS=1 TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_COP_FAKE="$PWD/tests/topics/fake-cop.py" TOKENBATON_TRACK_GH=0 TOKENBATON_ASKS_LOOP=0 TOKENBATON_BOARD_UNTRUSTED=legion TOKENBATON_PRODACT=1
SHOTS="${1:-}" O="$(mktemp -d "$HOME/.cache/prodact-XXXXXX")" R="/tmp/baton-prodact-$$"
far() { ssh -o LogLevel=ERROR legion "wsl.exe -d forge-runner -u dev -- $*" 2>/dev/null; }
trap '[[ "${LOCAL:-0}" == 1 ]] || far rm -rf "$R"; rm -rf "$O"' EXIT
[[ "${LOCAL:-0}" == 1 ]] || legion-run --sync-only || exit 1

one() {        # phone|desktop, chromium|webkit, its port
  local k="$1" e="$2" p cp url base tok host
  ctl=""       # not local: the trap runs when this function is over
  export TOKENBATON_TEST_OWNER="prodact $k $e $$ in $(basename "$PWD")" TOKENBATON_TEST_UNIT="tokenbaton-board-test-prodact-$k-$e"
  export TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-prodact-$k-$e" TOKENBATON_TEST_TMUX="baton-test-prodact-$k-$e"
  export TOKENBATON_GHT_FIXTURES="$O/$k-$e" CTL_SECRET
  CTL_SECRET="$(head -c 18 /dev/urandom | base64 | tr -d '/+=')"
  mkdir -p "$TOKENBATON_GHT_FIXTURES"
  p="$(free_port "$3")" cp="$(free_port "$(($3 + 5))")"
  trap '[[ -z "$ctl" ]] || kill "$ctl" 2>/dev/null; nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1' EXIT
  python3 tests/prodact/hub.py "$TOKENBATON_GHT_FIXTURES" none || { echo "FAIL no replies"; exit 1; }
  url="$(nice -n19 bin/tokenbaton-board-test start --port "$p" | tail -1)" || { echo "FAIL could not start"; exit 1; }
  base="${url%%/?t=*}" tok="$(cat "$TOKENBATON_TEST_HOME/board-web.token")"
  host="$(sed -E 's#^https?://([^:/]+).*#\1#' <<< "$base")"
  nice -n19 python3 tests/prodact/ctl.py "$host" "$cp" "$TOKENBATON_GHT_FIXTURES" & ctl=$!
  for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$tok" "$base/api/sessions" && break; sleep 0.5; done
  local r=(env BATON_TEST_TOKEN="$tok" CTL="http://$host:$cp" CTL_SECRET="$CTL_SECRET" nice -n19 ionice -c3 node tests/prodact/page.mjs "$base" "$k" "$e" "$R")
  [[ "${LOCAL:-0}" == 1 ]] || r=(timeout 280 legion-run --no-sync "${r[@]}")
  "${r[@]}"
}
rc=0 port=8121
runs=(${ONLY:-phone-chromium phone-webkit desktop-chromium desktop-webkit})
for r in "${runs[@]}"; do
  while [[ $(jobs -rp | wc -l) -ge 3 ]]; do wait -n; done
  ( (one "${r%-*}" "${r#*-}" "$port") > "$O/$r.log" 2>&1; echo $? > "$O/$r.rc") & port=$((port + 10))
done
wait
for r in "${runs[@]}"; do [[ "$(cat "$O/$r.rc")" == 0 ]] || rc=1
  echo "── $r: $(grep -c ^PASS "$O/$r.log") passed, $(grep -c ^FAIL "$O/$r.log") failed"; if [[ -n "${V:-}" ]]; then cat "$O/$r.log"; else grep -v ^PASS "$O/$r.log"; fi
done
if [[ -n "$SHOTS" ]]; then mkdir -p "$SHOTS"; if [[ "${LOCAL:-0}" == 1 ]]; then cp "$R"/*.png "$SHOTS"; else far tar -C "$R" -cz . | tar -xz -C "$SHOTS"; fi; fi
[[ $rc == 0 ]] && echo "prodact: all passed" || echo "prodact: failed"
exit $rc
