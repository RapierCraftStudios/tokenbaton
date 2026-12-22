#!/usr/bin/env python3
"""A session is its pane id AND its tmux server (bin/paneid.py): an id stored under an earlier server never means the new
session tmux gave the same number. The ledger, its CLI and every store of baton's, in memory (no tmux, no server).
The restart itself, on a real tmux: tests/tmux-restart/run.sh.          python3 tests/pane-identity.py"""
import importlib.machinery, importlib.util, json, os, shutil, sys, tempfile, time, types

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != HERE]       # tests/typing.py is not typing
T = tempfile.mkdtemp(prefix="pane-identity-")
os.environ.update(TOKENBATON_HOME=T + "/home", TOKENBATON_COPILOT_HOME=T + "/copilot", TOKENBATON_TMUX_SOCKET="pane-identity-none")
os.environ.pop("TOKENBATON_BOARD_TEST", None)
os.makedirs(T + "/home/copilot")


def load(name, f):
    L = importlib.machinery.SourceFileLoader(name, os.path.join(HERE, "..", "bin", f))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, L))
    L.exec_module(m)
    return m


fails = []


def ok(c, msg, why=""):
    print(("PASS " if c else "FAIL ") + msg + (f"  ({why})" if why and not c else ""))
    c or fails.append(msg)


now = time.time()
S0, S1, S2 = (f"{int(now) - d}:{p}" for d, p in ((90000, 11), (600, 22), (5, 33)))      # three servers, one after another
OLD = "@" + S1.split(":")[0]

# ── the ledger alone ──
A = load("asks", "tokenbaton-asks")
P = A.paneid
ok(P.retire("%6", S1) == "%6" + OLD and P.retire("session:%6", S1) == "session:%6" + OLD, "an id is stamped with its server")
ok(P.retire("%6" + OLD, S2) == "%6" + OLD, "a stamped id is never stamped again, nor turned back")
ok(P.retire("see %6 there", S1) == "see %6 there", "text that mentions a pane is left as written")
ok(P.show("%6" + OLD + " closed") == "%6 (gone) closed", "people read '%6 (gone)'")
ok(not P.live("%6" + OLD) and P.live("%6") and P.gone("%6" + OLD), "live and gone ids are told apart")

srv = [S1]
L = A.Ledger(T + "/ledger/asks.json")
L.server, L.names = lambda: srv[0], lambda s: ({"%6": "no-ms drain"}, S1)
live = {"%6", "%7"}
alive = lambda p: p in live
a1 = A.capture(L, "drain the no-milestone issues", {"kind": "session", "pid": "%6", "name": "no-ms drain"}, "%6", "alter-1")["id"]
A.apply(L, {"id": a1, "state": "waiting", "until": "time:+1h"}, "%6", alive)
a2 = A.capture(L, "watch the other one", {"kind": "copilot", "cop": ""}, "copilot")["id"]
A.apply(L, {"id": a2, "state": "waiting", "until": "idle:%7"}, "copilot", alive)
ok(L.load()["srv"] == S1 and L.get(a1)["holder"] == "%6", "the ledger records the server its ids belong to")
srv[0] = S2                                                        # tmux restarts; %6 and %7 are new sessions, alive
L.sync()
x = L.get(a1)
ok(x["holder"] == "%6" + OLD and x["where"]["pid"] == "%6" + OLD, "restart: the holder is the old %6, not the new one", x)
ok("held by %6 (gone)" in A.line_text(x), "the line shows its holder as gone", A.line_text(x))
w = A.tick(L, lambda k, key: {"state": "gone"} if k == "idle" and P.gone(key) else {"state": "busy"}, now, alive)
x = L.get(a1)
g = next(y for y in w if y["id"] == a1)
ok(x["holder"] == "copilot:alter-1" and g["holder"] == "copilot:alter-1" and g["cop"] == "alter-1", "its copilot has it and is woken", w)
ok("%6 “no-ms drain” is gone" in g["why"], "the wake says which session is gone", g["why"])
ok("its session %6 “no-ms drain” is gone" in A.line_text(x), "the line still says whose it was", A.line_text(x))
ok(x["state"] == "waiting", "and it keeps its wait")
ok(L.get(a2)["state"] == "doing", "a wait on the old %7 going idle is over: it is gone, whatever the new %7 does", L.get(a2))
r = A.apply(L, {"id": a1, "take": True}, "%6", alive)
ok(L.get(a1)["holder"] == "%6" and "gone" not in L.get(a1), "the new %6 can take the line itself; then it is its holder")
L.sync()
ok(L.get(a1)["holder"] == "%6", "the same server: nothing is retired")
srv[0] = ""
A.apply(L, {"id": a1, "note": "x"}, "%6", alive)
ok(L.get(a1)["holder"] == "%6" and L.load()["srv"] == S2, "tmux gives no answer: nothing is retired")

