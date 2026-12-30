#!/usr/bin/env python3
"""Run now on a card that counts down (owner, 2026-12-30): the click takes it off the timer (/api/copilot/auto/now), and it
runs as any card the owner approves. It runs exactly once, whoever comes first: a double click, two pages, or the timer
ending at that moment. Real feed, store and claims in a temp dir.   python3 tests/run-now.py   (also on Windows: py -3)"""
import datetime, importlib.machinery, importlib.util, os, shutil, sys, tempfile, threading, time, types

T = tempfile.mkdtemp(prefix="baton-runnow-")
os.environ.update(TOKENBATON_HOME=os.path.join(T, "home"), TOKENBATON_TMUX_SOCKET="runnow-none-%d" % os.getpid(), TOKENBATON_BOARD_AUTOLABEL="0")
os.environ.pop("TMUX", None)
os.makedirs(os.environ["TOKENBATON_HOME"], exist_ok=True)
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]   # tests/typing.py must not stand in for typing
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail != "" and not cond else "")); fails += not cond


s = types.SimpleNamespace(id="%1", state="idle", draft="", since=datetime.datetime.now(), title="one", body=[], suggest="", harness="claude", ppid="")
ran, fail = [], [""]


def typing(text, by):
    time.sleep(0.01)
    if fail[0]:
        raise ValueError(fail[0])
    ran.append((text, by))


bw.find = bw.session_peek = lambda pid, max_age=0: s if pid == "%1" else None
bw._cache = [s]
bw.sessions = lambda fresh=False: [s]
bw.sessions_stale = lambda: None
bw.panes_info = lambda: {"%1": {"cwd": T}}
bw.dec_panes_gone = lambda pids: set()
bw.type_text = lambda s, text, enter, **k: typing(text, "timer")
bw.type_wait = lambda pid, text, enter, **k: (typing(text, "click"), "sent")[1]
bw.cop_task_add = lambda *a, **k: None
bw.aa_recheck = lambda c: time.sleep(0.005) or ""
bw.aa_limits = lambda c: ""
bw.auto_quiet = lambda st=None: False              # whatever the time of day here
bw._cache_t = time.time()
os.makedirs(bw.COP_DIR, exist_ok=True)
bw.dec_migrate(); bw.dec_log_follow()
n = [0]


def queued(due, auto="queued", **k):
    """a card counting down, as an automatic update leaves it: (update's id, the card)"""
    n[0] += 1
    c = {"do": "send", "to": "%1", "text": f"text {n[0]}", "why": "w", "cid": f"r{n[0]}.0", **k}
    bw.dec_raise_turn(time.time(), [c])
    c = {**c, "auto": auto, "due": time.time() + due, "aa": {"decision": "approve", "rule": "classifier", "reason": "r"}}
    wid = bw.auto_newid()
    bw.auto_feed(lambda f: f["wakes"].append({"id": wid, "t": time.time(), "kind": "wake", "lines": [], "actions": [c], "text": ""}))
    return wid, c


now_ = lambda wid: bw.auto_feed()["wakes"][[w["id"] for w in bw.auto_feed()["wakes"]].index(wid)]["actions"][0]
item = lambda c: bw.ds().get(c["item"])


def click(wid, c):
    """what the page does: off the timer, then the owner's approve path"""
    r = bw.auto_take(wid, 0)
    if not r.get("ok"):
        return r
    out = []
    bw.batch_run([{"i": 0, "do": c["do"], "to": c["to"], "text": c.get("text"), "wake": wid, "wi": 0, "card": {k: v for k, v in c.items() if k not in ("auto", "due")}}], out.append)
    return out[0]


def times(c):
    return [by for t, by in ran if t == c["text"]]


