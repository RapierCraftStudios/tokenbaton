#!/usr/bin/env bash
# tests/freeze/redraws.sh [seconds a view]: the test baton of server.sh, then redraws.mjs. On the test runner, as ax.sh.
set -euo pipefail
cd "$(dirname "$0")/../.."; export FREEZE_SUFFIX=rd FREEZE_PORT="${FREEZE_PORT:-7482}"
trap 'tests/freeze/server.sh stop >/dev/null 2>&1' EXIT
URL="$(tests/freeze/server.sh start | tail -1)"
nice -n19 node tests/freeze/redraws.mjs "$URL" "${1:-5}"