# a ledger from before servers were recorded, already mixing both (the live one on 2026-12-22)
t1 = P.start(S2)
mk = lambda i, h, hs, t=now - 80000, **kw: {"id": i, "words": i, "t": t, "where": {"kind": "session", "pid": h, "name": "n " + i}, "by": "owner",
                                    "cop": "", "holder": h, "hsince": hs, "state": "doing", "until": None, "proof": [], "note": "",
                                    "upd": hs, "upd_by": h, "hist": [], **kw}
M = A.Ledger(T + "/mixed/asks.json")
os.makedirs(T + "/mixed")
json.dump({"seq": 9, "seen": 0, "lines": [mk("a4", "%6", t1 - 50), mk("a5", "%5", t1 + 2), mk("a6", "copilot", t1 - 50)]}, open(M.path, "w"))
M.server, M.names = lambda: S2, lambda s: ({"%6": "no-ms drain"}, S1)
M.sync()
ok(M.get("a4")["holder"] == "%6" + OLD and M.get("a4")["hname"] == "no-ms drain", "migration: a holder from before the restart is gone", M.get("a4"))
ok(M.get("a5")["holder"] == "%5" and M.get("a5")["where"]["pid"].startswith("%5@"), "... one set since is kept; where it was asked is not", M.get("a5"))
ok(M.get("a6")["holder"] == "copilot", "... a copilot's line is as it was")
b = open(M.path).read()
M.sync()
ok(open(M.path).read() == b, "... once")

# ── every store of baton's ──
m = load("bw", "tokenbaton-board-web")
srv, home = [S1], T + "/home"
m.paneid.server = lambda args=(): srv[0]
m.ASKS.server = lambda: srv[0]
m.pcops = lambda: [{"key": "alter-1", "name": "AlterLab", "rule": "~/a"}]
m.dec_panes_gone = lambda pids: set()
w8 = lambda f, d: json.dump(d, open(f, "w"))
rd = lambda f: json.load(open(f))
os.makedirs(m.COP_DIR, exist_ok=True)
os.makedirs(m.board.PANES, exist_ok=True)
m.board.socket_path = lambda: "/sock"


