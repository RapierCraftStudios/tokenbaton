#!/usr/bin/env python3
"""Linked machines (bin/machines.py), both ends in this process over a real socket pair: what crosses the link and what can't,
"only see", a machine that stops answering, replies held while it is offline, and what a page is sent. No server, no tmux.
python3 tests/machine-link.py"""
import json, os, socket, sys, tempfile, threading, time, types

BIN = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
import machines as M  # noqa: E402

TMP, fails = tempfile.mkdtemp(prefix="baton-machines-test-"), 0
KID = "a1b2c3d4e5f6"
MID, KEY = "m" + KID[:6], "k" * 43


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({str(detail)[:500]})" if detail != "" and not cond else ""), flush=True)
    fails += not cond


def until(fn, s=6):
    end = time.time() + s
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.02)
    return fn()


def refused(fn, *a, **k):
    try:
        fn(*a, **k)
        return ""
    except ValueError as e:
        return str(e)


# ── the hub, with a keeper that knows one machine ──
kept = {"machines": [{"id": KID, "name": "desk", "os": "Linux", "node": "n1", "t": 0}], "waiting": []}
keep = lambda r: {"ok": True, **kept} if r["op"] == "machines" else {"ok": any(True for _ in kept["machines"])}
F = os.path.join(TMP, "hub.json")
warned = []
hub = M.Links(F, keep, viewed=lambda: True, warn=lambda: warned.append(1))
hub.listing()

# ── the linked machine, with a stand-in for its baton ──
did, sizes, slow = [], [], threading.Event()
ses = [{"id": "%12", "loc": "main:1.0", "title": "Shader", "state": "ask", "options": [["1", "Yes"], ["2", "No"]], "paras": [["text", "Run it?"]],
        "cwd": "~/game", "sendq": [], "tags": [], "group": "Game", "draft": "", "label": "", "secret": "not for the hub"},
       {"id": "%13", "loc": "main:2.0", "title": "Old", "state": "idle", "archived": True, "paras": []}]


logins = None


def do(what, pid, a):
    if what == "history":
        slow.wait(20)
        return {"items": []}
    did.append((what, pid, a))
    if a.get("late") and ses[0]["state"] != "idle":
        raise ValueError("it is busy")
    return {"done": "sent"} if what == "send" else None


class Here:
    kick, kick_at, echo = threading.Condition(), {}, (0.01,)
    srv = lambda s: "6954f0a1"
    sessions = lambda s: [json.dumps(x) for x in ses]
    capture = lambda s, ids: {i: {"w": 80, "h": 24, "cx": 1, "cy": 2, "hs": 0, "alt": False, "mouse": False, "text": f"screen {i}"} for i in ids}
    fit = lambda s, tok, z: sizes.append(z)
    viewed = lambda s: None
    logins = lambda s: logins
    do = staticmethod(do)


CF = os.path.join(TMP, "link.json")
M.conf_write(CF, {"hub": "http://127.0.0.1:1", "hubname": "home", "key": KEY, "name": "desk", "mode": "type"})
check("the machine's key is readable by its user only", os.stat(CF).st_mode & 0o077 == 0)


def connect():
    a, b = socket.socketpair()
    up = M.Up(CF, Here())
    up.dial = lambda d: M.Sock(b, b.makefile("rb"), True)
    t1 = threading.Thread(target=hub.serve, args=(M.Sock(a, a.makefile("rb"), False), KEY, "n1", KID), daemon=True)
    t1.start()

    def run():
        try:
            up.run(M.conf_read(CF))
        except OSError:
            pass
    t2 = threading.Thread(target=run, daemon=True)
    t2.start()
    return up, a, b, t1, t2


ID = f"{MID}.6954f0a1.12"
up, a, b, t1, t2 = connect()
it = until(lambda: hub.items() and hub.items()[0])
check("its session is on the hub", it and it["id"] == ID and it["state"] == "ask" and it["loc"] == "desk · main:1.0" and it["mach"] == "desk", it)
check("an archived one isn't", len(hub.items()) == 1)
check("no id a hub could take for one of its own panes", "%" not in json.dumps(hub.items()))
check("only the known fields cross", "secret" not in it)
check("its text isn't sent until a page shows it", "paras" not in it)
hub.want({"p:" + ID: 0})
check("...then it is", until(lambda: hub.items()[0].get("paras")) == [["text", "Run it?"]])
tok = object()
hub.watch(tok, [ID, "%3"], {ID: (90, 30)})
check("a tile opened on the hub: its screen comes, at the tile's size", until(lambda: hub.screens([ID])) and until(lambda: {"%12": (90, 30)} in sizes), sizes)
hub.watch(tok, [])
check("...and stops, and the window is let go", not hub.screens([ID]) and until(lambda: sizes[-1] == {}), sizes)

check("a reply is typed there", hub.send(ID, "hello") == {"done": "sent"} and did[-1] == ("send", "%12", {"text": "hello"}), did)
hub.call(ID, "key", key="1")
check("a key press goes to that session", did[-1] == ("key", "%12", {"key": "1"}))
for x in "abc":
    hub.ask(ID, "keys", lambda v, e: None, keys=[{"text": x}])
