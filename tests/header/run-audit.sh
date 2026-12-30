#!/usr/bin/env bash
# run on the test runner inside the mirrored worktree: mock + audit
cd "$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
python3 tests/copmode/mock.py 7557 >/dev/null 2>&1 & M=$!
trap 'kill $M 2>/dev/null' EXIT
sleep 1.5
node tests/header/audit.mjs http://127.0.0.1:7557 "$@"
