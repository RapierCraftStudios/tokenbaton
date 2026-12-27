#!/usr/bin/env python3
"""The flow (bin/topicflow.py and its hooks in tokenbaton-board-web): when a topic is born, folds, dims, leaves and comes back;
what the line ahead looks like; core focus; the owner's absence; and what the copilots may say about all of it. No server, no
network.   python3 tests/topic-flow.py"""
import base64, importlib.machinery, importlib.util, json, os, sqlite3, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]
sys.dont_write_bytecode = True
BIN = os.path.realpath(os.path.join(HERE, "..", "bin"))
T = tempfile.mkdtemp(prefix="flow-")
os.environ.update(TOKENBATON_HOME=os.path.join(T, "home"), TOKENBATON_COPILOT_HOME=os.path.join(T, "copilot"), TOKENBATON_BOARD_TEST="1",
                  TOKENBATON_TMUX_SOCKET="flow-none", TOKENBATON_BOARD_AUTOLABEL="0", TOKENBATON_COP_FAKE=os.path.join(HERE, "tray", "fake-cop.py"))
os.makedirs(os.path.join(T, "home", "panes"))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(BIN, "tokenbaton-board-web"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
F = m.topicflow
H, D = 3600, 86400
fails = 0


def ok(cond, name, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({str(detail)[:900]})" if not cond and detail != "" else ""), flush=True)
    fails += not cond


# ── the rules, on plain data. now: 27 Dec 2026, 08:00 here ──
N = time.mktime((2026, 12, 27, 8, 0, 0, 0, 0, -1))
at = lambda d, h=0, mi=0, mo=12, y=2026: time.mktime((y, mo, d, h, mi, 0, 0, 0, -1))


def trk(status="on track", ago=H, work=True, **k):
    return {"id": "x", "title": "", "stages": [], "status": status, "since": N - ago, "upd": N - ago, "note": "", "hist": [], "blocked_by": "",
            "links": {"sessions": ["%1"] if work else []}, **k}


def row(i, *ks, title="", said=(), qs=(), cop="", **rec):
    return {"id": i, "title": title or i, "cop": cop, "rec": rec, "trk": [{**k, "id": i} for k in ks], "qs": list(qs), "said": list(said)}


def flow(*rows, lines=None, now=N, **k):
    v = F.build(list(rows), lines or {}, now, **k)
    return {t["id"]: t for t in v["topics"]}, v["gates"], v


one = lambda r, **k: flow(r, **k)[0][r["id"]]

# born
ok(one(row("a", trk(work=False)))["st"] == "said", "said once, nothing started: not in the flow yet")
ok(one(row("a", trk()))["st"] == "live", "born when work starts")
ok(one(row("a", trk(work=False, eta_t=N + H)))["st"] == "live", "born when it has a date")
ok(one(row("a", trk(work=False), said=[N - 5 * H, N - 60]))["st"] == "live", "born when the owner mentions it again")
ok(one(row("a", trk(work=False), said=[N - 120, N - 60]))["st"] == "said", "two words in one sitting are one mention")
ts, gs, _ = flow(row("a", trk(work=False), title="Release 4"), row("b", trk(), wait="topic:a"))
ok(ts["a"]["st"] == "live" and gs[0]["title"] == "Release 4", "born when something waits for it")

# folds under what it waits for
ok(one(row("a", trk(ago=5 * D), wait="topic:zz"))["wait"] == "", "waiting for a topic that is gone: it isn't waiting")
ts, gs, _ = flow(row("r", trk(eta_t=N + 3 * H), title="Release 4"), row("a", trk(ago=5 * D), wait="topic:r"), row("b", trk(ago=6 * D), wait="topic:r"),
                 row("c", trk(), wait=f"time:{at(30)}"), row("d", trk(), wait="text:a reply from the host"), row("e", trk(), wait=f"time:{at(30, 9)}"), row("f", trk(), wait=f"time:{int(N + 2 * H)}"))
ok([(g["title"], g["n"]) for g in gs] == [("10:00", 1), ("Release 4", 2), ("30 Dec", 2), ("a reply from the host", 1)], "the line ahead: in the order things happen, one point a day, the rest last", gs)
ok(ts["a"]["st"] == ts["b"]["st"] == "live" and ts["c"]["wait"] == ts["e"]["wait"], "what is folded never dims", ts)
ts, gs, _ = flow(row("r", trk(), title="Release"), row("a", trk(), wait="topic:r"), row("c", trk(), wait=f"time:{at(30)}"))
ok([g["title"] for g in gs] == ["Release", "30 Dec"], "a release with no time comes before a later date", gs)
ts, gs, _ = flow(row("r", trk(), title="Release", wait=f"time:{at(31)}"), row("a", trk(), wait="topic:r"), row("c", trk(), wait=f"time:{at(30)}"))
ok([g["title"] for g in gs] == ["30 Dec", "Release", "31 Dec"] or [g["title"] for g in gs] == ["30 Dec", "31 Dec", "Release"], "…but not before what it waits for itself", gs)
ts, gs, _ = flow(row("a", trk(), wait="topic:b"), row("b", trk(), wait="topic:a"), row("c", trk(), wait="topic:a"))
ok({t["st"] for t in ts.values()} == {"live"} and not (ts["a"]["wait"] and ts["b"]["wait"]) and ts["c"]["wait"] == "topic:a", "two that wait for each other are not lost", ts)
X = lambda **k: {"a1": {"id": "a1", "state": "waiting", "words": "the upgrade", "upd": N - H, **k}}
ts, gs, _ = flow(*(row(f"t{j}", trk(), wait=f"time:{at(27, 10, j)}") for j in (4, 1, 0)))
ok(len(gs) == 1 and gs[0]["title"] == "10:00" and gs[0]["n"] == 3, "today's times within ten minutes are one point", gs)
ok(one(row("a", trk(hist=[{"t": 1, "by": "copilot", "text": "Drafts are ready", "status": "on track"}, {"t": 2, "by": "baton", "text": "its session is gone", "status": "on track"}])))["line"] == "Drafts are ready", "baton's own notes are no line")
g = lambda u, **k: flow(row("a", trk(ask="a1")), lines=X(until=u, **k))[1]
ok(g({"kind": "pr", "key": "o/r#5"})[0]["title"] == "r#5" and g({"kind": "host", "host": "legion"})[0]["title"] == "legion is up" and g({"kind": "text", "text": "until the client replies"})[0]["title"] == "the client replies",
   "the ledger's own conditions are points too")
ok(not g({"kind": "idle", "pid": "%3"}), "waiting for a session to finish is running")
ts, gs, _ = flow(row("a", trk(ask="a1")), row("b", trk(ask="a2"), title="Upgrade"), lines={**X(until={"kind": "line", "line": "a2"}), "a2": {"id": "a2", "state": "doing", "words": "w"}})
ok(gs[0]["title"] == "Upgrade" and gs[0]["id"] == "b", "a line another topic holds is that topic", gs)

# what needs the owner
q = [(N - 3 * D, "Ship it?")]
t = one(row("a", trk(ago=9 * D), qs=[(N - 8 * D, "Ship it?")], wait="topic:r"))
ok(t["need"] and t["wait"] == "you" and t["st"] == "live" and t["old"], "a question needs them, never dims, and after 7 days asks keep or drop", t)
ok(not one(row("a", trk(ago=9 * D), qs=[(N - 8 * D, "Ship it?")], keep=N - D))["old"], "Keep: not asked again for 7 days")
ok(one(row("a", trk(astate="needs")))["need"] and one(row("a", trk(), wait="you"))["need"] and one(row("a", trk("blocked", blocked_by="session %3")))["need"], "the ledger, the copilot and a stuck session can say so")
ok(not one(row("a", trk("blocked", blocked_by="watch w3")))["need"], "a failed watch alone doesn't")

# dims and leaves
for days, st in ((1.9, "live"), (2.1, "quiet"), (6.9, "quiet"), (7.1, "gone")):
    ok(one(row("a", trk(ago=days * D)))["st"] == st, f"after {days} days without news or a word: {st}")
ok(one(row("a", trk(ago=9 * D), now="still running", now_t=N))["st"] == "gone", "a routine \"now\" is no news")
ok(one(row("a", trk(ago=9 * D), news="It moved", news_t=N - H))["st"] == "live" and one(row("a", trk(ago=9 * D), said=[N - H]))["st"] == "live", "news or a word from them brings it back")
ok(one(row("a", trk(ago=9 * D), news="The client replied", news_t=N - H))["back"], "…and it says it was away")
ok(one(row("a", trk(ago=5 * D)))["leaves"] == N + 2 * D, "a quiet one says when it leaves")
ok(one(row("a", trk(ago=20 * D), focus=1, focus_t=N - 20 * D))["st"] == "live" and one(row("a", trk(ago=20 * D), pin=1))["st"] == "live", "core focus and pinned topics never leave by the clock")
end = lambda h, **k: trk("done", ago=3 * D, ended=N - h * H, **k)
ok(one(row("a", end(5)))["st"] == "done" and one(row("a", end(5)))["line"] == "Done.", "finished: there until it is seen")
ok(one(row("a", end(5), seen=N - H))["st"] == "gone" and one(row("a", end(25)))["st"] == "gone", "…or for a day")
ok(one(row("a", end(40)), absent=(N - 50 * H, N - H))["st"] == "done" and one(row("a", end(40)), absent=(N - 50 * H, N - 25 * H))["st"] == "gone", "finished while they were away: a day from their return")
ok(one(row("a", end(5), news="Live at 12:05, no rollback", news_t=N - 5 * H))["line"] == "Live at 12:05, no rollback", "the copilot's word for how it ended wins over \"Done\"")
f = one(row("a", trk("failed", ended=N - H, note="the backup broke")))
ok(f["st"] == "done" and f["why"] == "failed" and f["line"] == "Failed. the backup broke", "a failure is said as one", f)

# comes back
R = lambda s="done", ago=H: row("r", trk(s, ago=9 * D, ended=N - ago), title="Release 4")
t = flow(R(), row("a", trk(ago=9 * D), wait="topic:r", wait_t=N - 8 * D))[0]["a"]
ok(t["st"] == "live" and t["line"] == "Back: Release 4 is done." and t["new"] and t["back"], "its wait ended: back, and it says why", t)
t = flow(R(ago=3 * D), row("a", trk(ago=9 * D), wait="topic:r", wait_t=N - 8 * D))[0]["a"]
ok(t["st"] == "quiet", "…and from then on it ages like any other", t)
ts, gs, _ = flow(R("failed"), row("a", trk(ago=9 * D), wait="topic:r"))
ok(ts["a"]["wait"] == "topic:r" and gs[0]["failed"], "a release that failed frees nothing", gs)
t = one(row("a", trk(ago=9 * D), wait=f"time:{at(27)}", wait_t=N - 5 * D))
ok(t["st"] == "live" and t["line"] == "Back: it's 27 Dec.", "its date came", t)
brk = trk("blocked", ago=9 * D, blocked_by="watch w1", hist=[{"t": N - 9 * D, "status": "on track", "text": "ok"}, {"t": N - H, "status": "blocked", "text": "the build is red"}, {"t": N - 60, "status": "blocked", "text": "still red"}])
t = one(row("a", brk))
ok(t["st"] == "live" and t["line"] == "the build is red" and t["t"] == N - H, "it broke: when, and with what", t)
P = N - D
ok(one(row("a", trk(ago=3 * H), park=P + D - H))["st"] == "gone" and one(row("a", trk(ago=3 * H), park=N - H))["why"] == "parked", "parked: gone whatever its age")
ok(one(row("a", trk(ago=9 * D), park=P, said=[P - H]))["st"] == "gone" and one(row("a", trk(ago=9 * D), park=P, said=[N - H]))["st"] == "live", "…until they mention it")
ok(one(row("a", brk, park=P))["st"] == "live" and one(row("a", trk(ago=9 * D), park=P, news="still going", news_t=N - H))["st"] == "gone", "…or it breaks; other news leaves it parked")
ok(flow(R(), row("a", trk(ago=9 * D), wait="topic:r", wait_t=N - 8 * D, park=P))[0]["a"]["st"] == "live", "…or its wait ends")

# what is new, and what stays out
ok(one(row("a", trk(), news="x", news_t=N - H))["new"] and not one(row("a", trk(), news="x", news_t=N - H, seen=N - 60))["new"], "new until it is seen")
ok(not one(row("a", trk(), news="x", news_t=N - 9 * H), floor=N - 8 * H)["new"], "what happened long before the flow was switched on isn't new")
_, _, v = flow(row("a", trk(), own=1), row("b", trk()))
ok([t["id"] for t in v["topics"]] == ["b"] and v["personal"] == 1, "a personal topic is not in it")
t = one(row("a", trk(eta_t=N + 3 * H), moved="Now 11:00. It was 10:00.", moved_t=N - H, now="Waiting for the backup"))
ok(t["line"] == "Now 11:00. It was 10:00." and t["eta"] == N + 3 * H, "a time that moved is news", t)

# waits, as the copilot writes them
res = lambda i: i if i in ("k1", "k12") else ""
pw = lambda s: F.parse_wait(s, res, m.askstore.when, N)
ok([pw(s) for s in ("", "nothing", "you", "the user", "k12", "topic:k1", "the client's reply")] == ["", "", "you", "you", "topic:k12", "topic:k1", "text:the client's reply"], "you, a topic, a reason, or nothing")
ok(pw("2026-12-30") == f"time:{int(at(30))}" and pw("30 Dec") == f"time:{int(at(30))}" and pw("12 Jan") == f"time:{int(at(12, mo=1, y=2027))}" and pw("09:15") == f"time:{int(at(27, 9, 15))}", "a date or a time", [pw("30 Dec"), pw("12 Jan"), pw("09:15")])
for bad in ("k99", "topic:nope", "date:soon"):
    try:
        ok(False, f"refused: {bad}", pw(bad))
    except ValueError as e:
        ok(True, f"refused: {bad} ({e})")

# core focus
W = lambda i, *days, n=2: [(at(d, 10) + j, i) for d in days for j in range(n)]
rec = lambda **k: {"focus": 0, "focus_by": "", "focus_t": 0, "park": 0, "own": 0, **k}
add, out = F.focus({"a": rec(), "b": rec(), "c": rec()}, W("a", 25, 26) + W("b", 26, n=9) + W("c", 26, 27, n=1), N)
ok([a[0] for a in add] == ["a"] and "4 times on 2 of your last 3 days" in add[0][2] and not out, "baton picks: 4 words on 2 of the last 3 days, not 9 in one day", (add, out))
ok([a[0] for a in F.focus({"a": rec()}, W("a", 10, 11) + W("", 12), N)[0]] == ["a"], "days away don't count")
on = lambda **k: rec(**{"focus": 1, "focus_by": "baton", "focus_t": at(10), **k})
ok(F.focus({"a": on()}, W("a", 20) + W("b", 25, 26, 27), N)[1] == ["a"] and not F.focus({"a": on()}, W("a", 20) + W("b", 26, 27), N)[1], "it ends after 3 days here without touching it")
ok(not F.focus({"a": rec(focus=-1, focus_t=at(27, 1))}, W("a", 25, 26), N)[0] and [a[0] for a in F.focus({"a": rec(focus=-1, focus_t=at(24))}, W("a", 25, 26), N)[0]] == ["a"], "they said it isn't: only what they write after that counts")
five = {f"f{j}": on(focus_by="you" if j else "baton") for j in range(5)}
for j, r in enumerate(five.values()):
    r["focus_t"] = at(24 + (j > 0))
add, out = F.focus({**five, "a": rec()}, W("a", 25, 26, 27), N)
ok([a[0] for a in add] == ["a"] and out == ["f0"], "a sixth takes the place of baton's own pick", (add, out))
for r in five.values():
    r.update(focus_by="you", focus_t=at(25))
ok(F.focus({**five, "a": rec()}, W("a", 25, 26, 27), N) == ([], []), "never of one they marked")
ok(not F.focus({"a": rec(own=1), "b": rec(closed=True)}, W("a", 25, 26) + W("b", 25, 26), N)[0], "nothing personal or finished")

# ── the store ──
p = os.path.join(T, "old.db")
c = sqlite3.connect(p); c.executescript(m.topics.SCHEMA); c.execute("INSERT INTO topics (id, title, t) VALUES ('k1', 'Old', 1)"); c.commit(); c.close()
S = m.topics.Store(p)
S.put("k1", wait="you", wait_t=5)
ok(S.all()["k1"]["wait"] == "you" and S.all()["k1"]["title"] == "Old" and m.topics.Store(p).all()["k1"]["wait_t"] == 5, "a store from before gets the columns and keeps what it had")
try:
    S.put("k1", title="x", t=9); ok(False, "nothing else can be written through it")
except ValueError:
    ok(True, "nothing else can be written through it")

# ── whole turns ──
blk = lambda *a: "\n".join("```baton-action\n" + json.dumps(x) + "\n```" for x in a)
topic = lambda i, **k: blk({"do": "topic", "id": i, **k})


def turn(text, msg="hello"):
    ev = []
    m.cop_turn(msg + " [text:" + base64.b64encode(text.encode()).decode() + "]", "", [], ev.append)
    return ev


m.track_apply(blk({"do": "track", "id": "k1", "title": "Release 4", "eta": "+3h", "links": {"watches": ["w1"]}}, {"do": "track", "id": "k2", "title": "Emails", "links": {"watches": ["w2"]}},
                  {"do": "track", "id": "k3", "title": "Exam prep", "links": {"watches": ["w3"]}}, {"do": "track", "id": "k4", "title": "Pitch deck", "links": {"watches": ["w4"]}}))
now = lambda: {t["id"]: t for t in m.flow_build()["topics"]}
raw = lambda i: m.TOPICS.all()[i]
ok(m.flow_stamp() == {} and "flow" not in m._cop_tls.__dict__, "off by default: the page's state says nothing of it")
turn("[[t:k2]] The emails ship with the release." + topic("k2", wait="k1", now="Drafts are ready"))
ok(now()["k2"]["wait"] == "topic:k1" and m.flow_build()["gates"][0]["title"] == "Release 4", "the copilot says what a topic waits for", now()["k2"])
turn("[[t:k1]] Later." + blk({"do": "track", "id": "k1", "eta": "+6h"}))
ok(raw("k1")["moved"].startswith("Now ") and now()["k1"]["line"] == raw("k1")["moved"], "a release whose time moved says so by itself", raw("k1")["moved"])
turn("[[t:k1]] Same." + blk({"do": "track", "id": "k1", "eta": "+361m"}))
v0 = raw("k1")["moved_t"]
ok(raw("k1")["moved_t"] == v0, "a minute more is no news")
turn("[[t:k3]] Noted." + topic("k3", personal=True), "exam prep is personal, keep it out")
ok("k3" not in now() and m.flow_build()["personal"] == 1, "personal, on the owner's word: out of the flow")
turn("[[t:k4]] Fine." + topic("k4", focus=True), "the deck is my main thing today")
ok(raw("k4")["focus"] == 1 and raw("k4")["focus_by"] == "you" and "the deck is my main thing today" in raw("k4")["focus_why"], "core focus by a sentence, with the sentence", raw("k4"))
turn("[[t:k4]] Parked." + topic("k4", park=True), "not now with the deck")
ok(now()["k4"]["st"] == "gone" and now()["k4"]["why"] == "parked" and not raw("k4")["focus"], "parked by a sentence, which doesn't bring it straight back", now()["k4"])
turn("[[t:k4]] It has 12 slides.", "how many slides does the deck have?")
ok(now()["k4"]["st"] == "live", "back when they mention it", now()["k4"])
turn("[[t:k4]] x" + topic("k4", focus=True) + topic("k2", park=True) + topic("k2", wait="k99") + topic("k1", wait="k1"), "BATON WAKE w7: automatic update")
sec = m.topics_section(None, None, {})
ok(not raw("k4")["focus"] and now()["k2"]["st"] == "live" and sec.count("said nothing in this turn") == 2, "an automatic turn can't say it for them, and is told so", sec)
ok("no such topic" in sec and "can't wait for itself" in sec, "a wait for nothing real is refused, and said", sec)
ok("waits for Release 4" in sec and "the line ahead, in order: Release 4 (about " in sec and "1 waits for it" in sec, "the copilot sees the flow: it can answer \"status?\"", sec)
turn("[[t:k2]] Sent to 5 people." + topic("k2", news="The first five emails went out", wait=""))
ok(now()["k2"]["line"] == "The first five emails went out" and now()["k2"]["wait"] == "", "news is shown, and a wait can end by its word")
m.track_apply(blk({"do": "track", "id": "k5", "title": "$19 test"}, {"do": "topic", "id": "k5"}))
ok(now()["k5"]["st"] == "said", "a tracker with nothing behind it is only something said")
P0 = m.COP_SYS if hasattr(m, "COP_SYS") else open(os.path.join(BIN, "tokenbaton-board-web")).read()
ok('"wait": "you"' in P0 and '"eta deploy?"' in P0, "the prompt says how")

# ── the owner's taps ──
op = lambda **k: m.topic_op(k)
op(op="flow", on=True)
ok(m.flow_stamp()["flow"] >= 1 and m.TOPICS.pref("flow_t"), "switched on: the page is told how many are new", m.flow_stamp())
for i in range(6, 12):
    m.track_apply(blk({"do": "track", "id": f"k{i}", "title": f"Job {i}", "links": {"watches": [f"w{i}"]}}))
for i in (6, 7, 8, 9):
    op(op="focus", id=f"k{i}", on=True)
m.TOPICS.put("k10", focus=1, focus_by="baton", focus_t=N, focus_why="baton picked it")
r = op(op="focus", id="k11", on=True)
ok(r["out"] == "Job 10" and not raw("k10")["focus"] and raw("k11")["focus"] == 1, "a sixth: baton's pick makes room, and they are told which", r)
op(op="undo", rows=r["undo"])
ok(raw("k10")["focus"] == 1 and raw("k10")["focus_by"] == "baton" and not raw("k11")["focus"], "Undo puts both back", (raw("k10"), raw("k11")))
op(op="focus", id="k10", on=True)
try:
    op(op="focus", id="k11", on=True); ok(False, "five of their own: a sixth is refused")
except ValueError as e:
    ok("all five" in str(e), "five of their own: a sixth is refused")
ok(len(m.flow_public()["focus"]) == 5, "five in core focus")
op(op="focus", id="k10", on=False)
ok(raw("k10")["focus"] == -1, "taken out by them: baton won't pick it from what they wrote before")
r = op(op="park", id="k11"); a = now()["k11"]["st"]; op(op="undo", rows=r["undo"])
ok(a == "gone" and now()["k11"]["st"] == "live", "Drop, and Undo")
op(op="park", id="k11"); op(op="still", id="k11")
ok(now()["k11"]["st"] == "live", "Bring back")
op(op="own", id="k11", on=True); a = "k11" in now(); op(op="own", id="k11", on=False)
ok(not a and "k11" in now(), "personal by a tap, and back")
n = m.flow_stamp()["flow"]; op(op="looked", ids=[t for t in now()])
ok(n and m.flow_stamp()["flow"] == 0, "Seen: nothing is new any more", (n, m.flow_stamp()))
for bad in ({"op": "undo", "rows": [{"id": "zz", "focus": 1}]}, {"op": "focus", "id": "nope", "on": True}, {"op": "flowcop", "cop": "nope"}, {"op": "looked", "ids": ["nope"]}):
    try:
        m.topic_op(bad); ok(False, f"refused: {bad}")
    except ValueError:
        ok(True, f"refused: {bad}")
op(op="focus", id="k9", on=False)
t = op(op="tell", text="Emails are my main focus today")
ok(t["did"].startswith("Emails is core focus") and raw("k2")["focus"] == 1 and "my main focus today" in raw("k2")["focus_why"], "a plain sentence is done at once", t)
op(op="undo", rows=t["undo"]); ok(not raw("k2")["focus"], "…with Undo")
ok(op(op="tell", text="emails is not my focus")["did"].endswith("stays in the flow.") and op(op="tell", text="park the emails")["did"].startswith("Emails is parked") and now()["k2"]["why"] == "parked", "…not my focus, and park")
op(op="still", id="k2")
ok([op(op="tell", text=x) for x in ("is the pitch deck my main focus?", "park job", "make the emails blue", "stop working on the kitchen", "")] == [{}] * 5, "a question, two it could mean, anything else: the copilot reads it")
A = {"key": "exam-f9b2e", "rule": "~/Projects/exam", "name": "Exam"}
m.pcops(lambda val: val.append({**A, "t": 1}))
with m.cop_in(A):
    m.track_apply(blk({"do": "track", "id": "k1", "title": "Mock test", "links": {"watches": ["w1"]}}))
mine = [t["id"] for t in m.flow_build()["topics"] if t["cop"] == A["key"]]
op(op="flowcop", cop=A["key"], on=False)
ok(mine and not [t for t in m.flow_build()["topics"] if t["cop"] == A["key"]] and [c for c in m.flow_public()["cops"] if c["key"] == A["key"]][0]["in"] is False, "a whole copilot can stay out", mine)

# ── what they said ──
f = m.flow_said_find("deck slides")
ok(f["said"] and f["said"][0]["id"] == "k4" and "how many slides" in f["said"][0]["text"], "search finds their words and the topic they went to", f)
ok(m.flow_said_find("PITCH main")["said"][0]["id"] == "k4", "…also by the topic's title")
m.askstore.capture(m.ASKS, "make a youtube video for me to record", {"kind": "copilot", "cop": ""}, "copilot")
f = m.flow_said_find("youtube")
ok(f["said"][0]["id"] == "" and f["said"][0]["state"] == "doing", "one that never became a topic says so", f)
ok(not m.flow_said_find("exam prep personal")["said"] and not m.flow_said_find("  ")["said"], "a personal topic's words stay out")

# ── away and back ──
wr = lambda t, **k: open(m.HERE_F, "w").write(json.dumps({"t": t, **k}))
os.path.exists(m.HERE_F) and os.remove(m.HERE_F)
ok(m.owner_here(N) == 0, "the first sign of them ever is no return")
ok(m.owner_here(N + 2 * H) == 0 and m.owner_here(N + 4 * H) == 0, "under 3 hours isn't away")
ok(m.owner_here(N + 4 * H + 3 * H) == N + 4 * H and json.load(open(m.HERE_F))["away"] == [N + 4 * H, N + 7 * H], "3 hours: they were away, since then")
ok(m.owner_here(N + 7 * H + 60) == 0, "said once: a second device doesn't open it again")
wr(time.time() - 5 * H)
m._owner_at["%1"] = time.time() - H
ok(op(op="back")["away"] == 0, "typing in a session is being here")
m._owner_at.clear(); wr(time.time() - 5 * H)
ok(op(op="back")["away"] > 0, "back after 5 hours: the page is told to open it")
op(op="flow", on=False); wr(time.time() - 5 * H)
ok(op(op="back")["away"] == 0 and m.flow_stamp() == {}, "switched off: never")
ok("/api/topic" not in m.HERE_PATHS and {"/api/send", "/api/copilot"} <= m.HERE_PATHS, "what counts as a sign of them")

m.TOPICS.tx = lambda fn: 1 / 0
m.flow_said(["k1"]); m.flow_moved("k1", 1, 2, 3)
ok(True, "a store that fails never costs a reply")
print("\nALL PASS" if not fails else f"\n{fails} FAILED")
sys.exit(1 if fails else 0)
