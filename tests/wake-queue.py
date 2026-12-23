#!/usr/bin/env python3
"""a baton restart loses nothing that is in flight (baton-bugs-2026-12-22 #2): copilot messages and wake events are on
   disk before anyone is told they are queued, stay there until the turn that carried them ended, come back once each
   after a restart, and a stop (SIGTERM) lets running cards finish and starts no new ones.
   python3 tests/wake-queue.py"""
import atexit, importlib.machinery, importlib.util, json, os, shutil, signal, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [p for p in sys.path if os.path.realpath(p or ".") != HERE]      # tests/typing.py is not the standard library's
if len(sys.argv) < 2:
    os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-wakeq-test-")    # never the real state dir
os.environ.pop("TOKENBATON_BOARD_TEST", None)


def load(name="bw"):
    """the server's code as a new process would have it: nothing in memory, the same state folder"""
    L = importlib.machinery.SourceFileLoader(name, os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, L))
    L.exec_module(m)
    m.sessions = lambda *a, **k: []
    m.panes_info = lambda *a, **k: {}
    m.live_emit = lambda o: None
    return m


if sys.argv[1:] == ["stop-child"]:                # a server stand-in: one card that takes 1.5 s, then SIGTERM from outside
    bw = load()
    bw.dec_guard_card = lambda cid: ""
    bw.dec_ran = lambda *a, **k: None
    bw.wq_load()
    bw.stop_on_term()
    threading.Thread(target=lambda: bw.card_run_once("slow.0", lambda: (time.sleep(1.5), {"done": "sent"})[1]), daemon=True).start()
    time.sleep(0.2)
    print("up", flush=True)
    bw._stopping.wait(20)
    try:
        bw.card_run_once("late.0", lambda: print("LATE RAN", flush=True))
    except bw.BatonStopping as ex:
        print("late:", ex, flush=True)
    time.sleep(30)
    sys.exit(9)

fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


disk = lambda m: json.load(open(m.WAKEQ_F))
rec = lambda m, i: next((x for x in m.auto_feed().get("msgs", []) if x["id"] == i), {})
os.makedirs(os.path.expanduser("~/.cache"), exist_ok=True)
proj = tempfile.mkdtemp(prefix="wakeq-proj-", dir=os.path.expanduser("~/.cache"))      # a project folder is one under your home
atexit.register(shutil.rmtree, proj, True)

# (1) a file that imports the server never writes the queue
m = load()
with m._auto_lock:
    m._auto_q.append({"t": time.time(), "kind": "move", "id": "%1"})
check("without wq_load nothing is written", not os.path.exists(m.WAKEQ_F))

# (2) queued: on disk before the sender is told
m = load()
check("nothing to load at first", m.wq_load() == 0)
A = m.pcop_open(proj, "Acme")
note = m.pcop_message(None, A["key"], "hold the release")
mid = m._auto_q[-1]["task"]
d = disk(m)
check("a message is on disk when its sender hears 'queued'", [e["eid"] for e in d["q"]] == [mid] and d["q"][0]["text"] == "hold the release", d)
with m._auto_lock:
    m._auto_q.append({"t": time.time(), "kind": "move", "id": "%1", "label": "one", "cop": ""})
    m._auto_q.append({"t": time.time() - 2 * 86400, "kind": "move", "id": "%2", "label": "old", "cop": ""})
check("so is any wake event", len(disk(m)["q"]) == 3 and all(e.get("eid") for e in disk(m)["q"]))
mt = os.stat(m.WAKEQ_F).st_mtime_ns
m.auto_feed(); m.auto_stamp()
check("a look at the queue writes nothing", os.stat(m.WAKEQ_F).st_mtime_ns == mt)

# (3) restart while queued: back once, in order; the message isn't failed; a two-day-old event is no news
m = load()
check("after a restart the message and the event are back, the stale event isn't",
      m.wq_load() == 2 and [e["kind"] for e in m._auto_q] == ["msg", "move"], m._auto_q)