def seed(t):
    """one of everything, about %6 and %7, made at t"""
    w8(m.META_F, {"server": S1, "panes": {"%6": {"label": "no-ms drain", "archived": True}, "%7": {"label": "bug 2"}}})
    w8(m.TRACK_F, {"trackers": [
        {"id": "alter-1-k5", "cop": "alter-1", "title": "drain", "stages": [], "stage": "", "status": "blocked", "eta": "", "note": "",
         "links": {"sessions": ["%6", "%7"], "tasks": [], "watches": [], "prs": [], "runs": [], "urls": []}, "since": t, "upd": t, "upd_by": "copilot",
         "auto_block": {"prev": "waiting", "why": "session %6"}, "hist": [{"t": t, "text": "x", "by": "baton", "src": "session:%6"}]},
        {"id": "k9", "title": "other", "stages": [], "stage": "", "status": "on track", "eta": "", "note": "", "since": t, "upd": t,
         "links": {"sessions": ["%271"]}, "hist": []}],
        "pending": [{"t": t, "id": "k10", "links": {"sessions": ["%6"]}, "note": ""}]})
    w8(m.COP_TASKS_F, [{"id": "t1", "to": "%6", "t": t, "state": "asked", "q": "go", "label": "no-ms drain"}])
    w8(m.WATCH_F, {"seq": 1, "watches": [{"id": "w1", "kind": "session", "target": "%6", "until": "idle", "since": t, "state": "active", "expires": now + 9e3, "base": {}}]})
    w8(m.GOALS_F, {"seq": 1, "goals": [{"id": "g1", "title": "g", "status": "active", "sessions": [{"pid": "%6", "started": t}],
                                        "tasks": [{"id": "x1", "owner": "%6", "status": "running"}]}]})
    w8(m.COP_Q_F, [{"id": "q1", "t": t, "state": "open", "title": "?", "to": "%6", "cards": [{"do": "send", "to": "%6", "text": "about %6"}]}])
    w8(m.AUTO_FEED_F, {"seq": 1, "v": 0, "wakes": [{"id": 1, "t": t, "events": [{"id": "%6"}], "actions": [{"do": "send", "to": "%6"}]}]})
    w8(m.ART_F, {"items": [{"id": "p", "url": "u", "pid": "%6", "t": t}], "seen": {}})
    w8(m.GHT_OPENS_F, {"items": [{"id": "g", "target": "x", "pids": ["%6"], "t": t}], "stamp": 1})
    w8(m.WS_F, {"ws": {"tabs": [{"id": "t1", "slots": [{"pin": "%6", "cur": "%6"}], "hidden": ["%7"], "tree": {"k": ["%6", {"k": ["%7"]}]}}]}, "t": t, "dev": "d"})
    w8(m.SENDQ_F, {"%6": [{"q": "a", "text": "please merge", "t": t, "why": "", "ppid": ""}]})
    m._sendq = None
    open(m.board.PANES + "/6", "w").write(f"idle {int(t)} old-sid /sock\n")
    m.ds().raise_item(f"c:{int(t)}", "card", session="%6", body={"do": "send", "to": "%6", "text": "go"}, t=t)


def bare_left():
    out = []
    for f in (m.TRACK_F, m.COP_TASKS_F, m.WATCH_F, m.GOALS_F, m.COP_Q_F, m.AUTO_FEED_F, m.ART_F, m.GHT_OPENS_F, m.WS_F, m.SENDQ_F):
        def go(o):
            if isinstance(o, dict):
                [go(k) or go(v) for k, v in o.items()]
            elif isinstance(o, list):
                [go(v) for v in o]
            elif isinstance(o, str) and P.REF.fullmatch(o):
                out.append((os.path.basename(f), o))
        go(rd(f))
    return out


