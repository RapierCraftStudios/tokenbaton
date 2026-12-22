#!/usr/bin/env python3
"""bin/tokenbaton-delta, the server's half of the deltas: what a page is sent for the version it has.   python3 tests/delta/store.py
   With a file argument: writes a random run of states and messages for tests/delta/core.test.mjs to replay."""
import importlib.machinery, importlib.util, json, os, random, sys
L = importlib.machinery.SourceFileLoader("bdelta", os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "bin", "tokenbaton-delta"))
bd = importlib.util.module_from_spec(importlib.util.spec_from_loader("bdelta", L)); L.exec_module(bd)


def state(r, prev=None):
    """a random state, or a few random steps on from prev"""
    s = json.loads(json.dumps(prev)) if prev else {"sessions": [], "trackers": [], "asks": {"seen": 0, "n": 0, "lines": []}, "coptasks": [],
        "decisions": {"items": [], "later": [], "n": 0}, "events": [], "goals": [], "arts": 0.5, "ver": "a", "copauto": {"v": 1}}
    s.setdefault("_n", 0)
    for _ in range(r.randint(1, 4) if prev else 40):
        k = r.choice(["sessions", "trackers", "asks", "coptasks", "decisions", "goals", "arts", "events", "seen"])
        s["_n"] += 1; n = s["_n"]
        if k in ("goals", "arts"): s[k] = [n, {"é": "}, \"w\": "}] if k == "goals" else n + .5; continue
        if k == "seen": s["asks"]["seen"] = n; continue
        if k == "events": s["events"] = (s["events"] + [{"t": n, "id": "%1"}])[-5:]; continue
        L = s[k]["lines" if k == "asks" else "items"] if k in ("asks", "decisions") else s[k]
        do = r.random()
        if do < .3 or not L: L.insert(r.randint(0, len(L)), {"id": f"%{n}" if k == "sessions" else f"{k[0]}{n}", "state": "idle", "status": "ok", "title": f"t{n}", "paras": [["text", f"p{n}"]], "hist": [n], "words": "ü" * 3})
        elif do < .45: L.pop(r.randrange(len(L)))
        elif do < .55: r.shuffle(L)
        elif do < .75: r.choice(L)["state"] = f"s{n}"
        elif do < .8: x = r.choice(L); x.pop("stale", 0) if "stale" in x else x.update(stale=True)
        else: r.choice(L).update(paras=[["text", f"p{n}"]], hist=[n], note=f"n{n}")
    return s


pub = lambda s: {k: v for k, v in s.items() if k != "_n"}
strs = lambda s: {k: bd.dumps(v) for k, v in pub(s).items()}
if len(sys.argv) > 1:
    runs = []
    for seed in range(60):
        r = random.Random(seed); st = bd.Store(); s = None; steps = []; seen = [0]
        for _ in range(25):
            s = state(r, s); st.update(strs(s), 1000 + st.v); seen.append(st.v)
            # what a page may ask now: any version it could be at, any groups (with the version they are complete at)
            groups = ["trackers", "asks", "coptasks"] + ["p:" + x["id"] for x in s["sessions"]]
            asks = []
            for _ in range(5):
                v = r.choice(seen); w = {g: r.choice([0, v, r.choice([x for x in seen if x <= v])]) for g in r.sample(groups, r.randint(0, min(4, len(groups))))}
                asks.append({"v": v, "w": w, "m": json.loads(st.message(st.epoch, v, w)[0])})
            steps.append({"state": pub(s), "v": st.v, "asks": asks, "full": json.loads(st.message("", 0, {g: 0 for g in groups})[0])})
        runs.append(steps)
    json.dump({"runs": runs}, open(sys.argv[1], "w")); sys.exit(0)

