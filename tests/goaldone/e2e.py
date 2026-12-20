#!/usr/bin/env python3
"""tests/goaldone/e2e.py <base url> <test home> [perf]   (driven by e2e.sh): done goals stay done, over HTTP.
perf: only seed the goals and cards and measure /api/sessions p95 (to compare two builds on the same seed)."""
import base64, http.client, json, os, sys, time, urllib.parse

base, home = sys.argv[1:3]
PERF_ONLY = sys.argv[3:4] == ["perf"]
if any(f":{p}" in base for p in (7461, 7462, 7464, 7465, 7467, 7468, 7471)):
    sys.exit("never the real baton")
u = urllib.parse.urlparse(base)
tok = open(os.path.join(home, "board-web.token")).read().strip()
H = {"Cookie": f"bt={tok}", "X-Board": "1", "Content-Type": "application/json", "Origin": base,
     "User-Agent": "Mozilla/5.0 (test: the owner's page)"}     # the owner's browser, as baton tells it from a session
COP = os.path.join(home, "copilot")
fails = []


def ok(c, msg):
    print(("PASS " if c else "FAIL ") + msg, flush=True)
    if not c:
        fails.append(msg)


def conn():
    return http.client.HTTPConnection(u.hostname, u.port, timeout=60)


def req(method, path, body=None, c=None):
    for attempt in range(5):
        try:
            c = conn() if attempt or c is None else c
            c.request(method, path, body=json.dumps(body) if body is not None else None, headers=H)
            r = c.getresponse(); b = r.read(); break
        except (OSError, http.client.HTTPException):
            if attempt == 4:
                raise
            time.sleep(0.5)
    return r.status, b


def sess(c=None):
    st, b = req("GET", "/api/sessions", c=c)
    return json.loads(b) if st == 200 and b else None


def post(path, body):
    st, b = req("POST", path, body)
    try:
        return st, json.loads(b)
    except ValueError:
        return st, {"raw": b.decode(errors="replace")}


def goals():
    return {g["id"]: g for g in json.load(open(os.path.join(COP, "goals.json")))["goals"]}


def wait(fn, s=20):
    end = time.time() + s
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.25)
    return None


def perf(rounds=5):
    c = conn()
    for _ in range(30):
        sess(c)
    p = []
    for r in range(rounds):
        L = []
        for _ in range(300):
            t = time.perf_counter(); sess(c); L.append((time.perf_counter() - t) * 1000)
        L.sort(); p.append(L[285])
        print(f"   round {r}: p50 {L[150]:.2f} ms  p95 {L[285]:.2f} ms", flush=True)
    return min(p)


def goal(gid, status, tasks=(), sessions=(), ended=0):
    return {"id": gid, "title": f"goal {gid}", "text": "t", "status": status, "created": time.time() - 9000, "started": time.time() - 9000,
            "ended": ended, "limits": {"max_live": 3, "max_total": 8, "budget": 15.0, "hours": 8, "overnight": True},
            "tasks": [{"text": f"task {t['id']}", **t} for t in tasks], "sessions": [dict(s) for s in sessions], "log": [], "cop_cost": 0.0}


