#!/usr/bin/env python3
"""a card runs once (2026-12-11 18:28: one approval started the same session three times): every card has a run-once
   id; however many pages, tabs, retries, approve-alls or automatic approvals ask to run it, at the same moment or
   later, one run happens and the rest get its result. A failed run gives the id back; a restart remembers what ran.
   python3 tests/card-once.py"""
import importlib.machinery, importlib.util, json, os, sys, tempfile, threading, time

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-once-test-")    # never the real state dir
os.environ.pop("TOKENBATON_BOARD_TEST", None)
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def together(n, fn):
    """n calls of fn() released at the same instant; their results (or exceptions) in order"""
    gate, out = threading.Barrier(n), [None] * n

    def one(i):
        gate.wait()
        try:
            out[i] = fn()
        except Exception as ex:          # noqa: BLE001
            out[i] = ex
    th = [threading.Thread(target=one, args=(i,)) for i in range(n)]
    for t in th:
        t.start()
    for t in th:
        t.join(30)
    return out


def reset():
    with bw._claims_lock:
        bw._claims.clear()
        bw._claims_loaded[0] = False


# (1) the same approval 5 times at once: one run, five answers with its result
runs = []


def start(req, cop=None):                 # stands in for starting a Claude session: slow, like under load
    runs.append(req.get("name"))
    time.sleep(0.3)
    return {"id": f"%{900 + len(runs)}"}


bw.start_session = start
bw.sessions_stale = lambda: None
res = together(5, lambda: bw.card_run_once("t1.0", lambda: bw.batch_card({"do": "new", "name": "Detect sub-agent prompts"})))
check("5 concurrent runs of one card: 1 session started", len(runs) == 1, runs)
check("…all 5 get the first run's result", all(isinstance(r, tuple) and r[0].get("id") == "%901" for r in res), res)
check("…4 of them are marked as already run", sum(r[1] for r in res) == 4, [r[1] for r in res])
r, dup = bw.card_run_once("t1.0", lambda: bw.batch_card({"do": "new", "name": "x"}))
check("a later run of it: nothing again, the first result", len(runs) == 1 and dup and r["id"] == "%901", (runs, r, dup))

# (2) approve-all 5 times at once (two pages, tabs, a retry after a slow answer): one run per card
runs.clear()
card = {"do": "new", "name": "Agent-ready ad creative vision", "cid": "t2.3", "dir": "~/p", "prompt": "p"}
emitted = []
lock = threading.Lock()


def emit(o):
    with lock:
        emitted.append(o)


together(5, lambda: bw.batch_run([{**card, "i": 0, "bid": f"page-{time.time_ns()}", "card": dict(card)}], emit))
check("approve-all of one 'new' card from 5 requests at once (each its own page bid): 1 session", len(runs) == 1, runs)
check("…the other 4 answer dup with the first session's id",
      sum(1 for e in emitted if e.get("dup") and e.get("id") == "%901") == 4 and sum(1 for e in emitted if not e.get("dup")) == 1, emitted)

# (3) every path at once: a click (single endpoint), approve-all, the tray, a learned approval on the server
runs.clear()
c3 = {"do": "new", "name": "mixed", "cid": "t3.0"}
paths = [lambda: bw.card_run_once(bw.card_cid(c3), lambda: bw.batch_card(c3)),                          # /api/new from a click
         lambda: bw.batch_run([{**c3, "i": 0, "bid": "a", "card": c3}], emit),                          # approve-all
         lambda: bw.batch_run([{**c3, "i": 0, "bid": "b", "card": dict(c3)}], emit),                    # the tray's approve
         lambda: bw.card_run_once(bw.card_cid({**c3, "wake": 77, "wi": 0}, 77, 0), lambda: bw.batch_card(c3)),   # learned run
         lambda: bw.card_run_once(bw.card_cid(c3), lambda: bw.batch_card(c3))]                          # the countdown
gate, outs = threading.Barrier(5), []
th = [threading.Thread(target=lambda f=f: (gate.wait(), outs.append(f()))) for f in paths]
for t in th:
    t.start()
for t in th:
    t.join(30)
check("click + approve-all + tray + learned approval + countdown, at once: 1 session", len(runs) == 1, runs)

# (4) send / key / exit cards through the single endpoints' runner
sent = []
bw.find = lambda pid: bw.board.Sess(id=pid, state="ask", since=None, body=[], draft="", suggest="")
def fake_type(pid, text, enter, done=None, s=None, **kw):
    sent.append((pid, text, enter))
    if done:
        done(None)  # type_wait waits for the submission acknowledgement


