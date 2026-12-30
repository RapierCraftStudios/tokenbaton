#!/usr/bin/env python3
"""Machines: one baton (the hub) shows the sessions of the owner's other machines, and the owner answers them there.

  tokenbaton join [--name N] [--hub URL] [--only-see | --see-and-type] [--json]   link this machine to the owner's hub
  tokenbaton leave                                                                unlink it

join finds the hub among your own Tailscale devices, shows a code, and waits until you type that code on the hub (More,
Devices and machines; or there: sudo tokenbaton-owner approve CODE). An agent can run join; only the owner can approve.
Running it again is harmless. With --json each step is a line of JSON: {"code": ...}, then {"linked": true}, or {"error": ...}.

Every machine keeps a whole baton of its own. The linked one dials out to the hub (a WebSocket to /link), so it opens no port:
  up      its sessions' names and states; the text and screens the hub's pages have open; when its account logins end
  down    what the owner types and clicks for one session (DO below: nothing else can be asked)
  never   a login's token, approvals, or anything about other machines
Its key says "I am this machine", never "I am the owner", and works only from the Tailscale device it was approved for.
"Only see" is kept by the linked machine itself: the hub can switch it on, and only that machine switches it off.

The hub never waits for a machine: each link has its own threads and fills a copy in memory, which the page is served from.
A session elsewhere has an id like m1a2b3c.6954f0a1.12 (machine, when its tmux started, pane): never %12, which would be read
as a pane here. It is added to what the page is sent, not to baton's own list of sessions, so nothing automatic acts on it."""
import base64, collections, json, os, re, secrets, socket, subprocess, sys, threading, time, urllib.error, urllib.request, zlib

BEAT, GONE = 10, 30             # s: each side speaks at least this often; silent this long is offline
HOLD_S = 12 * 3600              # a reply to a machine that is offline is held this long
CALL_S = 25                     # an answer from a machine is waited for this long
MAX_MSG = 8 << 20
FAR = re.compile(r"(m[0-9a-f]{6})\.([0-9a-f]{1,12}\.\d{1,7})")
LID = re.compile(r"([0-9a-f]{1,12})\.(\d{1,7})")
SEE = {"history", "scrollback", "screen", "commands"}
TYPE = {"send", "draft", "key", "keys", "wheel", "cancel", "now"}
STATES = {"ask", "idle", "busy", "job"}


class LinkLost(ValueError):
    """the machine went away while it was being asked: whether it did it isn't known"""


def far(i):
    m = FAR.fullmatch(str(i or ""))
    return m.groups() if m else None


