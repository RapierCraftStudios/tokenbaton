#!/usr/bin/env bash
# A session dropped on a group's tab joins that group, with Undo (regroup in bin/page/menus.js): unit checks, then the browser at
# 1440 and 390 px (page.mjs) on a test instance of its own (unit tokenbaton-board-test-regroup, port 7943) with 16 stand-in
# sessions and 7 made by the test. At the same time, on a second instance (regroupold), the drops that must not change on the page
# of the commit before (BASE, 0968735), which also gives the "before" pictures.
# The browser runs on the test runner at nice 19 / idle I/O; LOCAL=1 runs it here.
#   tests/regroup/e2e.sh [shotdir]          BASE=none: without the older page
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
export TOKENBATON_TEST_OWNER="regroup e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1 TOKENBATON_BOARD_AUTOLABEL=0
# only this run's own browser gets in: a page left open on the test runner since an earlier run would sign itself in and save its old tabs here
export TOKENBATON_BOARD_UNTRUSTED="$(tests/on-runner --peer)"
BASE="${BASE:-0968735}" P="${REGROUP_PORT:-7943}"
O="$(mktemp -d "$HOME/.cache/regroup-XXXXXX")"
trap 'rm -rf "$O"' EXIT
nice -n19 node --test --test-reporter=dot tests/regroup/unit.mjs || { echo "FAIL unit checks"; exit 1; }
[[ "${LOCAL:-0}" == 1 ]] || tests/on-runner --sync-only || exit 1
run() (        # run <name> <bin> <port> <before|off|on>: an instance of <bin>, seeded, and the browser on it; the log in $O/<name>
  export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$1 TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$1" TOKENBATON_TEST_TMUX=baton-test-$1
  port="$3" h="$TOKENBATON_TEST_HOME" w="$O/w" ctl=""
  [[ "$4" == on ]] && w="$O/on"                    # the two that are compared show the same folder names
  [[ "$4" == before ]] && w="$O/b"
  [[ "$port" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
  port="$(free_port "$port")"
  export TOKENBATON_REPORTS="$w/reports"
  mkdir -p "$w/proj/.git" "$w/other/.git" "$w/reports/notes"
  echo "<!doctype html><title>notes</title><h1>Notes</h1><p>Stand-in page of the test.</p>" > "$w/reports/notes/index.html"
  trap '[[ -n "$ctl" ]] && kill "$ctl" 2>/dev/null; nice -n19 "$2/tokenbaton-board-test" stop >/dev/null 2>&1' EXIT
  url="$(nice -n19 "$2/tokenbaton-board-test" start --port "$port" | tail -1)" || { echo "FAIL could not start"; exit 1; }
  base="${url%%/?t=*}" tok="$(cat "$h/board-web.token")"
  for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$tok" "$base/api/sessions" && break; sleep 0.5; done
  nice -n19 python3 tests/perf/seed.py "$h" "$TOKENBATON_TEST_TMUX" "$base" "$tok" 16 >/dev/null || { echo "FAIL seeding"; exit 1; }
  cp="$((port + 1000))" secret="$(head -c 18 /dev/urandom | base64 | tr -d '/+=')" host="$(sed -E 's#^https?://([^:/]+).*#\1#' <<< "$base")"
  PT_HOME="$h" PT_SOCK="$TOKENBATON_TEST_TMUX" PT_W="$w" PT_CTL_SECRET="$secret" nice -n19 python3 tests/panels/ctl.py "$host" "$cp" & ctl=$!
  r=(env BATON_TEST_TOKEN="$tok" PT_W="$w" PT_HOME_DIR="$HOME" PT_CTL="http://$host:$cp" PT_CTL_SECRET="$secret" nice -n19 ionice -c3 node tests/regroup/page.mjs "$base" "$4")
  [[ "${LOCAL:-0}" == 1 ]] || r=(timeout 420 tests/on-runner --no-sync "${r[@]}")
  "${r[@]}"
) > "$O/$1.log" 2>&1
rc=0 old=""
if [[ "$BASE" != none ]]; then
  mkdir "$O/old"; git archive "$BASE" | tar -x -C "$O/old" || exit 1
  run regroupold "$O/old/bin" $((P+1)) before & old=$!
fi
run regroup "$PWD/bin" "$P" on || rc=1
[[ -z "$old" ]] || wait "$old" || rc=1
for n in ${old:+regroupold} regroup; do echo "── $n"; grep -av '^SHOTB64:' "$O/$n.log"; done
if [[ -n "${1:-}" ]]; then
  mkdir -p "$1"
  node -e 'import("./tests/tray/lib.mjs").then(m => process.stdout.write(m.DECODE))' > "$O/decode.py"
  for f in ${old:+"$O/regroupold.log"} "$O/regroup.log"; do python3 "$O/decode.py" "$f" "$1" drop-on-group; done
fi
[[ $rc == 0 ]] && echo "regroup: all passed" || echo "regroup: failed"
exit $rc
