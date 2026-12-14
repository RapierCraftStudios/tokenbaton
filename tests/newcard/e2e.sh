#!/usr/bin/env bash
# Copilot 'new' cards for Codex and pi, end to end, on a test instance of its own (unit tokenbaton-board-test-newcard,
# tmux -L baton-test-newcard, state in ~/.cache/tokenbaton-board-test-newcard). Bug of 2026-12-14: an approved
# {"do": "new", "harness": "codex"} card started Claude Code on Claude account 3.
# Nothing is a mock of baton's own path: the cards come from a stand-in copilot (tests/sessionflow/fake-cop.py), are
# approved in a real browser (tests/newcard/page.mjs, on Legion at nice 19; LOCAL=1: here at nice 19), and baton types
# the real `bin/tokenbaton codex…` / `pi:…` into the pane (TOKENBATON_TEST_LAUNCH is a wrapper that only sets a temp
# HOME and the stand-in binaries), which runs the real tokenbaton-agent, which starts the stand-in Codex
# (tests/codex/fake-codex.py, comm "codex") or the stand-in pi (tests/pi/fake-pi.mjs, node named "pi"). Logins are fake
# tokens in a temp HOME; no real model is ever called. Then: which binary runs in each started pane (its process tree),
# and what baton's scan says it is.
#   tests/newcard/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
ROOT="$PWD" I=newcard
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="newcard e2e $$" TOKENBATON_TEST_HOURS=1 TOKENBATON_BOARD_AUTOLABEL=0
PORT="${NEWCARD_PORT:-7507}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
O="$(mktemp -d "$HOME/.cache/newcard-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; tmux -L "$S" kill-server 2>/dev/null; rm -rf "$O"' EXIT
FH="$O/home"
mkdir -p "$O/bin" "$O/projects/app" "$FH/.codex/sessions" "$FH/.pi/agent"
python3 - "$FH/.codex/auth.json" "$FH/.pi/agent" <<'PY'
import base64, json, sys
b = lambda o: base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip("=")
json.dump({"auth_mode": "chatgpt", "tokens": {"id_token": "x." + b({"email": "dev@example.com"}) + ".y", "access_token": "TEST",
           "refresh_token": "TEST", "account_id": "acct-test"}}, open(sys.argv[1], "w"))
json.dump({"openai-codex": {"type": "oauth", "access": "TEST", "refresh": "TEST", "accountId": "acct-pi"},
           "opencode": {"type": "api_key", "key": "TEST-KEY-1"}}, open(sys.argv[2] + "/auth.json", "w"))
json.dump({"defaultProvider": "openai-codex", "defaultModel": "gpt-6-luna"}, open(sys.argv[2] + "/settings.json", "w"))
PY
printf '#!/bin/sh\nexec python3 %q "$@"\n' "$ROOT/tests/codex/fake-codex.py" > "$O/bin/codex"
printf '#!/bin/sh\nexec node %q "$@"\n' "$ROOT/tests/pi/fake-pi.mjs" > "$O/bin/pi"
# what baton types runs this: the real tokenbaton, with the temp HOME and the stand-ins (never the real codex or pi,
# which your shell's rc file puts first on PATH)
cat > "$O/launch.sh" <<EOF
#!/bin/sh
export HOME="$FH" TOKENBATON_CODEX_HOME1="$FH/.codex" TOKENBATON_PI_HOME1="$FH/.pi/agent"
export TOKENBATON_CODEX_BIN="$O/bin/codex" TOKENBATON_PI_BIN="$O/bin/pi" PATH="$O/bin:\$PATH"
exec "$ROOT/bin/tokenbaton" "\$@"
EOF
chmod +x "$O/bin/codex" "$O/bin/pi" "$O/launch.sh"
export PATH="$O/bin:$PATH" TOKENBATON_CODEX_HOME1="$FH/.codex" TOKENBATON_PI_HOME1="$FH/.pi/agent" TOKENBATON_TEST_PROJECTS="$O/projects"
URL="$(TOKENBATON_COP_FAKE="$ROOT/tests/sessionflow/fake-cop.py" TOKENBATON_TEST_LAUNCH="$O/launch.sh" FAKE_DELAY=0.001 \
  nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}"
