#!/usr/bin/env bash
# Prompts in Decisions say what they are about: unit checks, then the browser at 1440 and 390 px (page.mjs) on a test
# instance of its own (unit tokenbaton-board-test-prompttitles, port 7853, tmux -L baton-test-prompttitles) with four
# stand-in sessions on a prompt. The browser runs on Legion at nice 19 / idle I/O; LOCAL=1 runs it here.
#   tests/prompttitles/e2e.sh [shotdir]          BEFORE=<commit>: only the screenshots, of baton as of that commit
set -uo pipefail
cd "$(dirname "$0")/../.."
I=prompttitles
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="prompttitles e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_COP_FAKE="$PWD/tests/tray/fake-cop.py"      # no real copilot turn
PORT="${PROMPTTITLES_PORT:-7853}" H="$TOKENBATON_TEST_HOME" BIN="$PWD/bin" MODE="" fails=0
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/prompttitles-XXXXXX")"
trap 'nice -n19 "$BIN/tokenbaton-board-test" stop >/dev/null 2>&1; rm -rf "$O"' EXIT
if [[ -n "${BEFORE:-}" ]]; then
  mkdir "$O/old"; git archive "$BEFORE" | tar -x -C "$O/old" || exit 1
  BIN="$O/old/bin" MODE=before
else
  nice -n19 python3 tests/prompttitles/unit.py || exit 1
fi
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
URL="$(nice -n19 "$BIN/tokenbaton-board-test" start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}" TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
CFG="$(nice -n19 python3 tests/prompttitles/seed.py "$H" "$TOKENBATON_TEST_TMUX" "$BASE" "$TOK" "$O")" || { echo "seeding failed"; exit 1; }
R=(env CFG="$CFG" BATON_TEST_TOKEN="$TOK" nice -n19 ionice -c3 node tests/prompttitles/page.mjs "$BASE" $MODE)
[[ "${LOCAL:-0}" == 1 ]] || R=(timeout 400 legion-run "${R[@]}")
"${R[@]}" > "$O/log" 2>&1; rc=$?
grep -av '^SHOTB64:' "$O/log"
if [[ -n "${1:-}" ]]; then
  mkdir -p "$1"
  node -e 'import("./tests/tray/lib.mjs").then(m => process.stdout.write(m.DECODE))' > "$O/decode.py"
  python3 "$O/decode.py" "$O/log" "$1" prompt-titles
fi
if [[ -z "$MODE" ]]; then                         # what each stand-in session was sent
  for want in "bash=1" "edit=3" "bash-warning=" "question="; do
    got="$(cat "$O/keys-${want%%=*}" 2>/dev/null)"
    [[ "$got" == "${want#*=}" ]] && echo "PASS  ${want%%=*}: its session got '${want#*=}'" || { echo "FAIL  ${want%%=*}: its session got '$got', not '${want#*=}'"; fails=1; }
  done
fi
exit $((rc || fails))