# 1) baton runs, tmux restarts
m.meta_server_check()
ok(m._srv[0] == S1 and rd(m.SRV_F)["srv"] == S1, "the first look records the server")
seed(now - 300)
m._last_state.update({"%6": "idle", "%7": "busy"})
m._end_state["%6"] = "job"
m._auto_q[:] = [{"t": now, "kind": "ask", "id": "%6", "label": ""}]
srv[0] = S2
started = []
real_thread = m.threading.Thread
m.threading.Thread = lambda target=None, **k: types.SimpleNamespace(start=lambda: started.append(target))
ok(not m.srv_known(S2) and started == [m.meta_server_check], "a pane of the new server isn't looked at before the old ids are retired")
m.threading.Thread = real_thread
ok(m.meta_server_check() is True and m.srv_known(S2), "then it is")
ok(bare_left() == [], "no store has a bare id left", bare_left())
k = rd(m.TRACK_F)["trackers"][0]
ok(k["links"]["sessions"] == ["%6" + OLD, "%7" + OLD] and "“no-ms drain”" in k["note"] and "is gone (the tmux server restarted)" in k["note"], "a tracker shows its sessions as gone", k)
ok(k["status"] == "waiting" and "auto_block" not in k, "... and isn't blocked by one that ended")
ok(rd(m.TRACK_F)["trackers"][1]["hist"] == [], "a link to a session that closed long before is retired silently")
q = [e for e in m._auto_q if e["kind"] == "restart"]
ok({e["cop"] for e in q} == {"", "alter-1"} and "alter-1-k5" in next(e["text"] for e in q if e["cop"]), "the tracker's copilot is woken, once", m._auto_q)
ok("please merge" in next(e["text"] for e in q if not e["cop"]) and rd(m.SENDQ_F) == {}, "a held send is out of the queue, and said so")
ok(not [e for e in m._auto_q if e["kind"] == "ask"] and "%6" not in m._end_state, "nothing queued or remembered is left for the new %6")
ok(rd(m.META_F)["panes"] == {} and rd(home + "/board-web.prev.json")["panes"]["%6"]["label"] == "no-ms drain", "names and archived flags go too, kept aside")
ok(not os.path.exists(m.board.PANES + "/6"), "the hook's note of the old %6 (its state and session id) is removed")
it = m.ds().get(f"c:{int(now - 300)}")
ok(it["status"] == "expired" and "tmux" in it["reason"], "a card waiting for the old session has left the tray", it)
ok(m.watch_check(rd(m.WATCH_F)["watches"][0]) == ("info", "session %6 is gone"), "its watch says it is gone")
ok(not m.track_on_session({"id": "%6", "to": "ask", "from": "busy", "label": "new one"}), "what the new %6 does is no tracker's news")
ok(m.asks_alive("%6" + OLD) is False, "a holder of an earlier server is never alive, whoever has its number")
ok("%6 (gone)" in m.trackers_section() and OLD not in m.trackers_section(), "the copilot reads '%6 (gone)'", m.trackers_section())
m.track_one({"do": "track", "id": "k9", "links": {"sessions": ["%271"]}})
m.track_one({"do": "track", "id": "k9", "unlink": {"sessions": ["%271 (gone)"]}})
ok(rd(m.TRACK_F)["trackers"][1]["links"]["sessions"] == ["%271"], "'%271 (gone)' unlinks the gone one only")
b = {f: open(f).read() for f in (m.TRACK_F, m.WS_F, m.COP_TASKS_F)}
ok(m.meta_server_check() is False and all(open(f).read() == v for f, v in b.items()), "the same server again: nothing changes")
srv[0] = ""
ok(m.meta_server_check() is False and m._srv[0] == S2, "no tmux server: nothing changes")

# baton and tmux both restarted: the wake queue comes back from its file, with the old server's ids
ev = lambda t, kind, pid: {"t": t, "kind": kind, "id": pid, "label": "", "eid": f"{kind}{pid}{t}", "text": "x"}
w8(m.WAKEQ_F, {"q": [ev(now, "ask", "%6"), ev(now, "ledger", "%6")], "fly": [ev(now, "track", "%7")]})
m._auto_q.clear()
ok(m.wq_load(now) == 3, "the queue file is read back")
S3 = f"{int(now)}:44"
srv[0], m._srv[0] = S3, S2
m.meta_server_check()
j = rd(m.WAKEQ_F)["q"]
S2T = f"@{P.start(S2)}"
ok(sorted(e["id"] for e in j if e["kind"] != "restart") == ["%6" + S2T, "%7" + S2T] and any(e["kind"] == "restart" for e in j),
   "a queued wake about an old session never names the new one, on disk too", j)
m._wq["on"] = False