for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 40); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
fails=0
ok() { if eval "$1"; then echo "PASS  $2"; else echo "FAIL  $2"; fails=$((fails+1)); fi; }
api() { curl -s -H "Cookie: bt=$TOK" -H "X-Board: 1" -H "Content-Type: application/json" "$BASE$1" ${2:+--data-binary "$2"}; }
# the comms of every process under a pane's shell (breadth first, /proc only)
comms() { local pp; pp="$(tmux -L "$S" display-message -p -t "$1" '#{pane_pid}' 2>/dev/null)" || return; local q=("$pp") out=()
  while ((${#q[@]})); do local p="${q[0]}"; q=("${q[@]:1}"); out+=("$(cat /proc/"$p"/comm 2>/dev/null)")
    for c in $(cat /proc/"$p"/task/*/children 2>/dev/null); do q+=("$c"); done; done; echo "${out[*]}"; }
harness_of() { api /api/sessions | jq -r --arg i "$1" '.sessions[] | select(.id==$i) | .harness // "claude"'; }

P0="$(tmux -L "$S" list-panes -a -F '#{pane_id}' 2>/dev/null)"      # panes before the cards
# the browser
CFG="$(jq -nc --arg d "$O/projects/app" '{dir:$d}')"
LOG="$O/page.log"
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env CFG="$CFG" BATON_TEST_TOKEN="$TOK" node tests/newcard/page.mjs "$BASE" > "$LOG" 2>&1; rc=$?
else timeout 400 legion-run env CFG="$CFG" BATON_TEST_TOKEN="$TOK" node tests/newcard/page.mjs "$BASE" > "$LOG" 2>&1; rc=$?; fi
grep -E '^(PASS|FAIL)' "$LOG"; grep -vE '^(PASS|FAIL|START:|SHOTB64:)' "$LOG" | head -5
ok '[[ $rc == 0 ]]' "page checks"
PC="$(grep '^START:codex:' "$LOG" | cut -d: -f3)"
PANES="$(tmux -L "$S" list-panes -a -F '#{pane_id}' 2>/dev/null | grep -vxF -f <(echo "$P0"; echo none))"
ok '[[ "$PC" == %* && "$(wc -w <<<"$PANES")" == 3 ]]' "three panes started, one per approved card ($(echo $PANES))"
PX="" PP="" CC="" CX="" CP=""
for i in $(seq 1 80); do
  for p in $PANES; do c="$(comms "$p")"; [[ " $c " == *" pi "* ]] && PP=$p CP="$c"; [[ $p != "$PC" && " $c " == *" codex "* ]] && PX=$p CX="$c"; done
  CC="$(comms "$PC")"; [[ " $CC " == *" codex "* && -n "$PP" && -n "$PX" ]] && break; sleep 0.25
done
ok '[[ " $CC " == *" codex "* && " $CC " != *" claude "* && " $CC " != *" pi "* ]]' "the harness-form card's pane ($PC) runs codex, not Claude Code ($CC)"
ok '[[ -n "$PX" && " $CX " != *" claude "* ]]' "the account-form card's pane ($PX) runs codex, not Claude Code ($CX)"
ok '[[ -n "$PP" && " $CP " != *" claude "* && " $CP " != *" codex "* ]]' "the pi card's pane ($PP) runs pi, not Claude Code ($CP)"
anyclaude() { local p; for p in $PANES; do [[ " $(comms "$p") " == *" claude "* ]] && return 0; done; return 1; }
ok '! anyclaude' "no started pane runs Claude Code"
cpid="$(pgrep -x codex -P "$(pgrep -f -P "$(tmux -L "$S" display-message -p -t "$PC" '#{pane_pid}')" tokenbaton-agent | head -1)" 2>/dev/null | head -1)"
ok '[[ -n "$cpid" ]] && tr "\0" " " < /proc/$cpid/cmdline | grep -q fake-codex.py' "…and that codex is the stand-in, started by tokenbaton-agent"
for i in $(seq 1 60); do [[ "$(harness_of "$PC")" == codex && "$(harness_of "$PX")" == codex && "$(harness_of "$PP")" == pi ]] && break; sleep 0.5; done
ok '[[ "$(harness_of "$PC")" == codex && "$(harness_of "$PX")" == codex && "$(harness_of "$PP")" == pi ]]' "baton's scan: codex, codex, pi ($(harness_of "$PC"), $(harness_of "$PX"), $(harness_of "$PP"))"
ok '[[ "$(jq -r .account "$H/pi/"*.json 2>/dev/null | sort -u)" == pi:opencode ]]' "pi runs on pi:opencode (its extension's state file)"
# the server alone: a card on a missing CLI fails loudly, no window
W0="$(tmux -L "$S" list-windows -a 2>/dev/null | wc -l)"
R="$(api /api/new "$(jq -nc --arg d "$O/projects/app" '{dir:$d, tmux:"test", account:"codex:3"}')")"
ok '[[ "$(jq -r .ok <<<"$R")" != true && "$(jq -r .error <<<"$R")" == *"codex:3 is not logged in"* ]]' "an account not logged in is refused ($(jq -r '.error // .ok' <<<"$R"))"
ok '[[ "$(tmux -L "$S" list-windows -a 2>/dev/null | wc -l)" == "$W0" ]]' "…and no window opens"
echo; [[ $fails == 0 ]] && echo "all passed" || echo "$fails FAILED"
exit $((fails > 0))
