#!/usr/bin/env bash
# The flow on the page (page.mjs): 390 px with touch and 1440 px, each in Chromium and in WebKit, and an iPad's 1024 and 1180 px in WebKit, every run on a test instance of
# its own (units tokenbaton-board-test-flow-*), seeded by seed.py. The browsers run on Legion at nice 19 / idle I/O, three at
# a time (the owner's limit). ONLY="phone-webkit desktop-chromium" picks runs; LOCAL=1 runs the browsers here.
#   tests/flow/e2e.sh [shotdir]
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
export TOKENBATON_TEST_HOURS=1 TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_COP_FAKE="$PWD/tests/topics/fake-cop.py" TOKENBATON_TRACK_GH=0 TOKENBATON_ASKS_LOOP=0 TOKENBATON_BOARD_UNTRUSTED=legion
SHOTS="${1:-}" O="$(mktemp -d "$HOME/.cache/flow-XXXXXX")" R="/tmp/baton-flow-$$"
far() { ssh -o LogLevel=ERROR legion "wsl.exe -d forge-runner -u dev -- $*" 2>/dev/null; }
trap '[[ "${LOCAL:-0}" == 1 ]] || far rm -rf "$R"; rm -rf "$O"' EXIT
[[ "${LOCAL:-0}" == 1 ]] || legion-run --sync-only || exit 1

one() {        # phone|desktop, chromium|webkit, its port
  local k="$1" e="$2" p url base tok
  export TOKENBATON_TEST_OWNER="flow $k $e $$ in $(basename "$PWD")" TOKENBATON_TEST_UNIT="tokenbaton-board-test-flow-$k-$e"
  export TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-flow-$k-$e" TOKENBATON_TEST_TMUX="baton-test-flow-$k-$e"
  p="$(free_port "$3")"
  trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1' EXIT
  url="$(nice -n19 bin/tokenbaton-board-test start --port "$p" | tail -1)" || { echo "FAIL could not start"; exit 1; }
  base="${url%%/?t=*}" tok="$(cat "$TOKENBATON_TEST_HOME/board-web.token")"
  for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$tok" "$base/api/sessions" && break; sleep 0.5; done
  python3 tests/flow/seed.py "$TOKENBATON_TEST_HOME" || { echo "FAIL seeding"; exit 1; }
  local r=(env BATON_TEST_TOKEN="$tok" nice -n19 ionice -c3 node tests/flow/page.mjs "$base" "$k" "$e" "$R")
  [[ "${LOCAL:-0}" == 1 ]] || r=(timeout 280 legion-run --no-sync "${r[@]}")
  "${r[@]}"
}
rc=0 port=8021
runs=(${ONLY:-phone-chromium phone-webkit desktop-chromium desktop-webkit ipad-webkit})
for r in "${runs[@]}"; do
  while [[ $(jobs -rp | wc -l) -ge 3 ]]; do wait -n; done
  ( (one "${r%-*}" "${r#*-}" "$port") > "$O/$r.log" 2>&1; echo $? > "$O/$r.rc") & port=$((port + 10))
done
wait
for r in "${runs[@]}"; do [[ "$(cat "$O/$r.rc")" == 0 ]] || rc=1
  echo "── $r: $(grep -c ^PASS "$O/$r.log") passed, $(grep -c ^FAIL "$O/$r.log") failed"; if [[ -n "${V:-}" ]]; then cat "$O/$r.log"; else grep -v ^PASS "$O/$r.log"; fi
done
if [[ -n "$SHOTS" ]]; then mkdir -p "$SHOTS"; if [[ "${LOCAL:-0}" == 1 ]]; then cp "$R"/*.png "$SHOTS"; else far tar -C "$R" -cz . | tar -xz -C "$SHOTS"; fi; fi
[[ $rc == 0 ]] && echo "flow: all passed" || echo "flow: failed"
exit $rc
