#!/usr/bin/env bash
# tests/freeze/ax.sh: the test baton of server.sh (its own suffix and port), then ax.mjs in headless Chromium.
# On the test runner: tests/on-runner tests/freeze/ax.sh (it has no tailnet: put a `tailscale` that prints 127.0.0.1 on PATH)
set -euo pipefail
cd "$(dirname "$0")/../.."; export FREEZE_SUFFIX=ax FREEZE_PORT="${FREEZE_PORT:-7481}"
trap 'tests/freeze/server.sh stop >/dev/null 2>&1' EXIT
URL="$(tests/freeze/server.sh start | tail -1)"
nice -n19 node tests/freeze/ax.mjs "$URL"
