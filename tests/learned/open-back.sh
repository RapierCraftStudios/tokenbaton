#!/usr/bin/env bash
# An auto-approved 'open' card that no panel takes comes back to the Decisions tray, saying why, on a test instance of
# its own (unit tokenbaton-board-test-openback, port 7577, tmux -L baton-test-openback; the 5 min a panel has is 3 s
# here, the 60 s undo window 6 s). No page is open while it waits; then tests/learned/open-back.mjs looks at the tray on
# a desktop and at 390 px and approves it. The browser runs on Legion; LOCAL=1: here.   tests/learned/open-back.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
I=openback
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="open-back $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_COP_FAKE="$PWD/tests/learned/fake-cop.py" TOKENBATON_AA_PAGE_WAIT=3
PORT="${OPENBACK_PORT:-7577}" H="$TOKENBATON_TEST_HOME"
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
W="$(mktemp -d "$HOME/.cache/baton-openback.XXXXXX")"; mkdir -p "$W/reports/demo"
echo '<!doctype html><title>Demo</title><h1>demo</h1>' > "$W/reports/demo/index.html"
export TOKENBATON_REPORTS="$W/reports"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$W"' EXIT
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}" TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
nice -n19 python3 - "$BASE" "$TOK" "$H" "$W/reports/demo/" <<'PY' || exit 1
import base64, json, os, sys, time, urllib.request
base, tok, home, target = sys.argv[1:]
def api(path, body=None):
    r = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", "X-Board": "1", "Cookie": f"bt={tok}", "Origin": base})
    b = urllib.request.urlopen(r, timeout=60).read()
    try: return json.loads(b or b"{}")
    except ValueError: return b.decode()
def wait(f, s):
    end = time.time() + s
    while time.time() < end:
        v = f()
        if v: return v
        time.sleep(0.3)
def ok(c, m, info=""):
    print(("PASS  " if c else "FAIL  ") + m + (f"  · {info}" if not c else ""), flush=True)
    if not c: sys.exit(1)
api("/api/copilot/auto/settings", {"scale": 0.1, "quiet_from": "", "quiet_to": ""})
os.makedirs(home + "/copilot", exist_ok=True)
with open(home + "/copilot/log.jsonl", "a") as f:
    for i in range(9):
        f.write(json.dumps({"t": time.time() - 3600 + i, "ev": "approve", "card": {"do": "open", "kind": "web", "target": target, "why": f"h{i}"}}) + "\n")
ok(wait(lambda: any(r["cls"] == "open" and r["on"] for r in api("/api/copilot/aa")["learned"]["classes"]), 30), "'open' is a learned class")
card = {"do": "open", "kind": "web", "target": target, "title": "Demo report", "why": "the report is ready"}
api("/api/copilot", {"msg": f"[sflow:{base64.b64encode(json.dumps([card]).encode()).decode()}] go"})
item = lambda: next((i for i in api("/api/decisions")["items"] if i["kind"] == "approval" and i["card"].get("do") == "open"), None)
r = wait(lambda: (item() or {}).get("retired"), 30)
ok(r and "auto-approved: learned open" in r["reason"], "auto-approved: it leaves the tray", item())
b = wait(lambda: (lambda i: i if i and not i.get("retired") else None)(item()), 30)
ok(b and b.get("held") == "no panel was open to run it", "no panel took it: back in the tray, with the reason", item())
time.sleep(12)
b = item()
ok(b and not b.get("retired"), "and it stays there: it isn't auto-approved again", b)
PY
R=(env BATON_TEST_TOKEN="$TOK" node tests/learned/open-back.mjs "$BASE")
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 "${R[@]}"; else timeout 300 legion-run nice -n19 "${R[@]}"; fi; rc=$?
echo; [[ $rc == 0 ]] && echo "open-back e2e: all passed" || echo "open-back e2e: failed"
exit $rc
