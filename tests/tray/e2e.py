#!/usr/bin/env python3
"""tests/tray/e2e.py <base url> <test home> <tmux socket> <outdir>   (driven by e2e.sh): the Decisions tray, server side"""
import http.client, json, os, sys, time, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import seed

base, home, sock, out = sys.argv[1:5]
u = urllib.parse.urlparse(base)
tok = open(os.path.join(home, "board-web.token")).read().strip()
H = {"Cookie": f"bt={tok}", "X-Board": "1", "Content-Type": "application/json", "Origin": base,
     "User-Agent": "Mozilla/5.0 (test: the owner's page)"}     # the owner's browser, as baton tells it from a session
fails = []
def ok(c, msg):
    print(("PASS " if c else "FAIL ") + msg, flush=True)
    if not c: fails.append(msg)
def conn(): return http.client.HTTPConnection(u.hostname, u.port, timeout=15)
def req(method, path, body=None, extra=None, c=None):
    for attempt in range(5):
        try:
            c = conn() if attempt or c is None else c
            c.request(method, path, body=json.dumps(body) if body is not None else None, headers={**H, **(extra or {})})
            r = c.getresponse(); b = r.read(); break
        except (OSError, http.client.HTTPException):
            if attempt == 4: raise
            time.sleep(0.5)
    return r.status, r.getheader("ETag"), b
def sess(extra=None, c=None):
    st, et, b = req("GET", "/api/sessions", extra=extra, c=c)
    return st, et, (json.loads(b) if st == 200 and b else None)
def dec(): return sess()[2]["decisions"]
def ids(d=None, kind=None): return [i["id"] for i in (d or dec())["items"] if kind in (None, i["kind"])]
def post(path, body):
    st, _, b = req("POST", path, body)
    try: return st, json.loads(b) if b.strip().startswith(b"{") else b.decode()
    except ValueError: return st, b.decode()
def act(op, iid, until=None):
    return post("/api/decisions", {"op": op, "id": iid, **({"until": until} if until else {})})
def wait(fn, s=15):
    end = time.time() + s
    while time.time() < end:
        v = fn()
        if v: return v
        time.sleep(0.25)
    return None
def log(): return [json.loads(l) for l in open(os.path.join(home, "copilot", "log.jsonl")) if l.strip()]
def find(d, kind, sub):
    return next((i for i in d["items"] + d["later"] if i["kind"] == kind and sub(i)), None)
def typed(k): 
    try: return open(P["typed"][k]).read()
    except OSError: return ""

def bcard(card, i=0, bid=None):
    """a card as the page's approve builds it for /api/copilot/batch: the card itself plus its action fields"""
    f = {k: card[k] for k in ("do", "to", "text", "key", "label", "group", "dir", "prompt", "name") if k in card}
    return {"card": dict(card), **f, "i": i, "bid": bid or f"tray-{os.getpid()}-{time.time()}", "cop": {"why": card.get("why", ""), "user": ""}}

def perf(rounds=5):
    c = conn(); sess(c=c)
    for _ in range(30): sess(c=c)
    p = []
    for r in range(rounds):
        L = []
        for _ in range(300):
            t = time.perf_counter(); sess(c=c); L.append((time.perf_counter() - t) * 1000)
        L.sort(); p.append(L[285])
        print(f"   round {r}: p50 {L[150]:.2f} ms  p95 {L[285]:.2f} ms  max {L[-1]:.2f} ms", flush=True)
    return min(p)

if sys.argv[5:6] == ["perf-only"]:
    pass
print("== speed baseline: no tray items")
for _ in range(60):
    if sess()[0] == 200: break
    time.sleep(0.5)
P = seed.sessions(home, sock, base, tok, out)
I1, I2, I3 = P["I"]; A = P["ask"]
for _ in range(40):                                  # the stand-ins are on the board
    if {I1, I2, I3, A} <= {s["id"] for s in sess()[2]["sessions"]}: break
    time.sleep(0.5)