def seed():
    os.makedirs(COP, exist_ok=True)
    now = time.time()
    gs = [goal("g1", "done", [{"id": "s1b", "status": "running", "attempts": 3, "owner": "%9001"}, {"id": "s3", "status": "pending"}],
               [{"pid": "%9001", "task": "s1b", "gone": now}], ended=now - 600),
          goal("g2", "active", [{"id": "v3", "status": "running", "attempts": 2}, {"id": "v4", "status": "pending"}],
               [{"pid": "%9002", "task": "v3", "gone": now, "last": "Nothing to do: release B is already live on be970ab."},
                {"pid": "%9003", "task": "v3", "gone": now, "noop": True}]),
          goal("g3", "active", [{"id": "w1", "status": "running"}], [])]
    gs += [goal(f"g{k}", "done" if k % 2 else "stopped", [{"id": f"x{j}", "status": "done"} for j in range(6)], ended=now - 7200) for k in range(4, 9)]
    json.dump({"seq": len(gs), "goals": gs}, open(os.path.join(COP, "goals.json"), "w"))
    acts = [{"do": "spawn", "goal": "g1", "task": "s1b", "dir": "/tmp", "prompt": "copilot speed", "name": "Copilot speed"},
            {"do": "spawn_many", "goal": "g1", "items": [{"task": "s3", "dir": "/tmp", "prompt": "p", "name": "Watch panel polish"}]},
            {"do": "reassign", "goal": "g1", "task": "s1b", "dir": "/tmp", "name": "again"},
            {"do": "spawn", "goal": "g3", "task": "w1", "dir": "/tmp", "prompt": "w", "name": "Wire it"}]
    acts += [{"do": "spawn", "goal": f"g{4 + k % 5}", "task": f"x{k % 6}", "dir": "/tmp", "prompt": f"bulk {k}", "name": f"bulk{k}"} for k in range(36)]
    with open(os.path.join(COP, "log.jsonl"), "a") as f:
        f.write(json.dumps({"t": now - 300, "ev": "turn", "msg": "seed", "focus": "", "answer": "seed", "actions": acts}) + "\n")
    feed = {"seq": 1, "v": 1, "wakes": [{"id": 1, "t": now - 5, "events": [], "lines": [], "text": "", "error": "", "actions": [
        {"do": "spawn", "goal": "g3", "task": "w1", "dir": "/tmp", "prompt": "queued", "name": "Queued", "auto": "queued", "due": now + 3600}]}]}
    json.dump(feed, open(os.path.join(COP, "auto-feed.json"), "w"))
    q = {"id": "q7", "t": now - 200, "state": "open", "turn": "seed", "title": "Restart the live switch?", "options": ["Yes", "No"],
         "cards": [{"do": "spawn", "goal": "g1", "task": "s1b", "dir": "/tmp", "prompt": "live switch", "name": "Live switch", "for": "Yes"}]}
    json.dump([q], open(os.path.join(COP, "questions.json"), "w"))


for _ in range(60):
    if sess():
        break
    time.sleep(0.5)

if PERF_ONLY:
    seed()
    wait(lambda: sess() and "decisions" in sess())
    print(f"p95 seeded {perf():.2f} ms")
    sys.exit(0)

print("== speed baseline: no goals, no cards")
FAST = os.environ.get("GOALDONE_FAST") == "1"
off = 0 if FAST else perf()
seed()

print("== the tray: a done goal's cards are gone")
d = wait(lambda: (lambda s: s["decisions"] if s and any(i["card"].get("goal") == "g3" for i in s["decisions"]["items"] if i["kind"] == "approval") else None)(sess()))
items = [(i["card"].get("do"), i["card"].get("goal")) for i in (d or {}).get("items", []) if i["kind"] == "approval"]
ok(d is not None and ("spawn", "g3") in items, f"an active goal's spawn card is in the tray ({len(items)} items)")
ok(not any(g in ("g1", "g4", "g5", "g6", "g7", "g8") for _, g in items), f"no card of a done or stopped goal is ({items[:6]})")

print("== /api/goal/act: a done goal starts nothing, approved by hand")
n0 = len(sess()["sessions"])
for c in ({"do": "spawn", "goal": "g1", "task": "s1b", "dir": "/tmp", "prompt": "x", "name": "Copilot speed"},
          {"do": "spawn_many", "goal": "g1", "items": [{"task": "s3", "dir": "/tmp", "prompt": "p"}]},
          {"do": "reassign", "goal": "g1", "task": "s1b", "dir": "/tmp"},
          {"do": "retry", "goal": "g1", "task": "s1b", "to": "%9001", "text": "again"},
          {"do": "goal_done", "goal": "g1", "report": "again"}):
    st, j = post("/api/goal/act", {"card": c})
    ok(st >= 400 and "g1 is done" in j.get("error", ""), f"{c['do']} on done g1 refused ({st} {j.get('error', j)!r})")
