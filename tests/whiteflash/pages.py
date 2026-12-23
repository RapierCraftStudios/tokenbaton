"""the pages the tiles show, slow on purpose: python3 pages.py <host> <port>
/slow  answers after 2.5 s, dark        /plain  the same with no background or colours of its own
/hang  a dark page whose image never arrives        /img  that image, held for 40 s"""
import sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HEAD = "<!doctype html><meta charset=utf-8><title>t</title>"
PAGES = {"/slow": HEAD + "<style>html{background:#103050;color:#103050}</style><p>slow</p>",
         "/plain": HEAD + "<p style='font-size:40px'>A page with no background of its own</p>",
         "/hang": HEAD + "<style>html{background:#103050}</style><img src=/img>"}


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        p = self.path.split("?")[0]
        time.sleep(40 if p == "/img" else 2.5 if p in ("/slow", "/plain") else 0)
        b = PAGES.get(p, "").encode()
        try:
            self.send_response(200 if b else 404)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        except OSError:
            pass

    def log_message(self, *a):
        pass


ThreadingHTTPServer((sys.argv[1], int(sys.argv[2])), H).serve_forever()
