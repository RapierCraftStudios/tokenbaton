#!/usr/bin/env bash
# the copilot panel's session-flow cards (new with name/group/worktree/tracker, exit) in a real browser, on a test instance
# of its own (unit tokenbaton-board-test-sflowpage, port 7498, tmux -L baton-test-sflowpage, state in
# ~/.cache/tokenbaton-board-test-sflowpage) with a stand-in copilot (tests/sessionflow/fake-cop.py) and stand-in sessions
# (tests/sessionflow/fake-launch.sh for started ones; fake idle sessions in fixture git clones for the exit cards).
# The browser (tests/sessionflow/page.mjs) runs on the test runner (tests/on-runner, nice 19 there); LOCAL=1 runs it here at nice 19.
# SHOT=<dir> keeps screenshots of the cards there.   tests/sessionflow/page.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
I="${SFLOWPAGE_INSTANCE:-sflowpage}"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="sessionflow page $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
PORT="${SFLOWPAGE_PORT:-7498}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
R="$(mktemp -d "$HOME/.cache/sflowpage-XXXX")"; O="$R/out"; mkdir -p "$O"
git_() { git -c user.email=t@t -c user.name=t -c init.defaultBranch=main "$@"; }
# fixture: a bare origin, the project clone (new cards start worktrees off it) and one clone per stand-in session, all pushed
git_ init -q --bare "$R/origin.git"
git_ clone -q "$R/origin.git" "$R/proj" 2>/dev/null; echo hi > "$R/proj/README"; git_ -C "$R/proj" add -A; git_ -C "$R/proj" commit -qm init; git_ -C "$R/proj" push -q origin main
for n in 1 2 3 4 5; do git_ clone -q "$R/origin.git" "$R/c$n" 2>/dev/null; done
HOST="$(tailscale ip -4 2>/dev/null | head -1)"; HOST="${HOST:-100.105.62.23}"; CP="$(( 7900 + RANDOM % 90 ))"
cat > "$R/ctl.py" <<'PY'
import http.server, os, shutil, sys
R, host, port = sys.argv[1:]
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        _, op, n = (self.path.split("/") + ["", ""])[:3]
        f = f"{R}/c{n}/dirty.txt"
        if op == "dirty": open(f, "w").write("x\n")
        elif op == "clean" and os.path.exists(f): os.remove(f)
        elif op == "gone" and n in ("1", "2", "3", "4", "5"): shutil.rmtree(f"{R}/c{n}")      # a fixture clone, as a deleted worktree
        t = f"{R}/out/typed{n}"
        body = (open(t).read() if os.path.exists(t) else "") if op == "typed" else "ok"
        self.send_response(200); self.end_headers(); self.wfile.write(body.encode())
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer((host, int(port)), H).serve_forever()
PY
nice -n19 python3 -I "$R/ctl.py" "$R" "$HOST" "$CP" >/dev/null 2>&1 & CPID=$!
trap 'kill $CPID 2>/dev/null; bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$R"' EXIT
ready=""; for i in $(seq 1 30); do curl -sf -o /dev/null "http://$HOST:$CP/ping" && { ready=1; break; }; sleep 0.2; done
[[ -n "$ready" ]] || { echo "control server didn't start" >&2; exit 1; }
L="$PWD/tests/sessionflow/fake-launch.sh"
for i in $(seq 1 60); do [[ -x "$L" ]] && break; sleep 5; done
[[ -x "$L" ]] || { echo "tests/sessionflow/fake-launch.sh is missing" >&2; exit 1; }
PORT="$(free_port "$PORT")"
URL="$(TOKENBATON_COP_FAKE="$PWD/tests/sessionflow/fake-cop.py" TOKENBATON_TEST_LAUNCH="$L" FAKE_DELAY=0.001 bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
TOK="$(cat "$H/board-web.token")"
fails=0
ok() { if eval "$1"; then echo "PASS $2"; else echo "FAIL $2"; fails=$((fails+1)); fi; }
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
# a tracker for the new card to link to
TOKENBATON_HOME="$H" python3 - <<'PY'
import importlib.machinery as m, importlib.util as u
L = m.SourceFileLoader("bw", "bin/tokenbaton-board-web"); b = u.module_from_spec(u.spec_from_loader("bw", L)); L.exec_module(b)
b.track_one({"do": "track", "id": "k1", "title": "Login redirect fix"})
PY
PANES=()
for n in 1 2 3 4 5; do
  p="$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -c "$R/c$n" -e "FAKE_SID=11111111-2222-4333-8444-0000000f0$n" -e "FAKE_OUT=$O/typed$n" "python3 $PWD/tests/decisions/fake-idle.py")"
  PANES+=("$p")
