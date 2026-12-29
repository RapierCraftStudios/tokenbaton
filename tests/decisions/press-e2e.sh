#!/usr/bin/env bash
# a press on a Decisions button counts even if the tray changes between press and release, on a test instance of its own
# (unit tokenbaton-board-test-press-<size>): the stand-in copilot proposes sends to four stand-in sessions, the page
# (tests/decisions/press-page.mjs, on the test runner at nice 19) presses Approve with real mouse or touch events while the tray is
# redrawn under it. Each approved text must reach its session exactly once.
# A session's notification that arrives with the press must not take it, nor lie on any of the tray's buttons.
#   ONLY=desktop|phone tests/decisions/press-e2e.sh      (default: both, one after the other; SHOTS=<dir> keeps pictures)
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
if [[ -z "${ONLY:-}" ]]; then rc=0; ONLY=desktop "$0" || rc=1; ONLY=phone "$0" || rc=1; exit $rc; fi
N="${PRESS_NAME:-press}-$ONLY"        # another instance when that one is busy: PRESS_NAME=press2
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$N TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$N"
export TOKENBATON_TEST_TMUX=baton-test-$N TOKENBATON_TEST_OWNER="press e2e $$" TOKENBATON_TEST_HOURS=1
export TOKENBATON_COP_FAKE="$PWD/tests/tray/fake-cop.py" TOKENBATON_BOARD_AUTOLABEL=0
H="$TOKENBATON_TEST_HOME" S="$TOKENBATON_TEST_TMUX"
PORT=7485; [[ $ONLY == phone ]] && PORT=7495
PORT="$(free_port "$PORT")"
O="$(mktemp -d "$HOME/.cache/press-e2e-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}"
for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
TOK="$(cat "$H/board-web.token")"
PANES=()
for k in 1 2 3 4; do
  PANES+=("$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -e "FAKE_SID=11111111-2222-4333-8444-00000000e0$k" -e "FAKE_OUT=$O/s$k" "python3 $PWD/tests/decisions/fake-idle.py")")
done
python3 -c 'import json,sys; json.dump(sys.argv[2:], open(sys.argv[1], "w"))' "$H/test-own-panes.json" "${PANES[@]}"
LIST="$(IFS=,; echo "${PANES[*]}")"
timeout 280 tests/on-runner env BATON_TEST_TOKEN="$TOK" node tests/decisions/press-page.mjs "$BASE" "$LIST" "$ONLY" > "$O/page.log" 2>&1; rc=$?
grep -v '^SHOTB64:' "$O/page.log" | sed 's/^/   /'
[[ -z "${SHOTS:-}" ]] || python3 - "$O/page.log" "$SHOTS" <<'PY'
import base64, collections, os, sys
d = collections.defaultdict(str)
for l in open(sys.argv[1], errors="replace"):
    if l.startswith("SHOTB64:"):
        _, n, c = l.rstrip("\n").split(":", 2); d[n] += c
os.makedirs(sys.argv[2], exist_ok=True)
for n, c in d.items(): open(os.path.join(sys.argv[2], n + ".png"), "wb").write(base64.b64decode(c))
PY
want="$(sed -n 's/^WANT //p' "$O/page.log")"
for i in $(seq 1 60); do [[ "$(cat "$O"/s? 2>/dev/null | wc -l)" -ge "${want:-0}" ]] && break; sleep 0.5; done
sleep 1
got="$(cat "$O"/s? 2>/dev/null | wc -l)" uniq="$(cat "$O"/s? 2>/dev/null | sort -u | wc -l)"
if [[ -n "$want" && "$got" == "$want" && "$uniq" == "$want" ]] && ! grep -q UNSEEN "$O"/s?; then echo "PASS  $ONLY: the sessions received all $want approved texts, each once, and nothing else"
else echo "FAIL  $ONLY: the sessions received $got lines, $uniq different, of ${want:-?} approved"; sort "$O"/s? | uniq -c | sed 's/^/     /'; rc=1; fi
[[ $rc == 0 ]] && echo "press e2e $ONLY: all passed" || echo "press e2e $ONLY: failed"
exit $rc
