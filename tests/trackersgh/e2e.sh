#!/usr/bin/env bash
# trackers kept current from GitHub, end to end, on a test instance of its own (unit tokenbaton-board-test-trackersgh,
# port 7497, tmux -L baton-test-trackersgh, state in ~/.cache/tokenbaton-board-test-trackersgh), with a fake `gh` first on
# PATH (tests/trackersgh/gh, scripted by state.json, every call logged). Python server only, no browser: runs here at
# nice 19 / idle I/O.   tests/trackersgh/e2e.sh
#  1. scenario: two trackers on one PR + one on a run; open -> checks red (blocked) -> run failed (blocked) -> checks
#     green (status back) -> merged; one call serves both trackers, backoff, ETag steady, nothing polled after the end
#  2. speed: /api/sessions p95 with the poller off vs on with active trackers; on <= off * 1.15 + 2 ms
set -euo pipefail
cd "$(dirname "$0")/../.."
I="${TRACKERSGH_INSTANCE:-trackersgh}"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="trackersgh e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_ASKS_LOOP=0      # the ledger binds new trackers ~30 s in: a write of its own
PORT="${TRACKERSGH_PORT:-7497}" H="$TOKENBATON_TEST_HOME"
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
G="$(mktemp -d)"; mkdir -p "$G/bin"
cp tests/trackersgh/gh "$G/bin/gh"; G="$G/bin"
# what /api/sessions shows of this machine, held still: accounts with fixed usage meters (the real ones move all day),
# one project folder (the list is ordered by when each last changed), no reports
A="$(dirname "$G")"; mkdir -p "$A/acc" "$A/projects/app" "$A/reports"
for n in 1 2; do echo "$((n * 20)) $(( $(date +%s) + 86400 )) 40 $(( $(date +%s) + 5 * 86400 )) $(date +%s)" > "$A/acc/live.$n"; done
export TOKENBATON_TEST_PROJECTS="$A/projects" TOKENBATON_REPORTS="$A/reports"
export PATH="$G:$PATH"                       # the instance inherits it: the fake gh first
export TOKENBATON_TRACK_GH_MIN=1 TOKENBATON_TRACK_GH_MAX=3 TOKENBATON_TRACK_GH_TICK=0.5
N="nice -n19 ionice -c3"
stop() { bin/tokenbaton-board-test stop >/dev/null 2>&1 || true; }
trap 'stop; rm -rf "$(dirname "$G")"' EXIT
start() {   # start [TRACK_GH value]: a fresh instance, a fresh fake gh log
  stop; rm -f "$G/calls.log"
  for i in $(seq 1 60); do ss -ltn "sport = :$PORT" | grep -q LISTEN || break; sleep 0.5; done   # the old one let go of the port
  export TOKENBATON_TRACK_GH="$1"
  for try in 1 2 3; do
    URL="$(TOKENBATON_HOME="$A/acc" bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
    for i in $(seq 1 40); do curl -sf -o /dev/null -H "Cookie: bt=$(cat "$H/board-web.token")" "$BASE/api/sessions" && return 0; sleep 0.5; done
    echo "instance did not come up (try $try); retrying" >&2; stop; sleep 5     # a busy machine: the old one may still hold the port
  done
  return 1
}
fails=0
echo "== scenario"
start 1
$N python3 tests/trackersgh/e2e.py scenario "$BASE" "$H" "$G" || fails=1
[[ "${SKIP_PERF:-0}" == 1 ]] && { echo; [[ $fails == 0 ]] && echo "trackersgh e2e (scenario only): passed" || { echo "trackersgh e2e: failed"; exit 1; }; exit 0; }
echo "== speed: poller off, then on (5 rounds of 300 sequential /api/sessions each, same machine; the quietest round counts, a shared box is noisy)"
start 0
OUT="$($N python3 tests/trackersgh/e2e.py perf "$BASE" "$H" "$G" 5)"; echo "$OUT"; OFF="$(sed -n 's/^P95 //p' <<<"$OUT")"
start 1
OUT="$(EXPECT_POLLING=1 $N python3 tests/trackersgh/e2e.py perf "$BASE" "$H" "$G" 5)"; echo "$OUT"; ON="$(sed -n 's/^P95 //p' <<<"$OUT")"
echo "p95 (quietest round): off ${OFF} ms, on ${ON} ms"
if python3 -c "import sys; off, on = map(float, sys.argv[1:]); print('limit %.3f ms' % (off*1.15+2)); sys.exit(0 if on <= off*1.15+2 else 1)" "$OFF" "$ON"; then echo "PASS /api/sessions p95 with the poller on is within 15% + 2 ms of off"
else echo "FAIL /api/sessions p95 with the poller on is over budget"; fails=1; fi
echo; [[ $fails == 0 ]] && echo "trackersgh e2e: all passed" || { echo "trackersgh e2e: failed"; exit 1; }
