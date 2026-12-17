#!/usr/bin/env bash
# Approve on an unwatch card, in a real browser (desktop 1440 and phone 390), on a test instance of its own (unit
# tokenbaton-board-test-unwatch, port 7527, tmux -L baton-test-unwatch). The browser (tests/unwatch/page.mjs) runs on
# Legion (legion-run, nice 19 there); LOCAL=1 runs it here at nice 19.   SHOT=<dir> keeps screenshots.
set -uo pipefail
cd "$(dirname "$0")/../.."
I=unwatch
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="unwatch page $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_COP_FAKE="$PWD/tests/tray/fake-cop.py" TOKENBATON_BOARD_AUTOLABEL=0
PORT="${UNWATCH_PORT:-7527}" H="$TOKENBATON_TEST_HOME"
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/unwatchpage-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}"
for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
python3 - "$H" <<'PY'
import json, os, sys, time
H, now = sys.argv[1], time.time()
cop = os.path.join(H, "copilot"); os.makedirs(cop, exist_ok=True)
W = lambda i, st="active": {"id": i, "kind": "timer", "target": f"look {i}", "until": "2099-01-01 10:00", "why": "", "source": "copilot",
    "expires": now + 86400, "base": {"at": now + 80000}, "since": now - 900, "state": st, "last": 0, "errors": 0, "results": 0, "status": "",
    **({"ended": now - 300} if st != "active" else {})}
ids = [f"w{v}{k}" for v in (1, 2) for k in (1, 2, 3, 4)]
json.dump({"seq": 90, "watches": [W(i) for i in ids] + [W("w50", "done")]}, open(os.path.join(cop, "watches.json"), "w"))
feed, log = {"seq": 2, "v": 1, "wakes": []}, open(os.path.join(cop, "log.jsonl"), "a")
def turn(n, t, acts, pcop="", wake=0):
    acts = [{**a, "cid": f"{n:012x}.{k}", **({"pcop": pcop, "proj": "~/Projects/x"} if pcop else {})} for k, a in enumerate(acts)]
    log.write(json.dumps({"t": t, "ev": "turn", "msg": f"turn {n}", "focus": "", "answer": f"answer {n}", "actions": acts, **({"cop": pcop} if pcop else {})}) + "\n")
    if wake:
        feed["wakes"].append({"id": wake, "t": t, "events": [], "lines": [], "text": "", "error": "", "actions": [{**a, "auto": "needs you"} for a in acts]})
U = lambda i: {"do": "unwatch", "id": i, "why": f"stop {i}"}
# per view: main copilot running (wX1) and ending at the click (wX2); project copilot, automatic update: the same (wX3, wX4)
turn(1, now - 800, [U("w11"), U("w12"), U("w21"), U("w22"), {"do": "tab", "op": "close", "tab": "nosuch1", "why": "close nosuch1"}, {"do": "tab", "op": "close", "tab": "nosuch2", "why": "close nosuch2"}])
turn(2, now - 700, [U("w13"), U("w14"), U("w23"), U("w24"), U("w50")], "alterproj-1234", 2)
log.close(); json.dump(feed, open(os.path.join(cop, "auto-feed.json"), "w"))
PY
for i in $(seq 1 40); do n="$(curl -s -H "Cookie: bt=$TOK" "$BASE/api/sessions" | python3 -c 'import json,sys; print(json.load(sys.stdin)["decisions"]["n"])' 2>/dev/null)"; [[ "$n" == 10 ]] && break; sleep 0.5; done
echo "   page against $BASE; $n cards wait"
SHOTV=""; [[ -n "${SHOT:-}" ]] && SHOTV=1
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env SHOT="$SHOTV" BATON_TEST_TOKEN="$TOK" node tests/unwatch/page.mjs "$BASE" > "$O/page.log" 2>&1; rc=$?
else timeout 400 legion-run env SHOT="$SHOTV" BATON_TEST_TOKEN="$TOK" node tests/unwatch/page.mjs "$BASE" > "$O/page.log" 2>&1; rc=$?; fi
{ grep -v '^SHOTB64:' "$O/page.log" || true; } | sed 's/^/   /'
if [[ -n "${SHOT:-}" ]]; then mkdir -p "$SHOT"; python3 - "$O/page.log" "$SHOT" <<'PY'
import base64, re, sys
d = {}
for l in open(sys.argv[1], errors="replace"):
    m = re.match(r"SHOTB64:([\w-]+):([A-Za-z0-9+/=]+)", l.strip())
    if m: d[m[1]] = d.get(m[1], "") + m[2]
for k, v in d.items(): open(f"{sys.argv[2]}/unwatch-{k}.png", "wb").write(base64.b64decode(v))
PY
fi
echo; [[ $rc == 0 ]] && echo "unwatch page: all passed" || echo "unwatch page: failed"
exit $rc
