#!/usr/bin/env python3
"""bin/pcmon/pcmon-recv.py: takes a good summary, refuses the rest, and writes a data.js the page can load."""
import http.client
import importlib.util
import json
import os
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("recv", os.path.join(here, "../bin/pcmon/pcmon-recv.py"))
recv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recv)
bad = 0


def check(name, ok):
    global bad
    bad += not ok
    print(("ok   " if ok else "FAIL ") + name)


def serve(allowed, out):
    s = ThreadingHTTPServer(("127.0.0.1", 0), recv.handler(allowed, out))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s.server_address[1]


def post(port, path, body):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request("POST", path, body)
    return c.getresponse().status


with tempfile.TemporaryDirectory() as d:
    p, f = serve("127.0.0.1", d), os.path.join(d, "data.js")
    doc = {"v": 1, "host": "PC", "cmd": "a \u2028 </script> é"}
    check("not JSON: 400, nothing written", post(p, "/push", b"{nope") == 400 and not os.path.exists(f))
    check("another version: 400", post(p, "/push", b'{"v":2}') == 400)
    check("another path: 400", post(p, "/x", json.dumps(doc)) == 400)
    check("empty: 400", post(p, "/push", b"") == 400)
    check("good: 204", post(p, "/push", json.dumps(doc).encode()) == 204)
    s = open(f, encoding="ascii").read()
    check("data.js holds the same data", json.loads(s[len("window.PCMON="):s.index(";window.pcmonData")]) == doc)
    check("a bad one later keeps the last good data", post(p, "/push", b"[]") == 400 and open(f).read() == s)
    check("another address: 403", post(serve("10.0.0.1", d), "/push", json.dumps(doc)) == 403)
sys.exit(bool(bad))
