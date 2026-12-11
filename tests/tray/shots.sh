#!/usr/bin/env bash
# screenshots for the Decisions tray write-up. MODE=before|after (default after). The instance runs the code in ROOT
# (default: this worktree; for "before" give a clean export of origin/main), the browser on Legion at nice 19 (LOCAL=1: here).
#   MODE=before ROOT=/tmp/x tests/tray/shots.sh      -> $OUT/before-*.png     (OUT default /home/dev/reports/decisions-tray-2026-12-11)
set -euo pipefail
HERE="$(cd "$(dirname "$0")/../.." && pwd)"
MODE="${MODE:-after}" ROOT="${ROOT:-$HERE}" OUT="${OUT:-/home/dev/reports/decisions-tray-2026-12-11}"
cd "$ROOT"
I="traysh$MODE"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="tray shots $MODE $$" TOKENBATON_TEST_HOURS=1
export TOKENBATON_COP_FAKE="$HERE/tests/tray/fake-cop.py" TOKENBATON_BOARD_AUTOLABEL=0
PORT="${SHOTS_PORT:-7527}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
W="$(mktemp -d "$HOME/.cache/trayshots-XXXX")"; mkdir -p "$OUT"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1 || true; rm -rf "$W"' EXIT
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
PANES=(); k=0
for name in "auth-redirect" "billing" "invoices" "docs"; do
  k=$((k+1)); mkdir -p "$W/$name"
  PANES+=("$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -c "$W/$name" -e "FAKE_SID=11111111-2222-4333-8444-0000000e0$k" -e "FAKE_OUT=$W/typed$k" "python3 $HERE/tests/decisions/fake-idle.py")")
done
python3 -c 'import json,sys; json.dump(sys.argv[2:], open(sys.argv[1], "w"))' "$H/test-own-panes.json" "${PANES[@]}"
sleep 4
CFG="$(python3 -c 'import json,sys; print(json.dumps({"mode": sys.argv[1], "p": sys.argv[2:]}))' "$MODE" "${PANES[@]}")"
cd "$HERE"
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env CFG="$CFG" BATON_TEST_TOKEN="$TOK" node tests/tray/shots.mjs "$BASE" > "$W/log" 2>&1 && rc=0 || rc=$?
else timeout 400 legion-run env CFG="$CFG" BATON_TEST_TOKEN="$TOK" node tests/tray/shots.mjs "$BASE" > "$W/log" 2>&1 && rc=0 || rc=$?; fi
{ grep -v '^SHOTB64:' "$W/log" || true; } | sed 's/^/   /'
python3 - "$W/log" "$OUT" "$MODE" <<'PY'
import base64, re, sys
d = {}
for l in open(sys.argv[1], errors="replace"):
    m = re.match(r"SHOTB64:([\w-]+):([A-Za-z0-9+/=]+)", l.strip())
    if m: d[m[1]] = d.get(m[1], "") + m[2]
for k, v in d.items(): open(f"{sys.argv[2]}/{sys.argv[3]}-{k}.png", "wb").write(base64.b64decode(v)); print("   wrote", f"{sys.argv[2]}/{sys.argv[3]}-{k}.png")
PY
exit $rc
