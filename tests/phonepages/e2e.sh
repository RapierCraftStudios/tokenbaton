#!/usr/bin/env bash
# A tab's pages on a phone, and every page in Jump: unit checks, then the browser at 1440 and 390 px (page.mjs) on a test
# instance of its own (unit tokenbaton-board-test-phonepages, port 7883, tmux -L baton-test-phonepages) with 22 stand-in
# sessions; tests/panels/ctl.py starts the ones that announce pages. The browser runs on the test runner at nice 19 / idle I/O;
# LOCAL=1 runs it here.
#   tests/phonepages/e2e.sh [shotdir]          BEFORE=<commit>: only the screenshots, of the page as of that commit
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
I=phonepages
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="phonepages e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_COP_FAKE="$PWD/tests/tray/fake-cop.py"      # no real copilot turn
# only this run's own browser gets in: a page left open on the test runner since an earlier run would sign itself in (tailnet trust) and save its old tabs here
export TOKENBATON_BOARD_UNTRUSTED="$(tests/on-runner --peer)"
PORT="${PHONEPAGES_PORT:-7883}" H="$TOKENBATON_TEST_HOME" BIN="$PWD/bin" MODE="" CTLPID=""
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/phonepages-XXXXXX")"
trap '[[ -n "$CTLPID" ]] && kill "$CTLPID" 2>/dev/null; nice -n19 "$BIN/tokenbaton-board-test" stop >/dev/null 2>&1; rm -rf "$O"' EXIT
export TOKENBATON_REPORTS="$O/reports"
mkdir -p "$O/proj/.git"
for p in launch usage signup pricing audit; do
  mkdir -p "$O/reports/$p"
  echo "<!doctype html><meta name=viewport content='width=device-width'><title>$p</title><style>body{font:15px sans-serif;margin:16px}</style><h1 id=hello>${p^} report</h1><p>Stand-in page of the test.</p>" > "$O/reports/$p/index.html"
done
if [[ -n "${BEFORE:-}" ]]; then
  mkdir "$O/old"; git archive "$BEFORE" | tar -x -C "$O/old" || exit 1
  BIN="$O/old/bin" MODE=before
else
  nice -n19 node --test tests/phonepages/unit.mjs || exit 1
fi
PORT="$(free_port "$PORT")"
URL="$(nice -n19 "$BIN/tokenbaton-board-test" start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}" TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
nice -n19 python3 tests/perf/seed.py "$H" "$TOKENBATON_TEST_TMUX" "$BASE" "$TOK" 22 >/dev/null || { echo "seeding failed"; exit 1; }
CP="$(( 7900 + RANDOM % 90 ))" SECRET="$(head -c 18 /dev/urandom | base64 | tr -d '/+=')" HOST="$(sed -E 's#^https?://([^:/]+).*#\1#' <<< "$BASE")"
PT_HOME="$H" PT_SOCK="$TOKENBATON_TEST_TMUX" PT_W="$O" PT_CTL_SECRET="$SECRET" nice -n19 python3 tests/panels/ctl.py "$HOST" "$CP" & CTLPID=$!
R=(env BATON_TEST_TOKEN="$TOK" PT_W="$O" PT_CTL="http://$HOST:$CP" PT_CTL_SECRET="$SECRET" nice -n19 ionice -c3 node tests/phonepages/page.mjs "$BASE" $MODE)
[[ "${LOCAL:-0}" == 1 ]] || R=(timeout 400 tests/on-runner "${R[@]}")
"${R[@]}" > "$O/log" 2>&1; rc=$?
grep -av '^SHOTB64:' "$O/log"
if [[ -n "${1:-}" ]]; then
  mkdir -p "$1"
  node -e 'import("./tests/tray/lib.mjs").then(m => process.stdout.write(m.DECODE))' > "$O/decode.py"
  python3 "$O/decode.py" "$O/log" "$1" phone-pages
fi
exit $rc
