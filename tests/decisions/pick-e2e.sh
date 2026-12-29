#!/usr/bin/env bash
# a decision's option pick end to end, on a test instance of its own (unit tokenbaton-board-test-pick, port 7477, tmux
# -L baton-test-pick, state in ~/.cache/tokenbaton-board-test-pick): three open questions to a stand-in session that
# records every line it is sent; the page (tests/decisions/pick-page.mjs, headless Chromium, on the test runner unless LOCAL=1)
# clicks the way the owner does. Checks here read the session's pane and the server's own files:
# The server answers /api/copilot/question 2 s late (TOKENBATON_TEST_QDELAY), like a loaded live baton.
#   q1 picked from its record (after a reload), triple-clicked: the picked option's card reaches the pane once; the
#      log has it approved (sent) and the other option dismissed; a later pick of it runs nothing ("already")
#   q4 three concurrent answers through the API: one runs its card once, two are repeats
#   q2 answered in the owner's own words: nothing reaches the pane, both cards are logged superseded ("free-text answer"),
#      not dismissed: the owner didn't say no to them (b937980)
#   q3 picked in a 30-minute-old reply on the page: its card reaches the pane, once
#   q5 'Later' needs no action, q6 the copilot carries out itself: the note says so, never "nothing was sent"
#   q7 its option was renamed in the tray after the page got its reply: the record's card runs, once, and the note says it ran
#   the server passes each ANSWER to the copilot once (stand-in copilot: tests/stream/fake-claude.py)
# The instance and its tmux server are removed at the end.
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
N="${PICK_NAME:-pick}"        # another instance when that one is busy: PICK_NAME=pick2 PICK_PORT=7481
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$N TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$N"
export TOKENBATON_TEST_TMUX=baton-test-$N TOKENBATON_TEST_OWNER="${TOKENBATON_TEST_OWNER:-decisions pick e2e}" TOKENBATON_TEST_HOURS=1
PORT="${PICK_PORT:-7477}" H="$TOKENBATON_TEST_HOME" S=baton-test-$N
O="$(mktemp -d /tmp/pick-e2e-XXXXXX)"
PORT="$(free_port "$PORT")"
URL="$(TOKENBATON_COP_FAKE="$PWD/tests/stream/fake-claude.py" FAKE_DELAY=0.001 TOKENBATON_TEST_QDELAY=2 bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
trap 'bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
fails=0
ok() { if eval "$1"; then echo "PASS $2"; else echo "FAIL $2"; fails=$((fails+1)); fi; }
api() { curl -s -H "Cookie: bt=$(cat "$H/board-web.token")" -H "X-Board: 1" -H "Origin: $BASE" -H "User-Agent: Mozilla/5.0 (test: the owner's page)" -H "Content-Type: application/json" "$BASE$1" ${2:+--data-binary "$2"}; }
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
           rec("q3", "Keep the failing-check admission?", ["Go", "Cut it"], []),
           {**rec("q5", "Restart tonight?", ["Restart", "Later"], [card("q5", "Restart", "PICK-E2E q5 restart")]), "then": ["", "none"]},
           rec("q6", "Slow the loop down?", ["Slow it down", "Leave it"], []),
           rec("q7", "Ship the page?", ["Ship it today", "Hold"], [card("q7", "Ship it today", "PICK-E2E q7 ship")]),
           rec("q4", "Both?", ["Both", "One"], [card("q4", "Both", "PICK-E2E q4 both"), card("q4", "One", "PICK-E2E q4 one")])], open(f, "w"))
PY
echo "   stand-in session $T; page against $BASE"
TOK="$(cat "$H/board-web.token")"
if [[ "${LOCAL:-0}" == 1 ]]; then
  BATON_TEST_TOKEN="$TOK" nice -n19 node tests/decisions/pick-page.mjs "$BASE" "$T" > "$O/page.log" 2>&1 && rc=0 || rc=$?
else
  timeout 300 tests/on-runner env BATON_TEST_TOKEN="$TOK" node tests/decisions/pick-page.mjs "$BASE" "$T" > "$O/page.log" 2>&1 && rc=0 || rc=$?
