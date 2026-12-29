#!/usr/bin/env bash
# a web tile's "open full size" button (↗) end to end, on a test instance of its own (unit tokenbaton-board-test-full,
# port 7496, tmux -L baton-test-full, state in ~/.cache/tokenbaton-board-test-full). One web tile per kind of target
# (a ~/ report path, an absolute report path, a :7460 report URL, an http URL elsewhere); each button gets a real mouse
# click and a new browser tab must open at the page itself. Then again as the desktop app (its user agent): reports open
# from the report server, never at baton's own address (an app before 0.5.1 drops those). tests/fullopen/app.test.mjs: the app's side. The browser runs on the test runner (tests/on-runner, nice 19 there);
# LOCAL=1 runs it here at nice 19.   tests/fullopen/e2e.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
node tests/fullopen/app.test.mjs
I="${FULL_INSTANCE:-full}"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="fullopen e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
PORT="${FULL_PORT:-7496}" H="$TOKENBATON_TEST_HOME"
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
W="$(mktemp -d "$HOME/.cache/baton-fullopen-e2e.XXXXXX")"
mkdir -p "$W/reports/audit" "$W/reports/deep/page" "$W/elsewhere"
echo '<!doctype html><title>Audit</title><h1>full-open audit</h1>' > "$W/reports/audit/index.html"
echo '<!doctype html><title>Deep</title><h1>full-open deep</h1>' > "$W/reports/deep/page/index.html"
echo '<!doctype html><title>Kept</title><h1>full-open kept</h1>' > "$W/reports/deep/kept.html"
echo '<!doctype html><title>Else</title><h1>full-open elsewhere</h1>' > "$W/elsewhere/index.html"
export TOKENBATON_REPORTS="$W/reports"
HOST0="$(tailscale ip -4 2>/dev/null | head -1)"; HOST0="${HOST0:-100.105.62.23}" RP="$(( 7900 + RANDOM % 90 ))"
export TOKENBATON_REPORTS_URL="http://$HOST0:$RP/"         # stands in for the report server (:7460) over the scratch reports
PORT="$(free_port "$PORT")"
URL="$(bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
HOST="$(sed -E 's#^https?://([^:/]+).*#\1#' <<< "$BASE")" XP="$(( 7700 + RANDOM % 200 ))"
nice -n19 python3 -I -m http.server "$XP" --bind "$HOST" --directory "$W/elsewhere" >/dev/null 2>&1 & XPID=$!
nice -n19 python3 -I -m http.server "$RP" --bind "$HOST0" --directory "$W/reports" >/dev/null 2>&1 & RPID=$!
trap 'kill $XPID $RPID 2>/dev/null; bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$W"' EXIT
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$(cat "$H/board-web.token")" "$BASE/api/sessions" && break; sleep 0.5; done
# what the server makes of each kind of target, as a copilot open card or an artifact gets it
TILES="$(TOKENBATON_HOME="$H" python3 - "$W" "$HOST" "$XP" <<'PY'
import importlib.machinery as m, importlib.util as u, json, os, sys
L = m.SourceFileLoader("bw", "bin/tokenbaton-board-web"); b = u.module_from_spec(u.spec_from_loader("bw", L)); L.exec_module(b)
w, host, xp = sys.argv[1:]; home = os.path.expanduser("~")
src = ["~" + w[len(home):] + "/reports/audit/", w + "/reports/deep/page", f"http://{host}:7460/deep/kept.html", f"http://{host}:{xp}/"]
want = ["/audit/", "/deep/page/", "/deep/kept.html", f"http://{host}:{xp}/"]
rep = os.environ["TOKENBATON_REPORTS_URL"]
out = []
for s, wt in zip(src, want):
    url, err = b.web_target(s)
    assert url and not err, (s, err)
    out.append({"src": s, "target": url, "want": wt if wt.startswith("http") else f"/r/{b.rkey()}" + wt,
                "app": wt if wt.startswith("http") else rep + wt[1:]})
print(json.dumps(out))
PY
)"
fails=0
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env TILES="$TILES" node tests/fullopen/e2e.mjs "$URL" || fails=1
else timeout 300 tests/on-runner env TILES="$TILES" node tests/fullopen/e2e.mjs "$URL" || fails=1; fi
echo; [[ $fails == 0 ]] && echo "fullopen e2e: all passed" || { echo "fullopen e2e: failed"; exit 1; }
