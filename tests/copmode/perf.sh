#!/usr/bin/env bash
# Before/after: the copilot panel on the seeded fixture, the page as it is against another copy of it (COPMODE_HTML, e.g.
# origin/main's), each measured RUNS times by perf.mjs on desktop and phone. Test ports only (7547/7548).
#   tests/copmode/perf.sh [before.html] [runs]
cd "$(dirname "$0")/../.." || exit 1
B=${1:-tests/copmode/.before.html}; N=${2:-3}
python3 tests/copmode/mock.py 7547 >/dev/null 2>&1 & A=$!
COPMODE_HTML="$B" python3 tests/copmode/mock.py 7548 >/dev/null 2>&1 & P=$!
trap 'kill $A $P 2>/dev/null' EXIT
sleep 1.5
for i in $(seq "$N"); do
  node tests/copmode/perf.mjs http://127.0.0.1:7548 before | grep '^{'
  node tests/copmode/perf.mjs http://127.0.0.1:7547 after | grep '^{'
done
