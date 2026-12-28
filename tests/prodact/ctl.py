"""The made-up GitHub moves on when the browser test says so:  ctl.py <host> <port> <replies' dir>   (CTL_SECRET)
POST /state {"s": a scene of hub.py, "run": its run's id}; another run id: the one before is gone, unless "keep". POST /calls: what was asked"""
import hmac, json, os, subprocess, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

host, port, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
HUB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hub.py")
last = [None]


class C(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        if not hmac.compare_digest(self.headers.get("X-Ctl", ""), os.environ["CTL_SECRET"]):
            return self.out(403, "no")
        q = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.path == "/calls":
            with open(os.path.join(out, "calls.log")) as f:
                return self.out(200, json.dumps([x.split(" ", 1)[1].strip() for x in f if " " in x]))
        run, lists, had = int(q["run"]), [f for f in os.listdir(out) if "production-action.yml_runs" in f and f.endswith(".json")], {}
        if q.get("keep"):
            for f in lists:
                with open(os.path.join(out, f)) as fh:
                    had[f] = [r for r in json.loads(json.load(fh)["body"])["workflow_runs"] if r["id"] != run]
        elif run != last[0]:
            for f in os.listdir(out):
                if f.endswith(".json"):
                    os.unlink(os.path.join(out, f))
        last[0] = run
        r = subprocess.run([sys.executable, HUB, out, q["s"]], env={**os.environ, "HUB_RUN": str(run)}, capture_output=True, text=True)
        for f, runs in had.items():
            with open(os.path.join(out, f)) as fh:
                new = json.loads(json.load(fh)["body"])["workflow_runs"]
            with open(os.path.join(out, f + ".tmp"), "w") as fh:
                json.dump({"status": 200, "body": json.dumps({"workflow_runs": new + runs})}, fh)
            os.replace(os.path.join(out, f + ".tmp"), os.path.join(out, f))
        self.out(500 if r.returncode else 200, r.stderr[-400:] or "ok")

    def out(self, code, body):
        b = body.encode()
        self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)


ThreadingHTTPServer((host, port), C).serve_forever()