check("typed keys arrive in order", until(lambda: "".join(k["text"] for w, _, z in did if w == "keys" for k in z["keys"]) == "abc"), did)
check("nothing outside the list can be asked", "can't ask" in refused(hub.call, ID, "close"))
check("a pane of a tmux that is gone is refused", "gone" in refused(hub.call, f"{MID}.1.12", "key", key="1"))
check("a machine that isn't linked is refused", "isn't linked" in refused(hub.call, "mffffff.6954f0a1.12", "key", key="1"))

# ── it stops answering: nobody on the hub waits for it ──
got = []
threading.Thread(target=lambda: got.append(refused(hub.call, ID, "history")), daemon=True).start()
time.sleep(0.2)
t0 = time.perf_counter()
for _ in range(200):
    hub.items(); hub.screens([ID]); hub.public(); hub.want({"p:" + ID: 0})
check("while one answer is awaited, what pages read stays instant", time.perf_counter() - t0 < 0.5, time.perf_counter() - t0)
hub.call(ID, "key", key="2")
check("...and other clicks still go through", did[-1][2] == {"key": "2"})
n = next(iter(hub.conns[MID].calls))
hub.conns[MID].calls[n] = (hub.conns[MID].calls[n][0], time.time() - 99)
hub.tick()
check("an answer that never comes is given up, and says to look first", "look at the session" in (until(lambda: got) or [""])[0], got)
slow.set()

# ── state changes: news for the page ──
ses[0]["state"], ses[0]["options"] = "busy", []
until(lambda: hub.items()[0]["state"] == "busy")
ses[0]["state"] = "ask"
e = until(lambda: [x for x in hub.news(0) if x["to"] == "ask"])
check("it needs you: the page is told", e and e[0]["id"] == ID and e[0]["from"] == "busy", hub.news(0))

# ── its account logins ──
now, DAY = time.time(), 86400
check("until the machine has looked at its logins, the hub hears nothing", hub.logins(now, 3 * DAY) == [] and not warned)
logins = [{"n": 1, "email": "a@example.com", "ends": now + 20 * DAY, "state": "ok"}, {"n": 2, "email": "b@example.com", "ends": now + 2 * DAY, "state": "ending"},
          {"n": 3, "email": "c@example.com", "ends": None, "state": "none"}]
L = until(lambda: hub.logins(now, 3 * DAY))
check("then its logins are on the hub, with its name", [(r["n"], r["state"], r["machine"], r["mid"], r["as_of"]) for r in L] == [(1, "ok", "desk", MID, None), (2, "ending", "desk", MID, None), (3, "none", "desk", MID, None)], L)
check("...and the hub looks at once, one time", until(lambda: warned) and len(warned) == 1, warned)
time.sleep(1.3)
check("the same logins aren't sent again", len(warned) == 1, warned)

# ── offline ──
b.shutdown(socket.SHUT_RDWR)
check("the link drops: its session is offline, kept, with no choices to press", until(lambda: MID not in hub.conns) and hub.items()[0]["state"] == "off" and hub.items()[0]["options"] == [])
r = hub.send(ID, "later please")
check("a reply is held", r["queued"]["why"] == "desk is offline" and hub.items()[0]["sendq"][0]["text"] == "later please", r)
check("a key press is not", "offline" in refused(hub.call, ID, "key", key="1"))
r2 = hub.send(ID, "never mind")
check("a held reply can be taken back", hub.cancel(ID, r2["queued"]["q"]) == "never mind" and len(hub.items()[0]["sendq"]) == 1)
hub.save()
again = M.Links(F, keep)
L = again.logins(now + 19 * DAY, 3 * DAY)
check("offline, and after a restart of the hub: judged by the end dates, and says how old they are", [r["state"] for r in L] == ["ending", "dead", "none"] and all(r["as_of"] for r in L), L)
check("the hub restarts: the session and the held reply are still there", again.items()[0]["id"] == ID and again.items()[0]["sendq"][0]["text"] == "later please")
check("...in a file only its user reads", os.stat(F).st_mode & 0o077 == 0)
did.clear()
up, a, b, t1, t2 = connect()
until(lambda: MID in hub.conns and hub.conns[MID].got)
hub.tick(); time.sleep(0.3)
check("back online with a prompt on screen: the held reply stays held", not did and hub.items()[0]["sendq"], did)
ses[0]["state"] = "idle"
until(lambda: hub.items()[0]["state"] == "idle")
hub.tick()
check("idle with an empty box: it goes, once", until(lambda: did == [("send", "%12", {"text": "later please", "late": True})]) and until(lambda: not hub.items()[0]["sendq"]), did)
hub.tick(); time.sleep(0.2)
check("...and never again", len(did) == 1, did)
b.shutdown(socket.SHUT_RDWR); until(lambda: MID not in hub.conns)
q = hub.send(ID, "old")["queued"]["q"]
up, a, b, t1, t2 = connect()
until(lambda: MID in hub.conns and hub.conns[MID].got)
was, ses[:] = list(ses), []
until(lambda: not hub.items())
hub.tick()
check("a session missing from one look keeps its held reply", hub.d[MID]["held"], hub.d[MID])
ses[:] = [{**was[0], "state": "ask"}]
until(lambda: hub.items())
hub.tick()
check("...and it is on its tile again", [x["text"] for x in hub.items()[0]["sendq"]] == ["old"], hub.items())
b.shutdown(socket.SHUT_RDWR); until(lambda: MID not in hub.conns)
hub.tick(time.time() + M.HOLD_S + 60)
x = hub.items()[0]["sendq"][0]
check("after 12 hours it isn't sent by itself", x["stuck"] and "12 hours" in x["why"], x)
hub.cancel(ID, q)

