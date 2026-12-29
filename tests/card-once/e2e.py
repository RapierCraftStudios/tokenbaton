#!/usr/bin/env python3
"""tests/card-once/e2e.py <base url> <test home>   (driven by e2e.sh): a card runs once, over HTTP and in two pages."""
import base64, glob, http.client, json, os, subprocess, sys, threading, time, urllib.parse

base, home = sys.argv[1:3]
if any(f":{p}" in base for p in (7461, 7462, 7464, 7465, 7467, 7468, 7471, 7497, 7537)):
    sys.exit("never the real baton")
u = urllib.parse.urlparse(base)
tok = open(os.path.join(home, "board-web.token")).read().strip()
H = {"Cookie": f"bt={tok}", "X-Board": "1", "Content-Type": "application/json", "Origin": base}
HERE = os.path.dirname(os.path.realpath(__file__))
fails = []


def ok(c, msg):
    print(("PASS " if c else "FAIL ") + msg, flush=True)
    if not c:
        fails.append(msg)


def call(method, path, body=None):
    c = http.client.HTTPConnection(u.hostname, u.port, timeout=120)
    c.request(method, path, body=json.dumps(body) if body is not None else None, headers=H)
    r = c.getresponse(); b = r.read(); c.close()
    return r.status, b


def get(path):
    st, b = call("GET", path)
    return json.loads(b) if st == 200 and b else {}


def post(path, body):
    st, b = call("POST", path, body)
    if path == "/api/copilot/batch":
        return st, [json.loads(l) for l in b.decode().splitlines() if l.strip()]
    try:
        return st, json.loads(b)
    except ValueError:
        return st, {"raw": b.decode(errors="replace")}


def wait(fn, s=30):
    end = time.time() + s
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.25)
    return fn()


def together(fns):
    gate, out = threading.Barrier(len(fns)), [None] * len(fns)

    def one(i):
        gate.wait()
        try:
            out[i] = fns[i]()
        except Exception as ex:      # noqa: BLE001
            out[i] = ex
    th = [threading.Thread(target=one, args=(i,)) for i in range(len(fns))]
    for t in th:
        t.start()
    for t in th:
        t.join(120)
    return out


def turn(cards, text="go"):
    m = f"[sflow:{base64.b64encode(json.dumps(cards).encode()).decode()}] {text}"
    st, b = call("POST", "/api/copilot", {"msg": m})
    for line in b.decode().splitlines():
        line = line[5:].strip() if line.startswith("data:") else line.strip()
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("t") == "done":
            return e.get("actions") or []
    return []


def launched(d):
    """stand-in Claude sessions started in folder d (tests/sessionflow/fake-launch.sh records each start)"""
    n = 0
    for f in glob.glob(os.path.join(home, "launched", "*.json")):
        try:
            n += json.load(open(f)).get("cwd") == os.path.realpath(d)
        except (OSError, ValueError):
            pass
    return n


def typed(pid, line):
    try:
        return sum(1 for l in open(os.path.join(home, "launched", pid.lstrip("%") + ".typed")) if l.rstrip("\n") == line)
    except OSError:
        return 0


dirs = {k: os.path.join(home, k) for k in ("work", "api", "page")}
for d in dirs.values():
    os.makedirs(d, exist_ok=True)

print("== a stand-in session to send to")
st, r = post("/api/new", {"dir": dirs["work"], "name": "once target", "prompt": "", "tmux": "test"})
A = r.get("id", "")
ok(st == 200 and A.startswith("%"), f"session started ({A})")
ok(wait(lambda: any(s["id"] == A and s["state"] == "idle" for s in get("/api/sessions").get("sessions", [])), 60), "it is idle at its prompt")

print("== cards carry a run-once id")
acts = turn([{"do": "new", "dir": dirs["api"], "name": "Once API", "prompt": "hello", "why": "e2e"},
             {"do": "send", "to": A, "text": "ONCE-SEND go on", "why": "e2e"}])
new, send = (next((a for a in acts if a.get("do") == d), {}) for d in ("new", "send"))
ok(bool(new.get("cid")) and bool(send.get("cid")) and new["cid"] != send["cid"], f"stamped: {new.get('cid')}, {send.get('cid')}")

print("== API: one 'new' card, run at once by approve-all on two pages, the tray, and a click")
bc = lambda bid: {**new, "i": 0, "bid": bid, "card": dict(new), "tmux": "test"}
out = together([lambda: post("/api/copilot/batch", {"cards": [bc("page-a")]}),
                lambda: post("/api/copilot/batch", {"cards": [bc("page-b")]}),
                lambda: post("/api/copilot/batch", {"cards": [bc("tray")]}),
                lambda: post("/api/new", {"dir": new["dir"], "prompt": new["prompt"], "name": new["name"], "tmux": "test", "cid": new["cid"]}),
                lambda: post("/api/new", {"dir": new["dir"], "prompt": new["prompt"], "name": new["name"], "tmux": "test", "cid": new["cid"]})])
time.sleep(2)
ok(launched(dirs["api"]) == 1, f"one session started (launched {launched(dirs['api'])}; answers {json.dumps(out)[:400]})")
ids = {(o[1][0] if isinstance(o[1], list) else o[1]).get("id") for o in out if isinstance(o, tuple) and o[0] == 200}
ok(len(ids) == 1 and None not in ids, f"every request answers with the same session ({ids})")
st, r = post("/api/new", {"dir": new["dir"], "prompt": new["prompt"], "name": new["name"], "tmux": "test", "cid": new["cid"]})
ok(st == 200 and r.get("dup") and r.get("id") in ids and launched(dirs["api"]) == 1, f"a click a minute later: the first result, nothing new ({r})")

