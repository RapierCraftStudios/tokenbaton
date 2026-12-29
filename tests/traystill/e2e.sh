#!/usr/bin/env bash
# The Decisions tray stays still while cards, questions and approvals come and go (page.mjs), at 1440 and 390 px, each on a test
# instance of its own (units tokenbaton-board-test-still-*, from port 7560), seeded by tests/tray/seed.py, with a stand-in
# copilot (tests/tray/fake-cop.py) and one production approval from the made-up GitHub (tests/prodact/hub.py). The browsers run
# on the test runner at nice 19 / idle I/O, two at a time; LOCAL=1 runs them here.
# RAW=<dir> keeps the raw traces there. ONLY="phone" picks one. MEASURE=1: numbers only.   tests/traystill/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
export TOKENBATON_TEST_HOURS=1 TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_COP_FAKE="$PWD/tests/tray/fake-cop.py" TOKENBATON_TRACK_GH=0 TOKENBATON_ASKS_LOOP=0 TOKENBATON_BOARD_UNTRUSTED="$(tests/on-runner --peer)" TOKENBATON_PRODACT=1
O="$(mktemp -d "$HOME/.cache/traystill-XXXXXX")"
trap 'rm -rf "$O"' EXIT
[[ "${LOCAL:-0}" == 1 ]] || tests/on-runner --sync-only || exit 1
one() {        # desktop|phone, its port
  local k="$1" p url base tok cfg i n
  export TOKENBATON_TEST_UNIT="tokenbaton-board-test-still-$k" TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-still-$k"
  export TOKENBATON_TEST_TMUX="baton-test-still-$k" TOKENBATON_TEST_OWNER="traystill $k $$ in $(basename "$PWD")" TOKENBATON_GHT_FIXTURES="$O/hub-$k"
  mkdir -p "$O/hub-$k" "$O/out-$k"
  trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1' EXIT
  python3 tests/prodact/hub.py "$O/hub-$k" comment || { echo "FAIL no replies"; exit 1; }
  p="$(free_port "$2")"
  url="$(nice -n19 bin/tokenbaton-board-test start --port "$p" | tail -1)" || { echo "FAIL could not start"; exit 1; }
  base="${url%%/?t=*}"
  for i in $(seq 1 60); do [[ -s "$TOKENBATON_TEST_HOME/board-web.token" ]] && curl -sf -o /dev/null -H "Cookie: bt=$(cat "$TOKENBATON_TEST_HOME/board-web.token")" "$base/api/sessions" && break; sleep 0.5; done
  tok="$(cat "$TOKENBATON_TEST_HOME/board-web.token")"
  cfg="$(nice -n19 python3 tests/tray/seed.py "$TOKENBATON_TEST_HOME" "$TOKENBATON_TEST_TMUX" "$base" "$tok" "$O/out-$k")" || { echo "FAIL seeding"; exit 1; }
  cfg="$(python3 -c 'import json,sys; print(json.dumps({**json.loads(sys.argv[1]), "prod": 1}))' "$cfg")"
  for i in $(seq 1 60); do n="$(curl -s -H "Cookie: bt=$tok" "$base/api/sessions" | python3 -c 'import json,sys; j=json.load(sys.stdin); print(j["decisions"]["n"], (j.get("prod") or {}).get("n"))' 2>/dev/null)"; [[ "$n" == "8 1" ]] && break; sleep 1; done
  echo "   seeded: $n on $base"
  local r=(env CFG="$cfg" BATON_TEST_TOKEN="$tok" MEASURE="${MEASURE:-0}" nice -n19 ionice -c3 node tests/traystill/page.mjs "$base" "$k")
  [[ "${LOCAL:-0}" == 1 ]] || r=(timeout 400 tests/on-runner --no-sync "${r[@]}")
  "${r[@]}"
}
rc=0 port=7560 runs=(${ONLY:-desktop phone})
for k in "${runs[@]}"; do ( (one "$k" "$port") > "$O/$k.log" 2>&1; echo $? > "$O/$k.rc") & port=$((port + 20)); done
wait
for k in "${runs[@]}"; do [[ "$(cat "$O/$k.rc")" == 0 ]] || rc=1
  echo "── $k"; grep -av '^TRACE:' "$O/$k.log"
  [[ -z "${RAW:-}" ]] || { mkdir -p "$RAW"; cp "$O/$k.log" "$RAW/$k.log"; }
done
[[ $rc == 0 ]] && echo "traystill: all passed" || echo "traystill: failed"
exit $rc
