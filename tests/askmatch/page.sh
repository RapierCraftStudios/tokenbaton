#!/usr/bin/env bash
# Own-words answers in a real browser: a free-text answer that names an option asks 'Run "<option>"?' in place (Run /
# Just send my text / Edit), a dictated one with no match asks Send / Edit; both within 100 ms of Send, on a desktop and
# at 390 px. A test instance of its own (unit tokenbaton-board-test-askmatch, port 7527, tmux -L baton-test-askmatch),
# seeded by tests/askmatch/seed.py. The browser (tests/askmatch/page.mjs) runs on Legion (legion-run, nice 19 there);
# LOCAL=1 runs it here at nice 19.   tests/askmatch/page.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
I=askmatch
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="askmatch page $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_COP_FAKE="$PWD/tests/tray/fake-cop.py" TOKENBATON_BOARD_AUTOLABEL=0
PORT="${ASKMATCH_PORT:-7527}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/askmatch-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}"
for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
CFG="$(nice -n19 python3 tests/askmatch/seed.py "$H" "$S" "$BASE" "$TOK" "$O")" || { echo "seeding failed"; exit 1; }
CFG="$(python3 -c 'import json,sys; print(json.dumps(json.loads(sys.argv[1])))' "$CFG")"
echo "   page against $BASE"
for i in $(seq 1 40); do n="$(curl -s -H "Cookie: bt=$TOK" "$BASE/api/sessions" | python3 -c 'import json,sys; print(json.load(sys.stdin)["decisions"]["n"])' 2>/dev/null)"; [[ "$n" == 12 ]] && break; sleep 0.5; done
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env CFG="$CFG" BATON_TEST_TOKEN="$TOK" node tests/askmatch/page.mjs "$BASE" > "$O/page.log" 2>&1; rc=$?
else timeout 400 legion-run env CFG="$CFG" BATON_TEST_TOKEN="$TOK" node tests/askmatch/page.mjs "$BASE" > "$O/page.log" 2>&1; rc=$?; fi
{ grep -v '^SHOTB64:' "$O/page.log" || true; } | sed 's/^/   /'
# what the server did: the picked option's card typed into its session, nothing for "Just send my text", and the
# cards an own-words answer left unrun superseded (free-text answer), never dismissed
sleep 2
python3 - "$H" "$O" <<'PY' || rc=1
import json, os, sqlite3, sys
H, O = sys.argv[1:3]
typed = open(f"{O}/typed3").read() if os.path.exists(f"{O}/typed3") else ""
db = sqlite3.connect(f"{H}/baton-decisions.db")
rows = [(json.loads(b).get("q"), json.loads(b).get("for"), st, rs) for b, st, rs in db.execute("SELECT body, status, reason FROM items WHERE kind='card'")]
bad = 0
def check(name, ok, info=""):
    global bad
    print(f"   {'PASS' if ok else 'FAIL'}  {name}{'' if ok else '  · ' + str(info)[:400]}"); bad += not ok
check("server: Run on qa typed its option's card (QCARD cut the release) into the session", "QCARD cut the release" in typed, typed)
check("server: Run on qd (phone) typed its option's card", "QCARD ship the hotfix" in typed, typed)
check("server: nothing typed for 'Just send my text' (qb) or the other options", not any(x in typed for x in ("QCARD merge 12", "QCARD hold 12", "QCARD wait for the redesign", "QCARD hold the hotfix")), typed)
log = [json.loads(l) for l in open(f"{H}/copilot/log.jsonl")]
qb = [(d["ev"], d.get("reason")) for d in log if isinstance(d.get("card"), dict) and d["card"].get("q") == "qb"]
check("server: qb's option cards are logged superseded (free-text answer), none dismissed", sorted(qb) == [("supersede", "free-text answer")] * 2, qb)
ql = [(d["ev"], d.get("reason")) for d in log if d.get("ev") != "turn" and isinstance(d.get("card"), dict) and d["card"].get("q") == "ql"]
check("server: the chat's ask (ql): its cards logged supersede, none dismissed", ql and all(e == ("supersede", "free-text answer") for e in ql), ql)
qls = [r for r in rows if r[0] == "ql"]
check("server: ql's cards in the store are superseded (free-text answer)", len(qls) == 2 and all(r[2:] == ("superseded", "free-text answer") for r in qls), qls)
check("server: nothing typed for ql", "QCARD local" not in typed, typed)
check("server: the click on qk (words left in the box) ran its card", "QCARD click local ok" in typed and "QCARD click local changes" not in typed, typed)
check("server: the click on qe (record, words left in the box) ran its card", "QCARD qe template ok" in typed and "QCARD qe changes" not in typed, typed)
qks = [r for r in rows if r[0] in ("qk", "qe")]
check("server: no qk/qe card superseded", not [r for r in qks if r[2] == "superseded"], qks)
check("server: no store card of qb is dismissed", not [r for r in rows if r[0] == "qb" and r[2] != "superseded"], [r for r in rows if r[0] == "qb"])
sys.exit(1 if bad else 0)
PY
if [[ -n "${SHOT:-}" ]]; then mkdir -p "$SHOT"; python3 -c "$(sed -n '/^export const DECODE = `/,/^`;/p' tests/tray/lib.mjs | sed '1d;$d' | sed 's/\\\\/\\/g')" "$O/page.log" "$SHOT" askmatch; fi
echo; [[ $rc == 0 ]] && echo "askmatch page: all passed" || echo "askmatch page: failed"
exit $rc
