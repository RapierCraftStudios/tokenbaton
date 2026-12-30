#!/usr/bin/env bash
# "Messages between sessions" in the More menu, at 1440 and 390 px (page.mjs), on a test instance of its own (unit
# tokenbaton-board-test-msgs, port 7963) with four threads written by seed.py.
# The browser runs on the test runner at nice 19 / idle I/O; LOCAL=1 runs it here.
#   tests/msgs/e2e.sh [shotdir]
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
export TOKENBATON_TEST_OWNER="msgs e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1 TOKENBATON_BOARD_AUTOLABEL=0
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-msgs TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-msgs" TOKENBATON_TEST_TMUX=baton-test-msgs
# only this run's own browser gets in: a page left open on the test runner since an earlier run would sign itself in and save its old tabs here
export TOKENBATON_BOARD_UNTRUSTED="$(tests/on-runner --peer)"
P="$(free_port "${MSGS_PORT:-7963}")" H="$TOKENBATON_TEST_HOME"
O="$(mktemp -d "$HOME/.cache/msgs-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
[[ "${LOCAL:-0}" == 1 ]] || tests/on-runner --sync-only || exit 1
url="$(nice -n19 bin/tokenbaton-board-test start --port "$P" | tail -1)" || { echo "FAIL could not start"; exit 1; }
base="${url%%/?t=*}" tok="$(cat "$H/board-web.token")"
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$tok" "$base/api/msgs" && break; sleep 0.5; done
rc=0
for k in desktop phone; do
  python3 tests/msgs/seed.py "$H" || { echo "FAIL seeding"; exit 1; }
  r=(env BATON_TEST_TOKEN="$tok" nice -n19 ionice -c3 node tests/msgs/page.mjs "$base" "$k")
  [[ "${LOCAL:-0}" == 1 ]] || r=(timeout 180 tests/on-runner --no-sync "${r[@]}")
  echo "── $k"
  "${r[@]}" > "$O/$k.log" 2>&1 || rc=1
  grep -av '^SHOTB64:' "$O/$k.log"
done
if [[ -n "${1:-}" ]]; then
  mkdir -p "$1"
  node -e 'import("./tests/tray/lib.mjs").then(m => process.stdout.write(m.DECODE))' > "$O/decode.py"
  for k in desktop phone; do python3 "$O/decode.py" "$O/$k.log" "$1" msgs; done
fi
[[ $rc == 0 ]] && echo "msgs: all passed" || echo "msgs: failed"
exit $rc
