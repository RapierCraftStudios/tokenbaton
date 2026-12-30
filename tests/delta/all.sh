#!/usr/bin/env bash
# The deltas, all of it: unit tests here (niced), the browser runs on the test runner, desktop and phone side by side, each against a
# test baton of its own on the test runner (7462, 7463; DELTA_PORT=<n> takes n and n+1).   tests/delta/all.sh
set -euo pipefail
cd "$(dirname "$0")/../.."; DP="${DELTA_PORT:-7462}" T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT; rc=0; pids=()
tests/on-runner --sync-only 2>/dev/null
nice -n19 python3 tests/delta/store.py >"$T/1" 2>&1 & pids+=($!)
nice -n19 node --test tests/delta/core.test.mjs tests/voice/cache.test.mjs >"$T/2" 2>&1 & pids+=($!)
timeout 100 tests/on-runner --no-sync env PORT="$DP" tests/delta/run.sh tests/delta/e2e.mjs 1280 >"$T/3" 2>&1 & pids+=($!)
timeout 100 tests/on-runner --no-sync env PORT="$((DP + 1))" tests/delta/run.sh tests/delta/e2e.mjs 390 >"$T/4" 2>&1 & pids+=($!)
for p in "${pids[@]}"; do wait "$p" || rc=1; done
cat "$T/1"; grep -E '^(not ok|ok|# (pass|fail))' "$T/2"; cat "$T/3" "$T/4"; exit $rc