# baseline: sessions up, tray empty (no log, no questions, the ask session hidden by dismissing it is not done here: it is one item)
off = perf()
print(f"P95_OFF {off:.3f}")

print("== seed and read the tray")
seed.files(home, P)
d = wait(lambda: (lambda d: d if d["n"] >= 8 else None)(dec()))
ok(d is not None, "the seeded tray fills: 8 items")
d = dec()
print("   ", [(i["kind"], i["id"][:14], i["title"][:36]) for i in d["items"]])
kinds = {k: [i for i in d["items"] if i["kind"] == k] for k in ("question", "approval", "session")}
ok(d["n"] == len(d["items"]) == 8 and d["later"] == [], f"n == len(items) == 8, nothing later (n={d['n']})")
ok({k: len(v) for k, v in kinds.items()} == {"question": 2, "approval": 5, "session": 1}, f"2 questions, 5 approvals, 1 session ({ {k: len(v) for k, v in kinds.items()} })")
ok(all(all(k in i for k in ("id", "kind", "t", "title", "src", "to")) for i in d["items"]), "every item has id, kind, t, title, src, to")
ok([i["t"] for i in d["items"]] == sorted((i["t"] for i in d["items"]), reverse=True), "items are newest first")
ok(all(i["id"].startswith({"question": "q:", "approval": "c:", "session": "s:"}[i["kind"]]) for i in d["items"]), "ids carry their kind prefix")
q1 = find(d, "question", lambda i: i["q"] == "q1"); q2 = find(d, "question", lambda i: i["q"] == "q2")
ok(q1 and q1["id"] == "q:q1" and q1["options"] == ["Merge now", "Split the cookie change", "Wait for review"] and q1["rec"] == 1
   and q1["recommend"] == "Split the cookie change" and q1["context"] and len(q1["descs"]) == 3 and "sketch" in q1, "question fields: q, context, options, descs, rec, recommend, sketch")
ok(q2 and q2["rec"] == -1, "a question without a recommendation has rec -1")
ap = kinds["approval"]
ok(all(all(k in i for k in ("card", "batch", "turn", "what")) for i in ap), "approval fields: card, batch, turn, what")
by = {(i["card"]["do"], i["card"].get("to", "")): i for i in ap}
ok(("label", I2) in by and ("key", A) in by and ("layout", "") in by and ("send", I3) in by and ("send", I1) in by, f"the five approvals are label I2, key ASK, layout, send I3, send I1 ({sorted(by)})")
ok(by[("send", I1)]["card"]["text"] == "rebase on main and run the tests", "T1's send to I1 is superseded by T2's: only the newer shows")
ok(by[("label", I2)]["turn"] < by[("send", I3)]["turn"] and ("label", I2) in by, "a card from an older turn is still there after newer turns (T3 dropped nothing)")
ok(by[("label", I2)]["batch"] is True and by[("layout", "")]["batch"] is False, "batch is true for label, false for layout")
ok(not any(i["card"].get("to") == "%9999" for i in ap), "a card to a gone session is not shown")
ok(not any(i["card"].get("label") == "stale" for i in ap), "a card a day old has left the tray")
s = kinds["session"][0]
ok(s["to"] == A and [o[0] for o in s["options"]][:3] == ["1", "2", "3"] and s["rec"] == "1" and "proceed" in s["question"].lower(), f"session item: options, rec key from the key card, question text ({s['question']!r}, rec {s['rec']!r})")
ok(s["id"].startswith(f"s:{A}:"), "session id is s:<pane>:<since>")

print("== ETag")
st, et, _ = sess()
st2, et2, _ = sess({"If-None-Match": et})
ok(st == 200 and et and st2 == 304, f"304 with If-None-Match when nothing changed (got {st2})")
ok(sess()[1] == et, "the tag is the same on a second read")

