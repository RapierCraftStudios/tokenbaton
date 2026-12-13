#!/usr/bin/env bash
# The window's watcher (bin/tokenbaton watch): idle and active paths.
#  - active: it follows its own Claude's record (a /resume or /clear is in go.<pid>.session within a tick) and
#    reads only that record, not the registry; its 5 s usage check runs no external command.
#  - idle ([Enter] continue, no Claude): it blocks on the wake pipe, with no wakeups at all, and
#    is woken by the next launch, then follows the new Claude.
#  - it ends with its window; `tokenbaton rewatch <pid>` gives a window started on the old code
#    (git show origin/main~N) a --watch-for watcher in place of its 1 s poller.
# No network and no real claude (a fake tokenbaton-profile stands in), state in a temp dir.
#   bash tests/wrapper-watch/unit.sh            OLD_REV=<rev> picks the old code for the rewatch test (default: none, skipped)
# Wakeup/fork counts are exact only where bash has its sleep/stat loadables (/usr/lib/bash); elsewhere they are skipped.
set -uo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
pass=0 fail=0 skip=0
T="$(mktemp -d)"
W="" FIFO="$T/tty"
cleanup() {
  [[ -n "$W" ]] && { pkill -P "$W" 2>/dev/null; kill "$W" 2>/dev/null; }
  [[ -n "${OW:-}" ]] && { pkill -P "$OW" 2>/dev/null; kill "$OW" 2>/dev/null; }
  pkill -f "$T/" 2>/dev/null; exec 7>&- 2>/dev/null; [[ -n "${KEEP:-}" ]] && echo "kept $T" || rm -rf "$T"
}
trap cleanup EXIT
check() { if eval "$2"; then pass=$((pass + 1)); echo "ok   - $1"; else fail=$((fail + 1)); echo "FAIL - $1"; sed 's/^/       out: /' "$T/out" 2>/dev/null | tail -5; fi; }
skipped() { skip=$((skip + 1)); echo "skip - $1"; }
waitfor() { local i; for (( i = 0; i < ${2:-50}; i++ )); do eval "$1" && return 0; sleep 0.1; done; return 1; }
LOADABLES=""; [[ -e /usr/lib/bash/sleep && -e /usr/lib/bash/stat ]] && LOADABLES=1

mkdir -p "$T/bin" "$T/shim" "$T/home/.claude/projects/p" "$T/home/.claude/sessions" "$T/acc"
cp "$REPO/bin/tokenbaton" "$T/bin/tokenbaton"
printf '#!/bin/sh\n' > "$T/bin/tokenbaton-statusline"
# Fake Claude: writes its record in the shared registry (status from $T/status), then waits to be killed.
cat > "$T/bin/tokenbaton-profile" <<'SH'
#!/usr/bin/env bash
n="$1"; shift
echo "$n $*" >> "$TB_TEST/launches"
sid="" prev=""
for a in "$@"; do [[ "$prev" == --session-id || "$prev" == --resume ]] && sid="$a"; prev="$a"; done
[[ -n "$sid" ]] && echo '{"type":"user"}' >> "$HOME/.claude/projects/p/$sid.jsonl"
export CLAUDE_CONFIG_DIR="$HOME/.claude-$n"
printf '{"pid":%s,"sessionId":"%s","startedAt":%s,"status":"idle"}' "$$" "$sid" "$(( $(date +%s) * 1000 ))" \
  > "$HOME/.claude/sessions/$$.json"
trap 'rm -f "$HOME/.claude/sessions/$$.json"; exit 0' TERM
while :; do sleep 1; done
SH
chmod +x "$T/bin/"*
# Shims log every external command the watcher could run in its hot path.
for c in date find tail grep cat ls; do
  printf '#!/bin/sh\necho "%s $*" >> "%s/shim.log"\nexec /usr/bin/%s "$@"\n' "$c" "$T" "$c" > "$T/shim/$c"; chmod +x "$T/shim/$c"
done
now="$(date +%s)"; far=$(( now + 3600 ))
for n in 1 2; do
  mkdir -p "$T/home/.claude-$n"; ln -s ../.claude/sessions "$T/home/.claude-$n/sessions"
  echo '{"claudeAiOauth":{"refreshToken":"r"}}' > "$T/home/.claude-$n/.credentials.json"
  echo "10 $far 0 $far $now" > "$T/acc/live.$n"
  echo "10 $now" > "$T/acc/used.$n"; touch -d "+1 hour" "$T/acc/used.$n"   # fresh endpoint cache: no fetch
