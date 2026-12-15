#!/usr/bin/env bash
# A copilot reply cut off mid-stream (screen locked, app switched, network changed, a silent dead socket, a reload)
# recovers on its own, without the turn running twice and without the browser's error text: page.mjs, at 390 px and
# 1440 px. A test instance of its own (unit tokenbaton-board-test-copresume, port 7547) with the stand-in copilot
# tests/stream/fake-claude.py. The browser runs on Legion via legion-run (LOCAL=1: here at nice 19).
#   MODE=before ROOT=<export of an older tree> tests/copresume/e2e.sh     the old page's behaviour, reported only
set -uo pipefail
HERE="$(cd "$(dirname "$0")/../.." && pwd)"
MODE="${MODE:-after}" ROOT="${ROOT:-$HERE}"
cd "$ROOT"
I=copresume$MODE
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="copresume $$ in $(basename "$HERE")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_COP_FAKE="$HERE/tests/stream/fake-claude.py" TOKENBATON_BOARD_AUTOLABEL=0 FAKE_DELAY="${FAKE_DELAY:-0.12}"
PORT="${COPRESUME_PORT:-7547}" H="$TOKENBATON_TEST_HOME"
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/copresume-XXXXXX")"
trap 'cd "$ROOT"; nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}"
for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
echo "   page against $BASE ($MODE)"
cd "$HERE"
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env MODE="$MODE" BATON_TEST_TOKEN="$TOK" node tests/copresume/page.mjs "$BASE" > "$O/page.log" 2>&1; rc=$?
else timeout 600 legion-run env MODE="$MODE" BATON_TEST_TOKEN="$TOK" node tests/copresume/page.mjs "$BASE" > "$O/page.log" 2>&1; rc=$?; fi
sed 's/^/   /' "$O/page.log"
if [[ "$MODE" == after ]]; then          # the server's own log: each message one turn, never two
  python3 - "$H" <<'PY' || rc=1
import json, sys, glob, collections
n = collections.Counter()
for f in glob.glob(sys.argv[1] + "/**/copilot/log.jsonl", recursive=True):
    for l in open(f):
        try: d = json.loads(l)
        except ValueError: continue
        if d.get("ev") == "turn" and str(d.get("msg", "")).startswith("resume test"): n[d["msg"].split("\n")[0]] += 1
bad = {k: v for k, v in n.items() if v > 1}
print(("   PASS" if n and not bad else "   FAIL") + "  server log: each message ran one turn  · " + json.dumps(dict(n)))
sys.exit(1 if bad or not n else 0)
PY
fi
echo; [[ $rc == 0 ]] && echo "copilot resume: all passed" || echo "copilot resume: failed"
exit $rc
