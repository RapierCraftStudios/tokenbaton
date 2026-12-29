#!/usr/bin/env bash
# tokenbaton's own prompt in baton, end to end, on a test baton of its own (unit tokenbaton-board-test-tbprompt, port
# 7501, tmux -L baton-test-tbprompt). Two tmux windows run this checkout's bin/tokenbaton (copied, with a stand-in
# tokenbaton-profile whose "Claude" is tests/tb-prompt/fake-frame.py: the reported pane's last frame, a sub-agent
# running under its box). Reported 2026-12-15: a window sat 13 h on "[Enter] continue … q to quit" as 'waiting on its
# own job'. Checks:
#  - while the stand-ins run, baton reads them as 'waiting on its own job' (the frame alone, as before)
#  - their Claudes exit: both windows show the prompt; baton lists both as 'needs you' (not 'job'), options Enter / q,
#    and the Decisions tray has an item for each
#  - the page, in a real browser (tests/tb-prompt/page.mjs; on the test runner at nice 19 via tests/on-runner, LOCAL=1 here), lists
#    both under "Needs you" in Waiting with Enter and q buttons; a click on window A's Enter resumes the same
#    conversation on the next account (the real tokenbaton launches account 2 with --resume <its id>)
#  - q from baton (/api/key) ends window B; a key other than Enter or q is refused
#   tests/tb-prompt/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
ROOT="$PWD"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-tbprompt TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-tbprompt"
export TOKENBATON_TEST_TMUX=baton-test-tbprompt TOKENBATON_TEST_OWNER="${TOKENBATON_TEST_OWNER:-tb prompt e2e}" TOKENBATON_TEST_HOURS=1
export TOKENBATON_TEST_LOCK="$HOME/.cache/tokenbaton-board-test-tbprompt.lock" TOKENBATON_TEST_FRONT=7502 TOKENBATON_TEST_HTTPS_PORT=7503
PORT="${TBPROMPT_PORT:-7501}" H="$TOKENBATON_TEST_HOME" S=baton-test-tbprompt
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
R="$(mktemp -d "$HOME/.cache/tbprompt-e2e-XXXXXX")"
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

# ── the windows' code: this checkout's tokenbaton, a stand-in profile ──
mkdir -p "$R/bin" "$R/home/.claude/sessions" "$R/home/.claude/projects/p" "$R/acc"
cp bin/tokenbaton "$R/bin/tokenbaton"; printf '#!/bin/sh\n' > "$R/bin/tokenbaton-statusline"
cat > "$R/bin/tokenbaton-profile" <<SH
#!/usr/bin/env bash
n="\$1"; shift; sid="" prev=""
for a in "\$@"; do [[ "\$prev" == --session-id || "\$prev" == --resume ]] && sid="\$a"; prev="\$a"; done
echo "\$n \$*" >> "$R/launches"
echo '{"type":"user"}' >> "\$HOME/.claude/projects/p/\$sid.jsonl"
export CLAUDE_CONFIG_DIR="\$HOME/.claude-\$n"
printf '{"pid":%s,"sessionId":"%s","startedAt":%s,"status":"idle"}' "\$\$" "\$sid" "\$(( \$(date +%s) * 1000 ))" > "\$HOME/.claude/sessions/\$\$.json"
export FAKE_SID="\$sid"
exec python3 "$ROOT/tests/tb-prompt/fake-frame.py"
SH
chmod +x "$R/bin/"*
now="$(date +%s)"; far=$(( now + 3600 ))
for n in 1 2; do
  mkdir -p "$R/home/.claude-$n"; ln -s ../.claude/sessions "$R/home/.claude-$n/sessions"
  echo '{"claudeAiOauth":{"refreshToken":"r"}}' > "$R/home/.claude-$n/.credentials.json"
  echo "10 $far 0 $far $now" > "$R/acc/live.$n"; echo "10 $now" > "$R/acc/used.$n"; touch -d "+1 hour" "$R/acc/used.$n"
done
ln -s "$H/panes" "$R/acc/panes"
P=()
for k in 1 2; do
  p="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -e "HOME=$R/home" -e "TOKENBATON_HOME=$H" \
        "TOKENBATON_HOME=$R/acc TOKENBATON_START=last TOKENBATON_PROFILES=2 $R/bin/tokenbaton 1; sleep 60")"
  P+=("$p")
done
python3 - "$H/test-own-panes.json" "${P[@]}" <<'PY'
import json, sys
f, *ps = sys.argv[1:]
try: own = set(json.load(open(f)))
except (OSError, ValueError): own = set()
own.update(ps); json.dump(sorted(own), open(f, "w"))
PY
wpid() { tmux -L "$S" display -p -t "$1" '#{pane_pid}'; }
win() { local sh; sh="$(wpid "$1")"; for k in $(cat "/proc/$sh/task/$sh/children" 2>/dev/null) "$sh"; do
  grep -q "$R/bin/tokenbaton" "/proc/$k/cmdline" 2>/dev/null && { echo "$k"; return; }; done; }
