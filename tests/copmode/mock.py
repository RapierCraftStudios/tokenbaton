#!/usr/bin/env python3
"""Copilot-mode mock: the real baton page (bin/tokenbaton-board-web.html) over seeded fake data (tests/copmode/data.py).
Dev only. No tmux, no sessions, no copilot: every POST is a no-op, and nothing touches ~/.tokenbaton or the real baton.

  tests/copmode/mock.py [port]              default 7547, bound to 127.0.0.1
    /?theme=black|light                     the current panel, every item type seeded (fixture.js fills the chat)
    /__copmode/a.html  /__copmode/b.html    the two copilot-mode directions over the same data (tests/copmode/directions)
    /__copmode/data.json                    the fixture itself
  COPMODE_HTML=<file> serves another copy of the page (an older tree's, for before/after numbers: tests/copmode/perf.mjs)"""
import json, os, sys, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.realpath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import data  # noqa: E402

STATIC = json.load(open(os.path.join(HERE, "static.json")))
NOW0 = time.time()
HEAD = ('<script>{const t=new URLSearchParams(location.search).get("theme");if(t)localStorage.setItem("baton.theme",t);'
        'localStorage.setItem("baton.cop","true");localStorage.setItem("baton.ctopen","true");}</script>')
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
        ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2", ".wasm": "application/wasm"}


def fixture():
    return data.build(time.time())


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body)
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def file(self, path):
        try:
            b = open(path, "rb").read()
        except OSError:
            return self.send(404, {"error": "not found"})
        self.send(200, b, MIME.get(os.path.splitext(path)[1], "application/octet-stream"))

    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        if p in ("/", "/index.html"):
            html = open(os.environ.get("COPMODE_HTML") or os.path.join(REPO, "bin", "tokenbaton-board-web.html"), encoding="utf-8").read()
            html = html.replace("<head>", "<head>" + HEAD, 1)
            # The script also contains an inert HTML fragment with a closing body tag.
            html = '<script src="/__copmode/fixture.js"></script></body>'.join(html.rsplit("</body>", 1))
            return self.send(200, html, MIME[".html"])
        if p == "/__copmode/data.json":
            return self.send(200, fixture())
        if p.startswith("/__copmode/"):
            rel = os.path.normpath(p[len("/__copmode/"):]).lstrip("/")
            if rel.startswith(".."):
                return self.send(404, {})
            return self.file(os.path.join(HERE, rel) if rel == "fixture.js" else os.path.join(HERE, "directions", rel))
        if p.startswith("/sketch/"):
            rel = os.path.normpath(p[len("/sketch/"):]).lstrip("/")
            return self.send(404, {}) if rel.startswith("..") else self.file(os.path.join(REPO, "bin", "sketch", rel))
        if p.startswith("/voice/"):
            rel = os.path.normpath(p[len("/voice/"):]).lstrip("/")
            return self.send(404, {}) if rel.startswith("..") else self.file(os.path.join(REPO, "bin", "voice", rel))
        if p == "/icon.svg":
            return self.file(os.path.join(REPO, "app", "icon.svg"))
        if p in ("/api/copilot/live", "/api/term"):                       # streams that never say anything
            self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
            try:
                while True:
                    time.sleep(15); self.wfile.write(b": ping\n\n"); self.wfile.flush()
            except OSError:
                return
        F = fixture()
        api = {"/api/sessions": F["sessions"], "/api/copilot/draft": {"version": 0, "text": ""}, "/api/copilot/history": {"items": []}, "/api/copilot/questions": F["questions"],
               "/api/copilot/auto": STATIC["auto"], "/api/copilot/aa": STATIC["aa"], "/api/copilot/memory": F["memory"],
               "/api/sketches": F["sketches"], "/api/artifacts": F["artifacts"], "/api/work": {"items": []}, "/api/perf": {}}
        if p in api:
            return self.send(200, api[p])
        if p.startswith("/api/"):
            return self.send(200, {})
        self.send(404, {"error": "not found"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n:
            self.rfile.read(n)
        p = urlparse(self.path).path
        if p == "/api/copilot/aa/check":
            return self.send(200, {"why": "held: this is the mock"})
        self.send(200, {"ok": True})


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 7547
    if port in (7461, 7465, 7471):
        sys.exit("never the real baton's port")
    print(f"copilot-mode mock on http://127.0.0.1:{port}/", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
