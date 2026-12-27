#!/usr/bin/env bash
# Page tiles filmed while they load, in Chromium and WebKit, at 390 and 1440 px, black theme (frames.mjs): a Markdown file and
# an HTML page with dark colours of its own must never show white. Browsers on Legion at idle priority, one lane per engine.
#   OUT=<dir>              keep the frames there
#   OLD=<export of an older tree>    film that tree's baton too ("old"), to compare; its flashes don't fail the run
#   MOVES=<n>              swap two tiles n times (1)
#   MD=<file> HTML=<file>  other pages than the built-in ones (copied)
set -uo pipefail
HERE="$(cd "$(dirname "$0")/../.." && pwd)"
. "$HERE/tests/port.sh"
W="$(mktemp -d "$HOME/.cache/baton-whiteframes.XXXXXX")"
R="$W/reports"; mkdir -p "$R/md" "$R/dark"
if [[ -n "${MD:-}" ]]; then cp "$MD" "$R/md/index.md"; else printf '# A report\n\nSome **Markdown** text.\n\n- one\n- two\n' > "$R/md/index.md"; fi
if [[ -n "${HTML:-}" ]]; then cp "$HTML" "$R/dark/index.html"; else
  echo '<!doctype html><html><meta charset=utf-8><title>Dark</title><style>body{background:#12151c;color:#e6e9ef}</style><h1>Dark</h1><p>Its own colours.</p></html>' > "$R/dark/index.html"; fi
declare -a NAMES=(new) ; declare -A ROOTS=([new]="$HERE")
[[ -n "${OLD:-}" ]] && NAMES+=(old) && ROOTS[old]="$OLD"
inst() { export TOKENBATON_TEST_UNIT=tokenbaton-board-test-wf-$1 TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-wf-$1" TOKENBATON_TEST_TMUX=baton-test-wf-$1 \
  TOKENBATON_TEST_OWNER="whiteframes $$ in $(basename "$HERE")" TOKENBATON_TEST_HOURS=1 TOKENBATON_BOARD_AUTOLABEL=0 TOKENBATON_REPORTS="$R"; cd "${ROOTS[$1]}"; }
trap 'for n in "${NAMES[@]}"; do (inst $n; nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1); done; rm -rf "$W"' EXIT
up() { inst "$1"; local url base tok key
  url="$(nice -n19 bin/tokenbaton-board-test start --port "$2" | tail -1)" || return 1
  base="${url%%/?t=*}"; tok="$(cat "$TOKENBATON_TEST_HOME/board-web.token")"
  for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$tok" "$base/api/sessions" && break; sleep 0.5; done
  key="$(TOKENBATON_HOME="$TOKENBATON_TEST_HOME" python3 -c '
import importlib.machinery as m, importlib.util as u
L = m.SourceFileLoader("bw", "bin/tokenbaton-board-web"); b = u.module_from_spec(u.spec_from_loader("bw", L)); L.exec_module(b); print(b.rkey())')"
  echo "$1=$base,$tok,/r/$key/" > "$W/$1.target"; }
P1="$(free_port 7627)"; P2="$(free_port "$((P1 + 10))")"
(cd "$HERE"; legion-run --sync-only) & S=$!
declare -A U; p=$P1; for n in "${NAMES[@]}"; do (up "$n" "$p") > "$W/$n.start" 2>&1 & U[$n]=$!; p=$P2; done
for n in "${NAMES[@]}"; do wait ${U[$n]}; [[ -s "$W/$n.target" ]] || { echo "FAIL  $n could not start"; cat "$W/$n.start"; exit 1; }; done
wait $S
mapfile -t T < <(cat "$W"/*.target)
cd "$HERE"; rc=0; declare -A E
for e in chromium webkit; do
  timeout 170 legion-run --no-sync nice -n19 ionice -c3 env OWN="${HTML:+1}" MOVES="${MOVES:-1}" node tests/whiteflash/frames.mjs $e "/tmp/whiteframes-$$/$e" "${T[@]}" > "$W/$e.log" 2>&1 & E[$e]=$!; done
for e in chromium webkit; do wait ${E[$e]}; done
for e in chromium webkit; do echo "── $e"; sort "$W/$e.log"; grep -qE '^PASS  new' "$W/$e.log" || rc=1; grep -qE '^FAIL  new' "$W/$e.log" && rc=1; done
if [[ -n "${OUT:-}" ]]; then mkdir -p "$OUT"; ssh -o LogLevel=ERROR legion "wsl.exe -d forge-runner -u dev -- tar -C /tmp/whiteframes-$$ -cz ." 2>/dev/null | tar -xz -C "$OUT"; echo "frames: $OUT"; fi
ssh -o LogLevel=ERROR legion "wsl.exe -d forge-runner -u dev -- rm -rf /tmp/whiteframes-$$" 2>/dev/null
[[ $rc == 0 ]] && echo "white frames: none" || echo "white frames: failed"
exit $rc
