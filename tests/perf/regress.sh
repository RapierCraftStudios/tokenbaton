#!/usr/bin/env bash
# baton's running costs with 30 stand-in sessions, against budgets: CPU of a scan, size of what a page is sent, frames an
# idle page draws, growth of the server's memory over a few hundred scans, and that a restart serves the kept snapshot
# without waiting for a scan. About a minute, all of it on the test runner (servers on 127.0.0.1:7462 and 7463, or the next free pair, each with its own
# tmux server and a state dir in /tmp). Budgets and what they were set from: tests/perf/regress.py.
#   tests/perf/regress.sh [--json] [--no-budget]        LOCAL=1: here     PORT=<n>     BIN=<another checkout's bin, on that machine>
set -euo pipefail
cd "$(dirname "$0")/../.."
E=(env ${PORT:+PORT="$PORT"} ${BIN:+BIN="$BIN"} nice -n19 ionice -c3 python3 tests/perf/regress.py "$@")
if [[ "${LOCAL:-0}" == 1 ]]; then exec timeout 280 "${E[@]}"; fi
exec timeout 300 tests/on-runner ${NOSYNC:+--no-sync} timeout 280 "${E[@]}"
