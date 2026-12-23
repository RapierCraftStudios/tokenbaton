#!/usr/bin/env bash
# Account switching with no human step, end to end, on a test baton of its own (unit tokenbaton-board-test-autosw,
# port 7504, tmux -L baton-test-autosw). Stand-in accounts 1 and 2 (live.N / used.N in a scratch state dir, a scratch
# HOME: never the real logins) are both full; four tmux windows each run a stand-in Claude (tests/decisions/fake-idle.py):
#   A  this checkout's bin/tokenbaton                 B  the same, archived in baton
#   C  the wrapper as it was before (origin's          D  the same, archived
#      bin/tokenbaton at TB_OLD_REF), as live windows started before this change still run it
# Each is moved off its full account the way the watcher (or baton's limit backstop) does it: the window's auto file
# and SIGUSR1, then its Claude stopped. Checks:
#  - A finds no room and waits by itself (no Enter prompt): baton shows it 'needs you' (waiting, Enter / q)
#  - B is archived: it parks on no account ('your move'), C and D sit on the old Enter prompt
#  - while both accounts stay full, nothing resumes anywhere (never onto a full account)
#  - account 2's 5-hour window resets: A resumes on account 2 by itself, at the reset (not after its back-off),
#    with no key pressed; switches.jsonl logs it (auto, waited); baton presses Enter for C (switches.jsonl: by baton)
#  - B and D, archived, stay parked on no account; once B is unarchived it resumes by itself
#  - E runs the wrapper from before claim_session (7f7d364^) through a claude-go link, started from the pane's shell,
#    as %38 and %42 did; the link then moves to the current code (as ~/.local/bin did). baton does not press Enter for
#    it (the old code would resume the conversation on account 2 unclaimed, and Claude Code would stop on 'This session
#    belongs to another account'): it quits it and runs claude-go --resume <id> in its shell, so the current code
#    resumes it on account 2 and claims it there (a session-owner entry for account 2 in its transcript)
#   tests/autoswitch/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
ROOT="$PWD"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-autosw TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-autosw"
export TOKENBATON_TEST_TMUX=baton-test-autosw TOKENBATON_TEST_OWNER="${TOKENBATON_TEST_OWNER:-autoswitch e2e}" TOKENBATON_TEST_HOURS=1
export TOKENBATON_TEST_LOCK="$HOME/.cache/tokenbaton-board-test-autosw.lock" TOKENBATON_TEST_FRONT=7505 TOKENBATON_TEST_HTTPS_PORT=7506
export TOKENBATON_TEST_LIMIT=1 TOKENBATON_TB_LIMIT_RETRY_S=3 TOKENBATON_TB_LIMIT_GAP_S=1
PORT="${AUTOSW_PORT:-7504}" H="$TOKENBATON_TEST_HOME" S=baton-test-autosw
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
R="$(mktemp -d "$HOME/.cache/autosw-e2e-XXXXXX")"
cleanup() { tmux -L "$S" kill-server 2>/dev/null; nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; pkill -f "$R/" 2>/dev/null; rm -rf "$R"; }
trap cleanup EXIT
PORT="$(free_port "$PORT")"
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start the test instance"; exit 1; }
BASE="${URL%%/?t=*}"
fails=0
ok() { if eval "$1"; then echo "PASS $2"; else echo "FAIL $2"; fails=$((fails+1)); fi; }
api() { curl -s -H "Cookie: bt=$(cat "$H/board-web.token")" -H "X-Board: 1" -H "Content-Type: application/json" -H "Origin: $BASE" "$BASE$1" ${2:+--data-binary "$2"}; }
for i in $(seq 1 60); do [[ -s "$H/board-web.token" ]] && api /api/sessions 2>/dev/null | grep -q '"sessions"' && break; sleep 0.5; done
waitfor() { local i; for (( i = 0; i < ${2:-60}; i++ )); do eval "$1" && return 0; sleep 0.25; done; return 1; }

