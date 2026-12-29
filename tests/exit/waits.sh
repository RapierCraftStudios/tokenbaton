#!/usr/bin/env bash
# Exit cards approved while their session waits on its own job, in a real browser on a desktop and at 390 px: the card
# says it waits, the approval is kept, /exit goes in when the job is done, and a session that got a message meanwhile is
# not ended. A test instance of its own (unit tokenbaton-board-test-exitwaits, port 7617, tmux -L baton-test-exitwaits)
# with a stand-in copilot (tests/sessionflow/fake-cop.py) and stand-in sessions (tests/exit/fake-job.py) in clean clones.
# The browser (tests/exit/waits.mjs) runs on the test runner (tests/on-runner, nice 19 there); LOCAL=1 runs it here.  tests/exit/waits.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
I=exitwaits
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="exit waits $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_COP_FAKE="$PWD/tests/sessionflow/fake-cop.py" TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_EXIT_SETTLE_S=3
H="$TOKENBATON_TEST_HOME" S=baton-test-$I
PORT="$(free_port "${EXITWAITS_PORT:-7617}")"
R="$(mktemp -d "$HOME/.cache/exitwaits-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$R"' EXIT
git_() { git -c user.email=t@t -c user.name=t -c init.defaultBranch=main "$@"; }
git_ init -q --bare "$R/origin.git"
git_ clone -q "$R/origin.git" "$R/c1" 2>/dev/null; echo hi > "$R/c1/README"; git_ -C "$R/c1" add -A; git_ -C "$R/c1" commit -qm init; git_ -C "$R/c1" push -q origin HEAD:main
for n in 2 3 4; do git_ clone -q "$R/origin.git" "$R/c$n" 2>/dev/null; done
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}"
TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
P=()
for n in 1 2 3 4; do
  touch "$R/job$n"
  P+=("$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -c "$R/c$n" -e "FAKE_SID=11111111-2222-4333-8444-0000000e000$n" -e "FAKE_OUT=$R/typed$n" -e "FAKE_JOB=$R/job$n" "python3 $PWD/tests/exit/fake-job.py")")
done
python3 -c 'import json,sys; json.dump(sys.argv[2:], open(sys.argv[1], "w"))' "$H/test-own-panes.json" "${P[@]}"
# the page prints JOBDONE <n> when session n's job is to end; its job file is removed here
export BATON_TEST_TOKEN="$TOK" CFG="{\"p\":[\"${P[0]}\",\"${P[1]}\",\"${P[2]}\",\"${P[3]}\"]}"
echo "   page against $BASE; sessions ${P[*]}"
run() { if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 node tests/exit/waits.mjs "$BASE"; else timeout 300 tests/on-runner env CFG="$CFG" BATON_TEST_TOKEN="$TOK" node tests/exit/waits.mjs "$BASE"; fi; }
run 2>&1 | while IFS= read -r l; do
  l="${l%$'\r'}"
  case "$l" in JOBDONE\ [1-4]) rm -f "$R/job${l#JOBDONE }" ;; *) printf '   %s\n' "$l" ;; esac
done
rc="${PIPESTATUS[0]}"
sleep 1
fails=0
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; fails=$((fails+1)); fi; }
typed() { cat "$R/typed$1" 2>/dev/null; }
ok "page checks" '[[ $rc == 0 ]]'
ok "desktop: approved during its job, ended after it with one /exit" '[[ "$(typed 1)" == "/exit" ]]'
ok "phone: approved during its job, ended after it with one /exit" '[[ "$(typed 2)" == "/exit" ]]'
ok "the one that got a message meanwhile was sent that message and no /exit" '[[ "$(typed 3)" == "keep going please" ]]'
ok "the dismissed one was typed nothing" '[[ -z "$(typed 4)" ]]'
echo; [[ $fails == 0 ]] && echo "exit waits e2e: all passed" || { echo "exit waits e2e: $fails failed"; exit 1; }
