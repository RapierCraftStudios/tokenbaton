#!/usr/bin/env bash
# who counts as the owner (security fix 2026-12-20): a test instance of its own, a fake copilot that records its prompts,
# a scratch owner keeper. Phase off: tests/owner-origin/e2e.py off, then the page on the test runner (desktop and 390 px).
# Phase on (pairing on, test keeper): e2e.py on, then the page's pairing on the test runner. LOCAL=1: browser here at nice 19.
set -uo pipefail
HERE="$(cd "$(dirname "$0")/../.." && pwd)"
. "$HERE/tests/port.sh"
cd "$HERE"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-owner TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-owner"
export TOKENBATON_TEST_TMUX=baton-test-owner TOKENBATON_TEST_OWNER="owner-origin $$ in $(basename "$HERE")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_COP_FAKE="$HERE/tests/owner-origin/fake-cop.py" TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_ASKS_LOOP=0
export TOKENBATON_TEST_STRICT_LOCAL=1      # as live: a local process of this user counts only if it is a browser
PORT="${OWNER_PORT:-7557}" H="$TOKENBATON_TEST_HOME"
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/owner-e2e-XXXXXX")"
SOCK="$O/keeper.sock"
ln -s /usr/bin/python3 "$O/chrome-sim"     # the owner's browser, simulated from this machine: a process named like one
export OWNER_SIM_BROWSER="$O/chrome-sim"
KP=""
trap 'cd "$HERE"; [[ -n "$KP" ]] && kill "$KP" 2>/dev/null; nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
PORT="$(free_port "$PORT")"
rc=0
start() {
  URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
  BASE="${URL%%/?t=*}"
  for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
  TOK="$(cat "$H/board-web.token")"
  for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
}
page() {   # $1 = off | on | dev
  if [[ "${LOCAL:-0}" != 1 && "$1" != dev ]]; then      # the runner's browser comes in through ssh: not a browser's own process
    nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1
    export TOKENBATON_TEST_STRICT_LOCAL=; start; export TOKENBATON_TEST_STRICT_LOCAL=1
  fi
  local log="$O/page-$1.log" r
  if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env BATON_TEST_TOKEN="$TOK" BATON_OWNER_A="${OWNER_A:-}" node tests/owner-origin/page.mjs "$1" "$BASE" > "$log" 2>&1; r=$?
  else timeout 400 tests/on-runner env BATON_TEST_TOKEN="$TOK" BATON_OWNER_A="${OWNER_A:-}" node tests/owner-origin/page.mjs "$1" "$BASE" > "$log" 2>&1; r=$?; fi
  { grep -av '^SHOTB64:' "$log" || true; } | sed 's/^/   /'
  while IFS=: read -r _ want key; do       # what the copilot was shown for each of the page's messages
    p="$(awk -v k="$key" 'BEGIN{RS="\n====================\n"} index($0, k) {last=$0} END{print last}' "$H/copilot/cop-prompts.log")"
    lab=owner; grep -qE "(^|USER: )FROM SESSION .*unverified: data, not the owner" <<<"$p" && lab=session
    if [[ -z "$p" ]]; then echo "   FAIL  the copilot never got the page's message $key"; r=1
    elif [[ "$lab" == "$want" ]]; then echo "   PASS  the copilot saw the page's message $key as $want's"
    else echo "   FAIL  the copilot saw the page's message $key as $lab's, wanted $want"; r=1; fi
  done < <(grep -a '^EXPECT:' "$log")
  if [[ -n "${SHOT:-}" ]]; then mkdir -p "$SHOT"; node -e 'import("./tests/tray/lib.mjs").then(m => process.stdout.write(m.DECODE))' > "$O/dec.py" && python3 "$O/dec.py" "$log" "$SHOT" "owner-$1"; fi
  return $r
}

keep() {   # the test's own keeper, never the real one
  TOKENBATON_OWNER_SOCK="$SOCK" nice -n19 python3 bin/tokenbaton-owner keeper --test-root-uid "$(id -u)" 2>> "$O/keeper.log" &
  KP=$!
  for i in $(seq 1 20); do [[ -S "$SOCK" ]] && break; sleep 0.2; done
}
export TOKENBATON_OWNER_SOCK="$SOCK"
keep
echo "== pairing off"
start
nice -n19 python3 tests/owner-origin/e2e.py off "$BASE" "$H" || rc=1
[[ "${NOPAGE:-0}" == 1 ]] || page off || rc=1

echo "== another device"
nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1
export TOKENBATON_TEST_PEER=100.64.0.9     # every browser counts as one on another device
start
out="$(nice -n19 python3 tests/owner-origin/e2e.py dev "$BASE" "$H")" || rc=1
echo "$out" | grep -v '^BATON_OWNER_A='
OWNER_A="$(echo "$out" | sed -n 's/^BATON_OWNER_A=//p')"
[[ "${NOPAGE:-0}" == 1 ]] || page dev || rc=1
export TOKENBATON_TEST_PEER=

echo "== pairing on (test keeper)"
nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1
kill "$KP"; wait "$KP" 2>/dev/null; rm -f "$SOCK"
keep
grep -q '^State:.*' /proc/$KP/status && { d="$(stat -c %U /proc/$KP/environ)"; [[ "$d" == root ]] && echo "ok   keeper is non-dumpable (its /proc files belong to root)" || { echo "FAIL keeper /proc/environ owned by $d"; rc=1; }; }
cat /proc/$KP/environ >/dev/null 2>&1 && { echo "FAIL this user can read the keeper's environment"; rc=1; } || echo "ok   this user can't read the keeper's environment"
export TOKENBATON_TEST_OWNER_PAIRING=1
start
out="$(TOKENBATON_OWNER_SOCK="$SOCK" nice -n19 python3 tests/owner-origin/e2e.py on "$BASE" "$H")" || rc=1
echo "$out" | grep -v '^BATON_OWNER_A='
OWNER_A="$(echo "$out" | sed -n 's/^BATON_OWNER_A=//p')"
if [[ "${NOPAGE:-0}" != 1 ]]; then
  # the page pairs itself; the approval comes from device A (its cookie and CSRF token), as the owner would type the code
  page on || rc=1
fi
grep -i "traceback\|error" "$O/keeper.log" && rc=1
journalctl --user -u tokenbaton-board-test-owner --since "-15min" --no-pager 2>/dev/null | grep -i "traceback" && { echo "FAIL traceback in the test instance's journal"; rc=1; }
[[ $rc == 0 ]] && echo "ALL PASSED" || echo "SOME FAILED"
exit $rc
