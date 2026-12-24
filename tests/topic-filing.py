#!/usr/bin/env python3
"""Topics (bin/topics.py and its hooks in tokenbaton-board-web): markers never reach a page, each paragraph is filed by the
first rule that applies, briefs and answers outlive a context reset, and whole turns with a stand-in copilot. No server, no
network.   python3 tests/topic-filing.py"""
import base64, importlib.machinery, importlib.util, json, os, random, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]
sys.dont_write_bytecode = True
BIN = os.path.realpath(os.path.join(HERE, "..", "bin"))
T = tempfile.mkdtemp(prefix="topics-")
os.environ.update(TOKENBATON_HOME=os.path.join(T, "home"), TOKENBATON_COPILOT_HOME=os.path.join(T, "copilot"), TOKENBATON_BOARD_TEST="1",
                  TOKENBATON_TMUX_SOCKET="topics-none", TOKENBATON_BOARD_AUTOLABEL="0", TOKENBATON_COP_FAKE=os.path.join(HERE, "tray", "fake-cop.py"))
os.makedirs(os.path.join(T, "home", "panes"))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(BIN, "tokenbaton-board-web"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
tp = m.topics
fails = 0


def ok(cond, name, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({str(detail)[:700]})" if not cond and detail != "" else ""), flush=True)
    fails += not cond


blk = lambda *a: "\n".join("```baton-action\n" + json.dumps(x) + "\n```" for x in a)
known = {"k1", "k2", "k3"}
res = lambda i: i if i in known else ""
brief = lambda ps: [(p["topic"], p["how"], p["text"]) for p in ps]

# ── markers out of the text, however the stream cuts it ──
S = tp.strip
ok(S("[[t:k1]] Build is green.\n\n[[t:k2]] Waiting.") == "Build is green.\n\nWaiting.", "a marker and its space go")
ok(S("[[t:k1]]\nBuild is green.") == "Build is green.", "a marker alone on its line takes the line")
ok(S("A [[t:k1]]\n\nB") == "A \n\nB", "one at a line's end keeps the paragraph break")
ok(S("[[c:279e31908d]] [[q:q17]] [[prompt:%252]] [x] [[ a[[t") == "[[c:279e31908d]] [[q:q17]] [[prompt:%252]] [x] [[ a[[t", "other references and brackets stay")
ok(S("[[t:way-too-long-for-an-id-of-a-tracker]] x") == "[[t:way-too-long-for-an-id-of-a-tracker]] x" and S("[[t:]] x") == "[[t:]] x", "what is no marker stays")
sample = "[[t:k1]] One [[c:ab]].\n\n[[t:p9b2e-k50]]\nTwo [[t:none]] three [[ and [[t: four\n\n" + blk({"do": "send", "to": "%1", "text": "see [[q:q1]]"}) + "\n[[t:k2]]"
rnd, bad, leak = random.Random(7), 0, 0
for _ in range(3000):
    st, i, out = tp.Strip(), 0, []
    while i < len(sample):
        n = rnd.choice((1, 1, 2, 3, 5, 9, 40))
        out.append(st.feed(sample[i:i + n])); i += n
        leak += "[[t:k" in "".join(out) or "[[t:p" in "".join(out) or "".join(out).endswith("[[t:") and "[[t: f" not in sample[:i + 2]
    bad += "".join(out) + st.feed("", True) != S(sample)
ok(not bad, "3000 random cuts: the same text as in one piece", bad)
ok(not leak, "…and at no moment a marker or half of one", leak)
got = []
em = tp.streamer(got.append)
for ev in ({"t": "delta", "text": "[[t:"}, {"t": "delta", "text": "k1]] Hel"}, {"t": "delta", "text": "lo ["}, {"t": "tool", "name": "x"}, {"t": "delta", "text": "[[t:k2]]"}, {"t": "flush"}, {"t": "round"}):
    em(ev)
ok(got == [{"t": "delta", "text": "Hel"}, {"t": "delta", "text": "lo "}, {"t": "delta", "text": "["}, {"t": "tool", "name": "x"}, {"t": "round"}], "events keep their order; nothing is held back past a tool call", got)

# ── what each marker covers ──
P = tp.pieces("Hi.\n\n[[t:k1]] A.\n\nStill A.\n\n[[t:k2]] B. [[t:k3]] C.\n\n[[t:none]] Bye.\n\n[[t:zz]] Lost.", res)
ok(brief(P) == [("", "", "Hi."), ("k1", "marker", "A.\n\nStill A."), ("k2", "marker", "B."), ("k3", "marker", "C."), ("", "marker", "Bye."), ("", "", "Lost.")], "a marker holds until the next", brief(P))
ok(P[-1]["bad"] == "zz", "an unknown topic is no topic, and said so")
P = tp.pieces("[[t:k1]] Pick one.\n" + blk({"do": "ask", "id": "q1", "title": "Which?"}) + "\n[[t:k2]]\n" + blk({"do": "send", "to": "%1", "text": "quote [[t:k3]] here"}), res)
ok([(p["topic"], p["text"], [b["do"] for b in p["blocks"]]) for p in P] == [("k1", "Pick one.", ["ask"]), ("k2", "", ["send"])], "blocks belong to the marker above; a marker inside one is not read", P)
ok(tp.pieces("", res) == [] and tp.pieces("[[t:k1]]", res) == [], "nothing said, nothing filed")

# ── the rules, in order ──
info = lambda i: ("Title " + i, "")
E = lambda raw, **k: [(e["kind"], e["topic"], e["how"], e["text"]) for e in tp.entries(raw, res, info, **k)]
ok(E("[[t:k1]] A.\n\n[[t:k2]] B.", wake=True, links={"k3"}) == [("update", "k1", "marker", "A."), ("update", "k2", "marker", "B.")], "1. the marker wins over the links")
ok(E("A.\n\n[[t:k2]] B.", msg="hm?", thread="k1") == [("you", "k1", "thread", "hm?"), ("reply", "k1", "thread", "A."), ("reply", "k2", "marker", "B.")], "2. the topic written in, for unmarked text")
ok(E("A.", wake=True, links={"k3"}) == [("update", "k3", "link", "A.")], "3. an update whose events have one topic")
ok(E("A.", wake=True, links={"k3", "k1"}) == [("update", "", "none", "A.")] and E("A.", wake=True) == [("update", "", "none", "A.")], "4. two topics or none: not filed, no guess")
ok(E("A.", msg="hi", links={"k3"}) == [("you", "", "none", "hi"), ("reply", "", "none", "A.")], "links never file a reply to the owner")
ok(E("[[t:none]] Fine.", wake=True, links={"k3"}) == [("update", "", "marker", "Fine.")], "[[t:none]] is an answer, not a gap for the links")
ok(E("[[t:k1]] A.\n\n[[t:k2]] B.", msg="both?")[:2] == [("you", "k1", "marker", "both?"), ("you", "k2", "marker", "both?")], "the owner's message goes to every topic its reply names")
D = tp.entries("[[t:k1]] Pick.\n" + blk({"do": "ask", "id": "q1", "title": "Which one?"}, {"do": "ask", "id": "a12", "state": "waiting", "title": "x"}, {"do": "ask", "id": "a3", "state": "done"}), res, info, qid=lambda q: "p-" + q)
ok([(e["kind"], e["topic"], e["text"], e.get("q")) for e in D] == [("reply", "k1", "Pick.", None), ("decision", "k1", "Which one?", "p-q1")], "a question is filed with its reply; a ledger update is no question", D)

# ── the store ──
db = os.path.join(T, "s", "topics.db")
s = tp.Store(db)
now = time.time()
ent = lambda topic, text, **k: {"topic": topic, "title": "Title " + topic if topic else "", "tcop": "", "cop": "", "kind": "update", "how": "marker" if topic else "none", "text": text, **k}
ok(s.file("t1", [ent("k1", "one"), ent("", "two")]) == 2 and s.file("t1", [ent("k1", "one")]) == 0, "a turn is filed once")
ok(oct(os.stat(db).st_mode)[-3:] == "600", "only its owner can read the file")
ts = [threading.Thread(target=lambda a=a: [s.file(f"{a}-{i}", [ent("k2", f"{a} {i}"), ent("k3", "x")]) for i in range(40)]) for a in "abcd"]
[t.start() for t in ts]; [t.join() for t in ts]
ok(len(s.rows("SELECT * FROM msgs WHERE topic = 'k2'")) == 160, "four copilots filing at once lose nothing")
s2 = tp.Store(db)
ok(s2.all()["k1"]["title"] == "Title k1" and len(s2.rows("SELECT * FROM msgs")) == 322, "it is all there after a restart")
s.brief("k1", "CI is green", "skip the canary?")
s.brief("k1", now_="Deploying")
r = s.all()["k1"]
ok((r["now"], r["open"]) == ("Deploying", "skip the canary?"), "a brief's lines change one by one", r)
s.brief("k1", open_="")
s.brief("k9", now_="word " * 100)
ok(s.all()["k1"]["open"] == "" and len(s.all()["k9"]["now"]) <= tp.SAY_MAX and s.all()["k9"]["now"].endswith("…"), "'' clears one; a long one is cut")
s.file("t2", [ent("k1", "Which one?", kind="decision", q="q1")], t=now - 50)
ok(s.answer("q1", "the blue one", now - 40) == "k1" and s.answer("q1", "the blue one", now - 39) == "k1", "an answer finds its question's topic")
ok([(d["title"], d["text"]) for d in s.decided("k1")] == [("Which one?", "the blue one")], "and is kept once, in the owner's words")
ok(s.answer("q404", "x") == "" and s.answer("q1", "") == "", "an answer to a question that was never filed changes nothing")
s.file("t3", [ent("k1", "Which now?", kind="decision", q="q1")], t=now - 30)
s.answer("q1", "the blue one", now - 20)
ok(len(s.decided("k1")) == 2, "the same id asked again later is a new decision")
for i in range(30):
    s.file(f"m{i}", [ent("k1", f"Q{i}", kind="decision", q=f"m{i}")]); s.answer(f"m{i}", "yes")
ok(len(s.rows("SELECT * FROM decided WHERE topic = 'k1'")) == tp.DECIDED_KEEP and s.decided("k1", 5)[-1]["title"] == "Q29", "the newest 20 answers are kept, the last five shown")
s.tx(lambda c: c.execute("UPDATE topics SET parent = 'k2' WHERE id = 'k1'"))
ok(s.root("k1") == "k2" and s.decided("k2", 1)[0]["title"] == "Q29", "a topic grouped into another shows its answers there")
s.tx(lambda c: c.execute("UPDATE topics SET parent = 'k1' WHERE id = 'k2'"))
ok(s.root("k1") in ("k1", "k2"), "a loop in the file never hangs")
s.tx(lambda c: c.execute("UPDATE topics SET parent = ''"))
try:
    s.tx(lambda c: (c.execute("DELETE FROM msgs"), 1 / 0))
except ZeroDivisionError:
    pass
ok(len(s.rows("SELECT * FROM msgs")) > 300, "a change that fails halfway changes nothing")
p = tp.Store(os.path.join(T, "s", "old.db"))
p.pruned = now
p.file("old", [ent("k1", "old")], t=now - 31 * 86400); p.file("new", [ent("k2", "new")], t=now)
p.file("old2", [ent("k3", "old")], t=now - 31 * 86400); p.tx(lambda c: c.execute("UPDATE topics SET pin = 1 WHERE id = 'k3'"))
p.prune(now)
ok([x["text"] for x in p.rows("SELECT text FROM msgs")] == ["new"] and set(p.all()) == {"k2", "k3"}, "after 30 days a message goes, and a topic with nothing left, unless it is pinned", p.all().keys())
ok(p.stats(24, now)["n"] == 1 and p.stats(24, now)["unfiled"] == 0, "stats count the last day")
p.file("n1", [ent("", "lost"), ent("", "q", kind="decision"), ent("k2", "", kind="reply")], t=now)
ok(p.stats(24, now) == {"n": 2, "by": {"marker": 1, "none": 1}, "unfiled": 0.5}, "…of what was said, by how it was filed", p.stats(24, now))
for cmd, want in (("stats", '"unfiled": 0.5'), ("sample", "k2 “Title k2”")):
    out = subprocess.run([sys.executable, os.path.join(BIN, "topics.py"), cmd, p.path], capture_output=True, text=True)
    ok(want in out.stdout and not out.returncode, f"topics.py {cmd} works from a shell", out)

# ── whole turns, with the stand-in copilot ──
A = {"key": "app-f9b2e", "rule": "~/Projects/app", "name": "App"}
m.pcops(lambda v: v.append(dict(A, t=now)))
m.track_apply(blk({"do": "track", "id": "k1", "title": "Deploy"}, {"do": "track", "id": "k2", "title": "Billing", "links": {"tasks": ["t5"]}}))
with m.cop_in(A):
    m.track_apply(blk({"do": "track", "id": "k1", "title": "App login"}))


def turn(text, msg="hello", ctx=None, evs=None):
    ev = []
    with m.cop_in(ctx):
        m._cop_tls.wake_evs = evs
        m.cop_turn(msg + " [text:" + base64.b64encode(text.encode()).decode() + "]", "", [], ev.append)
        m._cop_tls.wake_evs = None
    return ev


rows = lambda **k: [r for r in m.TOPICS.rows("SELECT * FROM msgs ORDER BY id") if all(r[a] == b for a, b in k.items())]
ev = turn("[[t:k1]] Shipping tonight.\n\n[[t:k2]]\nInvoices are right.\n" + blk({"do": "ask", "id": "q1", "title": "Refund them?", "options": ["Yes", "No"]}, {"do": "topic", "id": "k2", "now": "Invoices are right", "open": "refunds"}))
seen = "".join(e.get("text", "") for e in ev if e["t"] == "delta")
done = next(e for e in ev if e["t"] == "done")
ok("[[t:" not in json.dumps(ev) and "Shipping tonight." in seen and "Shipping tonight." in done["text"], "a turn's events carry the text and no marker", seen)
ok([(r["topic"], r["kind"], r["text"][:20]) for r in rows()][1:] == [("k2", "you", rows()[1]["text"][:20]), ("k1", "reply", "Shipping tonight."), ("k2", "reply", "Invoices are right."), ("k2", "decision", "Refund them?")], "its parts are filed", rows())
ok(m.TOPICS.all()["k2"]["now"] == "Invoices are right" and not any(c.get("do") == "topic" for c in done["actions"]), "a topic block sets the brief, no card")
ok("[[t:" not in open(m.COP_LOG).read(), "the log has no marker")
turn("[[t:k2]] Done, refunding.", "ANSWER [q1] Refund them?: Yes, but only this month")
ok([(d["title"], d["text"].split(" [text")[0]) for d in m.TOPICS.decided("k2")] == [("Refund them?", "Yes, but only this month")], "the owner's answer is in the brief", m.TOPICS.decided("k2"))
ok(not [r for r in rows(kind="you") if "ANSWER" in r["text"]], "…and isn't filed a second time as a message")
turn("Answered: it's fine.", "BATON WAKE w7: automatic update", evs=[{"id": "%9", "kind": "task", "task": "t5"}])
ok(rows()[-1]["topic"] == "k2" and rows()[-1]["how"] == "link" and rows()[-1]["kind"] == "update", "an unmarked update goes to its task's topic", rows()[-1])
turn("[[t:k1]] Login works.\n\n[[t:k77]] What?", ctx=A)
ok([(r["topic"], r["how"]) for r in rows(kind="reply")][-2:] == [("p9b2e-k1", "marker"), ("", "none")], "a project copilot's k1 is its own; an unknown one is not filed", rows()[-2:])
ok(m.TOPICS.all()["p9b2e-k1"]["cop"] == A["key"], "its topic knows its copilot")
with m.cop_in(A):
    m.topic_apply(blk({"do": "topic", "id": "k77", "now": "x"}, {"do": "topic", "id": "k1"}))
    nx = {}
    sec = m.topics_section(lambda k: k.get("cop") == A["key"], None, nx)
    again = m.topics_section(lambda k: k.get("cop") == A["key"], nx, {})
ok("FAILED: topic k77" in sec and "FAILED: topic k1 not updated: nothing to change" in sec and "FAILED" not in again, "a refused block is told once", sec)
ok('- p9b2e-k1 "App login" · no brief yet' in sec and "k2" not in sec.replace("k77", ""), "a project copilot's TOPICS are its own")
ok(again.startswith("TOPICS: unchanged"), "and only what changed the next time", again)
snap = m.cop_snapshot()
ok('- k2 "Billing" · now (' in snap and "the user decided: Refund them? → Yes, but only this month" in snap, "after a reset the snapshot has the briefs", snap[-1500:])
ok(dict(m.cop_sections(snap)).get("topics", 0) > 50, "its size is counted", m.cop_sections(snap))
m.track_apply(blk({"do": "untrack", "id": "k2"}))
turn("[[t:k2]] One more thing.")
ok(rows()[-1]["topic"] == "k2" and m.topic_info("k2")[0] == "Billing", "a topic outlives its tracker, name and all")
m._conv.clear()
c = m.cop_conv("x", [{"k": "you", "t": "BATON SNAPSHOT\n---\nUSER: hi"}, {"k": "ai", "t": "[[t:k1]] Hello.\n\n[[t:k2]] There."}], object())
ok(c["out"][-1]["t"] == "Hello.\n\nThere.", "a reloaded chat has no marker")

# ── the list and a thread, as the page asks for them ──
L = m.topics_public()
by = {t["id"]: t for t in L["topics"]}
ok(by["k1"]["new"] and by["k1"]["live"] and by["k1"]["last"]["kind"] == "reply" and not by["k2"]["live"], "the list: what is new, open or done, the last line", by)
ok(by["p9b2e-k1"]["cop"] == A["key"] and by["k2"]["title"] == "Billing" and L["unfiled"], "each with its copilot; an untracked one keeps its name; what isn't filed has a row", L)
m.topic_op({"op": "seen", "id": "k1"})
ok({t["id"]: t for t in m.topics_public()["topics"]}["k1"]["new"] == 0, "looked at: nothing new")
T = m.topic_public("k2")
q = next(x for x in T["msgs"] if x["kind"] == "decision")
ok(q["ans"].startswith("Yes, but only this month") and [x["id"] for x in T["msgs"]] == sorted(x["id"] for x in T["msgs"]) and not T["more"], "a thread: oldest first, a question with its answer", T)
turn("[[t:k1]] Which way?\n" + blk({"do": "ask", "id": "q2", "title": "Which way?", "options": ["A", "B"]}))
h = {t["id"]: t for t in m.topics_public()["topics"]}["k1"]
ok(h["need"] and h["qs"] == ["q2"], "a topic with an open question waits on the owner", h)
v = m.TOPICS.ver
m.topic_op({"op": "move", "id": "k1", "msg": q["id"]})
ok(m.TOPICS.ver > v and not any(x["q"] == "q1" for x in m.topic_public("k2")["msgs"]) and next(x for x in m.topic_public("k1")["msgs"] if x["q"] == "q1")["ans"], "a question moves with its answer")
lost = rows(kind="reply", topic="")[-1]
u = m.TOPICS.unfiled()
m.topic_op({"op": "move", "id": "k1", "msg": lost["id"]})
ok(rows(id=lost["id"])[0]["was"] == "" and m.TOPICS.unfiled() == u, "moving one by hand doesn't make the filing look better", (u, m.TOPICS.unfiled()))
for bad in ({"op": "move", "id": "k99", "msg": lost["id"]}, {"op": "move", "id": "k1", "msg": 10 ** 9}, {"op": "seen", "id": ""}, {"op": "drop", "id": "k1"}):
    try:
        m.topic_op(bad); ok(False, f"refused: {bad}")
    except ValueError:
        ok(True, f"refused: {bad}")
ok("/api/topic" in m.TYPING, "only the owner's browser may move or mark")
many = m.topics.Store(os.path.join(os.path.dirname(m.TOPICS.path), "many.db"))
for i in range(130):
    many.file(f"t{i}", [ent("k1", str(i))], t=1000 + i)
a, more = many.thread(["k1"]); b, more2 = many.thread(["k1"], a[0]["id"]); c, more3 = many.thread(["k1"], b[0]["id"])
ok([x["text"] for x in c + b + a] == [str(i) for i in range(130)] and (more, more2, more3) == (True, True, False), "older messages come 60 at a time, none lost or twice")

# ── pin, merge, and the copilot's own grouping ──
def says(fn, *a):
    try:
        fn(*a)
    except ValueError as e:
        return str(e)
    return ""


g = m.topics.Store(os.path.join(os.path.dirname(m.TOPICS.path), "group.db"))
who = lambda i: (f"Title {i}", "garden" if i == "k9" else "")
for i in range(1, 10):
    g.file(f"g{i}", [ent(f"k{i}", f"about {i}")])
g.group("k2", "k1", "copilot", who)
ok(g.root("k2") == "k1" and [x["topic"] for x in g.thread(g.under("k1"))[0]] == ["k1", "k2"], "grouped: shown together, each message still its own topic's")
g.group("k3", "k2", "copilot", who)
ok(g.all()["k3"]["parent"] == "k1", "into a grouped one: into the topic it shows in")
ok("already" in says(g.group, "k1", "k2", "you", who), "no loops")
g.ungroup("k2")
ok(g.root("k2") == "k2" and "took these two apart" in says(g.group, "k2", "k1", "copilot", who) and "took these two apart" in says(g.group, "k1", "k2", "copilot", who), "undone: the copilot can't do it again, either way round")
g.group("k2", "k1", "you", who); g.ungroup("k2", "you"); g.group("k2", "k1", "you", who)
ok(g.root("k2") == "k1", "the owner always can")
ok("merged it" in says(g.ungroup, "k2", "copilot") and "merged it" in says(g.group, "k2", "k4", "copilot", who) and "merged it" in says(g.group, "k1", "k4", "copilot", who), "what the owner merged the copilot leaves alone")
g.pin("k5", True)
ok("pinned" in says(g.group, "k5", "k4", "copilot", who) and "pinned" in says(g.group, "k4", "k5", "copilot", who), "and what they pinned")
ok("different copilots" in says(g.group, "k9", "k4", "copilot", who), "two copilots' topics don't mix")
g.group("k6", "k4", "copilot", who); g.keep("k6")
ok("merged it" in says(g.ungroup, "k6", "copilot"), "Keep makes it the owner's")

m.track_apply(blk({"do": "track", "id": "k3", "title": "Deploy checks"}, {"do": "track", "id": "k4", "title": "Deploy docs"}))
turn("[[t:k3]] Checks run.\n" + blk({"do": "topic", "id": "k3", "into": "k1"}, {"do": "topic", "id": "k3", "now": "Checks are green"}))
h = {t["id"]: t for t in m.topics_public()["topics"]}
ok("k3" not in h and h["k1"]["kids"] == [{"id": "k3", "title": "Deploy checks", "by": "copilot"}] and h["k1"]["now"] == "Checks are green", "a copilot's block groups; the brief is the shown topic's", h["k1"])
ok('- k1 "Deploy" (with k3) · ' in m.topics_section(None, None, {}), "its snapshot says what is in it")
turn("[[t:k3]] Still green.")
ok(rows()[-1]["topic"] == "k3" and m.topic_public("k3")["id"] == "k1", "the old marker still works, and the old id opens the topic it shows in")
m.topic_op({"op": "apart", "id": "k3"})
turn("[[t:k3]] Again." + blk({"do": "topic", "id": "k3", "into": "k1"}))
ok("took these two apart" in m.topics_section(None, None, {}) and m.TOPICS.root("k3") == "k3", "after Undo the copilot is told no")
with m.cop_in(A):
    m.topic_apply(blk({"do": "topic", "id": "k4", "into": "k1"}))
    ok("FAILED" in m.topics_section(lambda k: k.get("cop") == A["key"], None, {}) and m.TOPICS.root("k4") == "k4", "a project copilot can't group Main's topics")
m.topic_op({"op": "merge", "id": "k4", "into": "k3"}); m.topic_op({"op": "pin", "id": "k3", "on": True})
h = {t["id"]: t for t in m.topics_public()["topics"]}
ok(h["k3"]["pin"] and h["k3"]["kids"][0]["by"] == "you" and "k4" not in h, "the owner's merge and pin", h["k3"])

# ── updates as one line each ──
turn("[[t:k1]] It is live.\n\n[[t:k3]] Checks passed.", "BATON WAKE w21: automatic update", evs=[])
turn("[[t:k1]] Fine.\n\n[[t:none]] And something else.", "BATON WAKE w22: automatic update", evs=[])
turn("[[t:k4]] Docs too.", "BATON WAKE w23: automatic update", evs=[])
U = m.topic_updates()
ok(U[21] == [["k1", "Deploy", "It is live."], ["k3", "Deploy checks", "Checks passed."]], "an update: its topics with their first words", U)
ok(22 not in U, "one with a part in no topic is shown whole")
ok(U[23][0][:2] == ["k3", "Deploy checks"], "one in a merged topic opens the topic it shows in", U[23])
short = lambda on=True: says(m.topic_op, {"op": "short", "on": on})
ok("no check by hand yet" in short() and not m.TOPICS.pref("short"), "off, and refused without a check")
chk = lambda *a: subprocess.run([sys.executable, os.path.join(BIN, "topics.py"), "check", m.TOPICS.path, *map(str, a)], capture_output=True, text=True)
ok("only 20 paragraphs" in chk(19, 20).stdout and "only 20" in short(), "refused after a small check")
ok("44 of 50 were filed right" in chk(44, 50).stdout and "44 of 50" in short(), "refused at 44 of 50")
chk(45, 50)
m.TOPICS.file("lost", [ent("", "x", kind="update", how="none")] * 4, t=time.time())
ok("isn't filed, 10% at most" in short(), "refused while too much isn't filed", (short(), m.TOPICS.stats()))
for i in range(80):
    m.TOPICS.file(f"fill{i}", [ent("k1", "x", kind="update")], t=time.time())
ok(short() == "" and m.TOPICS.pref("short") and m.topics_public()["short"], "allowed at 45 of 50 with at most 1 in 10 unfiled", m.TOPICS.stats())
ok(short(False) == "" and not m.TOPICS.pref("short"), "and off again at any time")
ok(chk("x", 50).returncode and chk(3).returncode, "a check needs two numbers")

# ── the tray's items, each with its topic; the old views' setting ──
TRAY = {"items": [{"id": "q:q2", "q": "q2", "to": "%77"}, {"id": "a", "card": {"do": "new", "track": "k4"}}, {"id": "b", "to": "%77", "card": {"do": "send", "to": "%77"}},
                  {"id": "c", "to": "%78"}, {"id": "d", "to": "%79"}, {"id": "e", "q": "q404", "to": "%77"}], "later": [{"id": "f", "to": "%77"}], "n": 6}
m.track_apply(blk({"do": "track", "id": "k5", "title": "Pumps"}, {"do": "track", "id": "k6", "title": "Pipes"}))
def tie(d):
    for k in d["trackers"]:
        if k["id"] in ("k5", "k6"):
            k.setdefault("links", {})["sessions"] = ["%77", "%78"] if k["id"] == "k5" else ["%78"]
m.trackers(tie)
V = m.dec_topics(TRAY)
got = {x["id"]: x.get("topic") for x in V["items"] + V["later"]}
ok(got["q:q2"] == ["k1", "Deploy"], "a question links to where it is filed, not to its session's topic", got)
ok(got["a"] == ["k3", "Deploy checks"], "a card to its tracker's topic, the one that shows it", got)
ok(got["b"] == got["f"] == ["k5", "Pumps"], "else to the one topic its session has, snoozed or not", got)
ok(got["c"] is got["d"] is got["e"] is None, "two topics, none, or a question not filed: no link, no guess", got)
ok(V["n"] == 6 and "topic" not in TRAY["items"][0], "the tray itself is unchanged")
ok(m.dec_topics(TRAY) is V, "worked out once")
m.topic_op({"op": "apart", "id": "k4"})
ok({x["id"]: x.get("topic") for x in m.dec_topics(TRAY)["items"]}["a"] == ["k4", "Deploy docs"], "and again when a topic changed")
real, m.TOPICS.all = m.TOPICS.all, lambda: 1 / 0
m.TOPICS.ver += 1
ok(m.dec_topics(TRAY) is TRAY, "a store that fails never costs the tray")
m.TOPICS.all = real
ok(m.topics_public()["old"] is False, "the old views are hidden unless asked for")
m.topic_op({"op": "old", "on": True})
ok(m.topics_public()["old"] and m.topics.Store(m.TOPICS.path).pref("old"), "shown again, and kept")
m.topic_op({"op": "old", "on": False})

# ── written in a topic ──
said = []
real_prompt = m.cop_prompt
m.cop_prompt = lambda *a, **k: (said.append(real_prompt(*a, **k)), said[-1])[1]
ev = []
m.cop_turn("how far? [text:" + base64.b64encode(b"Nearly there.\n\n[[t:k2]] And invoices too.").decode() + "]", "", [], ev.append, topic="k1")
m.cop_prompt = real_prompt
ok([(r["topic"], r["kind"], r["how"]) for r in rows()][-3:] == [("k1", "you", "thread"), ("k1", "reply", "thread"), ("k2", "reply", "marker")], "a message in a topic is filed there, and so is the unmarked answer", rows()[-3:])
p1 = said[0][0]
ok('TOPIC THREAD: the user wrote the message below inside the topic k1 "Deploy"' in p1 and "the thread's last messages" in p1 and p1.index("TOPIC THREAD") < p1.rindex("USER: "), "the copilot is told which, with its brief and last messages", p1[-1500:])
ok("TOPIC THREAD" not in m.cop_prompt("hi", "", (), None)[0], "and not otherwise")

real, m.TOPICS.file = m.TOPICS.file, lambda *a, **k: 1 / 0
ok(any(e["t"] == "done" for e in turn("[[t:k1]] Still here.")), "a store that fails never costs a reply")
m.TOPICS.file = real
ok("[[t:k1]]" in m.COP_SYSTEM and '"do": "topic"' in m.COP_SYSTEM, "the prompt says how")

print("\n" + ("ALL PASS" if not fails else f"{fails} FAILED"))
sys.exit(1 if fails else 0)