print("== approve one through /api/copilot/batch")
lab = by[("label", I2)]
st, r = post("/api/copilot/batch", {"cards": [bcard(lab["card"])]})
print("   ", r if isinstance(r, str) else r)
ok(st == 200 and "error" not in str(r).lower(), "batch accepted the label card")
ok(wait(lambda: lab["id"] not in ids()), "the approved card left the tray")
ok(wait(lambda: any(x["id"] == I2 and x["label"] == "Billing fix" for x in sess()[2]["sessions"])), "and the label took effect on the session")
ok(wait(lambda: any(e.get("ev") == "approve" and e.get("card", {}).get("do") == "label" for e in log())), "the approval is in the copilot log")
ok(wait(lambda: sess()[1] != et), "the ETag changed after the approve")

print("== dismiss")
lay = find(dec(), "approval", lambda i: i["card"]["do"] == "layout")
et = sess()[1]
st, r = act("dismiss", lay["id"])
ok(st == 200 and r.get("ok") and lay["id"] not in [i["id"] for i in r["decisions"]["items"]], "dismiss returns the tray without it")
ok(wait(lambda: lay["id"] not in ids()), "the dismissed card is gone from /api/sessions")
ok(wait(lambda: any(e.get("ev") == "dismiss" and e.get("card", {}).get("do") == "layout" for e in log())), "the copilot log has the dismiss")
ok(wait(lambda: sess()[1] != et), "the ETag changed after a dismiss")
st, r = act("dismiss", "c:nonexistent")
ok(st >= 400 or (isinstance(r, dict) and r.get("error")), f"dismissing an unknown id is an error ({st} {str(r)[:60]})")

print("== a later turn supersedes")
seed.append_turn(home, time.time(), "T4", [{"do": "send", "to": I3, "text": "write the changelog entry and the release notes", "why": "release is close", "state": "idle"}])
d = wait(lambda: (lambda d: d if any("release notes" in i["card"].get("text", "") for i in d["items"] if i["kind"] == "approval") else None)(dec()))
ok(d is not None, "the newer card shows")
every = [i for i in dec()["items"] if i["kind"] == "approval" and i["card"]["do"] == "send" and i["card"]["to"] == I3]
sends = [i for i in every if not i.get("retired")]
ok(len(sends) == 1 and "release notes" in sends[0]["card"]["text"], f"only the newer send to I3 is live ({len(sends)})")
ok(all(i["retired"]["reason"] == "replaced by " + sends[0]["id"] for i in every if i.get("retired")), "the older one, if still shown, is struck 'replaced by' the newer")

print("== snooze")
it = sends[0]
st, r = act("snooze", it["id"], "1h")
dd = r["decisions"]
lt = next((x for x in dd["later"] if x["id"] == it["id"]), None)
ok(st == 200 and lt and 3500 < lt["until"] - time.time() < 3700 and it["id"] not in [i["id"] for i in dd["items"]], "snooze 1h: out of items, in later with until about an hour away")
ok(dd["n"] == len([i for i in dd["items"] if not i.get("retired")]), "n counts only the visible live items")
ok(wait(lambda: it["id"] not in ids() and it["id"] in [x["id"] for x in dec()["later"]]), "same in /api/sessions")
st, r = act("unsnooze", it["id"])
ok(wait(lambda: it["id"] in ids() and not any(x["id"] == it["id"] for x in dec()["later"])), "unsnooze brings it back")
st, r = act("snooze", it["id"], "tomorrow")
lt = next((x for x in r["decisions"]["later"] if x["id"] == it["id"]), None)
tm = time.localtime(lt["until"]) if lt else None
ok(lt and tm.tm_hour == 8 and tm.tm_min == 0 and 0 < lt["until"] - time.time() <= 86400 + 3600, "snooze tomorrow: 08:00 local")
act("unsnooze", it["id"])
st, r = act("snooze", it["id"], int(time.time()) + 3)
ok(wait(lambda: it["id"] in ids(), 90), "a short snooze comes back by itself when it ends")

