#!/usr/bin/env bash
# Regression tests: auto-switch must not depend on tokenbaton's per-window state
# files. A window whose go.<pid>.profile / .session / .started went missing, or
# that can't write go.<pid>.auto (full disk), still moves a conversation off a
# full account onto one with room, instead of falling back to the manual prompt.
#
# No network and no real claude: a fake tokenbaton-profile stands in for Claude
# Code, writing the session record tokenbaton watches, and usage comes from the
# status-line files (live.N).
#   bash tests/state-failsafe.sh
set -uo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
pass=0 fail=0

setup() {
  T="$(mktemp -d)"
  mkdir -p "$T/bin" "$T/home/.claude/projects/p" "$T/acc"
  cp "$REPO/bin/tokenbaton" "$T/bin/tokenbaton"
  ln -s tokenbaton "$T/bin/claude-go"
  printf '#!/bin/sh\n' > "$T/bin/tokenbaton-statusline"
  cat > "$T/bin/tokenbaton-profile" <<'SH'
#!/usr/bin/env bash
# Fake: log the launch, apply the test's hooks, then act as Claude Code.
n="$1"; shift
acc="$TOKENBATON_HOME" w="$PPID"
echo "$n $*" >> "$TB_TEST/launches"
sid="" prev=""
for a in "$@"; do [[ "$prev" == --session-id || "$prev" == --resume ]] && sid="$a"; prev="$a"; done
[[ -n "$sid" ]] && echo '{"type":"user"}' >> "$HOME/.claude/projects/p/$sid.jsonl"
# TB_LIMIT: account 1's last reply is the usage-limit error (as when Claude
# Code shows its limit dialog).
[[ -n "$sid" && -n "${TB_LIMIT:-}" && "$n" == 1 ]] \
  && echo '{"type":"assistant","error":"rate_limit"}' >> "$HOME/.claude/projects/p/$sid.jsonl"
if [[ "$n" == 1 ]]; then
  [[ -n "${TB_RM:-}" ]] && for x in $TB_RM; do rm -f "$acc/go.$w.$x"; done
  [[ -n "${TB_SWEEP:-}" ]] && "$TB_TEST/bin/tokenbaton" --pick > /dev/null 2>&1
  ls "$acc" > "$TB_TEST/after-hooks"
  [[ -n "${TB_READONLY:-}" ]] && chmod a-w "$acc"
fi
dir="$HOME/.claude-$n"; reg="$dir/sessions"
# TB_SHARED: records go to the shared registry, as with real tokenbaton-profile;
# the account is then known only from the process's CLAUDE_CONFIG_DIR.
[[ -n "${TB_SHARED:-}" ]] && { reg="$HOME/.claude/sessions"; export CLAUDE_CONFIG_DIR="$dir"; }
mkdir -p "$reg"
printf '{"sessionId":"%s","startedAt":%s,"status":"%s"}' \
  "$sid" "$(( $(date +%s) * 1000 ))" "${TB_STATUS:-idle}" > "$reg/$$.json"
[[ "$n" == 1 ]] && exec sleep 60
exit 0
SH
  chmod +x "$T/bin/"*
  local now far; now="$(date +%s)"; far=$(( now + 3600 ))
  for n in 1 2; do
    mkdir -p "$T/home/.claude-$n"
    echo '{"claudeAiOauth":{"refreshToken":"r"}}' > "$T/home/.claude-$n/.credentials.json"
  done
  echo "100 $far 0 $far $now" > "$T/acc/live.1"
  echo "${ROOM2:-0} $far 0 $far $now" > "$T/acc/live.2"
  echo 1 > "$T/acc/current"
}

# Seed the usage endpoint's cache for account $1: "<percent> <fetched at>". Its
# mtime is now, so tokenbaton reuses it instead of fetching.
endpoint() { echo "$2 $3" > "$T/acc/used.$1"; }

# Start a window on account 1 through $1 (tokenbaton or claude-go) and wait for
# it to end: it ends after relaunching on account 2, or is stopped after $2 seconds.
run() {
  local cmd="$1" limit="${2:-20}" pid i
  # Relative path: the window's command line is just ./<cmd>, whatever $T is.
  ( cd "$T/bin" && exec env -u CLAUDE_CONFIG_DIR HOME="$T/home" TOKENBATON_HOME="$T/acc" \
      TB_TEST="$T" TOKENBATON_PROFILES=2 TOKENBATON_CHECK_EVERY=1 \
      "./$cmd" 1 < /dev/null > "$T/out" 2>&1 ) &
  pid=$!
  for (( i = 0; i < limit * 10; i++ )); do kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done
  if kill -0 "$pid" 2>/dev/null; then
    pkill -P "$pid" 2>/dev/null; kill "$pid" 2>/dev/null
  fi
  wait "$pid" 2>/dev/null
  chmod -R u+w "$T/acc" 2>/dev/null
}

teardown() { chmod -R u+w "$T" 2>/dev/null; rm -rf "$T"; }

