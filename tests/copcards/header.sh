#!/usr/bin/env bash
# The copilot header check on the test runner (mock + Chromium there, nice 19), header shots decoded into OUT.  PREFIX=before|after
set -euo pipefail
cd "$(dirname "$0")/../.."
OUT="${OUT:-/home/dev/reports/copilot-cards-2026-12-13/shots}" PRE="${PREFIX:-after}"; mkdir -p "$OUT"
L="$(mktemp)"; trap 'rm -f "$L"' EXIT
timeout 300 tests/on-runner bash -c "python3 tests/copmode/mock.py 7547 >/dev/null 2>&1 & M=\$!; sleep 1.5; node tests/copcards/header.mjs http://127.0.0.1:7547 $PRE; R=\$?; kill \$M; exit \$R" > "$L" 2>&1 && RC=0 || RC=$?
[ "$RC" = 0 ] || grep -q '^SHOTB64:' "$L" || { tail -20 "$L"; exit 1; }
grep -v '^SHOTB64:' "$L" || true
python3 - "$L" "$OUT" <<'PY'
import base64, re, sys
d = {}
for l in open(sys.argv[1], errors="replace"):
    m = re.match(r"SHOTB64:([\w-]+):([A-Za-z0-9+/=]+)", l.strip())
    if m: d[m[1]] = d.get(m[1], "") + m[2]
for k, v in d.items(): open(f"{sys.argv[2]}/{k}.png", "wb").write(base64.b64decode(v))
print("wrote", len(d), "shots to", sys.argv[2])
PY
exit "$RC"