print("== questions")
ntyped = typed(2).count("QCARD")
st, r = post("/api/copilot/question", {"id": "q1", "op": "answer", "text": "Split the cookie change", "server": True, "pick": "Split the cookie change"})
print("   ", r)
ok(st == 200 and wait(lambda: "q:q1" not in ids()), "answering a question removes it")
ok(wait(lambda: "QCARD split the cookie change" in typed(2)), "the picked option's card ran (typed into the session)")
time.sleep(1)
t = typed(2)
ok("QCARD merge it now" not in t and "QCARD wait" not in t, "the other options' cards did not run")
st, r = act("dismiss", "q:q2")
ok(st == 200 and wait(lambda: "q:q2" not in ids()), "dismiss closes a question")
qs = json.load(open(os.path.join(home, "copilot", "questions.json")))
ok({q["id"]: q["state"] for q in qs}.get("q2") == "dismissed", "its record says dismissed")

print("== a session in state ask")
d = dec(); s = find(d, "session", lambda i: i["to"] == A)
ok(s is not None, "the ask session is an item")
st, r = act("dismiss", s["id"])
ok(wait(lambda: s["id"] not in ids()), "dismiss hides that prompt")
ok(s["id"] not in ids() and all(x["id"] != s["id"] for x in dec()["later"]), "and it is not in later either")
sock_path = P["sockpath"]; pane = A.lstrip("%")
def setstate(stn, t):
    with open(os.path.join(home, "panes", pane), "w") as f: f.write(f"{stn} {int(t)} fake-ask {sock_path}\n")
def screen(**kw):                                  # what the pane shows: the screen decides, not only the hook's word
    sp = {**json.load(open(os.path.join(out, "ask.json"))), **kw}
    f = os.path.join(out, "next.json"); json.dump(sp, open(f, "w"))
    seed.tmux(sock, "respawn-pane", "-k", "-t", A, f"python3 {seed.REPO}/tests/waiting/fake-pane.py {f}")
    time.sleep(1)
on_ask = lambda: find(dec(), "session", lambda i: i["to"] == A)
setstate("ask", time.time() - 5)
time.sleep(3)
ok(not on_ask(), "the same prompt, its since moved: stays dismissed")
screen(cmd="gh pr merge 44038 --squash")
s1 = wait(on_ask)
ok(s1 and s1["id"] != s["id"], f"another command, asked with the same question and options, is a new item ({s1 and s1['id']} vs {s['id']})")
act("dismiss", s1["id"]) if s1 else None
screen(state="idle")
setstate("idle", time.time() - 20)
ok(wait(lambda: not find(dec(), "session", lambda i: i["to"] == A)), "once answered (idle) it is no longer an item")
time.sleep(2)
screen(cmd="gh pr merge 44038 --squash")
setstate("ask", time.time())
s2 = wait(lambda: find(dec(), "session", lambda i: i["to"] == A))
ok(s2 and s2["id"] not in (s["id"], s1 and s1["id"]), f"its next prompt, once that one was answered, is a new item even with the same text ({s2 and s2['id']} vs {s1 and s1['id']})")


print("== updatable items (turns through the stand-in copilot, the path a real turn takes)")
import base64
def turn(cards, text="go"):
    m = f"[sflow:{base64.b64encode(json.dumps(cards).encode()).decode()}] {text}"
    c = conn(); c.request("POST", "/api/copilot", body=json.dumps({"msg": m}), headers=H)
    r = c.getresponse(); b = r.read().decode(); c.close()
    return r.status, b