done
# 174 other sessions' records, for live pids that aren't this window's (the old watcher read them all every second).
i=0; for p in /proc/[0-9]*; do p="${p#/proc/}"; (( i++ < 174 )) || break
  echo "{\"pid\":$p,\"sessionId\":\"other-$p\",\"status\":\"busy\"}" > "$T/home/.claude/sessions/$p.json"; done

# The watcher of window $1: its child that runs the same script and isn't the Claude.
watcher_of() { local k; for k in $(cat "/proc/$1/task/$1/children" 2>/dev/null); do
  [[ -e "$T/home/.claude/sessions/$k.json" ]] || { echo "$k"; return; }; done; }
claude_of() { local k; for k in $(cat "/proc/$1/task/$1/children" 2>/dev/null); do
  [[ -e "$T/home/.claude/sessions/$k.json" ]] && { echo "$k"; return; }; done; }
vcs() { awk '/^voluntary_ctxt_switches/{print $2}' "/proc/$1/status" 2>/dev/null; }
setsid_rec() {   # rewrite Claude $1's record with session $2 (what /resume or /clear does)
  local f="$T/home/.claude/sessions/$1.json"; sed -i "s/\"sessionId\":\"[^\"]*\"/\"sessionId\":\"$2\"/" "$f"
  echo '{"type":"user"}' >> "$T/home/.claude/projects/p/$2.jsonl"
}
start() {   # start a window (script $1) on account 1 with the tty fifo as its input; sets W
  rm -f "$FIFO"; mkfifo "$FIFO"
  ( cd "$T/bin" && exec env -u CLAUDE_CONFIG_DIR -u TMUX -u TMUX_PANE HOME="$T/home" TOKENBATON_HOME="$T/acc" TB_TEST="$T" \
      PATH="$T/shim:$PATH" TOKENBATON_PROFILES=2 TOKENBATON_START=last "$1" 1 < "$FIFO" > "$T/out" 2>&1 ) &
  W=$!; exec 7> "$FIFO"
}

# ── active path ──
start ./tokenbaton
waitfor '[[ -n "$(claude_of $W)" && -s "$T/acc/go.$W.session" ]]' 100
C1="$(claude_of "$W")"; WT="$(watcher_of "$W")"; S1="$(cat "$T/acc/go.$W.session")"
check "the window launched Claude pinned to a session id" '[[ -n "$C1" && -n "$S1" ]] && grep -q -- "--session-id $S1" "$T/launches"'
check "the watcher records its pid" 'waitfor "[[ \"\$(cat $T/acc/go.$W.watcher 2>/dev/null)\" == $WT ]]" 30'
check "the watcher writes the Claude's start time" 'waitfor "[[ -s $T/acc/go.$W.started ]]" 40'
setsid_rec "$C1" s2-resumed
check "a /resume is followed within a tick (2 s)" 'waitfor "[[ \"\$(cat $T/acc/go.$W.session)\" == s2-resumed ]]" 35'
if [[ -n "$LOADABLES" ]]; then
  sleep 6; : > "$T/shim.log"; v0="$(vcs "$WT")"; sleep 10; v1="$(vcs "$WT")"
  check "active: about one wakeup per 2 s tick over 10 s ($((v1 - v0)); the old watcher: 10 + ~30 for its forks)" '(( v1 - v0 >= 3 && v1 - v0 <= 7 ))'
  check "active: its usage checks ran no external command" '[[ ! -s "$T/shim.log" ]]'
else
  skipped "active wakeup/fork counts (no bash loadables here)"
fi

# ── idle path: Claude exits, the window waits at [Enter] continue ──
kill -TERM "$C1"
check "Claude has exited; the window waits at its prompt" 'waitfor "[[ -z \"\$(claude_of $W)\" ]]" 50'
check "the watcher is still there" 'kill -0 "$WT" 2>/dev/null'
sleep 3   # past its last 2 s tick, which sees Claude gone
if [[ -n "$LOADABLES" ]]; then
  v0="$(vcs "$WT")"; c0="$(awk '{print $14+$15+$16+$17}' "/proc/$WT/stat")"; sleep 8; v1="$(vcs "$WT")"; c1="$(awk '{print $14+$15+$16+$17}' "/proc/$WT/stat")"
  check "idle: no wakeups at all in 8 s ($((v1 - v0)))" '(( v1 - v0 == 0 ))'
  check "idle: no CPU time" '(( c1 == c0 ))'