bw.type_soon = fake_type
bw.cop_task_add = bw.auto_touch = bw.auto_grant = bw.beh_log = bw.touch_note = bw.kick = lambda *a, **k: None
keys = []
bw.board.tmux = lambda *a: keys.append(a) if a and a[0] == "send-keys" else ""
for path, req, got in (("/api/send", {"id": "%5", "text": "go on", "cid": "t4.0"}, sent),
                       ("/api/key", {"id": "%5", "key": "1", "cid": "t4.1"}, keys)):
    got.clear()
    s = bw.find("%5")
    out = together(5, lambda: bw.card_run_once(bw.card_cid(req), lambda: {"done": bw.card_act(path, "%5", s, req)}))
    check(f"{path} card 5 times at once: done once", len(got) == 1, got)
    check(f"…every caller gets '{out[0][0]['done']}'", all(o[0]["done"] == out[0][0]["done"] for o in out), out)
exits = []
bw.exit_session = lambda pid: exits.append(pid) or "sent /exit"
out = together(5, lambda: bw.card_run_once("t4.2", lambda: {"done": bw.exit_session("%5")}))
check("an exit card 5 times at once: /exit once", exits == ["%5"], exits)

# (5) goal cards: spawn and spawn_many run once
spawned = []
bw.goal_run = lambda c, manual=False: spawned.append(c["do"]) or time.sleep(0.2) or "started %77"
for do in ("spawn", "spawn_many"):
    spawned.clear()
    c = {"do": do, "goal": "g1", "cid": f"t5.{do}"}
    together(5, lambda: bw.card_run_once(bw.card_cid(c), lambda: bw.goal_run(c, manual=True)))
    check(f"a {do} card 5 times at once: once", spawned == [do], spawned)

# (6) a failed run gives the id back; waiters see its error
n = [0]


def flaky():
    n[0] += 1
    time.sleep(0.2)
    if n[0] == 1:
        raise ValueError("that session is gone")
    return {"done": "sent"}


out = together(3, lambda: bw.card_run_once("t6.0", flaky))
check("a failing run: it and its concurrent callers get the error, it ran once",
      n[0] == 1 and all(isinstance(o, ValueError) and "gone" in str(o) for o in out), (n, out))
r, dup = bw.card_run_once("t6.0", flaky)
check("…and a later try runs again (the owner can retry a real failure)", n[0] == 2 and not dup and r["done"] == "sent", (n, r, dup))

# (7) on disk: a restart remembers what ran; a claim left 'running' by a crash is never run again
reset()
r, dup = bw.card_run_once("t1.0", lambda: {"done": "WRONG"})
check("after a restart, a card that ran returns its first result", dup and r.get("id") == "%901", (r, dup))
with open(bw._claims_f(), "a") as f:
    f.write(json.dumps({"cid": "t7.crash", "t": time.time(), "st": "running"}) + "\n")
    f.write(json.dumps({"cid": "t7.old", "t": time.time() - 4 * 86400, "st": "done", "res": {"done": "x"}}) + "\n")
reset()
ran = []
with bw.dec_as("auto", "standing approval"):
    r, dup = bw.card_run_once("t7.crash", lambda: ran.append(1))
check("a run cut short by a crash is not run again by itself", not ran and dup, (ran, r))
r, dup = bw.card_run_once("t7.old", lambda: {"done": "fresh"})
check("claims older than 3 days are forgotten", not dup and r["done"] == "fresh")

# (7b) the owner approves a card a restart cut short (2026-12-22 12:40:57: 7 cards of an approve-all, "already run" and
# back in the tray on every later approve-all): what it did is looked up; it runs if it hadn't
NOW = time.time()


def cut(cid, body, status=None):
    """a card in the store, its claim left 'running' (or done, its item never settled) by a restart"""
    bw.ds().raise_item("c:" + cid, "card", title=cid, body={**body, "cid": cid}, t=NOW - 600)
    bw.ds().alias(cid, "c:" + cid)
    with open(bw._claims_f(), "a") as f:
        f.write(json.dumps({"cid": cid, "t": NOW - 500, "st": status or "running", **({"res": {"done": "sent"}} if status else {})}) + "\n")


def tryit(cid, by=None):
    ran = []
    try:
        if by:
            with bw.dec_as(by, "learned approval"):
                r, dup = bw.card_run_once(cid, lambda: ran.append(1) or {"done": "ran now"})
        else:
            r, dup = bw.card_run_once(cid, lambda: ran.append(1) or {"done": "ran now"})
    except ValueError as ex:
        r, dup = str(ex), None
    return len(ran), r, dup, bw.ds().get(cid)["status"]