# 2) the state of 2026-12-22: baton restarted on this version hours after the tmux restart, stores mixing both servers
srv[0] = S2
t0, t2 = P.start(S2) - 100, P.start(S2) + 2
seed(t0)
os.remove(m.SRV_F)
os.path.exists(m.EVENTS_F) and os.remove(m.EVENTS_F)
w8(home + "/board-web.prev.json", {"server": S1, "panes": {"%6": {"label": "no-ms drain"}}})
w8(m.META_F, {"server": S2, "panes": {"%6": {"label": "tmux CPU weight"}}})
d = rd(m.COP_TASKS_F); d.append({**d[0], "id": "t2", "t": t2}); w8(m.COP_TASKS_F, d)
with open(m.COP_LOG, "w") as f:
    for t, p in ((t0, "%6"), (t2, "%7")):
        f.write(json.dumps({"t": t, "ev": "turn", "answer": '```baton-action\n{"do": "track", "id": "k5", "links": {"sessions": ["%s"]}}\n```' % p}) + "\n")
with open(m.WS_HIST, "w") as f:
    f.write(json.dumps({"t": t0, "ws": {"tabs": [{"id": "t1", "hidden": ["%7"]}]}}) + "\n")
m._auto_q.clear()
m._srv[0] = ""                                                     # as main() starts
m.meta_server_check()
h = lambda t, x, src="session:%8": {"t": t, "text": x, "by": "baton", "src": src}
K = lambda *hs, since=t0 - 900: {"since": since, "hist": list(hs)}
new = lambda k: m.track_link_new(k, "%8", t0 + 100)
ok(new(K(h(t0 - 500, "x", ""), h(t0 + 200, "b is working"))), "a tracker's history shows a link made after the restart")
ok(not new(K(h(t0 - 500, "x", ""), h(t0 + 104, "a closed"), h(t0 + 200, "b is working"))), "... not one whose session closed with the old server")
ok(not new(K(h(t0 - 500, "x", ""))) and not new(K(*[h(t0 + 200 + i, "b is working") for i in range(40)])), "... nor one it can't tell")
k = rd(m.TRACK_F)["trackers"][0]
ok(k["links"]["sessions"] == ["%6" + OLD, "%7"], "migration: a link the copilot made after the restart is kept, one from before is gone", k["links"])
ok([t["to"] for t in rd(m.COP_TASKS_F)] == ["%6" + OLD, "%6"], "migration: a task goes by when it was sent")
ok(rd(m.META_F)["panes"]["%6"]["label"] == "tmux CPU weight", "migration: the running sessions keep their names")
ok(rd(m.WS_F)["ws"]["tabs"][0]["slots"][0]["pin"] == "%6" and rd(m.WS_F)["ws"]["tabs"][0]["hidden"] == [], "migration: the layout stays, minus what was hidden before the restart")
ok([e["cop"] for e in m._auto_q if e["kind"] == "restart" and "k5" in e["text"]] == ["alter-1"], "migration: the tracker's copilot is told", m._auto_q)
b = open(m.TRACK_F).read()
m.meta_server_check()
ok(open(m.TRACK_F).read() == b, "migration: once")
seed(t2)
os.remove(m.SRV_F)
m.meta_server_check()
ok(rd(m.TRACK_F)["trackers"][0]["links"]["sessions"] == ["%6", "%7"] and rd(m.SENDQ_F) and m.ds().get(f"c:{int(t2)}")["status"] == "pending",
   "migration: with no restart since anything was made, nothing is retired")

