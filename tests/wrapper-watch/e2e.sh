#!/usr/bin/env bash
# The window watcher with baton, end to end, on a test baton of its own (unit tokenbaton-board-test-wwatch, port 7462,
# tmux -L baton-test-wwatch, state in ~/.cache/tokenbaton-board-test-wwatch). Four tmux windows run this checkout's
# bin/tokenbaton (copied, with a stand-in tokenbaton-profile whose "Claude" is tests/decisions/fake-idle.py and whose
# session records live in a scratch HOME, never ~/.claude). Checks:
#  - baton lists all four as idle (your move); each window's watcher follows its own Claude (go.<pid>.session) and
#    wakes about once per 2 s tick, without forking
#  - two Claudes exit: their windows show "[Enter] continue <id> on next account, q to quit"; those watchers have
#    no wakeups at all; baton no longer lists a Claude there
#  - Enter in one: it resumes the same conversation on the next account; baton lists it idle again; its watcher
#    follows the new Claude's /clear; q in the other ends the window and its watcher
#  - the page, in a real browser (tests/wrapper-watch/page.mjs; on the test runner at nice 19 via tests/on-runner, LOCAL=1 here),
#    shows the three live stand-ins as your move
#   tests/wrapper-watch/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
ROOT="$PWD"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-wwatch TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-wwatch"
export TOKENBATON_TEST_TMUX=baton-test-wwatch TOKENBATON_TEST_OWNER="${TOKENBATON_TEST_OWNER:-wrapper watch e2e}" TOKENBATON_TEST_HOURS=1
export TOKENBATON_TEST_LOCK="$HOME/.cache/tokenbaton-board-test-wwatch.lock" TOKENBATON_TEST_FRONT=7486 TOKENBATON_TEST_HTTPS_PORT=7487
PORT="${WWATCH_PORT:-7462}" H="$TOKENBATON_TEST_HOME" S=baton-test-wwatch
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
R="$(mktemp -d "$HOME/.cache/wwatch-e2e-XXXXXX")"
cleanup() { tmux -L "$S" kill-server 2>/dev/null; nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; pkill -f "$R/" 2>/dev/null; rm -rf "$R"; }
trap cleanup EXIT
PORT="$(free_port "$PORT")"
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start the test instance"; exit 1; }
BASE="${URL%%/?t=*}"
fails=0
ok() { if eval "$1"; then echo "PASS $2"; else echo "FAIL $2"; fails=$((fails+1)); fi; }
api() { curl -s -H "Cookie: bt=$(cat "$H/board-web.token")" -H "X-Board: 1" "$BASE$1"; }
for i in $(seq 1 60); do [[ -s "$H/board-web.token" ]] && api /api/sessions 2>/dev/null | grep -q '"sessions"' && break; sleep 0.5; done
waitfor() { local i; for (( i = 0; i < ${2:-60}; i++ )); do eval "$1" && return 0; sleep 0.25; done; return 1; }

# ── the windows' code: this checkout's tokenbaton, a stand-in profile ──
mkdir -p "$R/bin" "$R/home/.claude/sessions" "$R/home/.claude/projects/p" "$R/acc" "$R/out"
cp bin/tokenbaton "$R/bin/tokenbaton"; printf '#!/bin/sh\n' > "$R/bin/tokenbaton-statusline"
cat > "$R/bin/tokenbaton-profile" <<SH
#!/usr/bin/env bash
n="\$1"; shift; sid="" prev=""
for a in "\$@"; do [[ "\$prev" == --session-id || "\$prev" == --resume ]] && sid="\$a"; prev="\$a"; done
echo "\$n \$*" >> "$R/launches"
echo '{"type":"user"}' >> "\$HOME/.claude/projects/p/\$sid.jsonl"
export CLAUDE_CONFIG_DIR="\$HOME/.claude-\$n"
printf '{"pid":%s,"sessionId":"%s","startedAt":%s,"status":"idle"}' "\$\$" "\$sid" "\$(( \$(date +%s) * 1000 ))" > "\$HOME/.claude/sessions/\$\$.json"
export FAKE_SID="\$sid" FAKE_OUT="$R/out/\${TMUX_PANE#%}"
exec python3 "$ROOT/tests/decisions/fake-idle.py"
SH
chmod +x "$R/bin/"*
now="$(date +%s)"; far=$(( now + 3600 ))
for n in 1 2; do
  mkdir -p "$R/home/.claude-$n"; ln -s ../.claude/sessions "$R/home/.claude-$n/sessions"
  echo '{"claudeAiOauth":{"refreshToken":"r"}}' > "$R/home/.claude-$n/.credentials.json"
  echo "10 $far 0 $far $now" > "$R/acc/live.$n"; echo "10 $now" > "$R/acc/used.$n"; touch -d "+1 hour" "$R/acc/used.$n"
done
# The windows keep their own state ($R/acc: go.*, usage; the test home links the real account files, never written here),
# but their pane files are the test baton's, as in production (launch removes a pane's file when its Claude exits).
ln -s "$H/panes" "$R/acc/panes"
P=()
for k in 1 2 3 4; do
  p="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -e "HOME=$R/home" -e "TOKENBATON_HOME=$H" \
        "TOKENBATON_HOME=$R/acc TOKENBATON_START=last TOKENBATON_PROFILES=2 $R/bin/tokenbaton 1; sleep 30")"
  P+=("$p")
