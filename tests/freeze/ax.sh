#!/usr/bin/env bash
# tests/freeze/ax.sh: the test baton of server.sh (its own suffix and port), then ax.mjs in headless Chromium.
# The browser runs on the test runner (tests/on-runner); LOCAL=1 runs it here at nice 19.
set -euo pipefail
cd "$(dirname "$0")/../.."; export FREEZE_SUFFIX=ax FREEZE_PORT="${FREEZE_PORT:-7481}"
trap 'tests/freeze/server.sh stop >/dev/null 2>&1' EXIT
URL="$(tests/freeze/server.sh start | tail -1)"
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 node tests/freeze/ax.mjs "$URL"
else timeout 600 tests/on-runner node tests/freeze/ax.mjs "$URL"; fi