fi
grep -v '^FB ' "$O/page.log" | sed 's/^/   /'
ok '[[ $rc == 0 ]]' "page checks"
sleep 2
got="$(cat "$O/t" 2>/dev/null || true)"; echo "   the pane received:"; sed 's/^/     /' <<<"${got:-(nothing)}"
ok '[[ "$(grep -c "^PICK-E2E q1 say about 18$" <<<"$got")" == 1 ]]' "q1: the picked option's card reached the session, once"
ok '! grep -q "q1 keep around twenty" <<<"$got"' "q1: the other option's card did not"
ok '! grep -q "PICK-E2E q2" <<<"$got"' "q2: own words: nothing reached the session"
ok '[[ "$(grep -c "^PICK-E2E q3 keep the admission$" <<<"$got")" == 1 ]] && ! grep -q "q3 cut" <<<"$got"' "q3: the old reply's picked card reached the session, once"
ok '! grep -q "PICK-E2E q5" <<<"$got"' "q5: 'Later' sent nothing"
ok '[[ "$(grep -c "^PICK-E2E q7 ship$" <<<"$got")" == 1 ]] && ! grep -q "q7 stale" <<<"$got"' "q7: the renamed option's card reached the session, once, from the record"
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
ok '[[ "$(log supersede q2 "Show them")" == "1 "* && "$(log supersede q2 "Round them")" == "1 "* ]]' "q2: both cards logged superseded by the answer, once each"
ok '[[ "$(log dismiss q2 "Show them")$(log dismiss q2 "Round them")$(log approve q2 "Show them")$(log approve q2 "Round them")" == "0 0 0 0 " ]]' "q2: neither logged dismissed or approved"
st="$(python3 -c 'import json,sys; print(" ".join(q["id"] + "=" + q["state"] for q in json.load(open(sys.argv[1]))))' "$H/copilot/questions.json")"
ok '[[ "$st" == "q1=answered q2=answered q3=answered q5=answered q6=answered q7=answered q4=open" ]]' "every question the page answered is answered on the server ($st)"
r="$(api /api/copilot/question '{"id": "q1", "op": "answer", "text": "About 18", "server": true, "pick": "About 18"}')"
sleep 1
ok '[[ "$r" == *'"'"'"already": "About 18"'"'"'* && "$r" != *'"'"'"ran"'"'"'* && "$(grep -c "q1 say about 18" "$O/t")" == 1 ]]' "a second pick of q1 runs nothing and says it was already answered"
# three answers to q4 at once through the API (two tabs, retries), all inside the 2 s delay: one runs, two are repeats
for i in 1 2 3; do api /api/copilot/question '{"id": "q4", "op": "answer", "text": "Both", "server": true, "pick": "Both"}' > "$O/q4.$i" & done; wait
sleep 1; for f in "$O"/q4.*; do echo "   q4 reply: $(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d.pop("questions",0); print(json.dumps(d))' "$f")"; done
ok '[[ "$(grep -l '"'"'"ran"'"'"' "$O"/q4.* | wc -l)" == 1 && "$(grep -l '"'"'"already": "Both"'"'"' "$O"/q4.* | wc -l)" == 2 && "$(grep -c "PICK-E2E q4 both" "$O/t")" == 1 ]]' "q4: three concurrent answers: one runs its card once, two are repeats"
# the server delivers each answer once (a stand-in copilot answers): twice in one message, then again in a later
# turn (a retry, or a stopped answer restarted with its original message), reach the copilot once in all
api /api/copilot '{"msg": "ANSWER [q2] Show the PR counts?: Round them\nANSWER [q2] Show the PR counts?: Round them\nalso: hi"}' >/dev/null
api /api/copilot '{"msg": "ANSWER [q2] Show the PR counts?: Round them\n\nCORRECTION (I stopped your previous answer to add this; it wins where it conflicts):\n- [answer q2] ANSWER [q2] Show the PR counts?: Round them"}' >/dev/null
n2="$(python3 - "$H/copilot/log.jsonl" <<'PY'
import json, sys
print(" ".join(str(d["msg"].count("ANSWER [q2]")) for d in map(json.loads, open(sys.argv[1])) if d.get("ev") == "turn" and not d["msg"].startswith("BATON WAKE")))     # an automatic update may come in between
PY
)"
ok '[[ "$n2" == "1 0" ]]' "the server delivers an answer once: in one message, and again later (ANSWER [q2] per turn: $n2)"
echo; [[ $fails -eq 0 ]] && echo "all passed" || echo "$fails failed"
exit $((fails > 0))
