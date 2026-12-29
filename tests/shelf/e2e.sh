#!/usr/bin/env bash
# A tab's pages on a shelf (bin/page/shelf.js): unit checks, then the browser at 1440 and 390 px (page.mjs) on a test
# instance of its own (unit tokenbaton-board-test-shelf, port 7893, tmux -L baton-test-shelf) with 16 stand-in sessions, five
# report pages, a sketch and a recorded GitHub run. At the same time, on two more instances (shelfoff, shelfold), the same
# steps in tabs without a shelf on this page and on that of the commit before the shelf (BASE, 6e0e754): the answers must be
# the same (same.mjs).
# The browser runs on the test runner at nice 19 / idle I/O; LOCAL=1 runs it here.
#   tests/shelf/e2e.sh [shotdir]          BASE=none: without the comparison
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
export TOKENBATON_TEST_OWNER="shelf e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1 TOKENBATON_BOARD_AUTOLABEL=0
export TOKENBATON_TRACK_GH=0 TOKENBATON_GHT_EVERY=3 TOKENBATON_GHT_IDLE=20
# only this run's own browser gets in: a page left open on the test runner since an earlier run would sign itself in (tailnet trust) and save its old tabs here
export TOKENBATON_BOARD_UNTRUSTED="$(tests/on-runner --peer)"
BASE="${BASE:-6e0e754}" P="${SHELF_PORT:-7893}"
O="$(mktemp -d "$HOME/.cache/shelf-XXXXXX")"
trap 'rm -rf "$O"' EXIT
nice -n19 node --test --test-reporter=dot tests/shelf/unit.mjs || { echo "FAIL unit checks"; exit 1; }
nice -n19 python3 tests/ghtiles/make_fixtures.py "$O/fx" >/dev/null || exit 1
export TOKENBATON_GHT_FIXTURES="$O/fx/running"
[[ "${LOCAL:-0}" == 1 ]] || tests/on-runner --sync-only || exit 1
run() (        # run <name> <bin> <port> <before|off|on>: an instance of <bin>, seeded, and the browser on it; the log in $O/<name>
  export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$1 TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$1" TOKENBATON_TEST_TMUX=baton-test-$1
  port="$3" h="$TOKENBATON_TEST_HOME" w="$O/w-$1" ctl=""
  [[ "$port" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
  port="$(free_port "$port")"
  export TOKENBATON_REPORTS="$w/reports"
  mkdir -p "$w/proj/.git"
  for p in launch usage signup pricing audit; do
    mkdir -p "$w/reports/$p"
    echo "<!doctype html><meta name=viewport content='width=device-width'><title>$p</title><style>body{font:16px/1.5 system-ui,sans-serif;margin:32px;max-width:70ch;color:#222}</style><h1 id=hello>${p^} report</h1><p>Stand-in page of the test.</p><p style='margin-top:1800px'>The end.</p>" > "$w/reports/$p/index.html"
  done
  trap '[[ -n "$ctl" ]] && kill "$ctl" 2>/dev/null; nice -n19 "$2/tokenbaton-board-test" stop >/dev/null 2>&1' EXIT
  url="$(nice -n19 "$2/tokenbaton-board-test" start --port "$port" | tail -1)" || { echo "FAIL could not start"; exit 1; }
  base="${url%%/?t=*}" tok="$(cat "$h/board-web.token")"
  for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$tok" "$base/api/sessions" && break; sleep 0.5; done
  nice -n19 python3 tests/perf/seed.py "$h" "$TOKENBATON_TEST_TMUX" "$base" "$tok" 16 >/dev/null || { echo "FAIL seeding"; exit 1; }
  TOKENBATON_HOME="$h" nice -n19 python3 tests/panels/seed.py >/dev/null || { echo "FAIL seeding sketches"; exit 1; }
  cp="$((port + 1000))" secret="$(head -c 18 /dev/urandom | base64 | tr -d '/+=')" host="$(sed -E 's#^https?://([^:/]+).*#\1#' <<< "$base")"
  PT_HOME="$h" PT_SOCK="$TOKENBATON_TEST_TMUX" PT_W="$w" PT_CTL_SECRET="$secret" nice -n19 python3 tests/panels/ctl.py "$host" "$cp" & ctl=$!
  r=(env BATON_TEST_TOKEN="$tok" PT_W="$w" PT_CTL="http://$host:$cp" PT_CTL_SECRET="$secret" nice -n19 ionice -c3 node tests/shelf/page.mjs "$base" "$4")
  [[ "${LOCAL:-0}" == 1 ]] || r=(timeout 420 tests/on-runner --no-sync "${r[@]}")
  "${r[@]}"
) > "$O/$1" 2>&1
rc=0 old=""
if [[ "$BASE" != none ]]; then
  mkdir "$O/old"; git archive "$BASE" | tar -x -C "$O/old" || exit 1
  run shelfold "$O/old/bin" $((P+1)) before & old=$!
fi
run shelfoff "$PWD/bin" $((P+2)) off & off=$!
run shelf "$PWD/bin" "$P" on || rc=1
wait "$off" || rc=1
[[ -z "$old" ]] || wait "$old" || { rc=1; echo "FAIL the older commit's page"; grep -av '^SHOTB64:\|^OFF:' "$O/shelfold"; }
for n in shelfoff shelf; do grep -av '^SHOTB64:\|^OFF:' "$O/$n"; done
[[ -z "$old" ]] || node tests/shelf/same.mjs "$O/shelfold" "$O/shelfoff" || rc=1
if [[ -n "${1:-}" ]]; then
  mkdir -p "$1"
  node -e 'import("./tests/tray/lib.mjs").then(m => process.stdout.write(m.DECODE))' > "$O/decode.py"
  for f in ${old:+"$O/shelfold"} "$O/shelf"; do python3 "$O/decode.py" "$f" "$1" pages-shelf; done
fi
[[ $rc == 0 ]] && echo "shelf: all passed" || echo "shelf: failed"
exit $rc
