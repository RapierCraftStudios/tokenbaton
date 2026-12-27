#!/usr/bin/env bash
# Markdown reports as pages in a browser: in baton's web tile (the page sheet at 390 px) and on the report server, in
# Chromium and WebKit, at 390 and 1440 px, in the black and the light theme (page.mjs). One file has everything a report
# uses, one is hostile. The page's text and the servers' answers: tests/md-page.py.
# Test instances of their own; scratch reports under ~/.cache, removed at the end. The browsers run on Legion at idle
# priority, one lane per engine.
#   OUT=<dir>                       keep the screenshots there
#   DOCS="name=folder ..."          these report folders (copied) instead of the two built-in files
#   OLD=<export of an older tree>   photograph them in that tree's baton too ("old"), to compare
set -uo pipefail
HERE="$(cd "$(dirname "$0")/../.." && pwd)"
. "$HERE/tests/port.sh"
W="$(mktemp -d "$HOME/.cache/baton-mdpage.XXXXXX")" SRV= NAMES=(new) LIST=all,hostile
R="$W/reports"; mkdir -p "$R"
declare -A ROOTS=([new]="$HERE"); [[ -n "${OLD:-}" ]] && NAMES+=(old) && ROOTS[old]="$OLD"
if [[ -n "${DOCS:-}" ]]; then LIST=; for d in $DOCS; do cp -r "${d#*=}" "$R/${d%%=*}"; LIST+="${LIST:+,}${d%%=*}"; done
else python3 "$HERE/tests/mdpage/fixture.py" "$R"; fi
inst() { export TOKENBATON_TEST_UNIT=tokenbaton-board-test-md-$1 TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-md-$1" TOKENBATON_TEST_TMUX=baton-test-md-$1 \
  TOKENBATON_TEST_OWNER="mdpage $$ in $(basename "$HERE")" TOKENBATON_TEST_HOURS=1 TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_REPORTS="$R"; cd "${ROOTS[$1]}"; }
trap 'kill $SRV 2>/dev/null; for n in "${NAMES[@]}"; do (inst $n; nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1); done; rm -rf "$W"' EXIT
up() { inst "$1"; local url base tok key
  url="$(nice -n19 bin/tokenbaton-board-test start --port "$2" | tail -1)" || return 1
  base="${url%%/?t=*}"; tok="$(cat "$TOKENBATON_TEST_HOME/board-web.token")"
  for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$tok" "$base/api/sessions" && break; sleep 0.5; done
  key="$(TOKENBATON_HOME="$TOKENBATON_TEST_HOME" python3 -c '
import importlib.machinery as m, importlib.util as u
L = m.SourceFileLoader("bw", "bin/tokenbaton-board-web"); b = u.module_from_spec(u.spec_from_loader("bw", L)); L.exec_module(b); print(b.rkey())')"
  echo "$1=$base,$tok,/r/$key/" > "$W/$1.target"; }
P1="$(free_port 7647)"; P2="$(free_port "$((P1 + 10))")"; P3="$(free_port "$((P2 + 10))")"
(cd "$HERE"; legion-run --sync-only) > "$W/sync" 2>&1 & S=$!
declare -A U; p=$P1; for n in "${NAMES[@]}"; do (up "$n" "$p") > "$W/$n.start" 2>&1 & U[$n]=$!; p=$P2; done
for n in "${NAMES[@]}"; do wait ${U[$n]}; [[ -s "$W/$n.target" ]] || { echo "FAIL  $n could not start"; cat "$W/$n.start"; exit 1; }; done
wait $S || { echo "FAIL  could not sync to Legion"; cat "$W/sync"; exit 1; }
mapfile -t T < <(cat "$W"/*.target)
HOST0="$(sed -E 's#^[^=]*=https?://([^:/]+).*#\1#' <<< "${T[0]}")"
cd "$HERE"; rc=0; declare -A E
nice -n19 python3 -I bin/tokenbaton-reports "$P3" --bind "$HOST0" --directory "$R" >/dev/null 2>&1 & SRV=$!
for e in chromium webkit; do
  timeout 170 legion-run --no-sync nice -n19 ionice -c3 env DOCS="$LIST" node tests/mdpage/page.mjs $e "/tmp/mdpage-$$/$e" "http://$HOST0:$P3" "${T[@]}" > "$W/$e.log" 2>&1 & E[$e]=$!; done
for e in chromium webkit; do wait ${E[$e]} || rc=1; echo "── $e"; cat "$W/$e.log"; grep -q '^PASS' "$W/$e.log" || rc=1; done
if [[ -n "${OUT:-}" ]]; then mkdir -p "$OUT"; ssh -o LogLevel=ERROR legion "wsl.exe -d forge-runner -u dev -- tar -C /tmp/mdpage-$$ -cz ." 2>/dev/null | tar -xz -C "$OUT"; echo "screenshots: $OUT"; fi
ssh -o LogLevel=ERROR legion "wsl.exe -d forge-runner -u dev -- rm -rf /tmp/mdpage-$$" 2>/dev/null
[[ $rc == 0 ]] && echo "Markdown pages in a browser: all passed" || echo "Markdown pages in a browser: failed"
exit $rc
