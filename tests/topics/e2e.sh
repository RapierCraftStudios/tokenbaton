#!/usr/bin/env bash
# Topics on the page, at 1440 px (the panel at its usual 420) and 390 px (touch), side by side: page.mjs, each on a test
# instance of its own (units tokenbaton-board-test-topics-desktop and -phone, ports 7973 and 7983), with trackers written by
# seed.py and a copilot that streams what the test tells it to (fake-cop.py).
# The browsers run on the test runner at nice 19 / idle I/O; LOCAL=1 runs them here. ONLY=desktop or phone runs one.
#   tests/topics/e2e.sh [shotdir]
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
export TOKENBATON_TEST_HOURS=1 TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_COP_FAKE="$PWD/tests/topics/fake-cop.py" TOKENBATON_TRACK_GH=0 TOKENBATON_ASKS_LOOP=0
# only this run's own browser gets in: a page left open on the test runner since an earlier run would sign itself in and save its old tabs here
export TOKENBATON_BOARD_UNTRUSTED="$(tests/on-runner --peer)"
SHOTS="${1:-}" O="$(mktemp -d "$HOME/.cache/topics-XXXXXX")"
trap 'rm -rf "$O"' EXIT
[[ "${LOCAL:-0}" == 1 ]] || tests/on-runner --sync-only || exit 1

one() {        # desktop|phone, its port
  local k="$1" p url base tok
  export TOKENBATON_TEST_OWNER="topics $k $$ in $(basename "$PWD")" TOKENBATON_TEST_UNIT="tokenbaton-board-test-topics-$k"
  export TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-topics-$k" TOKENBATON_TEST_TMUX="baton-test-topics-$k"
  p="$(free_port "$2")"
  trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1' EXIT
  url="$(nice -n19 bin/tokenbaton-board-test start --port "$p" | tail -1)" || { echo "FAIL could not start"; exit 1; }
  base="${url%%/?t=*}" tok="$(cat "$TOKENBATON_TEST_HOME/board-web.token")"
  for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$tok" "$base/api/sessions" && break; sleep 0.5; done
  python3 tests/topics/seed.py "$TOKENBATON_TEST_HOME" || { echo "FAIL seeding"; exit 1; }
  local r=(env BATON_TEST_TOKEN="$tok" nice -n19 ionice -c3 node tests/topics/page.mjs "$base" "$k")
  [[ "${LOCAL:-0}" == 1 ]] || r=(timeout 240 tests/on-runner --no-sync "${r[@]}")
  "${r[@]}"
}
pids=() ks=()
for k in ${ONLY:-desktop phone}; do
  [[ "$k" == desktop ]] && p=7973 || p=7983
  (one "$k" "$p") > "$O/$k.log" 2>&1 &
  pids+=($!) ks+=("$k")
done
rc=0
for i in "${!pids[@]}"; do wait "${pids[$i]}" || rc=1; echo "── ${ks[$i]}"; grep -av '^SHOTB64:' "$O/${ks[$i]}.log"; done
if [[ -n "$SHOTS" ]]; then
  mkdir -p "$SHOTS"
  node -e 'import("./tests/tray/lib.mjs").then(m => process.stdout.write(m.DECODE))' > "$O/decode.py"
  for k in "${ks[@]}"; do python3 "$O/decode.py" "$O/$k.log" "$SHOTS" topics; done
fi
[[ $rc == 0 ]] && echo "topics: all passed" || echo "topics: failed"
exit $rc
