#!/usr/bin/env python3
"""tests/learned/e2e.py <base url> <test home> [perf]   (driven by e2e.sh): learned approvals over HTTP.
perf: only seed a large approval history and a tray, then measure /api/sessions p95 (to compare two builds)."""
import base64, http.client, json, os, sys, time, urllib.parse

base, home = sys.argv[1:3]
PERF_ONLY = sys.argv[3:4] == ["perf"]
if any(f":{p}" in base for p in (7461, 7462, 7464, 7465, 7467, 7468, 7471, 7497, 7537)):
    sys.exit("never the real baton")
u = urllib.parse.urlparse(base)
tok = open(os.path.join(home, "board-web.token")).read().strip()
H = {"Cookie": f"bt={tok}", "X-Board": "1", "Content-Type": "application/json", "Origin": base}
COP = os.path.join(home, "copilot")
fails = []
CLS = "send instruction · E2E"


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


def get(path, c=None):
    st, b = req("GET", path, c=c)
    return json.loads(b) if st == 200 and b else None


def post(path, body):
    st, b = req("POST", path, body)
    try:
        return st, json.loads(b)
    except ValueError:
        return st, {"raw": b.decode(errors="replace")}


def wait(fn, s=25):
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
        get("/api/sessions", c)
    p = []
    for r in range(rounds):
        L = []
        for _ in range(300):
            t = time.perf_counter(); get("/api/sessions", c); L.append((time.perf_counter() - t) * 1000)
        L.sort(); p.append(L[285])
        print(f"   round {r}: p50 {L[150]:.2f} ms  p95 {L[285]:.2f} ms", flush=True)
    return min(p)


def seed_big():
    """a few thousand owner answers over 40 classes and a day of turns (most cards answered)"""
    os.makedirs(COP, exist_ok=True)
    now = time.time()
    with open(os.path.join(COP, "log.jsonl"), "a") as f:
        for i in range(4000):
            g = f"G{i % 40}"
            c = {"do": ("send", "draft", "label", "tab")[i % 4], "to": f"%{9000 + i % 40}", "text": f"add test number {i}", "why": f"w{i}", "op": "create"}
            f.write(json.dumps({"t": now - 86400 * 5 + i * 60, "ev": "approve" if i % 29 else "dismiss", "card": c, "grp": g}) + "\n")
        for k in range(60):
            acts = [{"do": "send", "to": f"%{9000 + j}", "text": f"turn {k} card {j}", "why": f"t{k}{j}"} for j in range(4)]
            f.write(json.dumps({"t": now - 3600 + k * 50, "ev": "turn", "msg": "seed", "focus": "", "answer": "", "actions": acts}) + "\n")


for _ in range(60):
    if get("/api/sessions"):
        break
    time.sleep(0.5)

if PERF_ONLY:
    seed_big()
    time.sleep(8)                     # the learner's backfill of the seed (background) is over before measuring
    print(f"p95 seeded {perf():.2f} ms")
    sys.exit(0)

typed = lambda pid: open(os.path.join(home, "launched", pid.lstrip("%") + ".typed")).read() if os.path.exists(os.path.join(home, "launched", pid.lstrip("%") + ".typed")) else ""


def aa():
    return get("/api/copilot/aa") or {}


def cls_row(name=CLS):
    return next((r for r in (aa().get("learned") or {}).get("classes", []) if r["cls"] == name), None)


def stamp():
    return ((get("/api/sessions") or {}).get("copauto") or {}).get("learn") or {}


def turn(cards, text="go"):
    m = f"[sflow:{base64.b64encode(json.dumps(cards).encode()).decode()}] {text}"
    c = conn(); c.request("POST", "/api/copilot", body=json.dumps({"msg": m}), headers=H)
    r = c.getresponse(); b = r.read().decode(); c.close()
    evs = []
    for line in b.splitlines():
        line = line[5:].strip() if line.startswith("data:") else line.strip()
        try:
            evs.append(json.loads(line))
        except ValueError:
            pass
    return r.status, evs


def tray():
    return (get("/api/decisions") or {}).get("items", [])


def tray_item(text):
    return next((i for i in tray() if i["kind"] == "approval" and i["card"].get("text") == text), None)