# ── the click ──
w, c = queued(600); r = click(w, c)
check("Run now: it runs at once, long before the timer", r.get("done") == "sent" and times(c) == ["click"], (r, ran))
check("…approved by the owner in the store", (item(c)["status"], item(c)["decision"], item(c)["decided_by"]) == ("executed", "approved", "owner"), item(c))
check("…and settled in the feed", now_(w).get("done") == "sent" and now_(w)["auto"] == "needs you", now_(w))
bw.auto_feed(lambda f: [a.update(due=0) for x in f["wakes"] for a in x["actions"]]); bw.auto_execute()
check("the timer's end finds nothing left to run", times(c) == ["click"], times(c))
check("a click after that: it ran", bw.auto_take(w, 0).get("done") == "sent", bw.auto_take(w, 0))

w, c = queued(-1); bw.auto_execute()
check("no click: the timer runs it, and the store says auto", times(c) == ["timer"] and item(c)["decided_by"] == "auto", (times(c), item(c)["decided_by"]))
check("a click too late: it says it ran, nothing again", click(w, c).get("done") == "sent" and times(c) == ["timer"])

w, c = queued(600); bw.auto_undo(w, 0)
check("undone: a click doesn't run it", click(w, c) == {"why": "it was undone"} and not times(c))
w, c = queued(600, auto="claimed", do="open")
check("a page is opening it already: said", bw.auto_take(w, 0) == {"why": "it is running already"})
check("no such card: said", bw.auto_take(99999, 0) == {"why": "that card is gone"} and bw.auto_take(w, 7) == {"why": "that card is gone"})
w, c = queued(600); fail[0] = "that session is showing a prompt"; r = click(w, c); fail[0] = ""
bw.auto_feed(lambda f: [a.update(due=0) for x in f["wakes"] for a in x["actions"]]); bw.auto_execute()
check("its run fails: said, and the timer doesn't try it afterwards", "showing a prompt" in r.get("error", "") and not times(c), (r, times(c)))
w, c = queued(600, dec="c:x"); bw.dec_state(lambda st: st["retired"].__setitem__("c:x", {"t": time.time(), "learned": "send"})); bw.auto_take(w, 0)
check("a learned card is back in the tray until it has run", "c:x" not in bw.dec_state()["retired"])


# ── at the same moment ──
def together(*fs):
    b, out = threading.Barrier(len(fs)), [None] * len(fs)

    def go(i, f):
        b.wait(); out[i] = f()
    th = [threading.Thread(target=go, args=(i, f)) for i, f in enumerate(fs)]
    [t.start() for t in th]; [t.join(30) for t in th]
    return out


bad = []
for i in range(25):
    w, c = queued(600); out = together(lambda: click(w, c), lambda: click(w, c))
    if times(c) != ["click"] or not all(o.get("done", "").startswith("sent") for o in out) or item(c)["decided_by"] != "owner":
        bad.append((times(c), out))
check("a double click, 25 times: once each, by the owner", not bad, bad[:2])
bad, who = [], {"click": 0, "timer": 0}
for i in range(60):                              # the click lands before, during and after the timer's own checks
    w, c = queued(-1); d = (i % 12) * 0.002
    out = together(bw.auto_execute, lambda: (time.sleep(d), click(w, c))[1])
    if len(times(c)) != 1 or "done" not in out[1] or item(c)["status"] != "executed" or (item(c)["decided_by"] == "owner") != (times(c) == ["click"]):
        bad.append((times(c), out[1], item(c)["decided_by"]))
    else:
        who[times(c)[0]] += 1
check("a click as the timer ends, 60 times: once each, and the store names who it was", not bad, bad[:2])
check("…both came first at times (the race was real)", all(who.values()), who)
bad = []
for i in range(15):
    w, c = queued(-1); together(bw.auto_execute, lambda: click(w, c), lambda: click(w, c), bw.auto_execute)
    if len(times(c)) != 1:
        bad.append(times(c))
check("a double click as the timer ends: once", not bad, bad)

shutil.rmtree(T, ignore_errors=True)
print(); print("all passed" if not fails else f"{fails} failed"); sys.exit(1 if fails else 0)