tr = os.path.join(bw.COP_DIR, "transcript.jsonl")
stamp = lambda t: bw.datetime.datetime.fromtimestamp(t, bw.datetime.timezone.utc).isoformat().replace("+00:00", "Z")
with open(tr, "w") as f:
    for t, text in ((NOW - 900, "go on"), (NOW - 499, "the hotfix goes first")):
        f.write(json.dumps({"type": "user", "timestamp": stamp(t), "message": {"content": text}}) + "\n")
proj = tempfile.mkdtemp(prefix="cutproj-", dir=bw.HOME)
os.rmdir(proj)
os.makedirs(proj)
keep_ = {k: getattr(bw, k) for k in ("session_id_for", "transcript_path", "panes_info", "meta_load", "pane_bare", "decisions_build")}
bw.session_id_for = lambda pid: {"%5": "sid"}.get(pid)
bw.transcript_path = lambda sid: tr if sid == "sid" else None
bw.panes_info = lambda: {"%71": {"cwd": proj + "-wt/cut-one", "window": "cut one"}, "%72": {"cwd": proj + "-wt/cut-bare", "window": "cut bare"},
                         "%73": {"cwd": proj + "-wt/cut-typed", "window": "cut typed"}, "%74": {"cwd": bw.HOME + "/other", "window": "cut two"}}
bw.meta_load = lambda: {"panes": {"%71": {"label": "Cut one"}, "%74": {"label": "cut two"}}}
bw.pane_bare = lambda pid: pid == "%72"
new = {"do": "new", "dir": proj, "prompt": "p"}
cut("c.sent", {"do": "send", "to": "%5", "text": "the hotfix goes first"})
cut("c.unsent", {"do": "send", "to": "%5", "text": "go on"})
cut("c.blind", {"do": "send", "to": "%6", "text": "go on"})
cut("c.key", {"do": "key", "to": "%5", "key": "1"})
cut("c.started", {**new, "name": "cut one"})
cut("c.fresh", {**new, "name": "cut two"})
cut("c.bare", {**new, "name": "cut bare"})
cut("c.typed", {**new, "name": "cut typed"})
cut("c.auto", {"do": "send", "to": "%5", "text": "go on"})
cut("c.unsettled", {"do": "send", "to": "%5", "text": "x"}, "done")
reset()
n_, r, dup, st = tryit("c.sent")
check("cut short, and its transcript has the text: not typed again, settled as sent", (n_, r["done"], st) == (0, "sent", "executed"), (n_, r, st))
n_, r, dup, st = tryit("c.unsent")
check("…its text is only there from before the card: it runs now", (n_, dup, st) == (1, False, "executed"), (n_, r, dup, st))
check("…and once only", tryit("c.unsent")[:1] == (0,))
for c in ("c.blind", "c.key", "c.typed"):
    n_, r, dup, st = tryit(c)
    check(f"{c}: nobody can tell: it fails and says so", n_ == 0 and dup is None and "can't tell" in r and st == "failed", (n_, r, st))
    check("…one more approval runs it", tryit(c)[0] == 1)