# ── the windows' code: this checkout's tokenbaton and the old one, a stand-in profile ──
mkdir -p "$R/new" "$R/old" "$R/old2" "$R/bin" "$R/home/.claude/sessions" "$R/home/.claude/projects/p" "$R/acc" "$R/out"
cp bin/tokenbaton "$R/new/tokenbaton"; git show "${TB_OLD_REF:-bdd75b7}:bin/tokenbaton" > "$R/old/tokenbaton"
git show 7f7d364^:bin/tokenbaton > "$R/old2/tokenbaton"; ln -s "$R/old2/tokenbaton" "$R/bin/claude-go"
for d in new old old2; do
  printf '#!/bin/sh\n' > "$R/$d/tokenbaton-statusline"
  cat > "$R/$d/tokenbaton-profile" <<SH
#!/usr/bin/env bash
n="\$1"; shift; sid="" prev=""
for a in "\$@"; do [[ "\$prev" == --session-id || "\$prev" == --resume ]] && sid="\$a"; prev="\$a"; done
echo "\${TMUX_PANE} \$n \$*" >> "$R/launches"
echo '{"type":"user"}' >> "\$HOME/.claude/projects/p/\$sid.jsonl"
# Claude Code marks a conversation it starts as its account's (a resume onto another account must be claimed first)
[[ " \$* " == *" --session-id "* ]] && echo "{\"type\":\"session-owner\",\"accountUuid\":\"acct-\$n\",\"via\":\"login\"}" >> "\$HOME/.claude/projects/p/\$sid.jsonl"
export CLAUDE_CONFIG_DIR="\$HOME/.claude-\$n"
printf '{"pid":%s,"sessionId":"%s","startedAt":%s,"status":"idle"}' "\$\$" "\$sid" "\$(( \$(date +%s) * 1000 ))" > "\$HOME/.claude/sessions/\$\$.json"
export FAKE_SID="\$sid" FAKE_OUT="$R/out/\${TMUX_PANE#%}"
exec python3 "$ROOT/tests/decisions/fake-idle.py"
SH
  chmod +x "$R/$d/"*
done
now="$(date +%s)"; far=$(( now + 3600 ))
for n in 1 2; do
  mkdir -p "$R/home/.claude-$n"; ln -s ../.claude/sessions "$R/home/.claude-$n/sessions"
  echo '{"claudeAiOauth":{"refreshToken":"r"}}' > "$R/home/.claude-$n/.credentials.json"
  echo "{\"oauthAccount\":{\"accountUuid\":\"acct-$n\",\"organizationUuid\":\"org-1\"}}" > "$R/home/.claude-$n/.claude.json"
  echo "10 $far 0 $far $now" > "$R/acc/live.$n"; echo "10 $now" > "$R/acc/used.$n"; touch -d "+2 hour" "$R/acc/used.$n"
done
ln -s "$H/panes" "$R/acc/panes"
P=()
for d in new new old old; do
  p="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -e "HOME=$R/home" -e "TOKENBATON_HOME=$H" \
        "TOKENBATON_HOME=$R/acc TOKENBATON_BATON_META=$H/board-web.json TOKENBATON_BATON_TMUX=\${TMUX%%,*} TOKENBATON_START=last TOKENBATON_PROFILES=2 \
         TOKENBATON_WAIT_MIN=120 TOKENBATON_WAIT_MAX=240 $R/$d/tokenbaton 1; sleep 600")"
  P+=("$p")
done
# E: an interactive shell in the pane, the command typed into it (claude-go, as the owner starts windows)
E="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -e "HOME=$R/home" "bash --norc --noprofile -i")"
waitfor '[[ "$(tmux -L "$S" display -p -t "$E" "#{pane_current_command}")" == bash ]]' 20
tmux -L "$S" send-keys -t "$E" "export TOKENBATON_HOME=$R/acc TOKENBATON_BATON_META=$H/board-web.json TOKENBATON_BATON_TMUX=\${TMUX%%,*} TOKENBATON_PROFILES=2 TOKENBATON_WAIT_MIN=120 TOKENBATON_WAIT_MAX=240; $R/bin/claude-go 1" Enter
P+=("$E")
A="${P[0]}" B="${P[1]}" C="${P[2]}" D="${P[3]}"
python3 - "$H/test-own-panes.json" "${P[@]}" <<'PY'
import json, sys
f, *ps = sys.argv[1:]
try: own = set(json.load(open(f)))
except (OSError, ValueError): own = set()
own.update(ps); json.dump(sorted(own), open(f, "w"))
PY
wpid() { tmux -L "$S" display -p -t "$1" '#{pane_pid}'; }
win() { local sh; sh="$(wpid "$1")"; for k in $(cat "/proc/$sh/task/$sh/children" 2>/dev/null) "$sh"; do
  grep -qE "$R/(new|old|old2)/tokenbaton|$R/bin/claude-go" "/proc/$k/cmdline" 2>/dev/null && { echo "$k"; return; }; done; }
