#!/usr/bin/env bash
# An account whose login ended moves its sessions like a full account does, with no human step, end to end, on a test
# baton of its own (unit tokenbaton-board-test-loginsw, port 7507, tmux -L baton-test-loginsw). Scratch HOME and state
# dir (never the real logins, sessions or tmux server). Stand-in accounts 1-3; a stand-in Claude on an account marked
# 'refuses' draws Claude Code's "Login expired · Select login method" dialog (tests/login-switch/fake-login.py, as on
# 2026-12-20 20:42) and logs every key it is sent; on any other account it sits idle (tests/decisions/fake-idle.py).
#   A  this checkout's bin/tokenbaton on account 1 (refuses, credentials still look fine): its own watcher moves the
#      conversation off it with 'continue', claimed for the new account; account 1 counts as logged out from then on
#   B  the wrapper live windows run (TB_OLD_REF), same screen: its watcher can't see it; baton's backstop moves it
#      (auto file, SIGUSR1, Claude stopped), and once the old code has resumed it there, idle, baton sends 'continue'
#   C  this checkout on account 3, idle; account 3's login then ends (refresh token past its end): moved at this idle
#      point, before any turn reaches the screen, with nothing typed
#   D  `tokenbaton 3` after that: starts on an account with a login, not on 3
# Nothing is ever chosen on the login screen (no key reaches it) and no login is started.
#   tests/login-switch/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
ROOT="$PWD"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-loginsw TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-loginsw"
export TOKENBATON_TEST_TMUX=baton-test-loginsw TOKENBATON_TEST_OWNER="${TOKENBATON_TEST_OWNER:-login-switch e2e}" TOKENBATON_TEST_HOURS=1
export TOKENBATON_TEST_LOCK="$HOME/.cache/tokenbaton-board-test-loginsw.lock" TOKENBATON_TEST_FRONT=7508 TOKENBATON_TEST_HTTPS_PORT=7509
export TOKENBATON_TEST_LIMIT=1 TOKENBATON_LIMIT_GRACE_S=15 TOKENBATON_LIMIT_RETRY_S=5 TOKENBATON_LOGIN_NUDGE_S=3
PORT="${LOGINSW_PORT:-7507}" H="$TOKENBATON_TEST_HOME" S=baton-test-loginsw
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
R="$(mktemp -d "$HOME/.cache/loginsw-e2e-XXXXXX")"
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

# ── the windows' code: this checkout's tokenbaton and the one live windows run; a stand-in profile ──
mkdir -p "$R/new" "$R/old" "$R/home/.claude/sessions" "$R/home/.claude/projects/p" "$R/acc" "$R/out" "$R/keys"
cp bin/tokenbaton "$R/new/tokenbaton"; git show "${TB_OLD_REF:-418d49c}:bin/tokenbaton" > "$R/old/tokenbaton"
for d in new old; do
  printf '#!/bin/sh\n' > "$R/$d/tokenbaton-statusline"
  cat > "$R/$d/tokenbaton-profile" <<SH
#!/usr/bin/env bash
n="\$1"; shift; sid="" prev=""
for a in "\$@"; do [[ "\$prev" == --session-id || "\$prev" == --resume ]] && sid="\$a"; prev="\$a"; done
echo "\${TMUX_PANE} \$n \$*" >> "$R/launches"
tx="\$HOME/.claude/projects/p/\$sid.jsonl"; touch "\$tx"
[[ " \$* " == *" --session-id "* ]] && echo "{\"type\":\"session-owner\",\"accountUuid\":\"acct-\$n\",\"via\":\"login\"}" >> "\$tx"
export CLAUDE_CONFIG_DIR="\$HOME/.claude-\$n"
printf '{"pid":%s,"sessionId":"%s","startedAt":%s,"status":"idle"}' "\$\$" "\$sid" "\$(( \$(date +%s) * 1000 ))" > "\$HOME/.claude/sessions/\$\$.json"
export FAKE_SID="\$sid" FAKE_OUT="$R/out/\${TMUX_PANE#%}" FAKE_KEYS="$R/keys/\${TMUX_PANE#%}" FAKE_TX="\$tx"
[[ -e "\$HOME/.claude-\$n/refuses" ]] && exec python3 "$ROOT/tests/login-switch/fake-login.py"
exec python3 "$ROOT/tests/decisions/fake-idle.py"
SH
  chmod +x "$R/$d/"*