check() {
  if eval "$2"; then pass=$((pass + 1)); echo "ok   - $1"
  else
    fail=$((fail + 1)); echo "FAIL - $1"
    sed 's/^/       launches: /' "$T/launches" 2>/dev/null
    sed 's/^/       out: /' "$T/out" 2>/dev/null
  fi
}

# The window was started with --session-id <id>; it must resume that id on account 2.
switched() {
  local sid
  sid="$(sed -n '1s/.*--session-id \([^ ]*\).*/\1/p' "$T/launches")"
  [[ -n "$sid" ]] && grep -q "^2 .*--resume $sid\$" "$T/launches" \
    && grep -q 'switching .* automatically' "$T/out" \
    && ! grep -q 'on next account, q to quit' "$T/out"
}

# --- tests ---------------------------------------------------------------

setup; run tokenbaton
check "baseline: full account switches automatically" switched
teardown

setup; TB_RM="profile session started" run tokenbaton
check "missing profile/session/started files: still switches the same conversation" switched
teardown

setup; TB_RM=profile TB_READONLY=1 run tokenbaton
check "state dir unwritable (no auto file can be written): still switches" switched
check "  ...and says so without a usage figure" "grep -q 'account 1 is at its usage limit' '$T/out'"
teardown

setup; TB_SWEEP=1 run claude-go
check "another window's start-up sweep keeps a live claude-go window's state" \
  "grep -q '^go\.[0-9]*\.profile\$' '$T/after-hooks'"
check "  ...and that window still switches" switched
teardown

setup; TB_SHARED=1 run tokenbaton
check "shared session registry: account read from the process, still switches" switched
teardown

setup; TB_SHARED=1 TB_RM=profile run tokenbaton
check "shared registry with the profile file gone: still switches" switched
teardown

setup; touch "$T/acc/go.999999999.profile" "$T/acc/go.999999999.auto"; run tokenbaton
check "a dead window's leftover files are removed" "[[ ! -e '$T/acc/go.999999999.profile' && ! -e '$T/acc/go.999999999.auto' ]]"
teardown

setup; TB_STATUS=busy TB_RM=profile run tokenbaton 4
check "a busy Claude is never closed, state files or not" "! grep -q '^2 ' '$T/launches'"
teardown

# Claude Code's limit dialog ("What do you want to do?") leaves the window
# "waiting", not "idle"; it must still switch. Any other dialog must not.
setup; TB_STATUS=waiting TB_LIMIT=1 run tokenbaton
check "limit dialog open (status waiting, last reply rate_limit): switches and continues" \
  'sid="$(sed -n "1s/.*--session-id \([^ ]*\).*/\1/p" "$T/launches")"
   [[ -n $sid ]] && grep -q "^2 .*--resume $sid continue\$" "$T/launches" \
     && grep -q "switching .* automatically" "$T/out"'
check "  ...and the switch is logged for baton (switches.jsonl: from 1 to 2, automatic)" \
  'python3 -c "import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; sys.exit(0 if (r[\"from\"], r[\"to\"], r[\"auto\"]) == (\"1\", \"2\", True) and r[\"sid\"] else 1)" "$T/acc/switches.jsonl"'
teardown

setup; TB_STATUS=waiting TB_RM=profile run tokenbaton 4
check "another dialog open (waiting, no limit error): never closed" "! grep -q '^2 ' '$T/launches'"
teardown

ROOM2=100 setup; TB_RM=profile run tokenbaton 4
check "no switch when no other account has room" "! grep -q '^2 ' '$T/launches'"
teardown

# Usage: the status line sees only the 5-hour and weekly windows. A fresh low
# figure there must not hide another limit the endpoint reports as full.
setup; now="$(date +%s)"; far=$(( now + 3600 ))
echo "35 $far 0 $far $now" > "$T/acc/live.1"; endpoint 1 100 "$now"
run tokenbaton
check "endpoint at 100% wins over a fresh 35% status line: switches" switched
teardown

setup; now="$(date +%s)"; far=$(( now + 3600 ))
echo "35 $far 0 $far $now" > "$T/acc/live.1"; endpoint 1 40 "$now"
run tokenbaton 4
check "both figures below the threshold: no switch" "! grep -q '^2 ' '$T/launches'"
teardown

# An endpoint figure fetched before a reset the status line has seen is stale:
# account 2's 100% from before its reset must not block the switch to it.
setup; now="$(date +%s)"
echo "100 $(( now - 60 )) 0 0 $now" > "$T/acc/live.2"; endpoint 2 100 $(( now - 120 ))
run tokenbaton
check "endpoint figure from before a passed reset is ignored: switches" switched
teardown

# ...but one fetched after that reset still counts.
setup; now="$(date +%s)"
echo "100 $(( now - 60 )) 0 0 $now" > "$T/acc/live.2"; endpoint 2 100 $(( now - 30 ))
run tokenbaton 4
check "endpoint figure from after the reset still counts: no switch" "! grep -q '^2 ' '$T/launches'"
teardown

echo "$pass passed, $fail failed"
(( fail == 0 ))
