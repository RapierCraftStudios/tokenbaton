#!/usr/bin/env bash
# baton's speed budgets end to end, on a test instance of its own (unit tokenbaton-board-test-perf, port 7482,
# tmux -L baton-test-perf, state in ~/.cache/tokenbaton-board-test-perf), seeded with 40 stand-in sessions and the
# stand-in copilot (tests/stream/fake-claude.py). Fails if any budget in tests/perf/e2e.mjs is over.
# The browser runs on the test runner at nice 19 / idle I/O (tests/on-runner; LOCAL=1 runs it here, niced).
#   tests/perf/e2e.sh [--json <file on the browser's machine>] [--no-budget]      THROTTLE=4 RUNS=7 pass through
# Before the browser: the page and baton's scripts go out compressed (brotli/gzip) and revalidate with a 304; JSON is gzipped.
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-perf TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-perf"
export TOKENBATON_TEST_TMUX=baton-test-perf TOKENBATON_TEST_OWNER="perf e2e" TOKENBATON_TEST_HOURS=1
export TOKENBATON_TEST_LOCK="$HOME/.cache/tokenbaton-board-test-perf.lock" TOKENBATON_TEST_FRONT=7483 TOKENBATON_TEST_HTTPS_PORT=7484
export TOKENBATON_COP_FAKE="$PWD/tests/stream/fake-claude.py" FAKE_DELAY=0.02
export TOKENBATON_BOARD_AUTOLABEL=0      # no Haiku calls for 40 stand-ins (and no "labeling…" churn while measuring)
PORT="${PERF_PORT:-7482}" H="$TOKENBATON_TEST_HOME" S=baton-test-perf
PORT="$(free_port "$PORT")"
URL="$(bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
trap 'bin/tokenbaton-board-test stop >/dev/null 2>&1' EXIT
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$(cat "$H/board-web.token")" "$BASE/api/ws" && break; sleep 0.5; done
python3 tests/perf/seed.py "$H" "$S" "$BASE" "$(cat "$H/board-web.token")" 40 >/dev/null
TOKENBATON_HOME="$H" python3 tests/sketch/seed.py >/dev/null      # two sketches, for the Sketch panel's budget
# on the wire: the page and baton's own scripts compressed and revalidated (304 when unchanged), JSON compressed
fails=0 C=(-H "Cookie: bt=$(cat "$H/board-web.token")")
ok() { if eval "$1"; then echo "ok   $2"; else echo "FAIL $2"; fails=$((fails+1)); fi; }
hdr() { curl -s -o /dev/null -D - "${C[@]}" "$@" | tr -d '\r'; }
size() { curl -s -o /dev/null -w '%{size_download}' "${C[@]}" "$@"; }
# brotli is made in the background: the first answers are gzip
for i in $(seq 1 240); do hdr -H "Accept-Encoding: br, gzip" "$BASE/" | grep -qi "^content-encoding: br" && break; sleep 1; done
raw="$(size "$BASE/")"; gz="$(size -H 'Accept-Encoding: gzip' "$BASE/")"; br="$(size -H 'Accept-Encoding: br, gzip' "$BASE/")"
ok '(( gz * 3 < raw && br < gz ))' "the page: $((raw / 1024)) kB raw, $((gz / 1024)) kB gzip, $((br / 1024)) kB brotli"
etag="$(hdr "$BASE/" | sed -n 's/^[Ee][Tt]ag: //p')"
ok '[[ -n "$etag" && "$(curl -s -o /dev/null -w "%{http_code}" "${C[@]}" -H "If-None-Match: $etag" "$BASE/")" == 304 ]]' "the page revalidates: unchanged costs a 304"
ok '[[ "$(hdr "$BASE/" | grep -i "^cache-control")" == *no-cache* ]]' "the page is never served stale (no-cache, not no-store)"
ok '[[ "$(hdr -H "Accept-Encoding: gzip" "$BASE/voice/voice.js" | grep -ci "^content-encoding: gzip")" == 1 ]]' "voice.js is compressed"
ok '[[ "$(hdr -H "Accept-Encoding: gzip" "$BASE/api/sessions" | grep -ci "^content-encoding: gzip")" == 1 ]]' "/api/sessions is compressed (gzip)"
ok '[[ "$(curl -s --compressed "${C[@]}" "$BASE/api/sessions" | python3 -c "import json,sys; print(len(json.load(sys.stdin)[\"sessions\"]))")" -ge 40 ]]' "…and decodes to the same answer"
ok '[[ "$(hdr "$BASE/api/sessions" | grep -ci "^content-encoding")" == 0 ]]' "…and plain to a client that doesn't ask for it"
E=(env THROTTLE="${THROTTLE:-1}" RUNS="${RUNS:-5}")
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 "${E[@]}" node tests/perf/e2e.mjs "$URL" "$@" || fails=$((fails+1))
else timeout 900 tests/on-runner "${E[@]}" nice -n19 ionice -c3 node tests/perf/e2e.mjs "$URL" "$@" || fails=$((fails+1)); fi
[[ $fails == 0 ]] && echo "perf e2e: all passed" || { echo "perf e2e: $fails failed"; exit 1; }