g1 = goals()["g1"]
ok(not any("started" in e["text"] or e["text"] == "goal done" for e in g1["log"]), "nothing started and no second 'goal done' in g1's log")
ok(len(sess()["sessions"]) == n0, "no new session on the board")

print("== a question's option card for a done goal: the pick runs nothing")
st, j = post("/api/copilot/question", {"id": "q7", "op": "answer", "text": "Yes", "server": True, "pick": "Yes"})
ran = j.get("ran") or []
ok(st == 200 and len(ran) == 1 and "g1 is done" in str(ran[0].get("error", "")), f"the picked spawn card is refused ({st} {ran})")
ok(len(sess()["sessions"]) == n0 and not any("started" in e["text"] for e in goals()["g1"]["log"]), "still no new session")

print("== no respawn after 2 sessions that found nothing to do")
st, j = post("/api/goal/act", {"card": {"do": "spawn", "goal": "g2", "task": "v3", "dir": "/tmp", "prompt": "live switch"}})
ok(st >= 400 and "nothing to do" in j.get("error", ""), f"spawn of v3 refused ({st} {j.get('error', j)!r})")

print("== goal_done: once, its queued card cancelled, its tray card gone")
st, j = post("/api/goal/act", {"card": {"do": "goal_done", "goal": "g3", "report": "all shipped"}})
ok(st == 200 and j.get("done") == "goal done", f"goal_done on g3 ({st} {j})")
feed = json.load(open(os.path.join(COP, "auto-feed.json")))
q = feed["wakes"][0]["actions"][0]
ok(q.get("auto") == "cancelled" and q.get("dismissed"), f"its queued automatic spawn is cancelled ({q.get('auto')})")
d = wait(lambda: (lambda s: s["decisions"] if s and not any(i["card"].get("goal") == "g3" for i in s["decisions"]["items"] if i["kind"] == "approval") else None)(sess()))
ok(d is not None, "its spawn card left the tray")
e1 = goals()["g3"]["ended"]
st, j = post("/api/goal/act", {"card": {"do": "goal_done", "goal": "g3", "report": "again"}})
ok(st >= 400 and goals()["g3"]["ended"] == e1 and goals()["g3"]["report"] == "all shipped", f"a second goal_done changes nothing ({st})")
time.sleep(3)
ok(not any(e["text"].startswith("started") for e in goals()["g3"]["log"]), "no session started for g3 after it was done")

print("== task_status on a done goal, through a copilot turn")
cards = [{"do": "task_status", "goal": "g1", "task": "s1b", "status": "done", "note": "a284abd on main; nothing to do, already live"},
         {"do": "task_status", "goal": "g1", "task": "s3", "status": "done", "note": "dropped"}]
m = f"[sflow:{base64.b64encode(json.dumps(cards).encode()).decode()}] mark g1's tasks"
st, b = req("POST", "/api/copilot", {"msg": m})
evs = [json.loads(l) for l in b.decode(errors="replace").splitlines() if l.strip().startswith("{")]
gn = next((e.get("goals") for e in evs if e.get("t") == "done"), None)
ok(st == 200 and gn is not None, f"copilot turn ran ({st}; goals {gn}; errors {[e.get('text') for e in evs if e.get('t') == 'error']})")
g1 = wait(lambda: (lambda g: g if all(t["status"] == "done" for t in g["tasks"]) else None)(goals()["g1"]))
ok(g1 is not None, f"g1's tasks now read done ({[t['status'] for t in goals()['g1']['tasks']]})")
ok(g1 and g1["status"] == "done" and g1["sessions"][0].get("noop"), "g1 is still done, and its session is noted as having found nothing to do")

print("== speed: /api/sessions p95 with 8 goals and 40 goal cards vs none")
on = 0 if FAST else perf()
ok(on <= off * 1.15 + 3, f"p95 seeded {on:.2f} ms vs none {off:.2f} ms")

print()
print("all passed" if not fails else f"{len(fails)} failed: " + "; ".join(fails))
sys.exit(1 if fails else 0)