def feed_card(text):
    for w in (get("/api/copilot/auto") or {}).get("wakes", [])[::-1]:
        for i, c in enumerate(w.get("actions", [])):
            if c.get("text") == text:
                return w, i, c
    return None


print("== a session in group E2E (stand-in Claude)")
os.makedirs(os.path.join(home, "work"), exist_ok=True)
st, r = post("/api/new", {"dir": os.path.join(home, "work"), "name": "learn e2e", "group": "E2E", "prompt": "hi", "tmux": "test", "cop": {"why": "e2e", "user": "e2e"}})
A = r.get("id", "")
ok(st == 200 and A.startswith("%"), f"session started ({A})")
ok(wait(lambda: os.path.exists(os.path.join(home, "panes", A.lstrip("%"))) and any(s["id"] == A and s["state"] == "idle" for s in get("/api/sessions")["sessions"]), 60),
   "it is idle at its prompt")
# tests only: the 60 s undo window becomes 6 s; no quiet hours (learned cards wait in quiet hours by design, and this
# test failed every night from 23:00 to 08:00 because the default 23:00-08:00 held the sweep)
post("/api/copilot/auto/settings", {"scale": 0.1, "quiet_from": "", "quiet_to": ""})
ok(not (get("/api/copilot/auto") or {}).get("settings", {}).get("quiet_from"), "quiet hours off for the test")

print("== promotion: 7 answers from history, the 8th in the panel promotes it, with a note")
now = time.time()
with open(os.path.join(COP, "log.jsonl"), "a") as f:
    for i in range(7):
        f.write(json.dumps({"t": now - 3600 + i, "ev": "approve", "card": {"do": "send", "to": A, "text": f"add test {i} for the parser", "why": f"h{i}"}, "grp": "E2E"}) + "\n")
r0 = wait(lambda: (lambda r: r if r and r["n"] == 7 else None)(cls_row()))
ok(r0 and not r0["on"], f"7/7 as-is from history: still asks ({r0 and (r0['n'], r0['on'])})")
s0 = stamp().get("v", 0)
post("/api/copilot/log", {"ev": "approve", "card": {"do": "send", "to": A, "text": "add test 7 for the parser", "why": "h7"}})
r1 = wait(lambda: (lambda r: r if r and r["on"] else None)(cls_row()))
ok(r1 and r1["n"] == 8 and r1["as-is"] == 8, f"the 8th as-is answer promotes it ({r1 and (r1['as-is'], r1['n'])})")
s1 = wait(lambda: (lambda s: s if s.get("v", 0) > s0 and s.get("kind") == "promoted" else None)(stamp()))
ok(s1 and CLS in s1["note"] and "8/8 as-is" in s1["note"], f"a promotion note reaches the page ({s1 and s1['note']})")
L = aa().get("learned") or {}
ok(any(n["kind"] == "promoted" and n["cls"] == CLS for n in L.get("notes", [])), "the ⚡ panel lists the note")

print("== a user turn: the card is auto-approved as learned; the tray sweep runs it after the undo window")
T1 = "add a regression test for the tokenizer"
st, evs = turn([{"do": "send", "to": A, "text": T1, "why": "learned run"}])
a1 = next((e["aa"] for e in evs if e.get("t") == "aa"), None)
ok(st == 200 and a1 and a1["decision"] == "approve" and a1["rule"] == "learned" and 5 <= a1["wait"] <= 6.1 and CLS in a1["reason"],
   f"the turn's card: approve, learned, its undo window ({a1 and (a1['decision'], a1.get('rule'), a1.get('wait'))})")