fi
check "idle: blocked reading the wake pipe (its stdin)" '[[ "$(cat /proc/$WT/wchan)" =~ pipe|read|poll|select ]] && [[ "$(readlink /proc/$WT/fd/0)" == pipe:* ]]'

# ── wake: Enter relaunches on account 2, and the watcher follows the new Claude ──
echo >&7
check "Enter resumes the session on the next account" 'waitfor "grep -q \"^2 .*--resume s2-resumed\" $T/launches" 50'
waitfor '[[ -n "$(claude_of $W)" ]]' 50; C2="$(claude_of "$W")"
check "the same watcher carries on" '[[ "$(watcher_of "$W")" == "$WT" ]]'
setsid_rec "$C2" s3-cleared
check "the new Claude's /clear is followed" 'waitfor "[[ \"\$(cat $T/acc/go.$W.session)\" == s3-cleared ]]" 35'

# ── the window ends: so does its watcher ──
kill -TERM "$C2"; waitfor '[[ -z "$(claude_of $W)" ]]' 50; sleep 0.5; echo q >&7
check "the window quits on q" 'waitfor "! kill -0 $W 2>/dev/null" 50'
check "its watcher ends with it" 'waitfor "! kill -0 $WT 2>/dev/null" 30'
check "and its state files are gone" '! ls "$T/acc"/go.$W.* >/dev/null 2>&1'
exec 7>&-; W=""

# ── rewatch: a window started on older code ──
mkdir -p "$T/old"
if [[ -n "${OLD_REV:-}" ]] && git -C "$REPO" show "$OLD_REV:bin/tokenbaton" > "$T/old/tokenbaton" 2>/dev/null; then
  chmod +x "$T/old/tokenbaton"; ln -s ../bin/tokenbaton-profile ../bin/tokenbaton-statusline "$T/old/"
  start ../old/tokenbaton; OW=$W
  waitfor '[[ -n "$(claude_of $OW)" && -s "$T/acc/go.$OW.session" ]]' 100
  OWT="$(watcher_of "$OW")"
  check "old window: its 1 s watcher is running" '[[ -n "$OWT" ]] && kill -0 "$OWT"'
  dry="$(cd "$T/bin" && HOME="$T/home" ./tokenbaton rewatch --dry-run 2>&1)"
  check "rewatch --dry-run scans every process without error and finds the old window" 'grep -qx "would rewatch $OW" <<< "$dry" && [[ "$dry" != *"unbound"* && "$dry" == *"would start new watchers"* ]]'
  check "  ...and changes nothing" 'kill -0 "$OWT"'
  out="$(cd "$T/bin" && HOME="$T/home" ./tokenbaton rewatch "$OW")"
  check "rewatch reports one window" '[[ "$out" == *"1 window"* ]]'
  check "rewatch stopped the old watcher" 'waitfor "! kill -0 $OWT 2>/dev/null" 30'
  NW=""; waitfor 'NW="$(pgrep -f -- "--watch-for $OW\$")"; [[ -n "$NW" ]]' 30
  check "a --watch-for watcher runs in its place" '[[ -n "$NW" ]]'
  check "it records itself" 'waitfor "[[ \"\$(cat $T/acc/go.$OW.watcher 2>/dev/null)\" == $NW ]]" 30'
  check "a second rewatch leaves it alone" '[[ "$(cd "$T/bin" && HOME="$T/home" ./tokenbaton rewatch "$OW")" == *"0 window"* ]]'
  setsid_rec "$(claude_of "$OW")" s4-new
  check "it follows the old window's /resume" 'waitfor "[[ \"\$(cat $T/acc/go.$OW.session)\" == s4-new ]]" 35'
  kill -TERM "$(claude_of "$OW")"; waitfor '[[ -z "$(claude_of $OW)" ]]' 50; sleep 0.5
  check "the old window's prompt resumes what the new watcher followed" 'echo >&7; waitfor "grep -q \"^2 .*--resume s4-new\" $T/launches" 50'
  waitfor '[[ -n "$(claude_of $OW)" ]]' 50; kill -TERM "$(claude_of "$OW")"; waitfor '[[ -z "$(claude_of $OW)" ]]' 50; sleep 0.5; echo q >&7
  check "old window quits" 'waitfor "! kill -0 $OW 2>/dev/null" 50'
  check "the --watch-for watcher ends within its 10 s look" 'waitfor "! kill -0 $NW 2>/dev/null" 130'
  OW=""
else
  skipped "rewatch (set OLD_REV to an older revision)"
fi

echo "wrapper-watch: $pass passed, $fail failed, $skip skipped"
(( fail == 0 ))
