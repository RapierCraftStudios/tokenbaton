#!/usr/bin/env bash
# where new sessions land, taking one out of a manual tab, and the tab bar with many tabs (desktop and phone), end to end, on a test instance of its own
# (unit tokenbaton-board-test-tabs, port 7487, tmux -L baton-test-tabs, state in ~/.cache/tokenbaton-board-test-tabs).
# Stand-in sessions (tests/panels/fake-session.py through tests/panels/ctl.py) work in a scratch folder under ~/.cache,
# removed at the end. The browser runs on the test runner (tests/on-runner, nice 19 there); LOCAL=1 runs it here at nice 19.
#   tests/tabs/e2e.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
I="${TABS_INSTANCE:-tabs}"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="tabs e2e $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
PORT="${TABS_PORT:-7487}" H="$TOKENBATON_TEST_HOME" S=baton-test-$I
[[ "$PORT" =~ ^(7461|7465|7471)$ ]] && { echo "never the real baton's port" >&2; exit 2; }
W="$(mktemp -d "$HOME/.cache/baton-tabs-e2e.XXXXXX")"
mkdir -p "$W/reports/demo" "$W/proj/.git" "$W/other/.git"
echo '<!doctype html><title>Review</title><h1>review page</h1>' > "$W/reports/demo/index.html"
export TOKENBATON_REPORTS="$W/reports"
PORT="$(free_port "$PORT")"
URL="$(bin/tokenbaton-board-test start --port "$PORT" | tail -1)"; BASE="${URL%%/?t=*}"
CP="$(( 7600 + RANDOM % 300 ))" SECRET="$(head -c 18 /dev/urandom | base64 | tr -d '/+=')" HOST="$(sed -E 's#^https?://([^:/]+).*#\1#' <<< "$BASE")"
PT_HOME="$H" PT_SOCK="$S" PT_W="$W" PT_CTL_SECRET="$SECRET" nice -n19 python3 tests/panels/ctl.py "$HOST" "$CP" & CTLPID=$!
trap 'kill $CTLPID 2>/dev/null; bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$W"' EXIT
for i in $(seq 1 30); do curl -sf -o /dev/null -H "Cookie: bt=$(cat "$H/board-web.token")" "$BASE/api/artifacts" && break; sleep 0.5; done
fails=0
E=(env PT_W="$W" PT_HOME_DIR="$HOME" PT_CTL="http://$HOST:$CP" PT_CTL_SECRET="$SECRET")
# e2e.mjs: where new sessions land; bar.mjs: the tab bar with many tabs at 1500 px and 390 px full.mjs: a card opening something
# in a full tab, at both widths (ONLY=e2e|bar|full for one)
for T in e2e bar full; do
  [[ -n "${ONLY:-}" && "$ONLY" != "$T" ]] && continue
  echo "── tests/tabs/$T.mjs"
  if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 "${E[@]}" node "tests/tabs/$T.mjs" "$URL" "$@" || fails=1
  else timeout 600 tests/on-runner "${E[@]}" node "tests/tabs/$T.mjs" "$URL" "$@" || fails=1; fi
done
echo; [[ $fails == 0 ]] && echo "tabs e2e: all passed" || { echo "tabs e2e: failed"; exit 1; }