pr = open(os.environ.get("LEARN_PROMPT_DUMP", os.path.join(home, "last-prompt.txt"))).read() if os.path.exists(os.path.join(home, "last-prompt.txt")) else ""
ok("STANDING APPROVALS" in pr and f"- {CLS} (learned: 8/8 as-is)" in pr, "the copilot snapshot lists it under STANDING APPROVALS, marked learned")
t_end = time.time()
it = wait(lambda: tray_item(T1), 10)
print(f"   in the tray {time.time() - t_end:.1f} s after the turn: {it and it.get('retired')}")
ok(it is not None and (not it.get("retired") or time.time() - t_end >= a1["wait"]), "with no page to run it, it sits in the tray first (for the page's window)")
ret = wait(lambda: (lambda i: i if i and i.get("retired") else None)(tray_item(T1)), 25)
ok(ret and "auto-approved: learned " + CLS in ret["retired"]["reason"], f"then it leaves the tray with a note ({ret and ret['retired']['reason']})")
fc = wait(lambda: feed_card(T1), 5)
ok(fc and fc[0].get("kind") == "learned" and fc[2].get("auto") in ("queued", "done"), "as a learned automatic update with an undo window")
ok(wait(lambda: T1 in typed(A), 25), "baton ran it after the window (the session got the text)")
ok(wait(lambda: (lambda f: f and f[2].get("auto") == "done")(feed_card(T1)), 10), "its automatic-update card says done")
ok(wait(lambda: tray_item(T1) is None, 80), "and the tray item is gone")
ok(cls_row()["on"] and cls_row()["n"] == 8, "baton's own run is not an answer: still 8/8")

print("== a page's countdown claims its card: the sweep leaves it alone")
T2 = "add a fuzz test for the tokenizer"
st, evs = turn([{"do": "send", "to": A, "text": T2, "why": "page run"}])
a2 = next((e["aa"] for e in evs if e.get("t") == "aa"), None)
card2 = {"do": "send", "to": A, "text": T2, "why": "page run", "aa": a2}
st, ck = post("/api/copilot/aa/check", {"card": card2})
ok(ck.get("why") == "", f"the page's check claims it ({ck})")
time.sleep(14)
ok(feed_card(T2) is None and tray_item(T2) and not tray_item(T2).get("retired"), "14 s later baton has not taken it (the page runs it)")
post("/api/copilot/log", {"ev": "approve", "card": {**card2, "aauto": "running", "done": "sent"}})
ok(wait(lambda: tray_item(T2) is None, 10), "the page's run (logged auto) answers the tray item")
ok(cls_row()["n"] == 8, "and is not counted as the owner's answer")

print("== never learnable: a card of the learned class that touches main stays with the owner")
T3 = "merge the branch into origin/main"       # a real merge to main (a rebase onto main is not one: tests/merge-rule.py)
st, evs = turn([{"do": "send", "to": A, "text": T3, "why": "never"}])
a3 = next((e["aa"] for e in evs if e.get("t") == "aa"), None)
ok(a3 and a3["decision"] == "ask" and a3["rule"] == "merge to main", f"asks: {a3 and a3['reason']}")
time.sleep(14)
ok(tray_item(T3) and not tray_item(T3).get("retired") and feed_card(T3) is None, "14 s later it is still in the tray, not queued")
post("/api/copilot/log", {"ev": "approve", "card": {"do": "send", "to": A, "text": T3, "why": "never"}})     # the owner approves it by hand
ok(wait(lambda: tray_item(T3) is None and (cls_row() or {}).get("n") == 9, 10), "approved by hand: an as-is answer of the class (9/9)")

print("== undo demotes the class at once, back to asking, with a note")
T4 = "add a benchmark for the tokenizer"
turn([{"do": "send", "to": A, "text": T4, "why": "undo me"}])
fc = wait(lambda: (lambda f: f if f and f[2].get("auto") == "queued" else None)(feed_card(T4)), 25)
ok(fc is not None, "the sweep queued it")
if fc is None:
    print("   feed:", feed_card(T4), "\n   tray:", tray_item(T4), "\n   class:", cls_row())
    for l in open(os.path.join(COP, "autoapprove.jsonl")).readlines()[-6:]:
        print("   aa:", l.strip()[:300])
    sys.exit(1)
s0 = stamp().get("v", 0)
st, r = post("/api/copilot/auto/undo", {"wake": fc[0]["id"], "i": fc[1]})
ok(r.get("ok"), "undone in its window")
row = cls_row()
ok(not row["on"], f"demoted at once ({row['on']})")
s2 = wait(lambda: (lambda s: s if s.get("v", 0) > s0 and s.get("kind") == "demoted" else None)(stamp()))
ok(s2 and CLS in s2["note"] and "undid" in s2["note"], f"a demotion note ({s2 and s2['note']})")
time.sleep(8)
ok(T4 not in typed(A), "it never ran")
T5 = "add a property test for the tokenizer"
TY = "send · instruction"                   # the per-type switch off around cards that aren't learned: no real model call
post("/api/copilot/aa/settings", {"types": {TY: False}})
st, evs = turn([{"do": "send", "to": A, "text": T5, "why": "asks now"}])
a5 = next((e["aa"] for e in evs if e.get("t") == "aa"), None)
ok(a5 and a5.get("rule") != "learned" and a5["decision"] == "ask", f"the next card of the class asks again ({a5 and a5.get('rule')})")
post("/api/copilot/aa/settings", {"types": {TY: None}})
post("/api/copilot/log", {"ev": "approve", "card": {"do": "send", "to": A, "text": T5, "why": "asks now"}})     # as-is, by hand

