#!/usr/bin/env python3
"""the checks of tests/copmsg/e2e.sh: argv = base URL, the test home, the scratch folder"""
import base64, glob, json, os, sys, time, urllib.request
BASE, H, O = sys.argv[1:4]
TOK = open(os.path.join(H, "board-web.token")).read().strip()
fails = 0


def check(name, ok, detail=""):
    global fails
    fails += not ok
    print(("   PASS  " if ok else "   FAIL  ") + name + ("" if ok else f"  {detail}"))


def call(path, body=None):
    r = urllib.request.Request(BASE + path, None if body is None else json.dumps(body).encode(),
                               {"Cookie": "bt=" + TOK, "X-Board": "1", "Content-Type": "application/json"})
    return urllib.request.urlopen(r, timeout=20).read().decode()


def msg(to, text, then=None):
    """a message block; `then`: blocks its receiver answers with (the stand-in acts on the marker in the text)"""
    return {"do": "copilot", "op": "message", "to": to, "text": text + (" " + mark(then) if then else "")}


mark = lambda blocks: "[sflow:" + base64.b64encode(json.dumps(blocks).encode()).decode() + "]"
say = lambda cop, *blocks: turn(cop, "go " + mark(list(blocks)))
msgs = lambda: json.loads(call("/api/copilot/auto"))["msgs"]
prompts = lambda: [open(f, errors="replace").read() for f in glob.glob(O + "/prompts/*")]


def turn(cop, text):
    evs = [json.loads(l) for l in call("/api/copilot", {"msg": text, "cop": cop}).splitlines() if l.strip()]
    return next((e for e in evs if e.get("t") == "done"), {"error": evs[-3:]})


def fate(tag, n=1, s=12):
    """the n records whose text starts with this tag, once none is queued"""
    end = time.time() + s
    while True:
        r = [m for m in msgs() if m["text"].startswith(tag)]
        if (len(r) >= n and all(m["status"] != "queued" for m in r)) or time.time() > end:
            return r
        time.sleep(0.4)


call("/api/copilot/auto/settings", {"scale": 0.02, "quiet_from": "00:00", "quiet_to": "23:59", "wake": True, "paused": False})
rule = "~" + O[len(os.path.expanduser("~")):]
A, B = (json.loads(call("/api/copilot/project", {"op": "open", "rule": f"{rule}/{n}", "name": n}))["copilot"]["key"] for n in ("Alpha", "Beta"))
ok = lambda r, f, t: len(r) == 1 and r[0]["status"] == "delivered" and (r[0]["from_key"], r[0]["to_key"]) == (f, t)

d = say(A, msg(B, "ab-key ping", [msg("alpha", "ba-name pong")]))
check("Alpha → Beta by key: queued, its record id on the turn", len(d.get("msgs") or []) == 1, d)
r = fate("ab-key"); check("... delivered (in quiet hours too)", ok(r, A, B), r)
p = [x for x in prompts() if "MESSAGE from the Alpha copilot" in x and "ab-key ping" in x]
check("... it woke Beta once, naming Alpha's key", len(p) == 1 and f"key {A}" in p[0], len(p))
r = fate("ba-name"); check("Beta answers Alpha by project name: delivered", ok(r, B, A), r)
check("... it woke Alpha one hop further", any("MESSAGE from the Beta copilot (hop 2" in x and "ba-name pong" in x for x in prompts()))

for frm, to, tag in (("", "Alpha", "main-a"), (A, "main", "a-main"), ("", B, "main-b"), (B, "main", "b-main")):
    say(frm, msg(to, tag + " hi"))
    r = fate(tag); check(f"{tag}: delivered as before", ok(r, frm, {"Alpha": A, "main": ""}.get(to, to)), r)

n0 = len(prompts())
d = say(A, msg("Nowhere", "ax-none hi"))
r = fate("ax-none")
check("an unknown target: FAILED at once, with why", len(r) == 1 and r[0]["status"] == "failed" and "no open project copilot" in r[0]["why"] and d.get("msgs") == [r[0]["id"]], r)
turn(A, "anything new?")
seen = [x for x in prompts() if r and f"- FAILED: your" in x and r[0]["id"] in x]
check("... and the sender's next prompt says FAILED", len(seen) == 1, len(seen))

# a chain that would never end: each side answers the other; the hop limit cuts it, and says so
chain = [msg(B, "loop4")]
for i, to in ((3, A), (2, B), (1, A)):
    chain = [msg(to, f"loop{i}", chain)]
say(B, *chain)
r = fate("loop", 4)
check("a ping-pong stops at the hop limit: 3 delivered, the 4th FAILED",
      [(m["text"][:5], m["status"]) for m in r] == [("loop1", "delivered"), ("loop2", "delivered"), ("loop3", "delivered"), ("loop4", "failed")]
      and "in a row" in r[-1]["why"], [(m["text"][:9], m["status"], m["why"]) for m in r])
print("copmsg e2e: " + ("failed" if fails else "all passed"))
sys.exit(1 if fails else 0)
