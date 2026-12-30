#!/usr/bin/env bash
# panel tiles end to end, on a test instance of its own (unit tokenbaton-board-test-pt, port 7478, tmux -L baton-test-pt,
# state in ~/.cache/tokenbaton-board-test-pt): sketch tiles, drag/resize/snap, reload, the Board tab, an artifact a
# stand-in session announces (its tab, a working web tile, the update badge), project icons, the copilot's open card.
# Reports and projects live in a scratch folder under ~/.cache (icons are only looked up under home); all removed at the end.
# The browser runs on the test runner (tests/on-runner; LOCAL=1 runs it here, niced); what it needs done here goes through ctl.py.
#   tests/panels/e2e.sh [--shots <dir on the browser's machine>]
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
I="${PT_INSTANCE:-pt}"                # PT_INSTANCE=<x> PT_PORT=<n>: another instance, when this one is busy
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="panels e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
PORT="${PT_PORT:-7478}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
W="$(mktemp -d "$HOME/.cache/baton-panels-e2e.XXXXXX")"
mkdir -p "$W/reports/demo" "$W/proj/.git" "$W/proj/.baton" "$W/proj/brand" "$W/plain/.git"
cat > "$W/reports/demo/index.html" <<'HTML'
<!doctype html><title>Demo</title><h1 id="hello">Panels e2e report v1</h1><img id="pic" src="pic.svg" width="40" height="40">
<script>document.body.dataset.ran = "yes"</script>
HTML
echo '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10" fill="#e76624"/></svg>' > "$W/reports/demo/pic.svg"
echo '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><circle cx="8" cy="8" r="7" fill="#00a888"/></svg>' > "$W/proj/.baton/icon.svg"
echo 'not this one' > "$W/proj/brand/logo.txt"
export TOKENBATON_REPORTS="$W/reports"
PORT="$(free_port "$PORT")"
URL="$(bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
CP="$(( 7600 + RANDOM % 300 ))" SECRET="$(head -c 18 /dev/urandom | base64 | tr -d '/+=')" HOST="$(sed -E 's#^https?://([^:/]+).*#\1#' <<< "$BASE")"
PT_HOME="$H" PT_SOCK="$S" PT_W="$W" PT_CTL_SECRET="$SECRET" python3 tests/panels/ctl.py "$HOST" "$CP" & CTLPID=$!
trap 'kill $CTLPID 2>/dev/null; bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$W"' EXIT
fails=0
ok() { if eval "$1"; then echo "PASS  $2"; else echo "FAIL  $2"; fails=$((fails+1)); fi; }
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$(cat "$H/board-web.token")" "$BASE/api/artifacts" && break; sleep 0.5; done
TOKENBATON_HOME="$H" python3 tests/panels/seed.py >/dev/null

# the report route: the key in the path is the permission, and every page is sandboxed
KEY="$(TOKENBATON_HOME="$H" TOKENBATON_REPORTS="$W/reports" python3 -c '
import importlib.machinery as m, importlib.util as u, os
L = m.SourceFileLoader("bw", "bin/tokenbaton-board-web"); b = u.module_from_spec(u.spec_from_loader("bw", L)); L.exec_module(b); print(b.rkey())')"
hdr="$(curl -s -D - -o /dev/null "$BASE/r/$KEY/demo/")"
ok '[[ "$hdr" == *" 200"* && "$hdr" == *"sandbox allow-scripts"* && "$hdr" == *"frame-ancestors '"'"'self'"'"'"* ]]' "a report is served sandboxed, framable by baton only"
ok '[[ "$(curl -s -o /dev/null -w "%{http_code}" "$BASE/r/00000000000000000000/demo/")" == 404 ]]' "a wrong key gets nothing"
ok '[[ "$(curl -s -o /dev/null -w "%{http_code}" --path-as-is "$BASE/r/$KEY/../../board-web.token")" == 404 ]]' "no way out of the reports folder"
ok '[[ "$(curl -s -o /dev/null -w "%{http_code}" "$BASE/r/$KEY/demo")" == 301 ]]' "a folder without its slash is redirected"

E=(env PT_W="$W" PT_HOME_DIR="$HOME" PT_CTL="http://$HOST:$CP" PT_CTL_SECRET="$SECRET")
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 "${E[@]}" node tests/panels/e2e.mjs "$URL" "$@" || fails=$((fails+1))
else timeout 600 tests/on-runner "${E[@]}" node tests/panels/e2e.mjs "$URL" "$@" || fails=$((fails+1)); fi
echo; [[ $fails == 0 ]] && echo "panels e2e: all passed" || { echo "panels e2e: $fails failed"; exit 1; }
