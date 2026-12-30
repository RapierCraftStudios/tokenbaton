#!/usr/bin/env bash
# baton's whole speed suite: running costs against budgets (regress.sh, on the test runner), /api/sessions while everything is busy
# (busy.sh, here), clicks and paints in a browser (e2e.sh). Run it before tokenbaton-deploy when a change touches the scan,
# the replies, the page's idle work or a cache.   tests/perf/all.sh
set -uo pipefail
cd "$(dirname "$0")/../.."; T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT; rc=0; pids=()
for t in regress busy e2e; do "tests/perf/$t.sh" >"$T/$t" 2>&1 & pids+=("$!:$t"); sleep 2; done      # the syncs to the test runner one after another
for p in "${pids[@]}"; do wait "${p%%:*}" || rc=1; echo "== ${p##*:}"; cat "$T/${p##*:}"; done
exit $rc