claude_of() { local w="$1" k; for k in $(cat "/proc/$w/task/$w/children" 2>/dev/null); do [[ -e "$R/home/.claude/sessions/$k.json" ]] && { echo "$k"; return; }; done; }
sess() { api /api/sessions | python3 -c '
import json, sys
j = json.load(sys.stdin)
s = next((x for x in j["sessions"] if x["id"] == sys.argv[1]), None)
print(json.dumps(s and {"state": s["state"], "options": [o[0] for o in s["options"]], "job": s["job"], "why": s.get("tbwhy", "")}))' "$1"; }
field() { sess "$1" | python3 -c 'import json,sys; d=json.load(sys.stdin); print((d or {}).get(sys.argv[1], "-"))' "$2"; }
cap() { tmux -L "$S" capture-pane -p -t "$1"; }
launched() { grep -c "^$1 " "$R/launches" 2>/dev/null; }

W=() SID=()
for p in "${P[@]}"; do waitfor '[[ -n "$(win '"$p"')" && -n "$(claude_of "$(win '"$p"')")" ]]' 80; W+=("$(win "$p")"); done
for i in 0 1 2 3 4; do waitfor '[[ -s "$R/acc/go.'"${W[$i]}"'.session" ]]' 40; SID+=("$(cat "$R/acc/go.${W[$i]}.session")"); done
ok '[[ ${#W[@]} == 5 && -n "${SID[0]}" && -n "${SID[4]}" ]]' "five windows run their stand-in Claude on account 1"
ok '! grep -q claim_session "/proc/${W[4]}/fd/255"' "E runs tokenbaton from before claim_session"
for p in "$B" "$D"; do api /api/archive "{\"id\": \"$p\", \"on\": true}" > /dev/null; done
ok 'waitfor "grep -q archived $H/board-web.json" 20' "B and D are archived in baton"

# ── both accounts full; every window is moved off account 1 the way the watcher does it ──
reset2=$(( $(date +%s) + 40 ))
echo "100 $reset2 50 $far $now" > "$R/acc/live.2"
echo "100 $far 100 $far $now" > "$R/acc/live.1"
for n in 1 2; do echo "100 $now" > "$R/acc/used.$n"; touch -d "+2 hour" "$R/acc/used.$n"; done
for i in 0 1 2 3 4; do
  echo "1 100 idle" > "$R/acc/go.${W[$i]}.auto"; kill -USR1 "${W[$i]}"; kill -TERM "$(claude_of "${W[$i]}")"
done
ok 'waitfor "cap $A | grep -q \"waiting for an account with room\"" 60' "A: no room, it waits by itself (no Enter prompt)"
ok '! cap $A | grep -q "\[Enter\] continue"' "A shows no Enter prompt"
ok 'waitfor "cap $B | grep -q \"stays parked on no account\"" 60' "B (archived): parked on no account"
ok 'waitfor "cap $C | grep -q \"q to quit: *\$\" && cap $D | grep -q \"q to quit: *\$\"" 60' "C and D (old code) sit on the old Enter prompt"
ok 'waitfor "[[ \$(field $A state)/\$(field $A why) == ask/waiting ]]" 60' "baton: A needs you (waiting), with Enter and q"
ok '[[ "$(field "$A" options)" == "['"'"'Enter'"'"', '"'"'q'"'"']" && "$(field "$A" job)" == "" ]]' "…its options Enter and q, not 'waiting on its own job'"
ok 'waitfor "[[ \$(field $B state)/\$(field $B why) == idle/parked ]]" 40' "baton: B is parked (your move, not needs you)"
ok 'waitfor "[[ \$(field $C why) == limit ]]" 40' "baton: C is on the old prompt after a limit"
ok 'waitfor "[[ \$(field $E why) == limit ]]" 40' "baton: E (pre-12-08 code) is on its prompt after a limit"
rm "$R/bin/claude-go"; ln -s "$R/new/tokenbaton" "$R/bin/claude-go"    # claude-go now runs the current code
sleep 12
ok '[[ "$(launched "$A")$(launched "$B")$(launched "$C")$(launched "$D")$(launched "$E")" == 11111 ]]' "both accounts full: nothing resumed anywhere ($(cut -d' ' -f1,2 "$R/launches" | tr '\n' ' '))"

# ── account 2's 5-hour window resets at $reset2 (the back-off alone would wait 120 s) ──
ok 'waitfor "[[ \$(launched $A) == 2 ]]" 480' "A resumes by itself once account 2 resets"
ok '(( $(date +%s) - reset2 < 90 ))' "…at the reset, not after its back-off ($(( $(date +%s) - reset2 )) s after it; back-off 120 s)"
ok 'grep -q "^$A 2 .*--resume ${SID[0]}" "$R/launches"' "…the same conversation, on account 2"
ok '[[ ! -s "$R/out/${A#%}" ]]' "…no key was pressed in A"
ok 'python3 -c "
import json, sys
r = [json.loads(l) for l in open(\"$R/acc/switches.jsonl\")]
a = [x for x in r if x[\"sid\"] == \"${SID[0]}\"]
sys.exit(0 if a and a[-1][\"auto\"] and a[-1][\"to\"] == \"2\" and a[-1][\"waited\"] > 0 and not a[-1].get(\"by\") else 1)"' "…switches.jsonl logs it: auto, to 2, after waiting"
ok 'waitfor "[[ \$(launched $C) == 2 ]]" 120' "C (old code): baton presses Enter for it once account 2 has room; it resumes"
ok 'grep -q "^$C 2 .*--resume ${SID[2]}" "$R/launches"' "…the same conversation, on account 2"
ok 'python3 -c "
import json, sys
r = [json.loads(l) for l in open(\"$R/acc/switches.jsonl\")]
sys.exit(0 if any(x.get(\"by\") == \"baton\" and x[\"to\"] == \"2\" and \"${SID[2]}\".startswith(x[\"sid\"]) for x in r) else 1)"' "…switches.jsonl logs it (auto, by baton)"
ok 'waitfor "[[ \$(launched $E) == 2 ]]" 120' "E (pre-12-08 code): baton quits it and resumes it with the current claude-go once account 2 has room"
ok 'grep -q "^$E 2 .*--resume ${SID[4]}" "$R/launches"' "…the same conversation, on account 2"
ok 'python3 -c "
import json, sys
o = [json.loads(l) for l in open(\"$R/home/.claude/projects/p/${SID[4]}.jsonl\") if \"session-owner\" in l]
sys.exit(0 if o and o[-1][\"accountUuid\"] == \"acct-2\" else 1)"' "…claimed for account 2 first (session-owner), so Claude Code would not stop on 'belongs to another account'"
ok 'tr "\0" " " < /proc/$(win $E)/cmdline | grep -q "$R/bin/claude-go --resume ${SID[4]}" && grep -q claim_session /proc/$(win $E)/fd/255' "…its window now runs the current code"
ok 'python3 -c "
import json, sys
r = [json.loads(l) for l in open(\"$R/acc/switches.jsonl\")]
sys.exit(0 if any(x.get(\"by\") == \"baton\" and x.get(\"relaunched\") and \"${SID[4]}\".startswith(x[\"sid\"]) for x in r) else 1)"' "…switches.jsonl logs it (by baton, relaunched)"
[[ $fails -gt 0 ]] && { echo "launches:"; cat "$R/launches"; echo "E transcript owners:"; grep -h session-owner "$R/home/.claude/projects/p/${SID[4]}.jsonl"; }
sleep 8
ok '[[ "$(launched "$B")$(launched "$D")" == 11 ]]' "B and D (archived) stay parked on no account"
ok 'cap $B | grep -q "stays parked" && cap $D | grep -q "q to quit: *$"' "…still on their lines"
api /api/archive "{\"id\": \"$B\", \"on\": false}" > /dev/null
ok 'waitfor "[[ \$(launched $B) == 2 ]]" 360' "B unarchived: it resumes by itself"
ok '[[ "$(launched "$D")" == 1 ]]' "D, still archived, still parked"


echo; [[ $fails -eq 0 ]] && echo "autoswitch e2e: all passed" || echo "autoswitch e2e: $fails failed"
exit $((fails > 0))
