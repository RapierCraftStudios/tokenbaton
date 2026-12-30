#!/usr/bin/env bash
# The top header: static rules (static.py), then the browser checks (e2e.mjs) at 390/768/1280/1920 and a 320-2000 px sweep,
# and the before/after speed (perf.mjs) against BEFORE (default: origin/main's page). The browser runs on the test runner via
# tests/on-runner at nice 19 (LOCAL=1: here, at nice 19 / ionice idle). Test ports only (7557/7558), on the seeded mock.
#   tests/header/e2e.sh [shotdir-on-the-runner]
set -uo pipefail
cd "$(dirname "$0")/../.." || exit 1
python3 tests/header/static.py || exit 1
[[ -f tests/header/.before.html ]] || git show "${BEFORE:-origin/main}:bin/tokenbaton-board-web.html" > tests/header/.before.html
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 bash tests/header/run.sh "${1:-}"
else timeout 900 tests/on-runner nice -n19 bash tests/header/run.sh "${1:-}"; fi
