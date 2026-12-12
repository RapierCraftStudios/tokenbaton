#!/usr/bin/env bash
# The copilot panel on a phone (390x844, touch): with a full top area (8+ decisions, 5 trackers, goals, questions, tasks,
# a watch) the conversation and the input box stay in view, the top area is at most ~40% of the screen, and every block
# folds and unfolds from its header (44 px), its state kept across a reload. A test instance of its own (unit
# tokenbaton-board-test-phonecop, port 7537), seeded by tests/tray/seed.py, tests/trackers-seed and seed-extra.py.
# Then ux.mjs: one-thumb cards and options, the on-screen keyboard, the Decisions sheet, nothing sideways, 15 px text,
# full-screen sketches and web tiles, and the first load on Slow 4G (ONLY=ux runs just that).
# The browser runs on Legion via legion-run (LOCAL=1: here at nice 19).
#   MODE=before ROOT=<export of an older tree> SHOT=<dir> tests/phonecop/e2e.sh     screenshots only, checks skipped
set -uo pipefail
HERE="$(cd "$(dirname "$0")/../.." && pwd)"
MODE="${MODE:-after}" ROOT="${ROOT:-$HERE}"
cd "$ROOT"
I=phonecop$MODE
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="phonecop $$ in $(basename "$HERE")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_COP_FAKE="$HERE/tests/tray/fake-cop.py" TOKENBATON_BOARD_AUTOLABEL=0
PORT="${PHONECOP_PORT:-7537}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/phonecop-XXXXXX")"
trap 'cd "$ROOT"; nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}"
for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
CFG="$(nice -n19 python3 "$HERE/tests/tray/seed.py" "$H" "$S" "$BASE" "$TOK" "$O" 4)" || { echo "seeding failed"; exit 1; }
TOKENBATON_HOME="$H" nice -n19 python3 "$HERE/tests/trackers-seed" >/dev/null || { echo "tracker seeding failed"; exit 1; }
nice -n19 python3 "$HERE/tests/phonecop/seed-extra.py" "$H" $(python3 -c 'import json,sys; print(" ".join(json.loads(sys.argv[1])["I"]))' "$CFG") >/dev/null
echo "   page against $BASE ($MODE)"
for i in $(seq 1 40); do n="$(curl -s -H "Cookie: bt=$TOK" "$BASE/api/sessions" | python3 -c 'import json,sys; print(json.load(sys.stdin)["decisions"]["n"])' 2>/dev/null)"; [[ "${n:-0}" -ge 8 ]] && break; sleep 0.5; done
cd "$HERE"
rc=0
for pg in ${ONLY:-page ux}; do
  if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env MODE="$MODE" DBG="${DBG:-}" CFG="$CFG" BATON_TEST_TOKEN="$TOK" node tests/phonecop/$pg.mjs "$BASE" >> "$O/page.log" 2>&1 || rc=1
  else timeout 500 legion-run env MODE="$MODE" DBG="${DBG:-}" CFG="$CFG" BATON_TEST_TOKEN="$TOK" node tests/phonecop/$pg.mjs "$BASE" >> "$O/page.log" 2>&1 || rc=1; fi
done
{ grep -v '^SHOTB64:' "$O/page.log" || true; } | sed 's/^/   /'
if [[ -n "${SHOT:-}" ]]; then mkdir -p "$SHOT"; python3 - "$O/page.log" "$SHOT" "$MODE" <<'PY'
import base64, re, sys
d = {}
for l in open(sys.argv[1], errors="replace"):
    m = re.match(r"SHOTB64:([\w-]+):([A-Za-z0-9+/=]+)", l.strip())
    if m: d[m[1]] = d.get(m[1], "") + m[2]
for k, v in d.items(): open(f"{sys.argv[2]}/{sys.argv[3]}-{k}.png", "wb").write(base64.b64decode(v)); print("   wrote", f"{sys.argv[2]}/{sys.argv[3]}-{k}.png")
PY
fi
echo; [[ $rc == 0 ]] && echo "phone copilot: all passed" || echo "phone copilot: failed"
exit $rc
