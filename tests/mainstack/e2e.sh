#!/usr/bin/env bash
# The opt-in "Main + list" layout (bin/page/mainlist.js): static checks, then the browser at 1440 and 390 px with the setting
# off and on (page.mjs), on a test instance of its own (unit tokenbaton-board-test-mainstack, port 7853, tmux -L
# baton-test-mainstack) with 16 stand-in sessions. The browser runs on Legion at nice 19 / idle I/O; LOCAL=1 runs it here.
#   tests/mainstack/e2e.sh [shotdir]     BASE=<commit>: also the same steps on that commit's page (and its screenshots), on a second
#   instance at the same time; with the setting off, this page must have the same functions, tiles, menus and commands
#   (same.py; MAY="fn ...": functions that may differ)
set -uo pipefail
cd "$(dirname "$0")/../.."
export TOKENBATON_TEST_OWNER="mainstack e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1 TOKENBATON_BOARD_AUTOLABEL=0
O="$(mktemp -d "$HOME/.cache/mainstack-XXXXXX")"
trap 'rm -rf "$O"' EXIT
nice -n19 node --test --test-reporter=dot tests/mainstack/static.test.mjs || { echo "FAIL static checks"; exit 1; }
[[ "${LOCAL:-0}" == 1 ]] || legion-run --sync-only || exit 1
run() (        # run <name> <bin> <port> [before]: an instance of <bin>, seeded, and the browser on it; the log in $O/<name>
  export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$1 TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$1" TOKENBATON_TEST_TMUX=baton-test-$1
  port="$3" h="$TOKENBATON_TEST_HOME"
  [[ "$port" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
  while ss -ltn 2>/dev/null | grep -q ":$port "; do port=$((port+10)); done
  trap 'nice -n19 "$2/tokenbaton-board-test" stop >/dev/null 2>&1' EXIT
  url="$(nice -n19 "$2/tokenbaton-board-test" start --port "$port" | tail -1)" || { echo "FAIL could not start"; exit 1; }
  base="${url%%/?t=*}" tok="$(cat "$h/board-web.token")"
  for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$tok" "$base/api/sessions" && break; sleep 0.5; done
  nice -n19 python3 tests/perf/seed.py "$h" "$TOKENBATON_TEST_TMUX" "$base" "$tok" 16 >/dev/null || { echo "FAIL seeding"; exit 1; }
  r=(env BATON_TEST_TOKEN="$tok" nice -n19 ionice -c3 node tests/mainstack/page.mjs "$base" ${4:-})
  [[ "${LOCAL:-0}" == 1 ]] || r=(timeout 300 legion-run --no-sync "${r[@]}")
  "${r[@]}"
) > "$O/$1" 2>&1
rc=0 P="${MAINSTACK_PORT:-7853}" old=""
if [[ -n "${BASE:-}" ]]; then
  mkdir "$O/old"; git archive "$BASE" | tar -x -C "$O/old" || exit 1
  run mainstackold "$O/old/bin" $((P+1)) before & old=$!
fi
run mainstack "$PWD/bin" "$P" || rc=1
[[ -z "$old" ]] || wait "$old" || { rc=1; echo "FAIL the older commit's page"; grep -av '^SHOTB64:\|^OFF:' "$O/mainstackold"; }
grep -av '^SHOTB64:\|^OFF:' "$O/mainstack"
[[ -z "$old" ]] || python3 tests/mainstack/same.py "$O/mainstackold" "$O/mainstack" ${MAY:-} || rc=1
if [[ -n "${1:-}" ]]; then
  mkdir -p "$1"
  node -e 'import("./tests/tray/lib.mjs").then(m => process.stdout.write(m.DECODE))' > "$O/decode.py"
  for f in ${old:+"$O/mainstackold"} "$O/mainstack"; do python3 "$O/decode.py" "$f" "$1" main-stack; done
fi
[[ $rc == 0 ]] && echo "mainstack: all passed" || echo "mainstack: failed"
exit $rc