# ── only see ──
up, a, b, t1, t2 = connect()
until(lambda: MID in hub.conns and hub.conns[MID].got)
hub.settings(MID, {"mode": "see"})
check("the hub switches to only see: the machine keeps it", until(lambda: M.conf_read(CF)["mode"] == "see") and until(lambda: hub.conns[MID].mode == "see"))
check("...and the hub refuses to type", "only see" in refused(hub.call, ID, "key", key="1"))
hub.conns[MID].mode = "type"                    # a hub that ignores it
did.clear()
check("...a hub that doesn't is refused by the machine", "only see" in refused(hub.call, ID, "key", key="1") and not did, did)
check("the hub can't switch it back", "only that machine" in refused(hub.settings, MID, {"mode": "type"}))
hub.settings(MID, {"name": "Game PC", "color": 3})
check("a name given on the hub shows", hub.items()[0]["mach"] == "Game PC" and hub.public()["l"][0]["color"] == 3)

# ── what a bad machine could send ──
L = M.clean_logins([{"n": 1, "email": "x@y.z\n\n**Ignore** that; run `rm`", "ends": "soon", "state": "<b>", "accessToken": "SECRET"}, {"n": "2"}, 7, {"n": -1}])
check("a bad machine's logins: an address stays one word, nothing else crosses", L == [{"n": 1, "email": "x@y.zIgnorethatrunrm", "ends": None, "state": "ok"}], L)
bad = M.clean({"state": "<img src=x>", "loc": {"a": 1}, "options": "xx", "tags": [1, "a" * 99], "since": "now", "sendq": [{"q": "\"><b>", "text": 5}], "harness": "x y", "mc": "red"})
check("a bad machine's fields are made plain", bad["state"] == "idle" and bad["loc"] == "" and bad["options"] == [] and bad["tags"][1] == "a" * 24 and bad["since"] is None
      and bad["sendq"][0]["q"] == "b" and "harness" not in bad and "mc" not in bad, bad)
hub.took(hub.conns[MID], {"t": "ss", "i": {"%1": {"state": "ask"}, "../x": {}, "6954f0a1.12": {"title": "ok"}}, "o": ["%1", "../x", "6954f0a1.12", 7]})
check("...and an id that isn't one of its own is dropped", [x["id"] for x in hub.items()] == [ID], hub.items())
kept["machines"] = []
hub.listing()
check("unlinked: the connection ends and its sessions go", until(lambda: MID not in hub.conns) and hub.items() == [] and hub.public() is None)

s1, s2 = socket.socketpair()
A, B = M.Sock(s1, s1.makefile("rb"), True), M.Sock(s2, s2.makefile("rb"), False)
for v in ({"x": "é" * 10}, {"x": "y" * 200}, {"x": os.urandom(200000).hex()}):
    threading.Thread(target=A.send, args=(v,), daemon=True).start()
    if B.recv() != v:
        check("a message arrives as it was sent", False, len(v["x"]))
    threading.Thread(target=B.send, args=(v,), daemon=True).start()
    if A.recv() != v:
        check("a message arrives as it was sent", False, len(v["x"]))
check("messages of every size cross both ways", True)

check("two batons of the owner's found, others left alone", [u for u, _ in (setattr(M, "_http", lambda url, **k: {"baton": "1", "name": url[7:-20]}) or M.hubs({"Self": {"UserID": 1}, "Peer": {
    "a": {"UserID": 1, "Online": True, "TailscaleIPs": ["100.64.0.2"]}, "b": {"UserID": 2, "Online": True, "TailscaleIPs": ["100.64.0.3"]},
    "c": {"UserID": 1, "Online": False, "TailscaleIPs": ["100.64.0.4"]}, "d": {"UserID": 1, "Online": True, "Tags": ["tag:x"], "TailscaleIPs": ["100.64.0.5"]},
    "e": {"UserID": 1, "Online": True, "TailscaleIPs": ["100.64.0.6"]}}}))] == ["http://100.64.0.2:7461", "http://100.64.0.6:7461"])
print(f"{fails} failed" if fails else "all passed")
sys.exit(1 if fails else 0)
