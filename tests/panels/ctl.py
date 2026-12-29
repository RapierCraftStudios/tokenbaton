#!/usr/bin/env python3
"""The few things tests/panels/e2e.mjs needs done next to the test instance while its browser runs on the test runner:
   POST /seed (one more version of the concepts sketch), /fake {text, dir?} (a stand-in session; prints its pane id),
   /write {path, text} (rewrite a file in the scratch folder). Every request carries X-Ctl: <secret>.
   PT_HOME, PT_SOCK, PT_W, PT_CTL_SECRET from tests/panels/e2e.sh.   ctl.py <host> <port>"""
import hmac, json, os, subprocess, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

H, SOCK, WD, SECRET = os.environ["PT_HOME"], os.environ["PT_SOCK"], os.environ["PT_W"], os.environ["PT_CTL_SECRET"]
REPO = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))


class Ctl(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        if not hmac.compare_digest(self.headers.get("X-Ctl", ""), SECRET):
            return self.out(403, "no")
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.path == "/seed":
            subprocess.run([sys.executable, f"{REPO}/tests/panels/seed.py", "concepts"], env={**os.environ, "TOKENBATON_HOME": H},
                           check=True, capture_output=True)
            return self.out(200, "ok")
        if self.path == "/fake":
            sub = str(req.get("dir") or "proj")          # a folder of the scratch folder (tests/tabs: "other")
            if not sub.isidentifier():
                return self.out(400, "bad dir")
            sid = "11111111-2222-4333-8444-" + str(int(time.time() * 1000))[-12:]
            pane = subprocess.run(["tmux", "-L", SOCK, "new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "test", "-c", f"{WD}/{sub}",
                                   "-e", f"FAKE_SID={sid}", "-e", f"FAKE_TEXT={req['text']}", "-e", "FAKE_DELAY=0.5",
                                   f"python3 {REPO}/tests/panels/fake-session.py"], capture_output=True, text=True, check=True).stdout.strip()
            f = f"{H}/test-own-panes.json"
            try:
                own = set(json.load(open(f)))
            except (OSError, ValueError):
                own = set()
            json.dump(sorted(own | {pane}), open(f, "w"))
            return self.out(200, pane)
        if self.path == "/write":
            p = os.path.realpath(os.path.join(WD, req["path"]))
            if not p.startswith(os.path.realpath(WD) + os.sep):
                return self.out(400, "outside the scratch folder")
            open(p, "w").write(req["text"])
            return self.out(200, "ok")
        return self.out(404, "?")

    def out(self, code, text):
        b = text.encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


ThreadingHTTPServer((sys.argv[1], int(sys.argv[2])), Ctl).serve_forever()
