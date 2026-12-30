#!/usr/bin/env python3
"""Two test batons on this machine, one the hub and one the linked machine (tests/machines/e2e.sh starts them).
   e2e.py link    tokenbaton join, the code, the link, see and type, prompts, scrollback, who may (session, copilot card, other device)
   e2e.py echo    how long a typed key takes to show, through the hub and on the machine's own baton
   e2e.py logins  a login that ends soon on the machine: the hub warns, with its name
   e2e.py off     the machine's baton is stopped: offline, a held reply, one taken back    e2e.py back   it is up again
   e2e.py leave   only see, then tokenbaton leave
Environment: HUB, HUB_HOME, FAR, FAR_HOME, FAR_TMUX, FAR_PANE, CTL and OUT (the stand-in Claude's), PEER, TOKENBATON_OWNER_SOCK"""
import base64, hashlib, hmac, http.client, json, os, re, socket, subprocess, sys, time
from urllib.parse import quote, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT, E = os.path.join(HERE, "..", ".."), os.environ
STATE, fails = os.path.join(E["HUB_HOME"], "e2e.json"), 0
UA = "Mozilla/5.0 (X11; Linux x86_64) Chrome/131.0"


def check(name, ok, info=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {str(info)[:500]}"), flush=True)
    fails += not ok
    return ok


def req(path, body=None, base="HUB", **head):
    u = urlparse(E[base])
    c = http.client.HTTPConnection(u.hostname, u.port, timeout=40)
    tok = open(os.path.join(E[base + "_HOME"], "board-web.token")).read().strip()
    h = {"Content-Type": "application/json", "X-Board": "1", "Cookie": f"bt={tok}", "Origin": E[base], "User-Agent": UA}
    h.update({k.replace("_", "-"): v for k, v in head.items()})
    c.request("POST" if body is not None else "GET", path, json.dumps(body) if body is not None else None, h)
    r = c.getresponse()
    d = r.read().decode(errors="replace")
    try:
        return r.status, json.loads(d)
    except ValueError:
        return r.status, d


def until(fn, s=15):
    end = time.time() + s
    while True:
        v = fn()
        if v or time.time() > end:
            return v
        time.sleep(0.25)


def ses():
    return next((s for s in req("/api/sessions")[1].get("sessions", []) if s.get("mach") and s["id"].endswith("." + E["FAR_PANE"][1:])), None)


def ctl(**d):
    with open(E["CTL"] + ".tmp", "w") as f:
        json.dump(d, f)
    os.replace(E["CTL"] + ".tmp", E["CTL"])


def out():
    try:
        return open(E["OUT"]).read().split("\n")[:-1]
    except OSError:
        return []


def OWN():                                  # the paired browser
    tok = open(os.path.join(E["HUB_HOME"], "board-web.token")).read().strip()
    return {"Cookie": f"bt={tok}; bo={E['BO']}", "X_Baton_CSRF": hmac.new(E["BO"].encode(), b"baton-owner-csrf", hashlib.sha256).hexdigest()[:32]}


def cli(*a, **kw):
    return [sys.executable, os.path.join(ROOT, "bin", "machines.py"), *a], {"env": {**E, "TOKENBATON_HOME": E["FAR_HOME"], "TOKENBATON_TEST_LINK_PEER": E["PEER"]}, "text": True, **kw}


def link():
    s, d = req("/link/hello")
    check("the hub says nothing to a stranger on its own machine", s == 403, d)
    s, d = req("/link/hello", X_Test_Peer=E["PEER"], Cookie="")
    check("another device of the owner's hears a name and a version, no more", s == 200 and set(d) == {"baton", "name"}, d)
    cmd, kw = cli("join", "--hub", E["HUB"], "--name", "desk", "--json", stdout=subprocess.PIPE)
    p = subprocess.Popen(cmd, **kw)
    first = json.loads(p.stdout.readline())
    code = first.get("code", "")
    check("tokenbaton join shows a code", re.fullmatch(r"[A-Z2-9]{4}-[A-Z2-9]{4}", code), first)
    s, d = req("/api/machines")
    check("the hub shows who asks, without the code", d["waiting"] and d["waiting"][0]["name"] == "desk" and d["waiting"][0]["ip"] == E["PEER"] and code not in json.dumps(d), d)
    check("the page is told that one asks", until(lambda: (req("/api/sessions")[1].get("machines") or {}).get("ask") == 1))
    s, d = req("/api/owner/approve", {"code": code})
    check("an unpaired browser can't approve it", s in (400, 403), (s, d))
    s, d = req("/api/owner/approve", {"code": "AAAA-AAAA"}, **OWN())
    check("a wrong code approves nothing", s == 400, (s, d))
    s, d = req("/api/owner/approve", {"code": code}, **OWN())
    check("the owner's paired browser approves it with the code", s == 200 and d.get("machine") == "desk", (s, d))
    check("join says it is linked", json.loads(p.stdout.readline()).get("linked") is True and p.wait(20) == 0)
    cmd, kw = cli("join", "--json", capture_output=True)
    r = subprocess.run(cmd, **kw)
    check("join again is harmless", json.loads(r.stdout).get("linked") is True and r.returncode == 0, r.stdout)
    key = json.load(open(os.path.join(E["FAR_HOME"], "board-link.json")))["key"]
    x = until(ses, 25)
    if not check("the machine's session is on the hub, with its name", x and x["mach"] == "desk" and x["state"] == "ask", x):
        return
    i = x["id"]
    check("the machine's baton says it is linked", (req("/api/machines", base="FAR")[1].get("up") or {}).get("on"), req("/api/machines", base="FAR"))
    check("...and refuses to be a hub", req("/link/ask", {"name": "x"}, base="FAR", X_Test_Peer="100.64.0.8")[0] == 409)
    check("its prompt's choices are there", [o[0] for o in x["options"]] == ["1", "2"], x["options"])
    s, d = req("/api/history?id=" + quote(i))
    check("its conversation is asked for there", s == 200 and "items" in d, (s, d))
    s, d = req("/api/scrollback?id=" + quote(i) + "&have=0")
    check("its scrollback too", s == 200 and "hs" in d, (s, d))
    s, d = req("/api/screen?id=" + quote(i))
    check("its screen too", s == 200 and "Do you want to proceed?" in d["text"], (s, d))
    want = "/api/sessions?d=1&e=&v=0&w=" + quote(f"p:{i}:0")
    check("its text comes once a page asks for it", until(lambda: "proceed" in json.dumps((req(want)[1].get("h") or {}).get("sessions", {}).get(i, {}))), req(want)[1].get("h"))

    # who may
    s, d = req("/api/key", {"id": i, "key": "1"}, X_Baton_Pane="%1")
    check("a session of the hub can't press its keys", s == 403 and not out(), (s, d))
    s, d = req("/api/key", {"id": i, "key": "1", "cid": "w1:0"})
    check("a copilot's card can't", s == 400 and "copilot" in d["error"] and not out(), (s, d))
    s, d = req("/api/key", {"id": i, "key": "1"}, X_Test_Peer=E["PEER"])
    check("the linked machine itself gets nothing on the hub", s == 403 and req("/api/sessions", X_Test_Peer=E["PEER"])[0] == 403, (s, d))
    s, d = req("/api/sessions", X_Test_Peer=E["PEER"], X_Baton_Machine=key, Cookie=f"bo={key}")
    check("...with its machine key neither", s == 403, s)
    s, d = req("/link", X_Test_Peer="100.64.0.8", X_Baton_Machine=key, Sec_WebSocket_Key="x")
    check("its key is worth nothing from another device", s == 403, (s, d))
    for p_, b in (("/api/close", {}), ("/api/exit", {}), ("/api/meta", {"label": "x"}), ("/api/archive", {}), ("/api/restart", {})):
        s, d = req(p_, {"id": i, **b})
        check(f"{p_} isn't done there from here", s == 400 and "baton there" in d["error"], (s, d))
    s, d = req("/api/copilot/batch", {"cards": [{"do": "send", "to": i, "text": "from a card"}]})
    check("an approve-all never reaches it", "from a card" not in "\n".join(out()) and '"ok": true' not in str(d), d)

    # see and type
    s, d = req("/api/key", {"id": i, "key": "1"})
    check("the owner's key reaches the prompt there", s == 200 and until(lambda: out() == ["PROMPTKEY '1'"]), (s, d, out()))
    s, d = req("/api/send", {"id": i, "text": "while it asks", "queue": 1})
    check("a reply while it shows a prompt is held there, by its own baton", s == 200 and d.get("queued"), (s, d))
    check("...and shows on the hub", until(lambda: [q["text"] for q in ses()["sendq"]] == ["while it asks"]), ses())
    s, d = req("/api/sendq/cancel", {"id": i, "q": d["queued"]["q"]})
    check("...and is taken back from the hub", s == 200 and d.get("text") == "while it asks", (s, d))
    ctl(state="idle")
    check("the hub sees it become idle", until(lambda: ses()["state"] == "idle", 25), ses())
    s, d = req("/api/send", {"id": i, "text": "hello from the hub", "queue": 1})
    check("a reply is typed and sent there", s == 200 and until(lambda: "SUBMIT hello from the hub" in out()), (s, d, out()))
    until(lambda: ses()["state"] == "idle")
    s, d = req("/api/input", {"id": i, "keys": [{"text": "typed"}, {"key": "Enter"}]})
    check("typed keys arrive", s == 200 and until(lambda: "SUBMIT typed" in out()), (s, d, out()))
    check("the hub's own list of sessions doesn't have it (nothing automatic acts on it)", all(not x["id"].startswith("m") for x in req("/api/sessions", base="FAR")[1]["sessions"])
          and i not in open(os.path.join(E["HUB_HOME"], "baton-meta.json")).read() if os.path.exists(os.path.join(E["HUB_HOME"], "baton-meta.json")) else True)
    json.dump({"id": i}, open(STATE, "w"))


def echo_ms(base, i, n=30):
    """keys typed one by one over the page's terminal socket: ms until the screen that comes back shows each"""
    u = urlparse(E[base])
    tok = open(os.path.join(E[base + "_HOME"], "board-web.token")).read().strip()
    c = socket.create_connection((u.hostname, u.port), timeout=15)
    c.sendall(("\r\n".join(["GET /api/tty HTTP/1.1", f"Host: {u.netloc}", "Upgrade: websocket", "Connection: Upgrade", f"Origin: {E[base]}",
              "Sec-WebSocket-Version: 13", "Sec-WebSocket-Key: " + base64.b64encode(os.urandom(16)).decode(), f"Cookie: bt={tok}", f"User-Agent: {UA}",
              "Sec-Fetch-Site: same-origin", "", ""])).encode())
    r = c.makefile("rb")
    if b" 101 " not in r.readline():
        raise RuntimeError("no socket")
    while r.readline().strip():
        pass

    def put(o):
        b, k = json.dumps(o).encode(), os.urandom(4)
        c.sendall(bytes([0x81]) + (bytes([0x80 | len(b)]) if len(b) < 126 else bytes([0xfe]) + len(b).to_bytes(2, "big")) + k + bytes(x ^ k[j % 4] for j, x in enumerate(b)))

    def get():
        n = r.read(2)[1]
        n = int.from_bytes(r.read(2), "big") if n == 126 else int.from_bytes(r.read(8), "big") if n == 127 else n
        return json.loads(r.read(n))

    def shown(text):
        while True:
            d = get()
            if d.get("t") == "err":
                raise RuntimeError(d)
            if d.get("t") == "scr" and text in json.dumps(d["s"].get(i, ""), ensure_ascii=False):
                return
    put({"t": "watch", "ids": f"{i}:100x30"})
    shown("Ready")
    time.sleep(1)
    out_, box = [], ""
    for k in range(n):
        box += "abcdefghij"[k % 10]
        t0 = time.time()
        put({"t": "keys", "id": i, "keys": [{"text": box[-1]}], "n": k + 1})
        shown("❯ " + box)
        out_.append(round((time.time() - t0) * 1000))
        time.sleep(0.12 + k % 5 * 0.09)             # at every phase of the loops in between
    put({"t": "keys", "id": i, "keys": [{"key": "C-u"}], "n": n + 1})
    time.sleep(0.5)
    c.close()
    return sorted(out_)


def echo():
    i = ses()["id"]
    until(lambda: ses()["state"] == "idle", 25)
    a, b = echo_ms("FAR", E["FAR_PANE"]), echo_ms("HUB", i)
    say = lambda x: f"median {x[len(x) // 2]} ms, slowest {x[-1]} ms"
    print(f"     a key to the screen: on the machine itself {say(a)}; through the hub {say(b)}", flush=True)
    check("typing through the hub feels direct", b[len(b) // 2] < 250 and b[-1] < 1500, b)


def profile(ends_in):
    d = os.path.join(E["FAR_LOGINS"], ".claude-2")
    os.makedirs(d, exist_ok=True)
    now = time.time()
    with open(os.path.join(d, ".claude.json"), "w") as f:
        json.dump({"oauthAccount": {"emailAddress": "test@example.com"}}, f)
    with open(os.path.join(d, ".credentials.json"), "w") as f:
        json.dump({"claudeAiOauth": {"accessToken": "SECRET-A", "refreshToken": "SECRET-R", "refreshTokenExpiresAt": int((now + ends_in) * 1000)}}, f)


def notices():
    return [w["text"] for w in req("/api/copilot/auto")[1].get("wakes", []) if w.get("notice") and "login" in w.get("text", "")]


def logins():
    t = until(notices, 20)
    check("a login that ends soon on the machine: the hub warns once, with the machine's name", len(t) == 1 and "account 2 on desk (test@example.com): login ends in 1d" in t[0]
          and "extends it on desk" in t[0], t)
    said = "".join(open(os.path.join(p, f), errors="replace").read() for p, _, fs in os.walk(E["HUB_HOME"]) for f in fs if f.endswith((".json", ".jsonl", ".log")))
    check("...and nothing of the login itself is on the hub", "SECRET-" not in said and "account 2 on desk" in said)


def off():
    i = json.load(open(STATE))["id"]
    x = until(lambda: (lambda s: s and s["state"] == "off" and s)(ses()), 45)
    if not check("its baton stops: the session stays, offline", x and x["id"] == i, ses()):
        return
    t0 = time.time()
    for _ in range(20):
        req("/api/sessions?d=1&e=&v=0&w=")
    check("the hub is as quick as ever", time.time() - t0 < 4, time.time() - t0)
    s, d = req("/api/key", {"id": i, "key": "1"})
    check("a key isn't held", s == 400 and "offline" in d["error"], (s, d))
    s, d = req("/api/send", {"id": i, "text": "for later", "queue": 1})
    check("a reply is held", s == 200 and "offline" in d["queued"]["why"], (s, d))
    s, d = req("/api/send", {"id": i, "text": "not this", "queue": 1})
    s, d = req("/api/sendq/cancel", {"id": i, "q": d["queued"]["q"]})
    check("one is taken back", d.get("text") == "not this", (s, d))
    check("the page shows the other", until(lambda: [q["text"] for q in ses()["sendq"]] == ["for later"]), ses())


def back():
    i = json.load(open(STATE))["id"]
    check("up again: it links by itself, the same session", until(lambda: (lambda s: s and s["state"] != "off" and s["id"] == i)(ses()), 75), ses())
    check("the held reply arrives", until(lambda: "SUBMIT for later" in out(), 30), out())
    time.sleep(3)
    check("...once, and the cancelled one never", out().count("SUBMIT for later") == 1 and "SUBMIT not this" not in out(), out())
    f = os.path.join(E["HUB_HOME"], "baton-login-warned.json")
    check("signed in again there: the hub's warning is over, with no new notice", until(lambda: json.load(open(f)) == {}, 20) and len(notices()) == 1, (open(f).read(), notices()))
    check("nothing stays held", until(lambda: ses()["sendq"] == []), ses())


def leave():
    i, m = json.load(open(STATE))["id"], req("/api/machines")[1]["machines"][0]
    s, d = req("/api/machines", {"op": "set", "id": m["id"], "mode": "see"}, X_Baton_Pane="%1")
    check("a session can't change a machine's settings", s == 403, (s, d))
    s, d = req("/api/machines", {"op": "set", "id": m["id"], "name": "Game PC", "color": 2, "mode": "see"})
    f = os.path.join(E["FAR_HOME"], "board-link.json")
    check("only see: kept by the machine itself", s == 200 and until(lambda: json.load(open(f))["mode"] == "see"), (s, d))
    until(lambda: req("/api/machines")[1]["machines"][0]["mode"] == "see")
    n = len(out())
    s, d = req("/api/send", {"id": i, "text": "no", "queue": 1})
    check("...typing is refused", s == 400 and "only see" in d["error"] and len(out()) == n, (s, d))
    check("...and it is still seen, under its new name", until(lambda: ses()["mach"] == "Game PC" and ses()["state"] == "idle"), ses())
    s, d = req("/api/machines", {"op": "unlink", "id": m["id"]})
    check("unlinking takes a paired browser", s == 400 and "paired" in d["error"], (s, d))
    cmd, kw = cli("leave", capture_output=True)
    r = subprocess.run(cmd, **kw)
    check("tokenbaton leave", "Unlinked" in r.stdout and not os.path.exists(f), r.stdout + r.stderr)
    check("its session leaves the hub", until(lambda: ses() is None and not req("/api/sessions")[1].get("machines"), 25), req("/api/machines"))


{"link": link, "echo": echo, "logins": logins, "renew": lambda: profile(30 * 86400), "soon": lambda: profile(40 * 3600), "off": off, "back": back, "leave": leave}[sys.argv[1]]()
sys.exit(1 if fails else 0)