check("they weren't in a turn: not marked as sent again", not any(e.get("again") for e in m._auto_q))
m.pcop_mcheck(m.auto_settings())
check("the first check after a restart leaves the message queued", rec(m, mid).get("status") == "queued", rec(m, mid))

# (4) restart in the middle of the turn that carries it (no goodbye: like kill -9)
with m._auto_lock:
    evs = m.wq_take(lambda e: e["kind"] == "msg")
d = disk(m)
check("a taken message stays on disk as in flight", [e["eid"] for e in d["fly"]] == [mid] and len(d["q"]) == 1, d)
m = load()
m.wq_load()
check("cut short in its turn: back first, marked", m._auto_q[0]["eid"] == mid and m._auto_q[0]["again"] == 1, m._auto_q)
_, lines = m.auto_lines([dict(m._auto_q[0])], m.auto_settings())
check("its line says it is sent again, and its original time", "hold the release" in lines[0] and "sent again: baton restarted" in lines[0]
      and f"RESENT after a baton restart, original time {m.when_(m._auto_q[0]['t'])}" in lines[0], lines)
with m._auto_lock:
    evs = m.wq_take(lambda e: e["kind"] == "msg")
m.pcop_mcheck(m.auto_settings())
check("the first check doesn't fail a message a turn is carrying", rec(m, mid).get("status") == "queued", rec(m, mid))

# (5) the turn: cut by baton's own stop it stays; ended, it is delivered and gone
def cut_turn(*a, **k):
    m._stopping.set()
    raise RuntimeError("claude exited 143")


m.cop_turn = cut_turn
m.auto_wake(evs)
check("a wake cut by the stop: still in flight, not failed, not in the feed",
      [e["eid"] for e in disk(m)["fly"]] == [mid] and rec(m, mid)["status"] == "queued" and not m.auto_feed()["wakes"], rec(m, mid))
m = load()
m.wq_load()
check("the second restart counts", m._auto_q[0]["again"] == 2)
prompts = []
m.cop_turn = lambda msg, focus, tiles, emit, **k: (prompts.append(msg), emit({"t": "done", "text": "ok", "actions": []}))
with m._auto_lock:
    evs = m.wq_take(lambda e: e["kind"] == "msg")
m.auto_wake(evs)
check("delivered: one prompt, record delivered, nothing in flight",
      len(prompts) == 1 and "hold the release" in prompts[0] and rec(m, mid)["status"] == "delivered" and disk(m)["fly"] == [], rec(m, mid))

# (6) duplicates: a crash after the turn was recorded but before the file was; the same event twice
q = disk(m)
ev = {**evs[0], "eid": mid}
json.dump({"q": q["q"] + q["q"], "fly": [ev]}, open(m.WAKEQ_F, "w"), default=str)
m = load()
m.wq_load()
check("a delivered message never comes back, a doubled event comes once", [e["kind"] for e in m._auto_q] == ["move"], m._auto_q)
wake_ev = dict(m._auto_q[0])
m.auto_feed(lambda f: f["wakes"].append({"id": 1, "t": time.time(), "events": [wake_ev], "actions": []}))
m = load()
check("nor does an event a recorded update carried", m.wq_load() == 0, m._auto_q)

# (7) a wake that failed by itself is failed as before, not repeated for ever
m.pcop_message(None, A["key"], "second")
mid2 = m._auto_q[-1]["task"]


def bad_turn(*a, **k):
    raise RuntimeError("no account has room")


m.cop_turn = bad_turn
with m._auto_lock:
    evs = m.wq_take(lambda e: True)
m.auto_wake(evs)
check("a turn that failed on its own: FAILED, said so, not queued again", rec(m, mid2)["status"] == "failed" and disk(m) == {"q": [], "fly": []}, rec(m, mid2))