n_, r, dup, st = tryit("c.started")
check("a 'new' card whose session is up: that session, no second one", (n_, r.get("id"), st) == (0, "%71", "executed"), (n_, r, st))
check("a 'new' card with no session of its name in that project starts now", tryit("c.fresh")[0] == 1)
check("…also when only its empty window was opened", tryit("c.bare")[0] == 1)
n_, r, dup, st = tryit("c.auto", "learned:send")
check("an automatic run never takes up a cut-short card: it stays for the owner", (n_, dup, st) == (0, True, "pending"), (n_, dup, st))
check("the pages' first look (card_claimed) lets the owner's approval through", bw.card_claimed("c.auto") is None)
out = together(5, lambda: bw.card_run_once("c.auto", lambda: time.sleep(0.2) or {"done": "ran now"}))
check("…5 approvals of it at once: one runs", sum(1 for o in out if o[1] is False) == 1 and all(o[0]["done"] == "ran now" for o in out), out)
n_, r, dup, st = tryit("c.unsettled")
check("a card that ran just before the restart, its item still waiting: settled, not run", (n_, dup, st) == (0, True, "executed"), (n_, dup, st))
# (7c) a card taken back never runs, cut short or not (2026-12-22: c:71677f8523, retracted at 13:04 and 13:25, each time
# refused as "already ran", was still in the tray and ran on the 14:03 approve-all)
bw.decisions_build = lambda *a, **k: {"items": [], "later": [], "n": 0}
cut("r.cut", {"do": "send", "to": "%5", "text": "taken back"})
cut("r.ran", {"do": "send", "to": "%5", "text": "the hotfix goes first"})
cut("r.sup", {**new, "name": "cut nine"})
reset()
iid, err = bw.dec_retract("c:r.cut", "folded into another task")
check("a cut-short card can be retracted", (iid, err, bw.ds().get("r.cut")["status"]) == ("c:r.cut", "", "retracted"), (iid, err))
check("…it leaves the pending cards (what the tray shows)", "c:r.cut" not in [x["id"] for x in bw.ds().pending(kind="card")])
iid, err = bw.dec_retract("c:r.ran", "never mind")
check("…one whose text is in the transcript did run: refused, and settled as run", not iid and "already ran" in err and bw.ds().get("r.ran")["status"] == "executed", (iid, err))
bw.dec_raise_turn(NOW, [{**new, "name": "cut nine", "prompt": "a newer brief", "cid": "r.sup2", "supersedes": "c:r.sup"}], "")
check("a newer version supersedes a cut-short card", bw.ds().get("r.sup")["status"] == "superseded", bw.ds().get("r.sup")["status"])
real_batch, ran_ = bw.batch_card, []
bw.batch_card = lambda c, seen=None: ran_.append(c.get("text") or c.get("name")) or {"done": "ran"}
for st_ in ("retracted", "superseded", "expired", "dismissed"):
    for kind in ("cut", "plain"):
        cid = f"r.{st_}.{kind}"
        body = {"do": "send", "to": "%5", "text": cid}
        if kind == "cut":
            cut(cid, body)
        else:
            bw.ds().raise_item("c:" + cid, "card", title=cid, body={**body, "cid": cid}, t=NOW, aliases=[cid])
        reset()
        assert bw.ds().transition(cid, st_, by="copilot")[0]
        out = []
        bw.batch_run([{**body, "i": 0, "bid": "x", "card": {**body, "cid": cid}}], out.append)              # approve all, the tray
        bw.batch_run([{**body, "i": 0, "bid": "y", "card": {**body, "item": "c:" + cid}}], out.append)      # …a copy without its run-once id
        one = tryit(cid)                                                                                     # a single approve
        auto = tryit(cid, "learned:send")
        check(f"a {st_} card ({kind}) runs by no path, and each says why", not ran_ and len(out) == 2 and all("not run: it" in o.get("error", "") for o in out)
              and one[0] == auto[0] == 0 and "not run: it" in one[1] and one[3] == st_, (ran_, out, one, auto))
bw.batch_card = real_batch
real_ds, bw.ds = bw.ds, lambda: (_ for _ in ()).throw(OSError("locked"))
try:
    bw.card_run_once("r.unread", lambda: ran_.append("x"))
except ValueError as ex:
    err = str(ex)
bw.ds = real_ds
check("the store can't be read: nothing runs, it says to try again", not ran_ and "try again" in err, (ran_, err))
for k, v in keep_.items():
    setattr(bw, k, v)
os.rmdir(proj)

# (8) ids: stamped cid first, else an automatic update's place; nested runs of one card in one thread don't wait
check("card_cid: the stamped id wins over wake/wi", bw.card_cid({"cid": "abc.1", "wake": 3, "wi": 0}) == "abc.1")
check("card_cid: an automatic update's card without one: w<wake>.<i>", bw.card_cid({"do": "key"}, 12, 2) == "w12.2")
check("card_cid: none for a plain request (the New session dialog)", bw.card_cid({"dir": "~/p"}) == "")
check("card_cid: a bad id is not used", bw.card_cid({"cid": "../../x y"}) == "")
t0 = time.time()
r, _ = bw.card_run_once("t8.0", lambda: bw.card_run_once("t8.0", lambda: "inner")[0])
check("a nested run of the same card in one thread runs, without waiting on itself", r == "inner" and time.time() - t0 < 1, r)
r, dup = bw.card_run_once("", lambda: "plain")
check("no id: runs every time (not a card)", r == "plain" and not dup)

# (9) cost on the approve path: one claim and two appended lines, against the work a card does
reset()
N = 400
t = time.perf_counter()
for i in range(N):
    bw.card_run_once(f"bench.{i}", lambda: {"done": "sent"})
first = (time.perf_counter() - t) / N * 1e6
t = time.perf_counter()
for i in range(N):
    bw.card_run_once(f"bench.{i}", lambda: {"done": "sent"})
again = (time.perf_counter() - t) / N * 1e6
print(f"     claim + run + record: {first:.0f} µs per card; an already-run card: {again:.0f} µs")
check("claiming a card costs under 1 ms", first < 1000, first)

print("all ok" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
