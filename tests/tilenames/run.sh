#!/usr/bin/env bash
# on the runner: the mock (the page now, and the BEFORE copy), the unit checks, then the browser checks
cd "$(dirname "$0")/../.." || exit 1
node --test tests/tilenames/static.test.mjs || exit 1
python3 tests/tilenames/mock.py 7561 >/dev/null 2>&1 & A=$!
COPMODE_HTML=tests/tilenames/.before.html python3 tests/tilenames/mock.py 7562 >/dev/null 2>&1 & P=$!
trap 'kill $A $P 2>/dev/null' EXIT
sleep 1.5
node tests/tilenames/e2e.mjs http://127.0.0.1:7561 http://127.0.0.1:7562