# (8) events folded into the user's own turn
m.pcop_message(None, A["key"], "third")
mid3 = m._auto_q[-1]["task"]
with m.cop_in(A):
    since = m.auto_since()
    check("folded into the user's turn: in flight until it ends", "third" in since and rec(m, mid3)["status"] == "queued" and len(disk(m)["fly"]) == 1)
    m2 = load(); m2.wq_load()
    check("... a restart in that turn brings it back", [e["eid"] for e in m2._auto_q] == [mid3])
    m.auto_since_done()
    check("... and it is delivered when the turn ends", rec(m, mid3)["status"] == "delivered" and disk(m)["fly"] == [], rec(m, mid3))

# (9) an event that is in flight at every crash is given up, and its sender told
m.pcop_message(None, A["key"], "poison")
mid4 = m._auto_q[-1]["task"]
for n in range(m.WAKEQ_TRIES + 1):
    with m._auto_lock:
        m.wq_take(lambda e: True)
    m = load(); m.wq_load()
check(f"given up after {m.WAKEQ_TRIES} restarts in its turn", not m._auto_q and rec(m, mid4)["status"] == "failed", (m._auto_q, rec(m, mid4)))

# (9b) a late restart (2026-12-23, 09:37: two messages from the night before, both reported failed, went out 14 h late)
m._auto_q[:] = []
now = time.time()
ev = lambda i, age, **k: {"t": now - age, "kind": "msg", "id": "", "task": i, "mid": i, "eid": i, "part": 1, "parts": 1, "cop": A["key"],
                          "hop": 1, "from": "main", "from_key": "", "text": f"text of {i}", **k}
old = lambda i, age, **k: m.pcop_mrec(i, t=now - age, from_key="", to_key=A["key"], to="Acme", text=f"text of {i}", status="queued", at=now - age, **k)
two = [ev("oldparts", 7200, part=n, parts=2, task=f"oldparts.{n}", eid=f"oldparts.{n}") for n in (1, 2)]
for i, age in (("oldqueue", 14 * 3600), ("oldparts", 7200), ("newfail1", 60), ("newdeliv", 60), ("fresh001", 60), ("freshfly", 120), ("edge0029", 29 * 60)):
    old(i, age)
m.pcop_mrec("newfail1", status="failed", why="the turn failed", told="failed")
m.pcop_mrec("newdeliv", status="delivered", told="delivered")
json.dump({"fly": [ev("oldfly01", 14 * 3600, cop="", **{"from": "Acme", "from_key": A["key"]}), ev("freshfly", 120)],      # oldfly01: its record was trimmed
           "q": [ev("oldqueue", 14 * 3600), *two, ev("newfail1", 60), ev("newdeliv", 60), ev("fresh001", 60), ev("edge0029", 29 * 60),
                 {"t": now - 7200, "kind": "move", "id": "%1", "label": "one", "cop": "", "eid": "move2h"}]}, open(m.WAKEQ_F, "w"))
m = load()
m.wq_load()
check("late restart: only the fresh messages and the wake event come back", [e["eid"] for e in m._auto_q] == ["freshfly", "fresh001", "edge0029", "move2h"], m._auto_q)
check("... the others are off the disk too", [e["eid"] for e in disk(m)["q"]] == ["freshfly", "fresh001", "edge0029", "move2h"] and not disk(m)["fly"], disk(m))
check("old, in parts, cut short, already failed: 'expired at restart'",
      all(rec(m, i).get("status") == "expired" and rec(m, i)["why"].startswith("expired at restart") for i in ("oldqueue", "oldparts", "oldfly01", "newfail1")),
      [rec(m, i) for i in ("oldqueue", "oldparts", "oldfly01", "newfail1")])
