#!/usr/bin/env bash
# The parts of the page that come only when they are used (bin/page/work.js, menus.js, owner.js): static checks, then the
# browser at 1440 and 390 px (page.mjs) on this page and, at the same time, on that of the commit before (BASE, b44ac9b): the
# answers must be the same (tests/shelf/same.mjs). Two test instances of their own (units tokenbaton-board-test-lazy and
# -lazyold, ports 7913 and 7914) with 6 stand-in sessions. The browser runs on the test runner at nice 19 / idle I/O; LOCAL=1: here.
#   tests/lazy/e2e.sh [shotdir]          BASE=none: without the comparison
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
export TOKENBATON_TEST_OWNER="lazy e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1 TOKENBATON_BOARD_AUTOLABEL=0
# only this run's own browser gets in: a page left open on the test runner since an earlier run would sign itself in (tailnet trust) and save its old tabs here
export TOKENBATON_BOARD_UNTRUSTED="$(tests/on-runner --peer)"
BASE="${BASE:-b44ac9b}" P="${LAZY_PORT:-7913}"
O="$(mktemp -d "$HOME/.cache/lazy-XXXXXX")"
trap 'rm -rf "$O"' EXIT
nice -n19 node --test --test-reporter=dot tests/lazy/static.test.mjs || { echo "FAIL static checks"; exit 1; }
[[ "${LOCAL:-0}" == 1 ]] || tests/on-runner --sync-only || exit 1
run() (        # run <name> <bin> <port> <before|after>: an instance of <bin>, seeded, and the browser on it; the log in $O/<name>
  export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$1 TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$1" TOKENBATON_TEST_TMUX=baton-test-$1
  port="$3" h="$TOKENBATON_TEST_HOME"
  [[ "$port" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
  port="$(free_port "$port")"
  trap 'nice -n19 "$2/tokenbaton-board-test" stop >/dev/null 2>&1' EXIT
  url="$(nice -n19 "$2/tokenbaton-board-test" start --port "$port" | tail -1)" || { echo "FAIL could not start"; exit 1; }
  base="${url%%/?t=*}" tok="$(cat "$h/board-web.token")"
  for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$tok" "$base/api/sessions" && break; sleep 0.5; done
  nice -n19 python3 tests/perf/seed.py "$h" "$TOKENBATON_TEST_TMUX" "$base" "$tok" 6 >/dev/null || { echo "FAIL seeding"; exit 1; }
  r=(env BATON_TEST_TOKEN="$tok" nice -n19 ionice -c3 node tests/lazy/page.mjs "$base" "$4")
  [[ "${LOCAL:-0}" == 1 ]] || r=(timeout 240 tests/on-runner --no-sync "${r[@]}")
  "${r[@]}"
) > "$O/$1" 2>&1
rc=0 old=""
if [[ "$BASE" != none ]]; then
  mkdir "$O/old"; git archive "$BASE" | tar -x -C "$O/old" || exit 1
  run lazyold "$O/old/bin" $((P+1)) before & old=$!
fi
run lazy "$PWD/bin" "$P" after || rc=1
[[ -z "$old" ]] || wait "$old" || { rc=1; echo "FAIL the older commit's page"; grep -av '^SHOTB64:\|^OFF:' "$O/lazyold"; }
grep -av '^SHOTB64:\|^OFF:' "$O/lazy"
[[ -z "$old" ]] || node tests/shelf/same.mjs "$O/lazyold" "$O/lazy" || rc=1
if [[ -n "${1:-}" ]]; then
  mkdir -p "$1"
  node -e 'import("./tests/tray/lib.mjs").then(m => process.stdout.write(m.DECODE))' > "$O/decode.py"
  for f in ${old:+"$O/lazyold"} "$O/lazy"; do python3 "$O/decode.py" "$f" "$1" lazy; done
fi
[[ $rc == 0 ]] && echo "lazy: all passed" || echo "lazy: failed"
exit $rc
