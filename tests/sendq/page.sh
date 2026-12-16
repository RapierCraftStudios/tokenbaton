#!/usr/bin/env bash
# Held sends in a real browser, on a test instance of its own (unit tokenbaton-board-test-sendq, port 7527, tmux -L
# baton-test-sendq). A stand-in Claude (tests/sendq/fake-claude.py) shows a permission prompt; the page sends to it by
# voice (batonVoiceHost.send, what a dictation does) and from its reply box, on a desktop and at 390 px: each shows as
# QUEUED on the tile at once, ✕ takes one back, a reload keeps them. Then the prompt is answered: every held send is
# delivered exactly once, in order, the cancelled one never, and no key ever reached the prompt. Then a voice send to a
# working session goes straight in. Last, a stand-in Codex: held while its turn runs (QUEUED, 'sends when its turn ends',
# Send now), delivered within about 1 s of its end, held across its pane's process being replaced, and Send now. The browser (tests/sendq/page.mjs) runs on Legion (legion-run, nice 19 there);
# LOCAL=1 runs it here at nice 19. SHOT=<dir> keeps its screenshots there.   tests/sendq/page.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
I=sendq
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="sendq page $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0
PORT="${SENDQ_PORT:-7527}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
O="$(mktemp -d "$HOME/.cache/sendqpage-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$O"' EXIT
while ss -ltn 2>/dev/null | grep -q ":$PORT "; do PORT=$((PORT+10)); done
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}"
TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
CTL="$O/ctl.json" OUT="$O/out.log"
ctl() { printf '{"state": "%s"}' "$1" > "$CTL.tmp" && mv "$CTL.tmp" "$CTL"; }
ctl ask
PANE="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -c "$PWD" "env FAKE_CTL=$CTL FAKE_OUT=$OUT python3 $PWD/tests/sendq/fake-claude.py")"
python3 - "$H/test-own-panes.json" "$PANE" <<'PY'
import json, sys
f, pane = sys.argv[1:]
try: own = set(json.load(open(f)))
except (OSError, ValueError): own = set()
json.dump(sorted(own | {pane}), open(f, "w"))
PY
echo "   session $PANE, page against $BASE"
state() { curl -s -H "Cookie: bt=$TOK" "$BASE/api/sessions" | python3 -c 'import json,sys
d = json.load(sys.stdin); s = [x for x in d["sessions"] if x["id"] == sys.argv[1]]
print(s[0]["state"] + " " + str(len(s[0].get("sendq") or [])) if s else "none")' "$PANE" 2>/dev/null; }
for i in $(seq 1 60); do [[ "$(state)" == ask* ]] && break; sleep 0.5; done
page() {
  if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env SHOT="${SHOT:-}" node tests/sendq/page.mjs "$URL" "$PANE" "$1"
  else timeout 300 legion-run env SHOT="${SHOT:-}" nice -n19 node tests/sendq/page.mjs "$URL" "$PANE" "$1"; fi
}
fails=0
ok() { if eval "$2"; then echo "PASS  $1"; else echo "FAIL  $1"; fails=$((fails+1)); fi; }
page held > "$O/held.log" 2>&1 || fails=$((fails+1))
{ grep -v '^SHOTB64:' "$O/held.log" || true; } | sed 's/^/   /'
if [[ -n "${SHOT:-}" ]]; then mkdir -p "$SHOT"; python3 - "$O/held.log" "$SHOT" <<'PY2'
import base64, re, sys
for l in open(sys.argv[1], errors="replace"):
    m = re.match(r"SHOTB64:([\w-]+):([A-Za-z0-9+/=]+)", l.strip())
    if m: open(f"{sys.argv[2]}/sendq-{m[1]}.png", "wb").write(base64.b64decode(m[2]))
PY2
fi
ok "nothing was typed while the prompt was on screen" "! grep -q . '$OUT' 2>/dev/null"
ctl busy                                                    # the prompt is answered; the turn goes on
for i in $(seq 1 40); do [[ "$(state)" == busy\ 0 ]] && break; sleep 0.5; done
sleep 1
WANT=$'SUBMIT voice to a prompt @1500\nSUBMIT typed to a prompt @1500\nSUBMIT voice to a prompt @390\nSUBMIT typed to a prompt @390'
ok "every held send delivered once the prompt is gone, in order, exactly once" "[[ \"\$(cat '$OUT')\" == \"\$WANT\" ]]"
ok "the cancelled ones never" "! grep -q cancel '$OUT'"
ok "no key reached the prompt" "! grep -q PROMPTKEY '$OUT'"
[[ $fails == 0 ]] || { echo "   delivered:"; sed 's/^/     /' "$OUT"; }
page after | sed 's/^/   /'; [[ ${PIPESTATUS[0]} == 0 ]] || fails=$((fails+1))
ok "a voice send to a working session went straight in, once" "[[ \$(grep -c '^SUBMIT voice while working @390\$' '$OUT') == 1 ]]"

# a stand-in Codex (tests/codex/fake-codex.py): held while its turn runs, delivered when it ends; held across its pane's
# process being replaced (a new pid); Send now
CX="$O/cx.ctl" CXO="$O/cx.out" CXH="$O/codex" SID=01a279f2-f976-7d60-a2b9-3fe8352c5cd5
mkdir -p "$CXH/sessions"; : > "$CX"
CXENV="env CODEX_HOME=$CXH FAKE_CTL=$CX FAKE_SUBMITS=$CXO FAKE_SID=$SID"
CPANE="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -c "$PWD" "$CXENV python3 $PWD/tests/codex/fake-codex.py")"
python3 - "$H/test-own-panes.json" "$CPANE" <<'PY'
import json, sys
f, pane = sys.argv[1:]
try: own = set(json.load(open(f)))
except (OSError, ValueError): own = set()
json.dump(sorted(own | {pane}), open(f, "w"))
PY
cstate() { PANE="$CPANE" state; }
cpage() {
  if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env SHOT="${SHOT:-}" node tests/sendq/page.mjs "$URL" "$CPANE" "$1" "$2"
  else timeout 300 legion-run env SHOT="${SHOT:-}" nice -n19 node tests/sendq/page.mjs "$URL" "$CPANE" "$1" "$2"; fi
}
submitted() { grep -qxF "SUBMIT $1" "$CXO" 2>/dev/null; }
for i in $(seq 1 40); do [[ "$(cstate)" == idle* ]] && break; sleep 0.5; done
echo "   codex $CPANE"
echo "work Investigating where the upload section belongs and whether it should move into quickstart, at length, past the pane's width" >> "$CX"
echo "spam 400" >> "$CX"
for i in $(seq 1 40); do [[ "$(cstate)" == busy* ]] && break; sleep 0.5; done
cpage cxhold "codex: held @1500" | grep -v '^SHOTB64:' | sed 's/^/   /'; [[ ${PIPESTATUS[0]} == 0 ]] || fails=$((fails+1))
sleep 1.5
ok "nothing typed into the running Codex turn" "! grep -q 'KEY_WHILE_WORKING\\|SUBMIT' '$CXO' 2>/dev/null"
echo done >> "$CX"; t0=$(date +%s%N)
for i in $(seq 1 50); do submitted "codex: held @1500" && break; sleep 0.1; done
ms=$(( ($(date +%s%N) - t0) / 1000000 ))
ok "its turn ends: delivered, within about 1 s ($ms ms)" "submitted 'codex: held @1500' && (( ms < 1500 ))"
cpage cxgone "codex: held @1500" | sed 's/^/   /'; [[ ${PIPESTATUS[0]} == 0 ]] || fails=$((fails+1))
for i in $(seq 1 20); do [[ "$(cstate)" == idle* ]] && break; sleep 0.5; done
echo "work Running the upload tests" >> "$CX"
for i in $(seq 1 40); do [[ "$(cstate)" == busy* ]] && break; sleep 0.5; done
cpage cxhold "codex: across a new pid" | grep -v '^SHOTB64:' | sed 's/^/   /'; [[ ${PIPESTATUS[0]} == 0 ]] || fails=$((fails+1))
OLDPID="$(tmux -L "$S" display -p -t "$CPANE" '#{pane_pid}')"
tmux -L "$S" respawn-pane -k -t "$CPANE" "$CXENV python3 $PWD/tests/codex/fake-codex.py resume $SID"
for i in $(seq 1 80); do submitted "codex: across a new pid" && break; sleep 0.1; done
ok "the pane's process replaced (pid $OLDPID -> $(tmux -L "$S" display -p -t "$CPANE" '#{pane_pid}')): delivered to the Codex there" "submitted 'codex: across a new pid'"
ok "…never to the ended log" "! grep -q 'across a new pid' '$H/baton-sendq.json.ended.jsonl' 2>/dev/null"
for i in $(seq 1 20); do [[ "$(cstate)" == idle* ]] && break; sleep 0.5; done
echo "work Refactoring the upload module" >> "$CX"
for i in $(seq 1 40); do [[ "$(cstate)" == busy* ]] && break; sleep 0.5; done
cpage cxhold "codex: send now" | grep -v '^SHOTB64:' | sed 's/^/   /'; [[ ${PIPESTATUS[0]} == 0 ]] || fails=$((fails+1))
cpage cxnow "codex: send now" | sed 's/^/   /'; [[ ${PIPESTATUS[0]} == 0 ]] || fails=$((fails+1))
ok "Send now typed it at once, once" "[[ \$(grep -cxF 'SUBMIT codex: send now' '$CXO') == 1 ]]"
echo; [[ $fails == 0 ]] && echo "sendq page: all passed" || echo "sendq page: FAILED ($fails)"
exit $((fails > 0))
