#!/usr/bin/env bash
# Names in narrow tile headers: unit checks, then a browser at 1440, 1920, 390 and 340 px against the page before the change
# (BEFORE, default the commit this came after). On the test runner (tests/on-runner) at nice 19 / ionice idle (LOCAL=1: here). Mock only,
# ports 7561/7562.
#   tests/tilenames/e2e.sh [shotdir]
set -uo pipefail
cd "$(dirname "$0")/../.." || exit 1
git show "${BEFORE:-bf6c8d2}:bin/tokenbaton-board-web.html" > tests/tilenames/.before.html || exit 1
LOG="$(mktemp)"; trap 'rm -f "$LOG" tests/tilenames/.before.html' EXIT
RUN=(nice -n19 ionice -c3 bash tests/tilenames/run.sh)
[[ "${LOCAL:-0}" == 1 ]] || RUN=(timeout 900 tests/on-runner "${RUN[@]}")
"${RUN[@]}" > "$LOG" 2>&1; rc=$?
grep -v '^SHOTB64:' "$LOG"
if [[ -n "${1:-}" ]]; then
  mkdir -p "$1"
  node -e 'import("./tests/tray/lib.mjs").then(m => process.stdout.write(m.DECODE))' > "$LOG.py"
  python3 "$LOG.py" "$LOG" "$1" tile-names; rm -f "$LOG.py"
fi
exit $rc