done
python3 - "$H/test-own-panes.json" "${P[@]}" <<'PY'
import json, sys
f, *ps = sys.argv[1:]
try: own = set(json.load(open(f)))
except (OSError, ValueError): own = set()
own.update(ps); json.dump(sorted(own), open(f, "w"))
PY
wpid() { tmux -L "$S" display -p -t "$1" '#{pane_pid}'; }   # the window's tokenbaton (the pane runs it via sh -c)
win() { local sh; sh="$(wpid "$1")"; for k in $(cat "/proc/$sh/task/$sh/children" 2>/dev/null) "$sh"; do
  grep -q "$R/bin/tokenbaton" "/proc/$k/cmdline" 2>/dev/null && { echo "$k"; return; }; done; }
claude_of() { local w="$1" k; for k in $(cat "/proc/$w/task/$w/children" 2>/dev/null); do [[ -e "$R/home/.claude/sessions/$k.json" ]] && { echo "$k"; return; }; done; }
watcher_of() { local w="$1" k; for k in $(cat "/proc/$w/task/$w/children" 2>/dev/null); do [[ -e "$R/home/.claude/sessions/$k.json" ]] || { echo "$k"; return; }; done; }
vcs() { awk '/^voluntary_ctxt_switches/{print $2}' "/proc/$1/status" 2>/dev/null; }
state() { api /api/sessions | python3 -c '
import json, sys
s = next((x for x in json.load(sys.stdin)["sessions"] if x["id"] == sys.argv[1]), None)
print(s["state"] if s else "-")' "$1"; }
cap() { tmux -L "$S" capture-pane -p -t "$1"; }

W=() C=()
for p in "${P[@]}"; do waitfor '[[ -n "$(win '"$p"')" && -n "$(claude_of "$(win '"$p"')")" ]]' 80; W+=("$(win "$p")"); done
for i in 0 1 2 3; do C+=("$(claude_of "${W[$i]}")"); done
ok '[[ ${#W[@]} == 4 && -n "${C[0]}" && -n "${C[3]}" ]]' "four windows each run their stand-in Claude (${W[*]})"
for i in 0 1 2 3; do waitfor '[[ "$(state '"${P[$i]}"')" == idle ]]' 60; done
ok '[[ "$(state "${P[0]}")$(state "${P[1]}")$(state "${P[2]}")$(state "${P[3]}")" == idleidleidleidle ]]' "baton lists all four as idle (your move)"
for i in 0 1 2 3; do waitfor '[[ -s "$R/acc/go.'"${W[$i]}"'.session" ]]' 40; done
ok '( for i in 0 1 2 3; do [[ "$(cat "$R/acc/go.${W[$i]}.session")" == "$(sed "s/.*\"sessionId\":\"\([^\"]*\)\".*/\1/" "$R/home/.claude/sessions/${C[$i]}.json")" ]] || exit 1; done )' \
  "each watcher follows its own Claude's session"
sleep 7; v0=(); for i in 0 1 2 3; do v0+=("$(vcs "$(watcher_of "${W[$i]}")")"); done; sleep 10
ok '( for i in 0 1 2 3; do d=$(( $(vcs "$(watcher_of "${W[$i]}")") - v0[i] )); echo "   active watcher ${W[$i]}: $d wakeups in 10 s"; (( d <= 7 )) || exit 1; done )' \
  "active watchers wake about once per 2 s tick (<= 7 in 10 s; the old one: 10 + its forks)"

# ── two Claudes exit ──
WT1="$(watcher_of "${W[1]}")" WT2="$(watcher_of "${W[2]}")"
kill -TERM "${C[1]}" "${C[2]}"
ok 'waitfor "cap ${P[1]} | grep -q \"continue .* on next account, q to quit\"" 60' "a window whose Claude exited offers to continue"
sleep 4; a1="$(vcs "$WT1")" a2="$(vcs "$WT2")"; sleep 10
ok '(( $(vcs "$WT1") == a1 && $(vcs "$WT2") == a2 ))' "their watchers have no wakeups at all in 10 s at the prompt"
ok '[[ "$(state "${P[1]}")" != idle && "$(state "${P[1]}")" != busy ]]' "baton no longer lists a working or idle Claude there ($(state "${P[1]}"))"
S1="$(cat "$R/acc/go.${W[1]}.session")"
tmux -L "$S" send-keys -t "${P[1]}" Enter
ok 'waitfor "grep -q \"^2 .*--resume $S1\" $R/launches" 60' "Enter resumes the same conversation on the next account"
waitfor '[[ -n "$(claude_of "${W[1]}")" ]]' 60; C1b="$(claude_of "${W[1]}")"
ok 'waitfor "[[ \"\$(state ${P[1]})\" == idle ]]" 60' "baton lists it idle again"
ok '[[ "$(watcher_of "${W[1]}")" == "$WT1" ]]' "the same watcher woke for it"
sed -i 's/"sessionId":"[^"]*"/"sessionId":"e2e-cleared"/' "$R/home/.claude/sessions/$C1b.json"
ok 'waitfor "[[ \"\$(cat $R/acc/go.${W[1]}.session)\" == e2e-cleared ]]" 20' "it follows that Claude's /clear within a tick"
tmux -L "$S" send-keys -t "${P[2]}" q Enter
ok 'waitfor "! kill -0 ${W[2]} 2>/dev/null && ! kill -0 $WT2 2>/dev/null" 40' "q ends the other window and its watcher"

# ── the page, in a real browser ──
B=(env WW_PANES="${P[0]},${P[1]},${P[3]}")
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 "${B[@]}" node tests/wrapper-watch/page.mjs "$URL" || fails=$((fails+1))
else timeout 600 tests/on-runner "${B[@]}" nice -n19 ionice -c3 node tests/wrapper-watch/page.mjs "$URL" || fails=$((fails+1)); fi

echo; [[ $fails -eq 0 ]] && echo "wrapper-watch e2e: all passed" || echo "wrapper-watch e2e: $fails failed"
exit $((fails > 0))
