#!/usr/bin/env bash
# The Decisions tray in a real browser, on a test instance of its own (unit tokenbaton-board-test-traypage, port 7517,
# tmux -L baton-test-traypage), seeded like e2e.sh (tests/tray/seed.py) with a stand-in copilot (tests/tray/fake-cop.py).
# The browser (tests/tray/page.mjs) runs on the test runner (tests/on-runner, nice 19 there); LOCAL=1 runs it here at nice 19.
# SHOT=<dir> keeps the page's screenshots there.   tests/tray/page.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
I=traypage
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="tray page $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_COP_FAKE="$PWD/tests/tray/fake-cop.py" TOKENBATON_BOARD_AUTOLABEL=0
# only this run's own browser gets in: a page left open on the test runner since an earlier run would sign itself in (tailnet trust) and save its old tabs here
export TOKENBATON_BOARD_UNTRUSTED="$(tests/on-runner --peer)"
PORT="${TRAYPAGE_PORT:-7517}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/traypage-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
PORT="$(free_port "$PORT")"
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}"
for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
CFG="$(nice -n19 python3 tests/tray/seed.py "$H" "$S" "$BASE" "$TOK" "$O")" || { echo "seeding failed"; exit 1; }
CFG="$(python3 -c 'import json,sys; print(json.dumps(json.loads(sys.argv[1])))' "$CFG")"
echo "   page against $BASE"
for i in $(seq 1 40); do n="$(curl -s -H "Cookie: bt=$TOK" "$BASE/api/sessions" | python3 -c 'import json,sys; print(json.load(sys.stdin)["decisions"]["n"])' 2>/dev/null)"; [[ "$n" == 8 ]] && break; sleep 0.5; done
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env CFG="$CFG" BATON_TEST_TOKEN="$TOK" node tests/tray/page.mjs "$BASE" > "$O/page.log" 2>&1; rc=$?
else timeout 400 tests/on-runner env CFG="$CFG" BATON_TEST_TOKEN="$TOK" node tests/tray/page.mjs "$BASE" > "$O/page.log" 2>&1; rc=$?; fi
{ grep -av '^SHOTB64:' "$O/page.log" || true; } | sed 's/^/   /'
if [[ -n "${SHOT:-}" ]]; then mkdir -p "$SHOT"; python3 - "$O/page.log" "$SHOT" <<'PY'
import base64, re, sys
d = {}
for l in open(sys.argv[1], errors="replace"):
    m = re.match(r"SHOTB64:([\w-]+):([A-Za-z0-9+/=]+)", l.strip())
    if m: d[m[1]] = d.get(m[1], "") + m[2]
for k, v in d.items(): open(f"{sys.argv[2]}/page-{k}.png", "wb").write(base64.b64decode(v))
PY
fi
echo; [[ $rc == 0 ]] && echo "tray page: all passed" || echo "tray page: failed"
exit $rc