def bykey(k, struck=False): return find(dec(), "approval", lambda i: i["card"].get("key") == k and bool(i.get("retired")) == struck)
def byq(q): return find(dec(), "question", lambda i: i["q"] == q)
st, b = turn([{"do": "send", "to": I2, "key": "inv-1", "text": "run the invoice tests", "why": "invoices"}])
x1 = wait(lambda: bykey("inv-1"))
ok(st == 200 and x1 is not None, f"a turn through the stand-in copilot proposes a keyed card ({st})")
ok(x1 and "upd" not in x1 and not x1.get("diff"), "a fresh item has no upd and no diff")
st, b = turn([{"do": "send", "to": I2, "key": "inv-1", "text": "run the invoice tests and the linter", "why": "invoices"}])
x2 = wait(lambda: (lambda x: x if x and "linter" in x["card"].get("text", "") else None)(bykey("inv-1")))
ok(x2 is not None, "the re-proposed card shows its new text")
ok(x2 and x1 and x2["id"] != x1["id"] and x2.get("replaces") == x1["id"], "the revision is a new item that replaces the first (owner 2026-12-14 07:30)")
old = find(dec(), "approval", lambda i: i["id"] == (x1 or {}).get("id"))
ok(old and old.get("retired", {}).get("reason") == "replaced by " + x2["id"] and old.get("replaced_by") == x2["id"], "the first one is struck 'replaced by <new>'")
ok(x2 and x2.get("upd", 0) >= x2["t"] and "text" in x2.get("diff", "") and "linter" in x2.get("diff", ""), f"upd and diff are set ({x2 and x2.get('diff')!r})")
ok(len([i for i in dec()["items"] if i["kind"] == "approval" and i["card"].get("key") == "inv-1" and not i.get("retired")]) == 1, "still one live item for the key")
ask = lambda title, opts, rec: {"do": "ask", "id": "q17", "title": title, "context": "c", "options": opts, "recommend": rec, "cards": []}
turn([ask("Ship the invoice export on Friday?", ["Yes", "No"], "Yes")])
y1 = wait(lambda: byq("q17"))
ok(y1 and y1["id"] == "q:q17", "an ask with id q17 puts q:q17 in the tray")
turn([ask("Ship the invoice export on Monday instead?", ["Yes", "Maybe", "No"], "Maybe")])
y2 = wait(lambda: (lambda x: x if x and "Monday" in x["title"] else None)(byq("q17")))
ok(y2 is not None and len([i for i in dec()["items"] if i["kind"] == "question" and i["q"].startswith("q17")]) == 1, "re-asking q17 updates the one item (no q17-2)")
ok(y2 and y2["id"] == y1["id"] and abs(y2["t"] - y1["t"]) < 0.01 and y2["options"] == ["Yes", "Maybe", "No"] and y2["rec"] == 1, "same id and t, new title, options and rec")
ok(y2 and y2.get("upd", 0) >= y2["t"] and y2.get("diff"), f"upd and diff set on the question ({y2 and y2.get('diff')!r})")
n_before = dec()["n"]
st, b = turn([{"do": "retire", "item": "q17", "reason": "superseded: owner changed direction"}], "the owner changed direction")
y3 = wait(lambda: (lambda x: x if x and x.get("retired") else None)(find(dec(), "question", lambda i: i["id"] == "q:q17")))
ok(y3 and y3["retired"]["reason"] == "superseded: owner changed direction" and y3["retired"]["t"] > 0, f"retire by question id: item.retired {{t, reason}} ({y3 and y3.get('retired')})")
ok(dec()["n"] == n_before - 1, f"a retired item counts out of n ({n_before} -> {dec()['n']})")
st, r = act("dismiss", "q:q17")
ok(st >= 400, f"a retired item cannot be dismissed or acted on ({st})")
turn([{"do": "retire", "item": "inv-1", "reason": "done another way"}])
z = wait(lambda: find(dec(), "approval", lambda i: i["id"] == x2["id"] and i.get("retired")))
ok(z and z["retired"]["reason"] == "done another way" and not bykey("inv-1"), f"retire by card key retracts the live card item ({z and z.get('retired')})")
t_ret = time.time()
ok(wait(lambda: not find(dec(), "question", lambda i: i["id"] == "q:q17") and not bykey("inv-1", True), 100), f"retired items are gone about 60 s after ({time.time() - t_ret:.0f} s)")