done
now="$(date +%s)"; far=$(( now + 3600 )); fut=$(( (now + 20 * 86400) * 1000 ))
for n in 1 2 3; do
  mkdir -p "$R/home/.claude-$n"; ln -s ../.claude/sessions "$R/home/.claude-$n/sessions"
  echo "{\"claudeAiOauth\":{\"refreshToken\":\"r$n\",\"refreshTokenExpiresAt\":$fut}}" > "$R/home/.claude-$n/.credentials.json"
  echo "{\"oauthAccount\":{\"accountUuid\":\"acct-$n\",\"organizationUuid\":\"org-1\"}}" > "$R/home/.claude-$n/.claude.json"
  echo "10 $far 10 $far $now" > "$R/acc/live.$n"; echo "10 $now" > "$R/acc/used.$n"; touch -d "+2 hour" "$R/acc/used.$n"
done
touch -d "-1 minute" "$R/home/.claude-"*/.credentials.json
touch "$R/home/.claude-1/refuses"          # account 1: Claude Code's login is refused there (its files still look fine)
ln -s "$H/panes" "$R/acc/panes"
ENV="TOKENBATON_HOME=$R/acc TOKENBATON_BATON_META=$H/board-web.json TOKENBATON_BATON_TMUX=\${TMUX%%,*} TOKENBATON_PROFILES=3 TOKENBATON_WAIT_MIN=120"
win_new() { tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -e "HOME=$R/home" -e "TOKENBATON_HOME=$H" "$ENV $1; sleep 600"; }
own() { python3 - "$H/test-own-panes.json" "$@" <<'PY'
import json, sys
f, *ps = sys.argv[1:]
try: own = set(json.load(open(f)))
except (OSError, ValueError): own = set()
own.update(ps); json.dump(sorted(own), open(f, "w"))
PY
}
wpid() { tmux -L "$S" display -p -t "$1" '#{pane_pid}'; }
win() { local sh; sh="$(wpid "$1")"; for k in $(cat "/proc/$sh/task/$sh/children" 2>/dev/null) "$sh"; do
  grep -qE "$R/(new|old)/tokenbaton" "/proc/$k/cmdline" 2>/dev/null && { echo "$k"; return; }; done; }
claude_of() { local w="$1" k; for k in $(cat "/proc/$w/task/$w/children" 2>/dev/null); do [[ -e "$R/home/.claude/sessions/$k.json" ]] && { echo "$k"; return; }; done; }
cap() { tmux -L "$S" capture-pane -p -t "$1"; }
launched() { grep -c "^$1 " "$R/launches" 2>/dev/null; }
launch_n() { grep "^$1 " "$R/launches" | sed -n "${2}p" | sed 's/--settings {.*}} //'; }
acct_of() { launch_n "$1" "$2" | cut -d' ' -f2; }

A="$(win_new "$R/new/tokenbaton 1")"
B="$(win_new "$R/old/tokenbaton 1")"
C="$(win_new "$R/new/tokenbaton 3")"
own "$A" "$B" "$C"
W=() SID=()
for p in "$A" "$B" "$C"; do waitfor '[[ -n "$(win '"$p"')" && -n "$(claude_of "$(win '"$p"')")" ]]' 80; W+=("$(win "$p")"); done
for i in 0 1 2; do waitfor '[[ -s "$R/acc/go.'"${W[$i]}"'.session" ]]' 40; SID+=("$(cat "$R/acc/go.${W[$i]}.session")"); done
ok '[[ ${#W[@]} == 3 && -n "${SID[0]}" && -n "${SID[1]}" && -n "${SID[2]}" ]]' "three windows started (A, B on account 1, C on 3)"
ok 'waitfor "cap $A | grep -q \"Select login method\" || [[ \$(launched $A) -ge 2 ]]" 40' "A's Claude stops on the login-expired dialog"