# 3) the go-live of 2026-12-22 19:50: links made after the restart, whose proof the log had cut off, and a card whose
#    session runs in another pane now
os.environ["HOME"] = T + "/user"                                   # transcripts, Claude's session registry: none of the real ones
proj = T + "/user/.claude/projects/" + m.re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(m.COP_DIR))
os.makedirs(proj)
SID = lambda n: f"{n:08d}-0000-4000-8000-000000000000"
iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))
blk = lambda *bs: "\n".join("```baton-action\n" + json.dumps({"do": "track", **b}) + "\n```" for b in bs)
with open(proj + "/a.jsonl", "w") as f:                            # one turn before the restart, one after it, whole
    for t, x in ((t0, blk({"id": "p-k1", "links": {"sessions": ["%3"]}}, {"id": "p-k2", "links": {"sessions": ["%4", "%9"]}})),
                 (t2, blk({"id": "p-k1", "links": {"sessions": ["%9"]}}, {"id": "k3", "links": {"sessions": ["%19"]}}) + "x" * 9000)):
        f.write(json.dumps({"type": "assistant", "timestamp": iso(t), "message": {"content": [{"type": "text", "text": x}]}}, separators=(",", ":")) + "\n")
with open(m.COP_LOG, "w") as f:                                    # the log: the first answer's end, and that they were applied
    for i in ("p-k1", "p-k3", "p-k6"):
        f.write(json.dumps({"t": t2 + 1, "ev": "track", "id": i, "a": {}}) + "\n")
    f.write(json.dumps({"t": t2 + 2, "ev": "turn", "answer": "x" * 4000}) + "\n")
trk = lambda i, *ps, **kw: {"id": i, "title": i, "stages": [], "stage": "", "status": "on track", "eta": "", "note": "", "since": t0 - 900, "upd": t0,
                            "links": {"sessions": list(ps)}, "hist": [], **kw}
w8(m.TRACK_F, {"trackers": [trk("p-k1", "%3", "%9"), trk("p-k2", "%4", "%9"), trk("p-k3", "%19"), trk("q-k3", "%19"), trk("k4", "%20", "%77"),
                            trk("k5", "%30", linked={"%30": {"t": t0, "sid": SID(5)}}, auto_block={"prev": "waiting", "why": "session %30"}), trk("p-k6", "%9", linked={"%9": {"t": t0, "sid": ""}})]})
now_in = {"%3": SID(3), "%4": SID(4), "%9": SID(9), "%19": SID(19), "%20": SID(20), "%22": SID(7), "%23": SID(5), "%40": SID(40), "%41": SID(40)}
m.panes_sids, m.pane_ident = lambda: dict(now_in), lambda p: {"ppid": "1", "win": "@" + p[1:], "name": "n", "cwd": "/w", "sid": now_in[p]} if p in now_in else None
card = lambda i, to, sid, **kw: m.ds().raise_item(f"c:x{i}", "card", session=to, copilot="p", body={"do": "send", "to": to, "text": "go", "ident": {"sid": sid, "win": "@1", "cwd": "/w"}, **kw}, t=t0)
for a in ((1, "%52", SID(7)), (2, "%9", SID(8)), (3, "%53", SID(40)), (4, "%22", SID(7))):
    card(*a)
