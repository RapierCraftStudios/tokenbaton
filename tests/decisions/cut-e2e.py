#!/usr/bin/env python3
"""tests/decisions/cut-e2e.py <base url> <test home> <unit> <transcript folder> <1400|390>   (driven by cut-e2e.sh)"""
import base64, glob, http.client, json, os, subprocess, sys, time, urllib.parse

base, home, unit, trdir, width = sys.argv[1:6]
u = urllib.parse.urlparse(base)
if u.port in (7461, 7465, 7471):
    sys.exit("never the real baton")
fails = []


def ok(c, msg):
    print(("PASS " if c else "FAIL ") + msg, flush=True)
    if not c:
        fails.append(msg)


def token():
    return open(os.path.join(home, "board-web.token")).read().strip()


def call(path, body=None):
    c = http.client.HTTPConnection(u.hostname, u.port, timeout=120)
    c.request("POST" if body is not None else "GET", path, body=json.dumps(body) if body is not None else None,
              headers={"Cookie": f"bt={token()}", "X-Board": "1", "Content-Type": "application/json", "Origin": base})
    r = c.getresponse(); b = r.read().decode(); c.close()
    return b


def get(path):
    try:
        return json.loads(call(path))
    except (OSError, ValueError, http.client.HTTPException):
        return {}


def wait(fn, s=60):
    end = time.time() + s
    while time.time() < end:
        if v := fn():
            return v
        time.sleep(0.3)
    return fn()


def turn(cards):
    call("/api/copilot", {"msg": f"[sflow:{base64.b64encode(json.dumps(cards).encode()).decode()}] go"})


def launched(d):
    n = 0
    for f in glob.glob(os.path.join(home, "launched", "*.json")):
        try:
            n += json.load(open(f)).get("cwd") == os.path.realpath(d)
        except (OSError, ValueError):
            pass
    return n


wait(lambda: get("/api/sessions").get("sessions") is not None)
work = os.path.join(home, "work"); os.makedirs(work, exist_ok=True)
A = json.loads(call("/api/new", {"dir": work, "name": "cut target", "prompt": "", "tmux": "test"})).get("id", "")
ok(bool(wait(lambda: any(s["id"] == A and s["state"] == "idle" for s in get("/api/sessions").get("sessions", [])), 90)), f"a stand-in session is idle ({A})")
sid = open(os.path.join(home, "panes", A.lstrip("%"))).read().split()[2]
os.makedirs(trdir, exist_ok=True)
open(os.path.join(trdir, sid + ".jsonl"), "w").write("{}\n")
typed = os.path.join(home, "launched", A.lstrip("%") + ".typed")

for w, h in ((int(width), 844 if width == "390" else 1000),):
    print(f"== {w} px")
    d = {k: os.path.join(home, f"{k}{w}") for k in ("cut", "plain", "back")}
    for x in d.values():
        os.makedirs(x, exist_ok=True)
    ask = lambda q: {"do": "ask", "title": f"{q} {w}?", "options": ["Yes, do it", "No"], "recommend": "Yes, do it", "context": "e2e"}
    turn([{"do": "new", "dir": d["cut"], "name": f"Cut {w}", "prompt": "hello", "why": "cut new"},
          {"do": "send", "to": A, "text": f"CUT-E2E cut {w}", "why": "cut send"},
          {"do": "new", "dir": d["plain"], "name": f"Plain {w}", "prompt": "hello", "why": "plain new"},
          {"do": "send", "to": A, "text": f"CUT-E2E plain {w}", "why": "plain send"}, ask("First"), ask("Second"),
          {"do": "new", "dir": d["back"], "name": f"Back {w}", "prompt": "hello", "why": "cut, then taken back"}])
    items = lambda: [i for i in get("/api/decisions").get("items", []) if not i.get("retired")]
    ok(bool(wait(lambda: len(items()) == 7)), f"the tray holds 5 approvals and 2 questions ({[i['title'] for i in items()]})")
    cut = [i["card"]["cid"] for i in items() if (i.get("card") or {}).get("why", "").startswith("cut")]
    ok(len(cut) == 3, f"three cards to cut short {cut}")
    with open(os.path.join(home, "copilot", "card-claims.jsonl"), "a") as f:       # claimed, then the restart
        f.writelines(json.dumps({"cid": c, "t": time.time(), "st": "running"}) + "\n" for c in cut)
    subprocess.run(["systemctl", "--user", "restart", unit], check=True)
    wait(lambda: any(s["id"] == A for s in get("/api/sessions").get("sessions", [])), 90)
    ok(len(items()) == 7, "after the restart all 7 still wait")
    back = next((i["card"] for i in items() if (i.get("card") or {}).get("name") == f"Back {w}"), {})
    turn([{"do": "retract", "item": back.get("item"), "reason": "folded into another task"}])      # the copilot takes one back
    ok(bool(wait(lambda: len(items()) == 6, 20)) and f"Back {w}" not in [(i.get("card") or {}).get("name") for i in items()], "the copilot retracts a cut-short card: it no longer waits in the tray")
    cmd = ["node", "tests/decisions/cut-page.mjs", base, str(w), str(h), "6"]
    if os.environ.get("LOCAL") == "1":
        p = subprocess.run(["nice", "-n19", *cmd], env={**os.environ, "BATON_TEST_TOKEN": token()}, capture_output=True, text=True)
    else:
        p = subprocess.run(["timeout", "300", "tests/on-runner", "env", f"BATON_TEST_TOKEN={token()}", *cmd], capture_output=True, text=True)
    print("\n".join("   " + l for l in (p.stdout + p.stderr).strip().splitlines()[-12:]))
    ok(p.returncode == 0, "page checks")
    r = [json.loads(l) for l in call("/api/copilot/batch", {"cards": [{**back, "i": 0, "bid": "old-page", "tmux": "test", "card": back}]}).splitlines()]
    ok("retracted" in r[0].get("error", ""), f"an old page's approve all of it is refused ({r})")
    r = json.loads(call("/api/new", {"dir": back["dir"], "prompt": "hello", "name": back["name"], "tmux": "test", "cid": back["cid"]}))
    ok("retracted" in r.get("error", ""), f"…and its single approve ({r})")
    time.sleep(1.5)
    ok(launched(d["back"]) == 0, f"the retracted card started nothing ({launched(d['back'])})")
    lines = open(typed).read().splitlines() if os.path.exists(typed) else []
    for k in ("cut", "plain"):
        ok(launched(d[k]) == 1, f"the {k} 'new' card started one session ({launched(d[k])})")
        ok(lines.count(f"CUT-E2E {k} {w}") == 1, f"the {k} send reached its session once ({lines.count(f'CUT-E2E {k} {w}')})")
    ok(not items(), f"nothing waits on the server ({[i['title'] for i in items()]})")
print(f"{len(fails)} failed" if fails else "all passed")
sys.exit(1 if fails else 0)