fails = 0
def check(name, ok, got=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  · {str(got)[:300]}")); fails += not ok
S = {"sessions": [{"id": "%1", "state": "busy", "paras": [["text", "a"]]}, {"id": "%2", "state": "idle", "paras": [["text", "b"]]}],
     "trackers": [{"id": "t1", "title": "T", "status": "ok", "hist": ["x" * 100]}], "asks": {"seen": 1, "lines": [{"id": "a1", "state": "doing", "words": "w"}]},
     "coptasks": [], "decisions": {"items": [], "n": 0}, "events": [{"t": 1}], "arts": 1}
st = bd.Store(); st.update(strs(S), 100); v1 = st.v
msg = lambda e, v, w=None: json.loads(st.message(e, v, w)[0])
m = msg("", 0)
check("a page with nothing gets a full snapshot, without the heavy parts", m["full"] == 1 and "paras" not in m["sessions"][0] and "hist" not in m["trackers"][0] and "h" not in m and m["asks"]["seen"] == 1, m)
m = msg("", 0, {"trackers": 0, "p:%2": 0})
check("…and with the heavy groups it asks for, only those", list(m["h"]) == ["sessions", "trackers"] and list(m["h"]["sessions"]) == ["%2"] and m["h"]["trackers"]["t1"]["hist"], m)
check("the same state again is no new version", not st.update(strs(S), 101) and st.v == v1)
check("nothing changed: nothing to say", st.message(st.epoch, v1)[1] is False)
S["sessions"][0]["paras"] = [["text", "a2"]]; st.update(strs(S), 102)
check("screen text of a session no page shows: nothing to say", st.message(st.epoch, v1)[1] is False and st.v == v1 + 1)
m = msg(st.epoch, v1, {"p:%1": v1, "p:%2": v1})
check("…and to a page showing it, that session's text alone", m["col"] == {"sessions": {"h": {"%1": {"paras": [["text", "a2"]]}}}} and m["from"] == v1, m)
S["trackers"][0]["status"] = "done"; S["asks"]["seen"] = 9; S["sessions"].pop(0); S["events"].append({"t": 2}); st.update(strs(S), 103)
m = msg(st.epoch, v1)
check("one item, the rest of a section, a removal, a new event", m["col"]["trackers"] == {"i": [{"id": "t1", "title": "T", "status": "done"}]} and m["col"]["asks"] == {"r": {"seen": 9}}
      and m["col"]["sessions"] == {"o": ["%2"]} and m["ev"] == [{"t": 2}] and "set" not in m, m)
check("another epoch (baton restarted) or a version from the future: full", msg("beef", v1).get("full") and msg(st.epoch, st.v + 5).get("full"))
S["trackers"].append({"id": "t1", "title": "twice"}); st.update(strs(S), 104)
check("a list with repeated ids goes whole", len(msg(st.epoch, st.v - 1)["set"]["trackers"]) == 2)
S["trackers"].pop(); st.update(strs(S), 105)
check("…and by item again after", msg(st.epoch, st.v - 1)["col"]["trackers"]["o"] == ["t1"])
check("parse_want takes only known groups", bd.parse_want("trackers:12,p:%3:0,decisions:x,evil:1,p:3:1,,asks:5") == {"trackers": 12, "p:%3": 0, "asks": 5}, bd.parse_want("trackers:12,p:%3:0,decisions:x,evil:1,p:3:1,,asks:5"))
sub = bd.Sub(st); check("a socket that never subscribed gets nothing", sub.next() is None)
sub.set({"e": st.epoch, "v": st.v}); a = json.loads(sub.next())
check("a subscription is answered at once, even with nothing new", a["same"] == 1 and sub.next() is None, a)
S["arts"] = 2; st.update(strs(S), 106); a = json.loads(sub.next())
check("a change is pushed once", a["t"] == "d" and a["set"] == {"arts": 2} and sub.next() is None, a)
S["goals"] = ["x" * 60000]; st.update(strs(S), 107); a = json.loads(sub.next()); S["arts"] = 3; st.update(strs(S), 108)
check("a big change is announced, then quiet until the page subscribes again", a.get("big") == 1 and sub.next() is None, a)
sub.set({"e": "beef", "v": 3}); check("a page of another epoch is told to fetch", json.loads(sub.next()).get("big") == 1)
sub.set({"off": 1}); check("off", sub.next() is None)
print("delta store: " + ("all passed" if not fails else f"{fails} failed")); sys.exit(bool(fails))
