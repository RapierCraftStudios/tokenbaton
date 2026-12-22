#!/usr/bin/env python3
"""The copilot-mode mock (tests/copmode/mock.py) with 12 sessions, enough to fill a tab. Dev only; made-up data.
  tests/tilenames/mock.py <port>      COPMODE_HTML=<file> serves another copy of the page (the one before the change)"""
import os, sys, time
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "copmode"))
import data, mock  # noqa: E402

build = data.build


def twelve(now=None):
    now = now or time.time()
    f = build(now)
    f["sessions"]["sessions"] += [
        data._sess("%19", 9, "cart-price-cache-race", "web", "idle", now - 700, "~/work/shopfront-wt/cache", "fix/price-cache", "The cache is keyed by currency now."),
        data._sess("%20", 10, "ledger-backfill", "api", "busy", now - 90, "~/work/ledger-wt/backfill", "chore/backfill", "Backfilling March."),
        data._sess("%21", 11, "image-resizer-rewrite", "web", "ask", now - 200, "~/work/shopfront-wt/images", "feat/resizer", "Delete the old resizer?",
                   options=[["1", "Yes"], ["2", "No"]]),
        data._sess("%22", 12, "nightly-import", "ops", "idle", now - 5000, "~/work/ledger-wt/import", "fix/import", "The import ran clean."),
    ]
    return f


data.build = twelve
if __name__ == "__main__":
    port = int(sys.argv[1])
    if port in (7461, 7465, 7471):
        sys.exit("never the real baton's port")
    ThreadingHTTPServer(("127.0.0.1", port), mock.H).serve_forever()
