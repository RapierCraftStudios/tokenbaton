#!/usr/bin/env bash
# Codex and pi in the usage section, in a real browser (tests/usage-codex/page.mjs) against a test instance of its own (unit
# tokenbaton-board-test-ucx, tmux -L baton-test-ucx); the summary is tests/usage-codex.py's (synthetic rollouts)
# with tests/usage-pi.py's pi part (synthetic pi sessions).
# The instance runs here; the browser on Legion at nice 19 (LOCAL=1: here at nice 19).   tests/usage-codex/page.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
I=ucx
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="usage-codex e2e $$" TOKENBATON_TEST_HOURS=1 TOKENBATON_BOARD_AUTOLABEL=0
PORT="${UCX_PORT:-7489}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
O="$(mktemp -d "$HOME/.cache/ucx-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; tmux -L "$S" kill-server 2>/dev/null; rm -rf "$O"' EXIT
nice -n19 python3 tests/usage-codex.py --summary "$O/summary.json" >/dev/null || { echo "FAIL tests/usage-codex.py"; exit 1; }
nice -n19 python3 tests/usage-pi.py --summary "$O/pi.json" >/dev/null || { echo "FAIL tests/usage-pi.py"; exit 1; }
python3 - "$O/summary.json" "$O/pi.json" <<'PY'
import json, sys                       # one summary with both: Codex's, plus pi's card, models and account row
s, p = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
s["harnesses"]["pi"] = p["harnesses"]["pi"]
s["models"] += [m for m in p["models"] if "/" in m["model"]]
s["accounts"] += [a for a in p["accounts"] if a["acct"] == "pi"]
json.dump(s, open(sys.argv[1], "w"))
PY
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}"
for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
TOK="$(cat "$H/board-web.token")"
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env SUMMARY="$O/summary.json" BATON_TEST_TOKEN="$TOK" node tests/usage-codex/page.mjs "$BASE"; rc=$?
else
  cp "$O/summary.json" .ucx-summary.json                 # legion-run mirrors the worktree: the summary goes with it
  timeout 500 legion-run env SUMMARY=.ucx-summary.json BATON_TEST_TOKEN="$TOK" node tests/usage-codex/page.mjs "$BASE"; rc=$?
  rm -f .ucx-summary.json
fi
echo; [[ $rc == 0 ]] && echo "all passed" || echo "FAILED"
exit $rc
