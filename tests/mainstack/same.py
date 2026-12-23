#!/usr/bin/env python3
"""The page with "Main + list" off against the page of an older commit: the OFF: lines two runs of page.mjs printed.
   same.py <older log> <this page's log> [function ...]     the functions named may differ (changed since for another reason)"""
import base64, json, re, sys


def read(path):
    out = {}
    for l in open(path, errors="replace"):
        m = re.match(r"OFF:(\w+):([A-Za-z0-9+/=]+)", l.strip())
        if m:
            out[m[1]] = json.loads(base64.b64decode(m[2]))
    return out


old, new, may = read(sys.argv[1]), read(sys.argv[2]), set(sys.argv[3:])
bad = 0
for part in ("functions", "desktop", "phone"):
    a, b = old.get(part), new.get(part)
    diff = ["nothing to compare"] if not a or not b else [k for k in sorted({*a, *b} - may) if a.get(k) != b.get(k)]
    bad += bool(diff)
    print(("FAIL  " if diff else "PASS  ") + f"OFF against the older commit: {part}, {len(a or {})} answers the same" + (f"  · differ: {diff[:12]}" if diff else ""))
    for k in diff[:3]:
        if a and b and part != "functions":
            print("      was", json.dumps(a.get(k))[:600], "\n      now", json.dumps(b.get(k))[:600])
sys.exit(bool(bad))