# ── A: the window's own watcher ──
ok 'waitfor "[[ \$(launched $A) -ge 2 ]]" 80' "A moves by itself"
ok '[[ "$(acct_of "$A" 2)" != 1 ]] && launch_n "$A" 2 | grep -q -- "--resume ${SID[0]} continue$"' "…the same conversation, on account $(acct_of "$A" 2), told to continue ($(launch_n "$A" 2))"
ok '[[ ! -s "$R/keys/${A#%}" ]]' "…no key was sent to the login screen (no method chosen, no login started)"
ok 'python3 -c "
import json, sys
o = [json.loads(l) for l in open(\"$R/home/.claude/projects/p/${SID[0]}.jsonl\") if \"session-owner\" in l]
sys.exit(0 if o and o[-1][\"accountUuid\"] == \"acct-$(acct_of "$A" 2)\" else 1)"' "…claimed for its new account first (no 'belongs to another account' stop)"
ok '[[ -e "$R/acc/login-dead.1" ]]' "account 1 is marked logged out (login-dead.1)"
ok 'python3 -c "
import json, sys
r = [json.loads(l) for l in open(\"$R/acc/switches.jsonl\")]
sys.exit(0 if any(x[\"sid\"] == \"${SID[0]}\" and x[\"auto\"] and x.get(\"why\") == \"login\" and x[\"from\"] == \"1\" for x in r) else 1)"' "…switches.jsonl logs it (auto, why login)"
ok 'TOKENBATON_HOME=$R/acc HOME=$R/home TOKENBATON_PROFILES=3 bin/tokenbaton --pick | grep -qvx 1' "--pick never offers account 1 now"

# ── B: old code; baton's backstop ──
ok 'waitfor "[[ \$(launched $B) -ge 2 ]]" 160' "B (live windows' code) is moved by baton's backstop"
ok '[[ "$(acct_of "$B" 2)" != 1 ]] && launch_n "$B" 2 | grep -q -- "--resume ${SID[1]}"' "…the same conversation, on account $(acct_of "$B" 2) ($(launch_n "$B" 2))"
ok '[[ ! -s "$R/keys/${B#%}" ]]' "…no key was sent to its login screen"
ok 'waitfor "grep -qx continue $R/out/${B#%} 2>/dev/null" 120' "…once it is idle there, baton sends 'continue' (the refused turn is answered)"
ok '[[ "$(grep -c . "$R/out/${B#%}")" == 1 ]]' "…once"
ok 'grep -q "\"kind\": \"login\"" "$H/baton-limit-switch.jsonl" 2>/dev/null || grep -q "\"kind\": \"login\"" "$R/acc/baton-limit-switch.jsonl" 2>/dev/null' "baton logs the move as a login move"

# ── C: proactive. Account 3's login ends while C sits idle on it ──
past=$(( ($(date +%s) - 30) * 1000 ))
echo "{\"claudeAiOauth\":{\"refreshToken\":\"r3\",\"refreshTokenExpiresAt\":$past}}" > "$R/home/.claude-3/.credentials.json"
ok 'waitfor "[[ \$(launched $C) -ge 2 ]]" 80' "C (idle on account 3 when its login ended) moves at that idle point"
ok '[[ "$(acct_of "$C" 2)" == 2 ]] && launch_n "$C" 2 | grep -q -- "--resume ${SID[2]}$"' "…to account 2 (1 refused, 3 ended), resumed with nothing typed ($(launch_n "$C" 2))"
ok '[[ ! -s "$R/out/${C#%}" ]]' "…no text sent into it"
ok '[[ ! -e "$R/acc/login-dead.2" ]]' "account 2, where conversations moved, is not marked: their old refusal predates its Claude"

# ── D: a new window asking for account 3 ──
D="$(win_new "$R/new/tokenbaton 3")"; own "$D"
ok 'waitfor "[[ \$(launched $D) -ge 1 ]]" 60' "D starts"
ok '[[ "$(acct_of "$D" 1)" == 2 ]]' "…on account 2, not on 3 whose login ended ($(launch_n "$D" 1))"
ok 'cap $D | grep -q "account 3.s login has ended"' "…and says why"

[[ $fails -gt 0 ]] && { echo "launches:"; cat "$R/launches"; echo "switches:"; cat "$R/acc/switches.jsonl" 2>/dev/null;
  echo "baton limit log:"; cat "$H/baton-limit-switch.jsonl" 2>/dev/null; echo "go.log:"; tail -20 "$R/acc/go.log" 2>/dev/null;
  for p in "$A" "$B" "$C"; do echo "== $p"; cap "$p" | tail -8; done; journalctl --user -u "$TOKENBATON_TEST_UNIT" --no-pager -n 30 | grep -i "limit\|login\|sendq" ; }
echo; [[ $fails -eq 0 ]] && echo "login-switch e2e: all passed" || echo "login-switch e2e: $fails failed"
exit $((fails > 0))