print("== 8 fresh answers bring it back; revoke and allow from the panel")
for i in range(7):
    post("/api/copilot/log", {"ev": "approve", "card": {"do": "send", "to": A, "text": f"add fresh test {i}", "why": f"f{i}"}})
r2 = wait(lambda: (lambda r: r if r and r["on"] else None)(cls_row()))
ok(r2 and r2["n"] == 8 and r2["as-is"] == 8, f"learned again, counted from the demotion ({r2 and (r2['as-is'], r2['n'])})")
st, j = post("/api/copilot/aa/learned", {"op": "revoke", "cls": CLS})
row = next(r for r in j["learned"]["classes"] if r["cls"] == CLS)
ok(not row["on"] and row["revoked"], "revoke: off at once")
post("/api/copilot/aa/settings", {"types": {TY: False}})
st, evs = turn([{"do": "send", "to": A, "text": "add one more test", "why": "revoked"}])
post("/api/copilot/aa/settings", {"types": {TY: None}})
a6 = next((e["aa"] for e in evs if e.get("t") == "aa"), None)
ok(a6 and a6.get("rule") != "learned", "a revoked class asks")
post("/api/copilot/log", {"ev": "approve", "card": {"do": "send", "to": A, "text": "add one more test", "why": "revoked"}})
time.sleep(3)
ok(not cls_row()["on"], "and stays revoked through more as-is answers")
st, j = post("/api/copilot/aa/learned", {"op": "allow", "cls": CLS})
ok(next(r for r in j["learned"]["classes"] if r["cls"] == CLS)["on"], "allow again: learned again")

print("== a dismissal of a learned card demotes it at once")
T7 = "add a doc test for the tokenizer"
st, evs = turn([{"do": "send", "to": A, "text": T7, "why": "dismiss me"}])
a7 = next((e["aa"] for e in evs if e.get("t") == "aa"), None)
ok(a7 and a7.get("rule") == "learned", "auto-approved as learned")
post("/api/copilot/aa/check", {"card": {"do": "send", "to": A, "text": T7, "why": "dismiss me", "aa": a7}})   # a page holds it
post("/api/copilot/log", {"ev": "dismiss", "card": {"do": "send", "to": A, "text": T7, "why": "dismiss me"}})
ok(not cls_row()["on"], "dismissed: demoted at once")
ok(any(n["kind"] == "demoted" and "dismissed" in n["text"] for n in wait(lambda: (aa().get("learned") or {}).get("notes"), 5) or []), "noted in the panel")

print("== four learned watch cards in an hour all run: cards with no session share no 'session' limit of three")
with open(os.path.join(COP, "log.jsonl"), "a") as f:
    for i in range(9):
        f.write(json.dumps({"t": time.time() - 3000 + i, "ev": "approve", "card": {"do": "watch", "kind": "timer", "until": f"+{i + 5}m", "target": f"h{i}", "why": f"h{i}"}}) + "\n")
ok(wait(lambda: (cls_row("watch") or {}).get("on")), "'watch' is a learned class")
turn([{"do": "watch", "kind": "timer", "until": "+50m", "target": f"check {i}", "why": f"watch {i}"} for i in range(4)])
W4 = lambda: [c for w in (get("/api/copilot/auto") or {}).get("wakes", []) for c in w.get("actions", []) if c.get("do") == "watch"]
done = wait(lambda: len([c for c in W4() if c.get("auto") == "done"]) == 4, 45)
ok(done, f"all four ran by themselves ({[(c.get('auto'), c.get('why_not')) for c in W4()]})")

st, b = req("GET", "/api/copilot/aa")
print()
if fails:
    print(f"{len(fails)} failed: {fails}")
sys.exit(1 if fails else 0)