print("== API: one 'send' card, 5 at once")
out = together([lambda: post("/api/send", {"id": A, "text": send["text"], "cid": send["cid"]}) for _ in range(5)])
time.sleep(2)
ok(typed(A, send["text"]) == 1, f"typed once ({typed(A, send['text'])}; {[o[1] for o in out if isinstance(o, tuple)]})")
ok(sum(1 for o in out if isinstance(o, tuple) and o[1].get("dup")) == 4, "4 of 5 answered as already run")

print("== two pages click the tray's Approve on one 'new' card at the same moment")
acts = turn([{"do": "new", "dir": dirs["page"], "name": "Once page", "prompt": "hello", "why": "e2e two pages"}])
item = wait(lambda: next((i for i in get("/api/decisions").get("items", []) if i.get("kind") == "approval"
                          and i["card"].get("name") == "Once page"), None))
ok(bool(item) and item["card"].get("cid") == (acts[0].get("cid") if acts else None), f"the tray item carries the card's id ({item and item['card'].get('cid')})")
if item:
    cmd = ["node", "tests/card-once/page.mjs", base, item["id"]]
    env = {**os.environ, "BATON_TEST_TOKEN": tok}
    if os.environ.get("LOCAL") == "1":
        p = subprocess.run(["nice", "-n19", *cmd], env=env, capture_output=True, text=True, timeout=240)
    else:
        p = subprocess.run(["timeout", "300", "tests/on-runner", "env", f"BATON_TEST_TOKEN={tok}", *cmd], capture_output=True, text=True, timeout=330)
    print("\n".join("   " + l for l in (p.stdout + p.stderr).strip().splitlines()[-12:]))
    ok(p.returncode == 0, "page checks")
    wait(lambda: launched(dirs["page"]) >= 1, 20)
    time.sleep(2)
    ok(launched(dirs["page"]) == 1, f"two pages, one click each at once: one session ({launched(dirs['page'])})")

print("== an automatic update's card runs at its due time while two clicks race it")
post("/api/copilot/auto/settings", {"scale": 0.02, "quiet_from": "", "quiet_to": "", "wake": True, "paused": False, "classes": {"steer": True}})
line = f"STEER-E2E {A} run the next step"


def steer():
    for w in get("/api/copilot/auto").get("wakes", [])[::-1]:
        for c in w.get("actions", []):
            if c.get("to") == A and c.get("text") == line:
                return c
    return None


c = wait(steer, 120)
if not c:
    for w in get("/api/copilot/auto").get("wakes", [])[-4:]:
        print("   wake", w.get("id"), w.get("lines"), [(x.get("to"), x.get("text"), x.get("auto")) for x in w.get("actions", [])], w.get("error"))
ok(bool(c) and c.get("cid"), f"the IDLE wake proposed a steer card with an id ({c and c.get('cid')}, auto {c and c.get('auto')})")
if c:
    due = float(c.get("due") or time.time())
    if due - time.time() > 0.3:                      # the clicks land around its due time: a real race with the server
        time.sleep(due - time.time() - 0.3)
    stop, clicks = time.time() + 3, []

    def clicker():
        while time.time() < stop:
            st, r = post("/api/send", {"id": A, "text": line, "cid": c["cid"]})
            clicks.append(r.get("dup"))
            time.sleep(0.05)
    th = [threading.Thread(target=clicker) for _ in range(2)]
    for t in th:
        t.start()
    for t in th:
        t.join()
    time.sleep(2)
    ok(typed(A, line) == 1, f"typed once ({typed(A, line)}), {len(clicks)} clicks, {sum(1 for x in clicks if not x)} ran")
    c2 = steer() or {}
    ok(c2.get("auto") == "done", f"the automatic run settled as done, by whichever came first ({c2.get('auto')}, {c2.get('done') or c2.get('why_not')})")

print("== cost on the approve path: /api/key with a fresh card id (claimed, recorded) vs without, interleaved")
tm = {"card": [], "plain": []}
for i in range(120):
    for kind in (("card", "plain") if i % 2 else ("plain", "card")):
        body = {"id": A, "key": "Up", **({"cid": f"bench{os.getpid()}.{i}"} if kind == "card" else {})}
        t = time.perf_counter(); st, _ = post("/api/key", body); tm[kind].append((time.perf_counter() - t) * 1000)
        ok(st == 200, f"key {kind} {i}") if st != 200 else None
q = lambda v, p: sorted(v)[int(p * (len(v) - 1))]
print(f"   with a card id: p50 {q(tm['card'], .5):.1f} ms, p95 {q(tm['card'], .95):.1f} ms;"
      f" without: p50 {q(tm['plain'], .5):.1f} ms, p95 {q(tm['plain'], .95):.1f} ms")
ok(q(tm["card"], .5) - q(tm["plain"], .5) < 2.0, f"the claim adds under 2 ms at the median ({q(tm['card'], .5) - q(tm['plain'], .5):+.2f} ms)")

print("== the server is clean")
ok(get("/api/sessions").get("sessions") is not None, "/api/sessions answers")
sys.exit(1 if fails else 0)
