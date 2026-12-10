#!/usr/bin/env bash
# a decision's option pick end to end, on a test instance of its own (unit tokenbaton-board-test-pick, port 7477, tmux
# -L baton-test-pick, state in ~/.cache/tokenbaton-board-test-pick): three open questions to a stand-in session that
# records every line it is sent; the page (tests/decisions/pick-page.mjs, headless Chromium, on Legion unless LOCAL=1)
# clicks the way the owner does. Checks here read the session's pane and the server's own files:
#   q1 picked from its record (after a reload): exactly the picked option's card reaches the pane, once; the log has
#      it approved (sent) and the other option dismissed; a second pick of the same question runs nothing
#   q2 answered in the owner's own words: nothing reaches the pane, both cards are logged dismissed
#   q3 picked in a 30-minute-old reply on the page: its card reaches the pane, once
# The instance and its tmux server are removed at the end.
set -euo pipefail
cd "$(dirname "$0")/../.."
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-pick TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-pick"
export TOKENBATON_TEST_TMUX=baton-test-pick TOKENBATON_TEST_OWNER="${TOKENBATON_TEST_OWNER:-decisions pick e2e}" TOKENBATON_TEST_HOURS=1
PORT="${PICK_PORT:-7477}" H="$TOKENBATON_TEST_HOME" S=baton-test-pick
O="$(mktemp -d /tmp/pick-e2e-XXXXXX)"
URL="$(bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
trap 'bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
fails=0
ok() { if eval "$1"; then echo "PASS $2"; else echo "FAIL $2"; fails=$((fails+1)); fi; }
api() { curl -s -H "Cookie: bt=$(cat "$H/board-web.token")" -H "X-Board: 1" -H "Content-Type: application/json" "$BASE$1" ${2:+--data-binary "$2"}; }
for i in $(seq 1 20); do api /api/copilot/questions >/dev/null 2>&1 && break; sleep 0.5; done
T="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -e FAKE_SID=11111111-2222-4333-8444-0000000000b1 -e "FAKE_OUT=$O/t" \
     "python3 $PWD/tests/decisions/fake-idle.py")"
python3 - "$H/test-own-panes.json" "$T" <<'PY'
import json, sys
f, p = sys.argv[1:]
try: own = set(json.load(open(f)))
except (OSError, ValueError): own = set()
own.add(p); json.dump(sorted(own), open(f, "w"))
PY
mkdir -p "$H/copilot"
python3 - "$H/copilot/questions.json" "$T" <<'PY'
import json, sys, time
f, T = sys.argv[1:]
card = lambda q, o, t: {"do": "send", "to": T, "q": q, "for": o, "text": t, "why": "", "state": "idle"}
rec = lambda q, title, opts, cards: {"id": q, "t": time.time() - 1800, "state": "open", "turn": "e2e", "title": title, "context": "",
                                     "recommend": "", "rec": -1, "options": opts, "descs": [], "to": T, "sketch": "", "cards": cards}
json.dump([rec("q1", "Say '~18' or 'around twenty' sessions?", ["Around twenty", "About 18"],
               [card("q1", "Around twenty", "PICK-E2E q1 keep around twenty"), card("q1", "About 18", "PICK-E2E q1 say about 18")]),
           rec("q2", "Show the PR counts?", ["Show them", "Round them"],
               [card("q2", "Show them", "PICK-E2E q2 show"), card("q2", "Round them", "PICK-E2E q2 round")]),
           rec("q3", "Keep the failing-check admission?", ["Go", "Cut it"], [])], open(f, "w"))
PY
echo "   stand-in session $T; page against $BASE"
TOK="$(cat "$H/board-web.token")"
if [[ "${LOCAL:-0}" == 1 ]]; then
  BATON_TEST_TOKEN="$TOK" nice -n19 node tests/decisions/pick-page.mjs "$BASE" "$T" > "$O/page.log" 2>&1 && rc=0 || rc=$?
else
  timeout 300 legion-run env BATON_TEST_TOKEN="$TOK" node tests/decisions/pick-page.mjs "$BASE" "$T" > "$O/page.log" 2>&1 && rc=0 || rc=$?
fi
grep -v '^MSGS ' "$O/page.log" | sed 's/^/   /'
ok '[[ $rc == 0 ]]' "page checks"
sleep 2
got="$(cat "$O/t" 2>/dev/null || true)"; echo "   the pane received:"; sed 's/^/     /' <<<"${got:-(nothing)}"
ok '[[ "$(grep -c "^PICK-E2E q1 say about 18$" <<<"$got")" == 1 ]]' "q1: the picked option's card reached the session, once"
ok '! grep -q "q1 keep around twenty" <<<"$got"' "q1: the other option's card did not"
ok '! grep -q "PICK-E2E q2" <<<"$got"' "q2: own words: nothing reached the session"
ok '[[ "$(grep -c "^PICK-E2E q3 keep the admission$" <<<"$got")" == 1 ]] && ! grep -q "q3 cut" <<<"$got"' "q3: the old reply's picked card reached the session, once"
log() { python3 - "$H/copilot/log.jsonl" "$@" <<'PY'
import json, sys
f, ev, q, o = sys.argv[1:]
rows = [json.loads(l) for l in open(f)] if __import__("os").path.exists(f) else []
r = [x for x in rows if x.get("ev") == ev and (x.get("card") or {}).get("q") == q and (x.get("card") or {}).get("for") == o]
print(len(r), (r[-1]["card"].get("done") or "") if r else "")
PY
}
ok '[[ "$(log approve q1 "About 18")" == "1 sent" ]]' "q1: logged approved → sent"
ok '[[ "$(log dismiss q1 "Around twenty")" == "1 "* ]]' "q1: the other option logged dismissed"
ok '[[ "$(log dismiss q2 "Show them")" == "1 "* && "$(log dismiss q2 "Round them")" == "1 "* && "$(log approve q2 "Round them")" == "0 " ]]' "q2: both cards logged dismissed, none approved"
st="$(python3 -c 'import json,sys; print(" ".join(q["id"] + "=" + q["state"] for q in json.load(open(sys.argv[1]))))' "$H/copilot/questions.json")"
ok '[[ "$st" == "q1=answered q2=answered q3=answered" ]]' "every question answered on the server ($st)"
r="$(api /api/copilot/question '{"id": "q1", "op": "answer", "text": "About 18", "server": true, "pick": "About 18"}')"
sleep 1
ok '[[ "$r" == *'"'"'"ran": []'"'"'* && "$(grep -c "q1 say about 18" "$O/t")" == 1 ]]' "a second pick of q1 runs nothing"
echo; [[ $fails -eq 0 ]] && echo "all passed" || echo "$fails failed"
exit $((fails > 0))
