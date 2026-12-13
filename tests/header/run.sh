#!/usr/bin/env bash
# on the runner: the mock (the page now, and the BEFORE copy), the e2e checks, then the speed numbers
cd "$(dirname "$0")/../.." || exit 1
python3 tests/copmode/mock.py 7557 >/dev/null 2>&1 & A=$!
COPMODE_HTML=tests/header/.before.html python3 tests/copmode/mock.py 7558 >/dev/null 2>&1 & P=$!
trap 'kill $A $P 2>/dev/null' EXIT
sleep 1.5
node tests/header/e2e.mjs http://127.0.0.1:7557 ${1:+"$1"}; rc=$?
node tests/header/perf.mjs http://127.0.0.1:7558 http://127.0.0.1:7557 || rc=1
exit $rc
