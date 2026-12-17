#!/usr/bin/env python3
"""pcmon-recv: takes the summary pcmon (a Windows PC, pcmon.cs) POSTs once a minute and writes it next to the monitor page.

One address only (--from), JSON only, 8 MB at most. The page loads data.js with a <script> tag: baton shows reports in an
opaque-origin frame, where fetch() of a neighbouring file is refused. Run by the systemd user unit pcmon-recv (pcmon.sh).
"""
import argparse
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX = 8 << 20


def handler(allowed, out):
    class H(BaseHTTPRequestHandler):
        timeout = 15

        def reply(self, code):
            self.send_response(code)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_POST(self):
            if self.client_address[0] != allowed:
                return self.reply(403)
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self.reply(400)
            if self.path != "/push" or not 0 < n <= MAX:
                return self.reply(400)
            try:
                d = json.loads(self.rfile.read(n))
                if not isinstance(d, dict) or d.get("v") != 1:
                    raise ValueError
            except ValueError:
                return self.reply(400)
            os.makedirs(out, exist_ok=True)
            tmp = os.path.join(out, ".data.js.tmp")
            with open(tmp, "w", encoding="ascii") as f:          # json.dumps escapes everything non-ASCII
                f.write("window.PCMON=" + json.dumps(d, separators=(",", ":")) + ";window.pcmonData&&window.pcmonData();\n")
            os.replace(tmp, os.path.join(out, "data.js"))
            self.reply(204)

        def log_message(self, *a):
            pass

    return H


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--bind", required=True)
    ap.add_argument("--port", type=int, default=7458)
    ap.add_argument("--from", dest="src", required=True, help="the PC's address")
    ap.add_argument("--out", required=True, help="the page's folder")
    a = ap.parse_args()
    print(f"pcmon-recv on {a.bind}:{a.port} for {a.src} -> {a.out}", file=sys.stderr)
    ThreadingHTTPServer((a.bind, a.port), handler(a.src, os.path.expanduser(a.out))).serve_forever()