claude_of() { local w="$1" k; for k in $(cat "/proc/$w/task/$w/children" 2>/dev/null); do [[ -e "$R/home/.claude/sessions/$k.json" ]] && { echo "$k"; return; }; done; }
sess() { api /api/sessions | python3 -c '
import json, sys
j = json.load(sys.stdin)
s = next((x for x in j["sessions"] if x["id"] == sys.argv[1]), None)
d = [i for i in j.get("decisions", {}).get("items", []) if i.get("kind") == "session" and i.get("to") == sys.argv[1]]
print(json.dumps(s and {"state": s["state"], "options": [o[0] for o in s["options"]], "job": s["job"], "why": s.get("tbwhy", ""), "tray": len(d)}))' "$1"; }
field() { sess "$1" | python3 -c 'import json,sys; d=json.load(sys.stdin); print((d or {}).get(sys.argv[1], "-"))' "$2"; }
cap() { tmux -L "$S" capture-pane -p -t "$1"; }

W=() C=()
for p in "${P[@]}"; do waitfor '[[ -n "$(win '"$p"')" && -n "$(claude_of "$(win '"$p"')")" ]]' 80; W+=("$(win "$p")"); done
for i in 0 1; do C+=("$(claude_of "${W[$i]}")"); done
ok '[[ ${#W[@]} == 2 && -n "${C[0]}" && -n "${C[1]}" ]]' "two windows each run their stand-in Claude (${W[*]})"
ok 'waitfor "[[ \$(field ${P[0]} state) == job ]]" 80' "while Claude runs, its frame (a sub-agent running) reads as 'waiting on its own job'"
SA="$(cat "$R/acc/go.${W[0]}.session" 2>/dev/null)"

# ── both Claudes exit: tokenbaton's prompt under that frame ──
kill -TERM "${C[0]}" "${C[1]}"
ok 'waitfor "cap ${P[0]} | grep -q \"continue .* on next account, q to quit\" && cap ${P[1]} | grep -q \"q to quit\"" 60' "both windows show tokenbaton's prompt"
ok 'waitfor "[[ \$(field ${P[0]} state)\$(field ${P[1]} state) == askask ]]" 60' "baton lists both as needs you"
J="$(sess "${P[0]}")"; echo "   ${P[0]}: $J"
ok '[[ "$J" == *"\"options\": [\"Enter\", \"q\"]"* && "$J" == *"\"job\": \"\""* ]]' "options Enter and q, not 'waiting on its own job'"
ok 'waitfor "[[ \$(field ${P[0]} tray) == 1 && \$(field ${P[1]} tray) == 1 ]]" 40' "the Decisions tray has an item for each"
api /api/key "{\"id\": \"${P[1]}\", \"key\": \"Escape\"}" > "$R/esc.json"
ok 'grep -q "Enter continues" "$R/esc.json" && cap ${P[1]} | grep -q "q to quit: *$"' "Escape is refused there ($(cat "$R/esc.json"))"

# ── the page, in a real browser: Waiting lists both under Needs you; a click on A's Enter ──
B=(env TB_PANES="${P[0]},${P[1]}" TB_CLICK="${P[0]}")
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 "${B[@]}" node tests/tb-prompt/page.mjs "$URL" || fails=$((fails+1))
else timeout 600 tests/on-runner "${B[@]}" nice -n19 ionice -c3 node tests/tb-prompt/page.mjs "$URL" || fails=$((fails+1)); fi
ok 'waitfor "grep -q \"^2 .*--resume $SA\" $R/launches" 60' "Enter from the page resumes window A's conversation ($SA) on account 2"
ok 'waitfor "[[ \$(field ${P[0]} state) == job ]]" 60' "baton reads the resumed Claude again"

# ── q from baton ends window B ──
api /api/key "{\"id\": \"${P[1]}\", \"key\": \"q\"}" > "$R/q.json"
ok 'waitfor "! kill -0 ${W[1]} 2>/dev/null" 40' "q from baton ends window B ($(cat "$R/q.json"))"
ok '! grep -q "^2 .*--resume" <(grep -v "$SA" "$R/launches")' "and nothing resumed it"
ok 'waitfor "[[ \$(field ${P[1]} state) != ask ]]" 40' "baton no longer lists it as needs you"

echo; [[ $fails -eq 0 ]] && echo "tb-prompt e2e: all passed" || echo "tb-prompt e2e: $fails failed"
exit $((fails > 0))
