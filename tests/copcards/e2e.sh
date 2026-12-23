#!/usr/bin/env bash
# Copilot chat labels end to end, on a test instance of its own (unit tokenbaton-board-test-copcards, port 7462 or the next free, tmux -L
# baton-test-copcards, state in ~/.cache/tokenbaton-board-test-copcards): two idle stand-in sessions, the stand-in copilot
# (tests/tray/fake-cop.py) proposing two sends, a question and a memory note. The browser (tests/copcards/page.mjs) runs
# on Legion at nice 19 (LOCAL=1: here at nice 19), desktop 1440 then phone 390. SHOT=<dir> keeps its screenshots.
#   tests/copcards/e2e.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
I=copcards
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="copcards e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_COP_FAKE="$PWD/tests/tray/fake-cop.py" TOKENBATON_BOARD_AUTOLABEL=0
# only this run's own browser gets in: a page left open on Legion since an earlier run would sign itself in (tailnet trust) and save its old tabs here
export TOKENBATON_BOARD_UNTRUSTED=legion
PORT="${COPCARDS_PORT:-7462}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
# grep reads to the end: with -q it leaves early, ss then dies of SIGPIPE, and under pipefail a taken port looks free now and then
while ss -ltn 2>/dev/null | grep ":$PORT " >/dev/null; do PORT=$((PORT+10)); done
O="$(mktemp -d "$HOME/.cache/copcards-XXXXXX")"
trap 'nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; tmux -L "$S" kill-server 2>/dev/null; rm -rf "$O"' EXIT
URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}"
for i in $(seq 1 60); do curl -sf -o /dev/null "$BASE/" && break; sleep 0.5; done
TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
PANES=(); k=0
for name in lanes header; do
  k=$((k+1)); mkdir -p "$O/$name"
  p="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -c "$O/$name" -e "FAKE_SID=11111111-2222-4333-8444-0000000c0$k" -e "FAKE_OUT=$O/typed$k" "python3 $PWD/tests/decisions/fake-idle.py")"
  [[ "$p" == %* ]] || { echo "FAIL no pane id for $name"; exit 1; }; PANES+=("$p")
done
python3 -c 'import json,sys; json.dump(sys.argv[2:], open(sys.argv[1], "w"))' "$H/test-own-panes.json" "${PANES[@]}"
k=0
for name in lanes header; do      # each pane's label, once the instance has seen it (it answers 400 until then)
  p="${PANES[$k]}"; k=$((k+1))
  for i in $(seq 1 120); do
    r="$(curl -s -H "Cookie: bt=$TOK" -H 'X-Board: 1' -H 'Content-Type: application/json' -d "{\"id\":\"$p\",\"label\":\"$name\"}" "$BASE/api/meta")"
    grep -q '"error"' <<<"$r" || break; sleep 0.5
  done
  grep -q '"error"' <<<"$r" && { echo "FAIL labelling $p: $r"; exit 1; }
done
CFG="$(python3 -c 'import json,sys; print(json.dumps({"p": sys.argv[1:]}))' "${PANES[@]}")"
echo "   page against $BASE (panes ${PANES[*]})"
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env CFG="$CFG" BATON_TEST_TOKEN="$TOK" node tests/copcards/page.mjs "$BASE" > "$O/page.log" 2>&1; rc=$?
else timeout 500 legion-run env CFG="$CFG" BATON_TEST_TOKEN="$TOK" node tests/copcards/page.mjs "$BASE" > "$O/page.log" 2>&1; rc=$?; fi
{ grep -av '^SHOTB64:' "$O/page.log" || true; } | sed 's/^/   /'
if [[ -n "${SHOT:-}" ]]; then mkdir -p "$SHOT"; python3 - "$O/page.log" "$SHOT" <<'PY'
import base64, re, sys
d = {}
for l in open(sys.argv[1], errors="replace"):
    m = re.match(r"SHOTB64:([\w-]+):([A-Za-z0-9+/=]+)", l.strip())
    if m: d[m[1]] = d.get(m[1], "") + m[2]
for k, v in d.items(): open(f"{sys.argv[2]}/{k}.png", "wb").write(base64.b64decode(v))
print("   wrote", len(d), "shots to", sys.argv[2])
PY
fi
# what the stand-ins received: the approved sends reached lanes, the dismissed ones never reached header
if grep -q "e2e dk one" "$O/typed1" 2>/dev/null && grep -q "e2e ph one" "$O/typed1" 2>/dev/null; then echo "   PASS  approved sends reached lanes"; else echo "   FAIL  approved sends reached lanes: $(head -c 300 "$O/typed1" 2>/dev/null)"; rc=1; fi
if ! grep -q "e2e" "$O/typed2" 2>/dev/null; then echo "   PASS  dismissed sends never reached header"; else echo "   FAIL  header received: $(head -c 300 "$O/typed2")"; rc=1; fi
echo; [[ $rc == 0 ]] && echo "copcards e2e: all passed" || echo "copcards e2e: failed"
exit $rc