card(5, "%52", SID(7), do="key", key="1")
card(6, "%52", SID(7), q="q9", **{"for": "a"})
w8(m.COP_Q_F, [{"id": "q9", "t": t0, "state": "answered", "title": "?", "to": "%52", "cards": []}])
os.remove(m.SRV_F)
m._auto_q.clear()
m._srv[0] = ""
m.meta_server_check()
K_ = {k["id"]: k for k in rd(m.TRACK_F)["trackers"]}
S_ = lambda i: K_[i]["links"]["sessions"]
ok(S_("p-k1") == ["%3" + OLD, "%9"] and not m.track_unsure(K_["p-k1"]), "a link in the part of the answer the log cut off is dated by the transcript, and kept", K_["p-k1"])
ok(S_("p-k2") == ["%4" + OLD, "%9" + OLD], "links last made before the restart are gone, though live panes have their numbers", K_["p-k2"])
ok(S_("p-k3") == ["%19"] and not m.track_unsure(K_["p-k3"]), "a block with a short id counts for the tracker it reached")
ok(S_("q-k3") == ["%19"] and m.track_unsure(K_["q-k3"]) == ["%19"], "... and dates no other copilot's: that one is unsure", K_["q-k3"])
ok(S_("k4") == ["%20", "%77" + OLD] and m.track_unsure(K_["k4"]) == ["%20"], "a link nobody can date: unsure while a live pane has its id, else gone", K_["k4"])
ok(S_("k5") == ["%23"] and K_["k5"]["auto_block"]["why"] == "session %23", "a link whose Claude session runs in another pane follows it, a block it set too", K_["k5"])
ok(S_("p-k6") == ["%9"] and m.track_unsure(K_["p-k6"]) == ["%9"], "updated since by a block nobody can find: its old date proves nothing", K_["p-k6"])
c1, c2, c3, c4, c5 = (m.ds().get(f"c:x{i}") for i in range(1, 6))
ok(c1["status"] == "pending" and c1["session"] == c1["body"]["to"] == "%22" and c1["body"]["ident"]["win"] == "@22", "a card whose session runs in another pane is pointed there", c1)
ok(m.dec_guard_card("c:x1") == "" and not m.pane_mismatch("%22", c1["body"]["ident"]), "... and may run", m.dec_guard_card("c:x1"))
ok(c2["status"] == "expired", "a card whose session is gone expires, though a live pane has its number")
ok(c3["status"] == "expired", "... also when its session is open in two panes")
ok(c4["status"] == "pending" and c4["body"]["to"] == "%22", "a session back under the same number keeps its card")
ok(c5["status"] == "expired", "a card that presses a key never moves: its prompt was on the old pane")
e = [e for e in m._auto_q if e["kind"] == "restart"]
ok(m.ds().get("c:x6")["body"]["to"] == "%22" and not any("c:x6" in x["text"] for x in e), "an answered question's card follows too, but isn't said to wait")
ok(e and all(x["tidy"] and "did NOT restart again" in x["text"] and f"tmux restart at {time.strftime('%H:%M', time.localtime(P.start(S2)))}" in x["text"] for x in e),
   "the wake says it is a cleanup, not a restart", e)
ok(any("Unsure, kept: " in x["text"] and "k4 (%20)" in x["text"] and "c:x1" in x["text"] for x in e), "... with what is unsure and which cards moved", e)
ok("unsure: %20" in m.trackers_section(), "the copilot's list marks it")
m.session_id_for = lambda p: now_in.get(p, "")
m.track_one({"do": "track", "id": "k4", "links": {"sessions": ["%20", "%22"]}})
k = {k["id"]: k for k in rd(m.TRACK_F)["trackers"]}["k4"]
ok(not m.track_unsure(k) and k["linked"]["%22"]["sid"] == SID(7) and now - 60 < k["linked"]["%20"]["t"], "linking it again settles it; a link has its time and Claude session id", k)
l = [json.loads(x) for x in open(m.COP_LOG)][-1]
ok(l["ev"] == "track" and l["links"] == ["%20", "%22"], "and the log says what was linked", l)
m.track_one({"do": "track", "id": "k4", "unlink": {"sessions": ["%22"]}})
k = {k["id"]: k for k in rd(m.TRACK_F)["trackers"]}["k4"]
ok("%22" not in k["linked"] and [json.loads(x) for x in open(m.COP_LOG)][-1]["unlinked"] == ["%22"], "an unlink forgets both, and is logged", k)
now_in["%50"] = ""
m.track_one({"do": "track", "id": "k4", "links": {"sessions": ["%50"]}})
now_in["%50"] = SID(50)
m.track_on_session({"id": "%50", "to": "busy", "from": "idle", "label": "new"})
ok({k["id"]: k for k in rd(m.TRACK_F)["trackers"]}["k4"]["linked"]["%50"]["sid"] == SID(50), "a session linked as it started gets its Claude session id later")

shutil.rmtree(T)
print(f"\n{len(fails)} failure(s)")
sys.exit(bool(fails))