print("== the owner edits before approving")
turn([{"do": "send", "to": I2, "key": "inv-2", "text": "original text for the session", "why": "edit me"}])
e1 = wait(lambda: bykey("inv-2"))
ok(e1 is not None and "edited" not in e1, "a keyed card to edit")
st, r = act("dismiss", "c:zzz")
st, r = post("/api/decisions", {"op": "edit", "id": e1["id"], "text": "the owner's own words"})
ok(st == 200 and r.get("ok"), f"edit accepted ({st} {str(r)[:80]})")
e2 = wait(lambda: (lambda x: x if x and x.get("edited") else None)(bykey("inv-2")))
ok(e2 and e2["card"]["text"] == "the owner's own words" and e2["edited"].get("t") and "own words" in e2["edited"].get("diff", ""), f"item.edited set and card.text holds the edit ({e2 and e2.get('edited')})")
ok(e2 and e2["id"] == e1["id"], "an edit keeps the item id")
turn([], "just chat after the card")
turn([], "more chat")
ok(wait(lambda: bykey("inv-2")) is not None and bykey("inv-2")["card"]["text"] == "the owner's own words", "newer turns neither drop an old card nor undo the edit")
st, r = post("/api/decisions", {"op": "edit", "id": e1["id"], "text": "  "})
ok(st >= 400, "an empty edit is refused")
st, r = post("/api/copilot/batch", {"cards": [bcard(e2["card"])]})
ok(st == 200, "approve sends item.card as is")
ok(wait(lambda: any(e.get("ev") == "approve" and e.get("edited") and "own words" in str(e.get("card", {}).get("text", "")) for e in log())), "the approve is logged edited: true")
ok(wait(lambda: "the owner's own words" in typed(1)) and "original text for the session" not in typed(1), "the session received the edited text, not the original")
turn([ask2 := {"do": "ask", "id": "q18", "title": "Pick a colour", "context": "", "options": ["red", "green", "blue"], "recommend": "green",
               "cards": [{"do": "send", "to": I3, "text": "QEDIT green please", "for": "green", "why": "q18"}]}])
f1 = wait(lambda: byq("q18"))
st, r = post("/api/decisions", {"op": "edit", "id": "q:q18", "options": ["rouge", "vert", "bleu"]})
f2 = wait(lambda: (lambda x: x if x and x["options"] == ["rouge", "vert", "bleu"] else None)(byq("q18")))
ok(f2 is not None and f2.get("edited") and f2["rec"] == 1, "question edit: options hold the new labels, rec follows")
st, r = post("/api/decisions", {"op": "edit", "id": "q:q18", "options": ["a", "b"]})
ok(st >= 400, "an edit with a different option count is refused")
st, r = post("/api/copilot/question", {"id": "q18", "op": "answer", "text": "vert", "server": True, "pick": "vert"})
ok(wait(lambda: "QEDIT green please" in typed(2)), "answering with the renamed option ran that option's card")

print("== speed: tray seeded with 40 items vs the empty tray")
seed.files(home, P, bulk=17)
d = wait(lambda: (lambda d: d if d["n"] >= 36 else None)(dec()))
n = dec()["n"]
ok(n >= 36, f"{n} items in the tray (17 tab cards, 17 bulk questions, the rest of the seed)")
on = perf()
print(f"P95_ON {on:.3f}")
lim = off * 1.15 + 2
ok(on <= lim, f"/api/sessions p95 with the tray seeded ({on:.2f} ms, {dec()['n']} items) within 15% + 2 ms of empty ({off:.2f} ms, limit {lim:.2f})")
print()
sys.exit(1 if fails else 0)
