#!/usr/bin/env bash
# A send card to a session whose input box holds a long folded paste ('[Pasted text #1 +11 lines]'), end to end (live
# 2026-12-22 15:45/15:47: 'sent' was recorded while the old text stayed in the box). On a test instance of its own (unit
# tokenbaton-board-test-sendbox, port 7597, tmux -L baton-test-sendbox), two stand-in Claudes (tests/sendbox/fake-box.py):
#   good  the paste is replaced and the card's text goes in, once, alone; the card is executed: sent
#   lost  every Enter is lost: nothing goes in, the card is failed, 'text stayed in the input box' in the tray; when Enter
#         works again, Send again sends it, once
# The browser (page.mjs) runs on Legion; LOCAL=1 runs it here at nice 19.   tests/sendbox/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
I=sendbox
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="sendbox e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0
PORT="${SENDBOX_PORT:-7597}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/sendbox-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}" TOK="$(cat "$H/board-web.token")" fails=0
ok() { if eval "$2"; then echo "PASS  $1"; else echo "FAIL  $1"; fails=$((fails+1)); fi; }
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
CFG="$(python3 tests/sendbox/seed.py "$H" "$S" "$O")" || { echo "seeding failed"; exit 1; }
pane() { tmux -L "$S" capture-pane -p -t "$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])[sys.argv[2]])' "$CFG" "$1")"; }
for i in $(seq 1 40); do [[ "$(pane good)$(pane lost)" == *"Pasted text #1 +11 lines"*"Pasted text #1 +11 lines"* ]] && break; sleep 0.25; done
ok "both boxes show a folded paste" '[[ "$(pane good)" == *"❯ [Pasted text #1 +11 lines]"* && "$(pane lost)" == *"❯ [Pasted text #1 +11 lines]"* ]]'
for i in $(seq 1 40); do [[ "$(curl -s -H "Cookie: bt=$TOK" "$BASE/api/decisions" | python3 -c 'import json,sys; print(json.load(sys.stdin)["n"])' 2>/dev/null)" == 2 ]] && break; sleep 0.5; done
# when the page has seen the failure, Enter works again in 'lost' (its box is left as it is)
( for i in $(seq 1 600); do grep -q READY-FOR-RETRY "$O/page.log" 2>/dev/null && break; sleep 0.2; done
  pane lost > "$O/lost.screen"; cp "$O/lost.out" "$O/lost.before" 2>/dev/null; printf '{"mode": "", "v": 1}' > "$O/lost.ctl.tmp"; mv "$O/lost.ctl.tmp" "$O/lost.ctl" ) &
R=(node tests/sendbox/page.mjs "$BASE")
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env CFG="$CFG" BATON_TEST_TOKEN="$TOK" "${R[@]}" > "$O/page.log" 2>&1; rc=$?
else timeout 200 legion-run env CFG="$CFG" BATON_TEST_TOKEN="$TOK" nice -n19 "${R[@]}" > "$O/page.log" 2>&1; rc=$?; fi
sed 's/^/   /' "$O/page.log"
ok "page checks" '[[ $rc == 0 ]]'
ok "good: the card's text went in once, alone, without the old paste" '[[ "$(cat "$O/good.out")" == "SUBMIT $(cat "$O/good.want")" ]]'
ok "lost: nothing had been submitted when the card failed" '[[ ! -s "$O/lost.before" ]]'
ok "lost: Send again put it in once, alone" '[[ "$(cat "$O/lost.out")" == "SUBMIT $(cat "$O/lost.want")" ]]'
python3 - "$H/baton-decisions.db" "$O/hist" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
rows = c.execute("select i.session, e.status, e.detail from events e join items i on i.id = e.item where i.kind='card' order by e.seq").fetchall()
by = {}
for s, st, d in rows:
    by.setdefault(s, []).append(st + (":" + d[:28] if st in ("failed", "executed") else ""))
open(sys.argv[2], "w").write("\n".join(sorted(" ".join(v) for v in by.values())) + "\n")
PY
ok "the decision store: one executed 'sent'; one failed with the reason, then executed" \
  '[[ "$(cat "$O/hist")" == "pending approved executed:sent"$'"'\\n'"'"pending approved failed:text stayed in the input box approved executed:sent" ]]'
[[ $fails == 0 ]] || { cat "$O/hist"; cat "$O"/*.out; pane good; pane lost; journalctl --user -u "$TOKENBATON_TEST_UNIT" --no-pager -o cat 2>/dev/null | grep "type:" | tail; }
echo; [[ $fails == 0 ]] && echo "sendbox e2e: all passed" || echo "sendbox e2e: FAILED ($fails)"
exit $((fails > 0))
