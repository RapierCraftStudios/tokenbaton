#!/usr/bin/env bash
# approve all end to end, on a test baton of its own (127.0.0.1:7480, tmux -L baton-test-batch-<port>, state in a temp dir)
# that answers every POST 2 s late (TOKENBATON_TEST_POST_DELAY), like a loaded live baton. Four stand-in sessions record
# every line they're sent and when; the page (tests/decisions/batch-page.mjs, headless Chromium) clicks like the owner:
#   round 1: 8 send cards (2 per session), one click: all approved within 100 ms, all sent within about 3 s
#   round 2: a 30-minute-old reply (outdated), 6 cards over 3 sessions, Approve all double-clicked and called again:
#            approved within 100 ms with no per-card confirm, done in under 3 s
#   every session receives each of its cards exactly once, in the order they were written
# All of it runs on the test runner (LOCAL=1: here), baton beside the browser: the times are baton's, not the internet's.
# With the browser alone there, 200 to 1500 ms of each batch were the way between the two machines (2026-12-29), while
# baton took 2449 to 2525 ms every time, so "under 3 s" failed or passed by the network.
# The instance and its tmux server are removed at the end.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ "${LOCAL:-0}" == 1 ]] || exec timeout 300 tests/on-runner env LOCAL=1 BATCH_PORT="${BATCH_PORT:-7480}" tests/decisions/batch-e2e.sh
. tests/port.sh
PORT="$(free_port "${BATCH_PORT:-7480}")" BASE="" SP=""
S="baton-test-batch-$PORT" H="$(mktemp -d /tmp/batch-home-XXXXXX)" O="$(mktemp -d /tmp/batch-e2e-XXXXXX)"
export TOKENBATON_HOME="$H" TOKENBATON_BOARD_TEST=1 TOKENBATON_TMUX_SOCKET="$S" TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_TEST_POST_DELAY=2 \
  TOKENBATON_COP_FAKE="$PWD/tests/stream/fake-claude.py" TOKENBATON_ASKS_LOOP=0 TOKENBATON_TRACK_GH=0 BATON_STT_AUTOFETCH=0
unset TMUX TMUX_PANE || true
trap '[[ -z "$SP" ]] || { kill "$SP" 2>/dev/null; wait "$SP" 2>/dev/null; } || true; tmux -L "$S" kill-server 2>/dev/null || true; rm -rf "$H" "$O"' EXIT
mkdir -p "$H/panes"
tmux -L "$S" -f /dev/null new-session -d -s test -x 200 -y 50; tmux -L "$S" set-environment -g TOKENBATON_HOME "$H"
nice -n19 python3 bin/tokenbaton-board-web --bind 127.0.0.1 --port "$PORT" >"$O/server.log" 2>&1 & SP=$!
BASE="http://127.0.0.1:$PORT"
for i in $(seq 1 40); do curl -s -o /dev/null "$BASE/" && break; sleep 0.5; done
fails=0
ok() { if eval "$1"; then echo "PASS $2"; else echo "FAIL $2"; fails=$((fails+1)); fi; }
PANES=()
for k in 1 2 3 4; do
  PANES+=("$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -e "FAKE_SID=11111111-2222-4333-8444-00000000c0$k" -e "FAKE_OUT=$O/s$k" -e FAKE_TS=1 \
       "python3 $PWD/tests/decisions/fake-idle.py")")
done
python3 -c 'import json,sys; json.dump(sys.argv[2:], open(sys.argv[1], "w"))' "$H/test-own-panes.json" "${PANES[@]}"
LIST="$(IFS=,; echo "${PANES[*]}")"
echo "   stand-in sessions $LIST; page against $BASE"
TOK="$(cat "$H/board-web.token")"
BATON_TEST_TOKEN="$TOK" nice -n19 node tests/decisions/batch-page.mjs "$BASE" "$LIST" > "$O/page.log" 2>&1 && rc=0 || rc=$?
grep -vE '^(CLICK|RESULT)' "$O/page.log" | sed 's/^/   /'
ok '[[ $rc == 0 ]]' "page checks"
for i in $(seq 1 40); do      # every card typed (a session's cards one after another): up to 20 s on a loaded machine
  n=0; for k in 1 2 3 4; do n=$((n + $(wc -l < "$O/s$k" 2>/dev/null || echo 0))); done; [[ $n -ge 14 ]] && break; sleep 0.5
done
sleep 1                       # and nothing more arrives after them
k=0
for p in "${PANES[@]}"; do
  k=$((k+1)); got="$(cut -f2- "$O/s$k" 2>/dev/null || true)"
  want="$(printf 'BATCH-E2E card %s to %s\n' $((k-1)) "$p" $((k+3)) "$p"; if [[ $k -le 3 ]]; then printf 'DBL-E2E card %s to %s\n' $((k-1)) "$p" $((k+2)) "$p"; fi)"
  ok '[[ "$got" == "$want" ]]' "session $p received each of its cards exactly once, in order"
  [[ "$got" == "$want" ]] || { echo "     got:"; sed 's/^/       /' <<<"$got"; echo "     want:"; sed 's/^/       /' <<<"$want"; }
done
# each card logged as approved once, and one copilot task each (the server logs them with the batch)
sleep 3
read -r na nt < <(python3 - "$H" <<'PY'
import json, os, sys
h = sys.argv[1]
log = [json.loads(l) for l in open(os.path.join(h, "copilot", "log.jsonl")) if l.strip()] if os.path.exists(os.path.join(h, "copilot", "log.jsonl")) else []
ap = [d for d in log if d.get("ev") == "approve" and "-E2E card" in str((d.get("card") or {}).get("text", ""))]
tf = os.path.join(h, "baton-cop-tasks.json")
ts = json.load(open(tf)) if os.path.exists(tf) else []
ts = ts.get("tasks", ts) if isinstance(ts, dict) else ts
print(len(ap), len([t for t in ts if "-E2E card" in t.get("q", "")]))
PY
)
echo "   logged approvals $na, copilot tasks $nt"
ok '[[ $na == 14 && $nt == 14 ]]' "each card logged as approved once, with one task each"
# when the text actually landed in the panes (the page's clicks are in epoch ms, from the same clock)
python3 - "$O" <<'PY'
import glob, sys
o = sys.argv[1]
log = open(o + "/page.log").read().split("\n")
c1 = next((int(l.split()[1]) for l in log if l.startswith("CLICK1 ")), 0)
c2 = next((int(l.split()[1]) for l in log if l.startswith("CLICK2 ")), 0)
rows = [l.split("\t", 1) for f in glob.glob(o + "/s*") for l in open(f).read().splitlines() if "\t" in l]
last1 = max((int(t) for t, x in rows if x.startswith("BATCH-E2E")), default=0)
last2 = max((int(t) for t, x in rows if x.startswith("DBL-E2E")), default=0)
if c1 and last1:
    print(f"   typed into the panes: round 1 last card {last1 - c1} ms after the click; round 2 {last2 - c2} ms after the double click")
PY
echo; [[ $fails -eq 0 ]] && echo "all passed" || echo "$fails failed"
exit $((fails > 0))