done
python3 -c 'import json,sys; json.dump(sys.argv[2:], open(sys.argv[1], "w"))' "$H/test-own-panes.json" "${PANES[@]}"
echo "   stand-in sessions ${PANES[*]}; fixture $R; page against $BASE"
CFG="$(python3 -c 'import json,sys; print(json.dumps({"dir": sys.argv[1], "p": sys.argv[4:], "ctl": f"http://{sys.argv[2]}:{sys.argv[3]}"}))' "$R/proj" "$HOST" "$CP" "${PANES[@]}")"
SHOTV=""; [[ -n "${SHOT:-}" ]] && SHOTV=1
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env CFG="$CFG" SHOT="$SHOTV" BATON_TEST_TOKEN="$TOK" node tests/sessionflow/page.mjs "$BASE" > "$O/page.log" 2>&1 && rc=0 || rc=$?
else timeout 300 tests/on-runner env CFG="$CFG" SHOT="$SHOTV" BATON_TEST_TOKEN="$TOK" node tests/sessionflow/page.mjs "$BASE" > "$O/page.log" 2>&1 && rc=0 || rc=$?; fi
grep -v '^SHOTB64:' "$O/page.log" | sed 's/^/   /'
if [[ -n "${SHOT:-}" ]]; then mkdir -p "$SHOT"; python3 - "$O/page.log" "$SHOT" <<'PY'
import base64, re, sys
d = {}
for l in open(sys.argv[1], errors="replace"):
    m = re.match(r"SHOTB64:([\w-]+):([A-Za-z0-9+/=]+)", l.strip())
    if m: d[m[1]] = d.get(m[1], "") + m[2]
for k, v in d.items(): open(f"{sys.argv[2]}/sflow-{k}.png", "wb").write(base64.b64decode(v))
PY
echo "   screenshots in $SHOT"; fi
ok '[[ $rc == 0 ]]' "page checks"
# what happened on disk: the started sessions got their worktrees (off origin/main, new branch) and ran in them
for w in fix-login add-docs; do
  ok '[[ -d "$R/proj-wt/$w" && "$(git -C "$R/proj-wt/$w" rev-parse --abbrev-ref HEAD)" == "$w" ]]' "worktree $w exists on branch $w"
  ok '[[ "$(git -C "$R/proj-wt/$w" rev-parse HEAD)" == "$(git -C "$R/proj" rev-parse origin/main)" ]]' "worktree $w is at origin/main"
  got=""; for i in $(seq 1 20); do got="$(grep -l "\"cwd\": \"$R/proj-wt/$w\"" "$H"/launched/*.json 2>/dev/null | head -1 || true)"; [[ -n "$got" ]] && break; sleep 0.5; done
  ok '[[ -n "$got" ]]' "a session was launched with cwd the $w worktree"
done
ok '[[ "$(cat "$O/typed1")" == "/exit" && "$(cat "$O/typed2")" == "/exit" && "$(cat "$O/typed3")" == "/exit" && "$(cat "$O/typed5")" == "/exit" && ! -s "$O/typed4" ]]' "/exit reached exactly the four approved (clean, with work left in the folder, folder gone), not the one still waiting"
echo; [[ $fails == 0 ]] && echo "sessionflow page e2e: all passed" || { echo "sessionflow page e2e: $fails failed"; exit 1; }