# ── the wire: RFC 6455 frames, one message each; a long one is deflated (a binary frame) ──
def _xor(b, k):
    n = len(b)
    return (int.from_bytes(b, "big") ^ int.from_bytes((k * (n // 4 + 1))[:n], "big")).to_bytes(n, "big") if n else b


class Sock:
    def __init__(self, conn, rfile, mask):
        self.c, self.r, self.mask, self.lock = conn, rfile, mask, threading.Lock()
        conn.settimeout(GONE)

    def send(self, obj):
        b, op = json.dumps(obj, ensure_ascii=False).encode("utf-8", "replace"), 1
        if len(b) > 1024:
            b, op = zlib.compress(b, 1), 2
        n, m = len(b), 0x80 if self.mask else 0
        head = bytes([0x80 | op]) + (bytes([m | n]) if n < 126 else bytes([m | 126]) + n.to_bytes(2, "big") if n < 65536
                                     else bytes([m | 127]) + n.to_bytes(8, "big"))
        if self.mask:
            k = secrets.token_bytes(4)
            head, b = head + k, _xor(b, k)
        with self.lock:
            self.c.sendall(head + b)

    def _read(self, n):
        b = self.r.read(n)
        if len(b) != n:
            raise ConnectionResetError
        return b

    def recv(self):
        """the next message (a dict); raises OSError once the other side is gone, silent or talks nonsense"""
        b0, b1 = self._read(2)
        op, n = b0 & 15, b1 & 127
        if n > 125:
            n = int.from_bytes(self._read(2 if n == 126 else 8), "big")
        if n > MAX_MSG or not b0 & 0x80 or op not in (1, 2) or bool(b1 & 0x80) == self.mask:
            raise ConnectionResetError
        k = self._read(4) if b1 & 0x80 else None
        b = self._read(n)
        b = _xor(b, k) if k else b
        try:
            if op == 2:
                z = zlib.decompressobj()
                b = z.decompress(b, 2 * MAX_MSG)
                if z.unconsumed_tail:
                    raise ConnectionResetError
            d = json.loads(b)
        except (ValueError, zlib.error):
            raise ConnectionResetError from None
        if not isinstance(d, dict):
            raise ConnectionResetError
        return d

    def close(self):
        try:
            self.c.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


# ── the hub ─────────────────────────────────────────────────────────────────
def _s(v, n=300):
    return v[:n] if isinstance(v, str) else ""


def _i(v):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 1e12 else 0


def _rows(v, n):
    return [x for x in v[:n] if isinstance(x, dict)] if isinstance(v, list) else []


def _pairs(v, n, a, b):
    return [[_s(x[0], a), _s(x[1], b)] for x in v[:n] if isinstance(x, list) and len(x) == 2] if isinstance(v, list) else []


def clean(x):
    """a session as another machine describes it: only these fields, of these types. Its words are shown as text and its state
    is one of STATES, whatever the machine sends"""
    out = {k: _s(x.get(k)) for k in ("loc", "title", "acct", "ask_from", "cwd", "dir", "tmux", "label", "group", "job", "stuck", "model")}
    out.update({k: _s(x.get(k), 4000) for k in ("draft", "suggest")})
    out.update(state=x.get("state") if x.get("state") in STATES else "idle", since=_i(x.get("since")) or None,
               options=_pairs(x.get("options"), 12, 4, 400), tags=[_s(t, 24) for t in x["tags"][:8]] if isinstance(x.get("tags"), list) else [],
               fullscreen=bool(x.get("fullscreen")), queue=_i(x.get("queue")),
               sendq=[{"q": re.sub(r"\W", "", _s(q.get("q"), 40)), "text": _s(q.get("text"), 20000), "t": _i(q.get("t")), "why": _s(q.get("why")),
                       "stuck": bool(q.get("stuck"))} for q in _rows(x.get("sendq"), 20)],
               auto=False, labeling=False, restart="", archived=False, hung=None, unarchive_req=None)
    for k in ("tbprompt", "tbwhy"):
        if x.get(k):
            out[k] = _s(x[k], 1000)
    if re.fullmatch(r"[a-z]{1,12}", _s(x.get("harness"))):
        out["harness"] = x["harness"]
    return out


def clean_screen(v):
    return {**{k: max(0, min(100000, _i(v.get(k)))) for k in ("w", "h", "cx", "cy", "hs")}, "alt": bool(v.get("alt")), "mouse": bool(v.get("mouse")),
            "text": _s(v.get("text"), 400000)}


def clean_logins(v):
    """a machine's account logins: number, address, end date, state. The address goes into a notice a copilot reads too, so
    only what an address is made of stays"""
    return [{"n": _i(x.get("n")), "email": re.sub(r"[^\w.+@-]", "", _s(x.get("email"), 80)) or "?", "ends": _i(x.get("ends")) or None,
             "state": x.get("state") if x.get("state") in ("ok", "ending", "dead", "none") else "ok"} for x in _rows(v, 20) if 0 < _i(x.get("n")) < 1000]


class Conn:
    """one linked machine, connected. What it is sent goes through a queue and a thread: whoever asks never waits for it"""
    def __init__(self, sock, mid, key, node):
        self.sock, self.mid, self.key, self.node, self.mode = sock, mid, key, node, "type"
        self.out, self.cv, self.closed = collections.deque(), threading.Condition(), False
        self.calls, self.n, self.got, self.beat, self.checked, self.viewed = {}, 0, False, 0.0, time.time(), None

    def put(self, m):
        with self.cv:
            if self.closed:
                return False
            self.out.append(m)
            if len(self.out) > 2000:            # it takes nothing any more
                self.closed = True
            self.cv.notify()
        if self.closed:
            self.sock.close()
        return True

    def writer(self):
        try:
            while True:
                with self.cv:
                    while not self.out and not self.closed:
                        self.cv.wait(5)
                    if self.closed:
                        return
                    m = self.out.popleft()
                self.sock.send(m)
        except OSError:
            self.sock.close()

    def ask(self, do, lid, a, cb):
        with self.cv:
            self.n += 1
            n = self.n
            self.calls[n] = (cb, time.time())
        if not self.put({"t": "do", "n": n, "do": do, "id": lid, "a": a}):
            self.answer(n, None, LinkLost("the link dropped"))

    def answer(self, n, v, err):
        with self.cv:
            cb = self.calls.pop(n, None)
        if cb:
            cb[0](v, err)

    def end(self):
        with self.cv:
            self.closed = True
            left, self.calls = list(self.calls.values()), {}
            self.cv.notify_all()
        self.sock.close()
        for cb, _ in left:
            cb(None, LinkLost("the link dropped while it was being asked: look at the session before you send it again"))


class Links:
    """the machines linked to this baton. keep: a call to the keeper (bin/tokenbaton-owner); changed(): what the page is sent has
    changed; warn(): a machine's logins have; shown(): a screen came in; viewed(): is a page open?; mask: secrets out of what goes to disk"""
    def __init__(self, file, keep, changed=lambda: None, shown=lambda: None, viewed=lambda: False, mask=lambda x: x, warn=lambda: None):
        self.f, self.keep, self.changed, self.shown, self.viewed, self.mask, self.warn = file, keep, changed, shown, viewed, mask, warn
        self.lock, self.conns, self.rev = threading.RLock(), {}, 0
        self.scr, self.paras, self.watchers, self.wants, self.asking, self.events = {}, {}, {}, {}, [], []
        self.dirty, self.saved, self.listed, self.told = False, 0.0, 0.0, {}
        try:
            with open(file) as f:
                d = json.load(f)
            self.d = {k: v for k, v in d.items() if re.fullmatch(r"m[0-9a-f]{6}", k) and isinstance(v, dict)}
        except (OSError, ValueError, AttributeError):
            self.d = {}
        for m in self.d.values():
            for L in m["held"].values():
                for x in L:
                    if x.pop("going", None):
                        x.update(stuck=True, why="baton restarted while it was being sent: look at the session first")
                    elif mask(x["text"]) != x["text"] or x.pop("masked", None):
                        x.update(stuck=True, why="baton restarted, and never stores a key or code: cancel it and send it again")

    def on(self):
        return bool(self.d or self.asking)

    def start(self):
        threading.Thread(target=self.loop, name="machines", daemon=True).start()

    def save(self):
        with self.lock:
            self.dirty, self.saved = False, time.time()
            d = json.loads(json.dumps(self.d))
        for m in d.values():
            for L in m["held"].values():
                for x in L:
                    if self.mask(x["text"]) != x["text"]:
                        x["masked"] = True
        tmp = self.f + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(self.mask(d), f, ensure_ascii=False)
        os.replace(tmp, self.f)

    # ── who is linked: the keeper's word ──
    def listing(self):
        r = self.keep({"op": "machines"})
        self.listed = time.time()
        if not r.get("ok"):
            return
        with self.lock:
            now, had = {("m" + m["id"][:6]): m for m in r["machines"]}, (self.asking, set(self.d))
            for mid, m in now.items():
                e = self.d.setdefault(mid, {"name": "", "color": 0, "seen": 0, "items": {}, "order": [], "held": {}, "mode": "type"})
                e.update(kid=m["id"], os=m["os"])
                e["name"] = e["name"] or m["name"] or "machine"
            gone = [mid for mid in self.d if mid not in now]
            for mid in gone:
                del self.d[mid]
            self.asking = r["waiting"]
            new = had != (self.asking, set(self.d))
        for mid in gone:
            c = self.conns.get(mid)
            if c:
                c.end()
        if new:
            self.save()
            self.changed()

    def public(self):
        """for every page: the machines' names and states, and how many ask to be linked. None: there are none"""
        with self.lock:
            if not self.on():
                return None
            return {"ask": len(self.asking), "l": [{"id": k, "name": m["name"], "color": m["color"], "on": k in self.conns, "n": len(m["order"])} for k, m in self.d.items()]}

    def detail(self):
        with self.lock:
            return {"machines": [{"id": k, "name": m["name"], "color": m["color"], "os": m["os"], "on": k in self.conns, "seen": int(m["seen"]),
                                  "mode": self.conns[k].mode if k in self.conns else m["mode"], "n": len(m["order"]),
                                  "ask": sum(x["state"] == "ask" for x in m["items"].values())} for k, m in self.d.items()],
                    "waiting": [{k: w[k] for k in ("id", "name", "os", "ip", "t")} for w in self.asking]}

    def settings(self, mid, req):
        with self.lock:
            m = self.d.get(mid)
            if not m:
                raise ValueError("no such machine")
            if "name" in req:
                m["name"] = _s(req["name"], 24).strip() or m["name"]
            if "color" in req:
                m["color"] = _i(req["color"]) % 8
            c = self.conns.get(mid)
        if req.get("mode") == "see":
            if not c:
                raise ValueError(f"{m['name']} is offline: it is that machine that keeps to it, so it has to hear it")
            c.put({"t": "see"})
        elif "mode" in req:
            raise ValueError("only that machine can switch it back: tokenbaton join --see-and-type")
        self.save()
        self.changed()

    # ── what the page is sent ──
    def items(self):
        with self.lock:
            on, off = [], []
            for mid, m in self.d.items():
                up = mid in self.conns
                for lid in m["order"]:
                    x, i = m["items"][lid], f"{mid}.{lid}"
                    y = {"id": i, **x, "loc": f"{m['name']} · {x['loc']}", "mach": m["name"], "mc": m["color"],
                         "sendq": [{k: h.get(k, "") for k in ("q", "text", "t", "why", "stuck")} for h in m["held"].get(lid, [])] + x["sendq"]}
                    if not up:
                        y.update(state="off", since=int(m["seen"]) or None, options=[], suggest="", job="", stuck="")
                    if i in self.paras:
                        y["paras"] = self.paras[i]
                    (on if up else off).append(y)
            return on + off

    def logins(self, now, soon):
        """every linked machine's account logins, judged here by their end dates, so one that ends while its machine is off is
        still warned about. "as_of": when that machine was last heard, if it is offline (it may have signed in since)"""
        with self.lock:
            out = []
            for mid, m in self.d.items():
                for r in m.get("logins", []):
                    st, ends = r["state"], r["ends"]
                    if ends and st in ("ok", "ending"):
                        st = "dead" if ends <= now else "ending" if ends - now < soon else "ok"
                    out.append({**r, "state": st, "mid": mid, "machine": m["name"], "as_of": None if mid in self.conns else m["seen"]})
            return out

    def news(self, since):
        with self.lock:
            return [e for e in self.events if e["t"] > since]

    def want(self, groups):
        """the sessions whose text a page shows now: "p:<id>" groups, said again while they show"""
        now = time.time()
        with self.lock:
            for g in groups:
                if g.startswith("p:m"):
                    self.wants[g[2:]] = now
        self.tell()

    def watch(self, tok, ids, sizes=None):
        """the terminal tiles one page shows, and their sizes; no ids: none any more"""
        ids = [i for i in ids if far(i)]
        with self.lock:
            if not ids and tok not in self.watchers:
                return
            self.watchers.pop(tok, None)
            if ids:
                self.watchers[tok] = {i: (sizes or {}).get(i) for i in ids}
        self.tell()

    def tell(self):
        """each machine hears what is on show here, when that has changed"""
        now = time.time()
        with self.lock:
            scr = {}
            for w in self.watchers.values():
                for i, wh in w.items():
                    scr[i] = wh or scr.get(i)
            for i in [i for i, t in self.wants.items() if now - t > 30]:
                del self.wants[i]
            for i in [i for i in self.scr if i not in scr]:
                del self.scr[i]
            for mid, c in self.conns.items():
                m = {"t": "show", "scr": {far(i)[1]: wh for i, wh in scr.items() if far(i)[0] == mid},
                     "text": sorted(far(i)[1] for i in self.wants if far(i) and far(i)[0] == mid)}
                if self.told.get(c) != m:
                    self.told[c] = m
                    c.put(m)

    def screens(self, ids):
        with self.lock:
            return {i: self.scr[i] for i in ids if i in self.scr}

    # ── what the owner does ──
    def _to(self, i, do):
        t = far(i)
        with self.lock:
            m = t and self.d.get(t[0])
            if not m:
                raise ValueError("that machine isn't linked any more")
            c = self.conns.get(t[0])
            if do in TYPE and (c.mode if c else m["mode"]) != "type":
                raise ValueError(f"{m['name']} is set to only see")
            return m, c, t[1]

    def ask(self, i, do, cb, **a):
        """cb(answer, error) from another thread"""
        m, c, lid = self._to(i, do)
        if not c:
            raise ValueError(f"{m['name']} is offline")
        c.ask(do, lid, a, cb)

    def call(self, i, do, **a):
        ev, out = threading.Event(), []
        self.ask(i, do, lambda v, e: (out.extend((v, e)), ev.set()), **a)
        if not ev.wait(CALL_S + 5):
            raise LinkLost("that machine didn't answer")
        if out[1]:
            raise out[1]
        return out[0]

    def send(self, i, text):
        """the owner's reply: typed there now (or held there, as for any session), or held here while the machine is offline"""
        m, c, lid = self._to(i, "send")
        if c:
            return self.call(i, "send", text=text)
        with self.lock:
            if lid not in m["items"]:
                raise ValueError("that session is gone")
            it = {"q": secrets.token_hex(6), "text": text, "t": time.time(), "why": f"{m['name']} is offline", "stuck": False}
            m["held"].setdefault(lid, []).append(it)
        self.save()
        self.changed()
        return {"queued": {k: it[k] for k in ("q", "text", "t", "why", "stuck")}}

    def _held(self, i, q):
        t = far(i)
        m = self.d.get(t[0]) if t else None
        return m, t and t[1], next((x for x in (m or {}).get("held", {}).get(t[1], []) if x["q"] == q), None) if m else None

    def _drop(self, m, lid, it):
        with self.lock:
            L = m["held"].get(lid, [])
            if it in L:
                L.remove(it)
            if not L:
                m["held"].pop(lid, None)
        self.save()
        self.changed()

    def cancel(self, i, q):
        with self.lock:
            m, lid, it = self._held(i, q)
            if it and it.get("going"):
                return ""
            if it:
                self._drop(m, lid, it)
                return it["text"]
        return self.call(i, "cancel", q=q)

    def now(self, i, q):
        with self.lock:
            m, lid, it = self._held(i, q)
            if it:
                _, c, _ = self._to(i, "send")
                if not c:
                    raise ValueError(f"{m['name']} is offline")
                if it.get("going"):
                    return ""
                it["going"] = True
        return self._deliver(i, m, lid, it, False) if it else self.call(i, "now", q=q)

    def _deliver(self, i, m, lid, it, late):
        try:
            r = self.call(i, "send", text=it["text"], late=late)
        except LinkLost as e:
            it.update(stuck=True, why=str(e))
            raise
        except ValueError as e:
            it["why"], it["next"] = str(e), time.time() + 10
            raise
        finally:
            it.pop("going", None)
            self.save()
            self.changed()
        self._drop(m, lid, it)
        return r

    def _late(self, i, m, lid, it):
        try:
            self._deliver(i, m, lid, it, True)
        except ValueError:
            pass                                # its why says it, on the tile

    # ── one machine's connection, on the thread of its request ──
    def serve(self, sock, key, node, kid):
        mid = "m" + kid[:6]
        self.listing()
        c = Conn(sock, mid, key, node)
        with self.lock:
            if mid not in self.d:
                return
            old = self.conns.get(mid)
            self.conns[mid] = c
        if old:
            old.end()
        threading.Thread(target=c.writer, name="machine " + mid, daemon=True).start()
        self.tell()
        try:
            while True:
                self.took(c, sock.recv())
        except OSError:
            pass
        finally:
            with self.lock:
                self.told.pop(c, None)
                if self.conns.get(mid) is c:
                    del self.conns[mid]
                    if mid in self.d:
                        self.d[mid]["seen"] = time.time()
                    self.scr = {k: v for k, v in self.scr.items() if not k.startswith(mid + ".")}
                    self.dirty = True
            c.end()
            self.changed()

    def took(self, c, m):
        t, mid = m.get("t"), c.mid
        if t == "r":
            e = m.get("e")
            return c.answer(m.get("n"), m.get("v"), ValueError(_s(e, 500)) if e else None)
        with self.lock:
            e = self.d.get(mid)
            if not e or self.conns.get(mid) is not c:
                raise ConnectionResetError
            e["seen"] = time.time()
            if t == "hi":
                c.mode = e["mode"] = "type" if m.get("mode") == "type" else "see"
            elif t == "ss":
                if isinstance(m.get("i"), dict):
                    for lid, x in list(m["i"].items())[:300]:
                        if LID.fullmatch(lid) and isinstance(x, dict):
                            x, was = clean(x), e["items"].get(lid)
                            e["items"][lid] = x
                            if was and was["state"] != x["state"]:
                                self.events = self.events[-199:] + [{"t": time.time(), "id": f"{mid}.{lid}", "from": was["state"], "to": x["state"], "label": x["label"] or x["title"]}]
                if isinstance(m.get("o"), list):
                    e["order"] = [i for i in m["o"][:300] if isinstance(i, str) and i in e["items"]]
                    e["items"] = {i: e["items"][i] for i in e["order"]}
                    c.got = True
            elif t == "logins":
                rows = clean_logins(m.get("l"))
                if rows == e.get("logins"):
                    return
                e["logins"] = rows
            elif t == "text" and isinstance(m.get("p"), dict):
                for lid, p in m["p"].items():
                    if lid in e["items"]:
                        self.paras[f"{mid}.{lid}"] = _pairs(p, 300, 12, 20000)
                if len(self.paras) > 60:                 # what no page shows any more
                    self.paras = {k: v for k, v in self.paras.items() if k in self.wants}
            elif t == "scr" and isinstance(m.get("s"), dict):
                on = {i for w in self.watchers.values() for i in w}
                for lid, v in m["s"].items():
                    if f"{mid}.{lid}" in on and isinstance(v, dict):
                        self.scr[f"{mid}.{lid}"] = clean_screen(v)
                self.rev += 1
            else:
                return
            self.dirty = self.dirty or t in ("ss", "logins")
        self.warn() if t == "logins" else self.shown() if t == "scr" else self.changed()

    # ── every second: beats, keys that were taken back, calls nobody answered, held replies ──
    def loop(self):
        while True:
            time.sleep(1)
            try:
                self.tick()
            except Exception as ex:             # noqa: BLE001  the links must outlive one bad turn
                print("machines:", repr(ex), file=sys.stderr, flush=True)

    def tick(self, now=None):
        now = now or time.time()
        if now - self.listed > 20:
            self.listing()
        with self.lock:
            conns = list(self.conns.values())
        view = bool(self.viewed())
        for c in conns:
            if now - c.beat > BEAT or view != c.viewed:
                c.beat, c.viewed = now, view
                c.put({"t": "beat", "view": view})
            if now - c.checked > 20:
                c.checked = now
                r = self.keep({"op": "mverify", "secret": c.key})
                if r.get("ok") is False:        # unlinked (a keeper that doesn't answer says nothing)
                    c.end()
            for n in [n for n, (_, t) in list(c.calls.items()) if now - t > CALL_S]:
                c.answer(n, None, LinkLost("that machine didn't answer in time: look at the session before you send it again"))
        if conns:
            self.tell()
        go = []
        with self.lock:
            for mid, m in self.d.items():
                c = self.conns.get(mid)
                for lid, L in list(m["held"].items()):
                    if c and c.got and lid not in m["items"]:
                        if now - L[0].setdefault("miss", now) < 60:     # one odd look at its tmux isn't the end of a session
                            continue
                        with open(self.f + ".ended.jsonl", "a") as f:
                            f.write(json.dumps(self.mask({"ended": now, "machine": m["name"], "held": L}), ensure_ascii=False) + "\n")
                        del m["held"][lid]
                        self.dirty = True
                        continue
                    L[0].pop("miss", None)
                    for x in L:
                        if not x["stuck"] and now - x["t"] > HOLD_S:
                            x.update(stuck=True, why="held for 12 hours: send it now, or cancel it")
                            self.dirty = True
                    x = next((x for x in L if not x["stuck"]), None)
                    s = m["items"].get(lid)
                    if x and c and c.got and c.mode == "type" and s["state"] == "idle" and not s["draft"] and not x.get("going") and now > x.get("next", 0):
                        x["going"] = True
                        go.append((f"{mid}.{lid}", m, lid, x))
        for a in go:
            threading.Thread(target=self._late, args=a, name="machine-held", daemon=True).start()
        if self.dirty and now - self.saved > 5:
            self.save()


# ── the linked machine ──────────────────────────────────────────────────────
def conf_read(f):
    try:
        with open(f) as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) and d.get("key") and d.get("hub") else None
    except (OSError, ValueError):
        return None


def conf_write(f, d):
    fd = os.open(f + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(d, fh)
    os.replace(f + ".tmp", f)


def _heads():
    p = os.environ.get("TOKENBATON_TEST_LINK_PEER")          # tests: two batons on one machine; only a test hub heeds it
    return {"X-Board": "1", **({"X-Test-Peer": p} if p else {})}


class Up:
    """this machine's end of the link. here: baton's own functions: srv() the tmux server's id in hex, sessions() [each one's
    JSON] (None: not looked yet), logins() its account logins, never a token (None: not looked yet), capture(pane ids), fit(token, {pane id: size}), do(what, pane id, args), viewed(), and its key-press condition: kick,
    kick_at, echo"""
    def __init__(self, file, here):
        self.f, self.here, self.state = file, here, ""

    def start(self):
        threading.Thread(target=self.loop, name="hub-link", daemon=True).start()

    def info(self):
        d = conf_read(self.f)
        return {"hub": d.get("hubname") or d["hub"], "on": self.state == "on", "mode": d.get("mode", "type")} if d else None

    def loop(self):
        wait = 1
        while True:
            d, t0 = conf_read(self.f), time.time()
            if not d:
                self.state = ""
                time.sleep(3)
                continue
            try:
                self.run(d)
            except Exception as ex:             # noqa: BLE001  whatever happened: dial again
                if not isinstance(ex, OSError):
                    print("hub link:", repr(ex), file=sys.stderr, flush=True)
            self.state = "off"
            wait = 1 if time.time() - t0 > 60 else min(60, wait * 2)
            time.sleep(wait + secrets.randbelow(1000) / 1000)

    def dial(self, d):
        host, _, port = d["hub"].split("://", 1)[-1].rstrip("/").rpartition(":")
        c = socket.create_connection((host, int(port)), timeout=10)
        try:
            c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            head = {"Host": f"{host}:{port}", "Upgrade": "websocket", "Connection": "Upgrade", "Sec-WebSocket-Version": "13",
                    "Sec-WebSocket-Key": base64.b64encode(secrets.token_bytes(16)).decode(), "X-Baton-Machine": d["key"], **_heads()}
            c.sendall(("GET /link HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in head.items()) + "\r\n").encode())
            r = c.makefile("rb")
            line = r.readline(300)
            if b" 101 " not in line:
                raise ConnectionRefusedError(line.decode("latin1").strip())
            while r.readline(2000) not in (b"\r\n", b""):
                pass
            return Sock(c, r, True)
        except BaseException:
            c.close()
            raise

    def run(self, d):
        sock = self.dial(d)
        st = {"closed": False, "scr": {}, "text": [], "view": False, "mode": d.get("mode", "type"), "gen": 0}
        q, cv = [], threading.Condition()

        def guard(fn):
            def go():
                try:
                    fn()
                except OSError:
                    pass
                except Exception as ex:         # noqa: BLE001
                    print("hub link:", repr(ex), file=sys.stderr, flush=True)
                finally:
                    sock.close()                # one part gone: the whole link starts again
            threading.Thread(target=go, name="hub-link", daemon=True).start()
        sock.send({"t": "hi", "v": 1, "mode": st["mode"]})
        guard(lambda: self.push_sessions(sock, st))
        guard(lambda: self.push_screens(sock, st))
        guard(lambda: self.typist(sock, st, q, cv))
        self.state = "on"
        try:
            while True:
                m = sock.recv()
                t = m.get("t")
                if t == "beat":
                    st["view"] = bool(m.get("view"))
                elif t == "see":
                    d["mode"] = st["mode"] = "see"
                    conf_write(self.f, d)
                    sock.send({"t": "hi", "v": 1, "mode": "see"})
                elif t == "show":
                    with self.here.kick:
                        st["scr"], st["text"] = dict(m.get("scr") or {}), list(m.get("text") or [])
                        st["gen"] += 1
                        self.here.kick.notify_all()
                elif t == "do":
                    if m.get("do") in ("keys", "key", "send", "draft", "wheel", "now"):      # one after another, as they came
                        with cv:
                            q.append(m)
                            cv.notify()
                    else:
                        threading.Thread(target=self.answer, args=(sock, st, m), name="hub-asks", daemon=True).start()
        finally:
            st["closed"] = True
            sock.close()
            with cv:
                cv.notify()
            self.here.fit(self, {})

    def pane(self, lid):
        m = LID.fullmatch(str(lid))
        if not m or m[1] != self.here.srv():      # that tmux is gone, and its pane numbers may be other sessions' now
            raise ValueError("that session is gone")
        return "%" + m[2]

    def answer(self, sock, st, m):
        try:
            do = m.get("do")
            if do not in SEE | TYPE:
                raise ValueError("a hub can't ask for that")
            if do in TYPE and st["mode"] != "type":
                raise ValueError("this machine lets the hub only see")
            out = {"v": self.here.do(do, self.pane(m.get("id")), m["a"] if isinstance(m.get("a"), dict) else {})}
        except Exception as ex:                 # noqa: BLE001
            out = {"e": str(ex) or type(ex).__name__}
        try:
            sock.send({"t": "r", "n": m.get("n"), **out})
        except OSError:
            pass

    def typist(self, sock, st, q, cv):
        while True:
            with cv:
                while not q and not st["closed"]:
                    cv.wait(5)
                if st["closed"]:
                    return
                batch, q[:] = list(q), []
            runs = []                           # keys that piled up for one session go in together
            for m in batch:
                a = m.get("a") if isinstance(m.get("a"), dict) else {}
                if m["do"] == "keys" and runs and runs[-1][0]["do"] == "keys" and runs[-1][0].get("id") == m.get("id"):
                    runs[-1][0]["a"]["keys"] += a.get("keys") or []
                    runs[-1][1].append(m.get("n"))
                else:
                    runs.append(({**m, "a": {**a, **({"keys": list(a.get("keys") or [])} if m["do"] == "keys" else {})}}, []))
            for m, also in runs:
                self.answer(sock, st, m)
                for n in also:
                    sock.send({"t": "r", "n": n, "v": None})

    def push_sessions(self, sock, st):
        sent, order, texts, beat, conf = {}, None, {}, time.time(), os.stat(self.f).st_mtime_ns
        raw, told = {}, None
        while not st["closed"]:
            rows = self.here.logins()
            if rows is not None and rows != told:
                told = json.loads(json.dumps(rows))
                sock.send({"t": "logins", "l": told})
            if st["view"]:
                self.here.viewed()
            srv, xs, now_raw, texts_ = self.here.srv(), {}, {}, self.here.sessions()
            if texts_ is None or not srv:       # just started, nothing looked at yet: "no sessions" would be wrong
                sock.send({"t": "beat"})
                time.sleep(1)
                continue
            for t in texts_:
                now_raw[t] = x = raw.get(t) or json.loads(t)
                if not x.get("archived"):
                    xs[f"{srv}.{x['id'][1:]}"] = x
            raw = now_raw
            lite = {i: {k: v for k, v in x.items() if k not in ("paras", "id")} for i, x in xs.items()}
            new = {i: x for i, x in lite.items() if sent.get(i) != x}
            if new or list(xs) != order:
                sock.send({"t": "ss", "i": new, "o": list(xs)})
                sent, order, beat = lite, list(xs), time.time()
            want = {i: xs[i].get("paras") for i in st["text"] if i in xs}
            p = {i: v for i, v in want.items() if texts.get(i) != v}
            if p:
                sock.send({"t": "text", "p": p})
            texts = want
            if time.time() - beat > BEAT:
                beat = time.time()
                sock.send({"t": "beat"})
            try:
                if os.stat(self.f).st_mtime_ns != conf:       # joined anew, or left
                    return
            except OSError:
                return
            time.sleep(1)

    def push_screens(self, sock, st):
        H, gen, last, seen, burst, ids = self.here, -1, {}, time.time(), [], {}
        while not st["closed"]:
            if gen != st["gen"]:
                with H.kick:
                    gen, scr = st["gen"], dict(st["scr"])
                ids = {}
                for i in scr:
                    try:
                        ids[self.pane(i)] = i
                    except ValueError:
                        pass
                size = lambda wh: (max(24, min(400, _i(wh[0]))), max(6, min(200, _i(wh[1]))))
                H.fit(self, {p: size(scr[i]) for p, i in ids.items() if isinstance(scr[i], list) and len(scr[i]) == 2})
                last, burst = {k: v for k, v in last.items() if k in ids}, [time.time() + x for x in H.echo]
            snap = H.capture(list(ids)) if ids else {}
            new = {ids[p]: v for p, v in snap.items() if p in ids and last.get(p) != v}
            if new:
                sock.send({"t": "scr", "s": new})
                last.update(snap)
            now = time.time()
            burst = [t for t in burst if t > now]
            end = burst[0] if burst else now + (0.25 if new else 0.4) if ids else now + 5
            with H.kick:
                while not st["closed"] and gen == st["gen"]:
                    k = max((H.kick_at.get(p, 0) for p in ids), default=0)
                    if k > seen:
                        seen, burst = k, [k + x for x in H.echo]
                        end = min(end, burst[0])
                    left = end - time.time()
                    if left <= 0:
                        break
                    H.kick.wait(left)


# ── tokenbaton join / leave ─────────────────────────────────────────────────
def _http(url, body=None, head=None, timeout=5):
    r = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(), headers={**_heads(), "Content-Type": "application/json", **(head or {})})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=timeout) as f:
            return json.loads(f.read(1 << 20))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read(1 << 20))
        except ValueError:
            return {"error": f"HTTP {e.code}"}
    except (OSError, ValueError) as e:
        return {"error": f"no answer ({type(e).__name__})"}


def _tailscale():
    exe = "tailscale" if os.name != "nt" else os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Tailscale", "tailscale.exe")
    try:
        return json.loads(subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=10).stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def hubs(ts, port=7461):
    """the owner's own online devices that answer as a baton: [(address, name)]"""
    me, out = ts.get("Self", {}).get("UserID"), []
    peers = [p for p in (ts.get("Peer") or {}).values() if p.get("Online") and p.get("UserID") == me and not p.get("Tags")]

    def look(p):
        ip = next((i for i in p.get("TailscaleIPs") or [] if i.startswith("100.")), "")
        r = _http(f"http://{ip}:{port}/link/hello", timeout=3) if ip else {}
        if r.get("baton"):
            out.append((f"http://{ip}:{port}", _s(r.get("name"), 60)))
    ts_ = [threading.Thread(target=look, args=(p,), daemon=True) for p in peers[:60]]
    for t in ts_:
        t.start()
    for t in ts_:
        t.join(5)
    return sorted(out)


def main(a):
    home = os.environ.get("TOKENBATON_HOME") or os.path.expanduser("~/.tokenbaton")
    f, js = os.path.join(home, "board-link.json"), "--json" in a
    opt = lambda k: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else ""

    def say(text, **d):
        print(json.dumps(d) if js else text, flush=True)

    def fail(text):
        say(text, error=text)
        return 1
    if not a or a[0] not in ("join", "leave") or "-h" in a or "--help" in a:
        print(__doc__.split("\n\n", 2)[1] + "\n\n" + __doc__.split("\n\n", 3)[2])
        return 0 if a and ("-h" in a or "--help" in a) else 2
    d = conf_read(f)
    if a[0] == "leave":
        if not d:
            say("This machine isn't linked.", linked=False)
            return 0
        r = _http(d["hub"] + "/link/leave", {}, {"X-Baton-Machine": d["key"]})
        os.unlink(f)
        say("Unlinked. Its sessions keep running here." + ("" if r.get("ok") else " The hub didn't hear it: unlink this machine there too."), linked=False, told=bool(r.get("ok")))
        return 0
    if "--only-see" in a and "--see-and-type" in a:
        return fail("choose one of --only-see and --see-and-type")
    mode = "see" if "--only-see" in a else "type" if "--see-and-type" in a else ""
    if d and not opt("--hub"):
        if mode and mode != d.get("mode", "type"):
            conf_write(f, {**d, "mode": mode})
        m = mode or d.get("mode", "type")
        say(f"Already linked to {d.get('hubname') or d['hub']} ({'see and type' if m == 'type' else 'only see'}).", linked=True, hub=d.get("hubname"), mode=m)
        return 0
    try:
        with open(os.path.join(home, "board-machines.json")) as fh:
            if json.load(fh):
                return fail("other machines are linked to this one: a hub can't join another hub")
    except (OSError, ValueError):
        pass
    ts = {} if opt("--hub") else _tailscale()
    if not opt("--hub") and not ts.get("Self", {}).get("Online"):
        return fail("Tailscale isn't connected on this machine: install it and sign in to your own account first")
    found = [(opt("--hub").rstrip("/"), "")] if opt("--hub") else hubs(ts)
    if not found:
        return fail("no baton answered on your other Tailscale devices. Is the hub on, and its baton up to date? Or name it: --hub http://<address>:7461")
    if len(found) > 1:
        return fail("more than one baton answered; choose the hub with --hub: " + ", ".join(f"{u} ({n})" for u, n in found))
    url, hub = found[0]
    if not hub:
        r = _http(url + "/link/hello")
        if not r.get("baton"):
            return fail(f"no baton at {url}: {r.get('error') or 'something else answered'}")
        hub = _s(r.get("name"), 60)
    name = (opt("--name") or socket.gethostname().split(".")[0])[:24]
    r = _http(url + "/link/ask", {"name": name, "os": {"nt": "Windows"}.get(os.name) or {"darwin": "macOS"}.get(sys.platform, "Linux")})
    if not r.get("code"):
        return fail(r.get("error") or "the hub gave no code")
    say(f"Hub    {hub}\nCode   {r['code']}   (good for {r['ttl'] // 60} minutes)\n\nWaiting for the owner to type it: in baton, More, Devices and machines. "
        f"Or on {hub}: sudo tokenbaton-owner approve {r['code']}", code=r["code"], hub=hub, ttl=r["ttl"])
    end = time.time() + r["ttl"]
    while time.time() < end:
        time.sleep(2)
        p = _http(url + "/link/poll", {"id": r["id"], "claim": r["claim"]})
        if p.get("state") == "approved":
            os.makedirs(home, exist_ok=True)
            conf_write(f, {"hub": url, "hubname": hub, "key": p["secret"], "name": name, "mode": mode or "type"})
            say(f"Linked to {hub}. This machine's baton connects within a few seconds (it has to be running).", linked=True, hub=hub)
            return 0
        if p.get("state") == "gone":
            break
    return fail("the code expired or was refused: run it again for a new one")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