check("a delivered one stays delivered, a fresh one queued", [rec(m, i).get("status") for i in ("newdeliv", "fresh001", "freshfly")] == ["delivered", "queued", "queued"])
r = rec(m, "oldfly01")
check("a trimmed record is rebuilt with its sender and time", (r.get("from_key"), r.get("to"), r.get("t")) == (A["key"], "the main copilot", now - 14 * 3600), r)
m.pcop_mcheck(m.auto_settings())
check("the first check leaves all that as it is", rec(m, "oldqueue")["status"] == "expired" and rec(m, "fresh001")["status"] == "queued")
_, lines = m.auto_lines([dict(e) for e in m._auto_q], m.auto_settings())
check("all that is still sent says RESENT and its original time", len(lines) == 4 and all(
      f"RESENT after a baton restart, original time {m.when_(e['t'])}" in l for e, l in zip(m._auto_q, lines)), lines)
check("only the one cut short says sent again", ["sent again" in l for l in lines] == [True, False, False, False], lines)
sec = m.pcop_msgs_section()
check("main reads what expired under COPILOT MESSAGES", all(f"message {i} to Acme" in sec for i in ("oldqueue", "oldparts", "newfail1"))
      and sec.count("- EXPIRED") == 3 and "expired at restart: it was 840 min old" in sec and "already failed (the turn failed)" in sec, sec)
check("... once", m.pcop_msgs_section() == "")
with m.cop_in(A):
    sec = m.pcop_msgs_section()
check("the project copilot reads its own, with the original date", "oldfly01 to the main copilot" in sec and m.when_(now - 14 * 3600) in sec and "may have seen it" in sec, sec)
with m._auto_lock:
    m._auto_q.append({"t": now, "kind": "move", "id": "%9", "label": "new", "cop": ""})
_, lines = m.auto_lines([dict(m._auto_q[-1])], m.auto_settings())
check("what was queued after the restart has no such label", "RESENT" not in lines[0], lines)

# (10) a file cut in half doesn't stop the start
open(m.WAKEQ_F, "w").write('{"q": [{"t"')
m = load()
check("an unreadable file: starts empty", m.wq_load() == 0)

# (11) an automatic card the restart cut short is the owner's now, not "done"
m = load(); m.wq_load()
m.dec_guard_card = lambda cid: ""
json.dump({"seq": 7, "v": 1, "wakes": [{"id": 7, "t": time.time(), "events": [], "actions": [
    {"do": "label", "to": "%1", "auto": "queued", "due": 1, "cid": "auto.0"}]}]}, open(m.AUTO_FEED_F, "w"))
with open(m._claims_f(), "a") as f:
    f.write(json.dumps({"cid": "auto.0", "t": time.time(), "st": "running"}) + "\n")
m.auto_execute()
c = m.auto_feed()["wakes"][-1]["actions"][0]
check("a cut-short automatic card needs you", c["auto"] == "needs you" and "restarted while it ran" in c["why_not"], c)

# (12) SIGTERM: the running card finishes and is recorded, a new one is refused whole, then it exits 0
p = subprocess.Popen([sys.executable, os.path.realpath(__file__), "stop-child"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
while (l := p.stdout.readline()) and l.strip() != "up":
    pass
t0 = time.time()
p.send_signal(signal.SIGTERM); time.sleep(0.2); p.send_signal(signal.SIGTERM)       # a second one changes nothing
out, _ = p.communicate(timeout=30)
claims = [json.loads(l) for l in open(m._claims_f())]
check("SIGTERM waits for the running card, then exits 0", p.returncode == 0 and time.time() - t0 < 10, (p.returncode, out))
check("... whose result is on disk", [c["st"] for c in claims if c["cid"] == "slow.0"] == ["running", "done"], claims)
check("... and starts no new one, which stays unclaimed", "late: not run" in out and "LATE RAN" not in out and not any(c["cid"] == "late.0" for c in claims), out)
print("wake-queue: " + (f"{fails} failed" if fails else "all passed"))
sys.exit(1 if fails else 0)
