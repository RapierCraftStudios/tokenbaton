#!/usr/bin/env python3
"""A held send that can't be confirmed holds up nothing (2026-12-22: %2, %3 and %345 had every later message waiting behind
a stuck ledger reminder). The delivery loop on stand-in sessions, no tmux: a send whose text never arrived is tried once
more, then stuck; one that may have gone in is never typed again; later sends pass a stuck one, in order; a session that
ended takes its stuck sends out of the queue; old ledger reminders are dropped.   python3 tests/sendq-stuck.py"""
import importlib.machinery, importlib.util, json, os, shutil, sys, tempfile, time, types

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]
T = tempfile.mkdtemp(prefix="baton-sendq-stuck-")
os.environ.update(TOKENBATON_HOME=T, TOKENBATON_TMUX_SOCKET="baton-none-%d" % os.getpid(), TOKENBATON_BOARD_AUTOLABEL="0",
                  TOKENBATON_SENDQ_POLL_S="0.02", TOKENBATON_SENDQ_GONE_S="0.1")
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail != "" and not cond else "")); fails += not cond


def until(cond, t=4):
    end = time.time() + t
    while time.time() < end and not cond():
        time.sleep(0.02)
    return cond()


live, hold, typed, errs = {"%1", "%2", "%3", "%4", "%5", "%6"}, {}, [], {}
NOT_IN = "not sent: the text never showed up in its input box (nothing was submitted)"
UNSURE = "unconfirmed: typed and Enter pressed once"


def type_wait(pid, text, enter, s=None, hold=False, expect=None):
    if hold and bw.send_hold(s):
        raise bw.SendHold(bw.send_hold(s))
    typed.append((pid, text))
    if errs.get(text):
        raise ValueError(errs[text].pop(0))
    return "sent"


bw.sessions_stale = lambda: None
bw.beh_log = bw.auto_touch = bw.auto_grant = lambda *a, **k: None
bw._group = lambda pid: ""
bw._tmux_started = lambda: 0.0
bw.find = lambda pid: types.SimpleNamespace(id=pid, state="idle", ppid="9") if pid in live else None
bw.panes_info = lambda: {p: {} for p in live}
bw.send_hold = lambda s: hold.get(s.id, "")
bw.type_wait = type_wait
held = lambda p: [(x["text"], x["stuck"]) for x in bw.sendq_of(p)]
times = lambda text: sum(t == text for _, t in typed)
ended = lambda: [json.loads(l) for l in open(bw.SENDQ_F + ".ended.jsonl")] if os.path.exists(bw.SENDQ_F + ".ended.jsonl") else []
S = bw.find

try:
    # the text never arrived, once: tried again, delivered
    errs["a"] = [NOT_IN]
    bw.sendq_add("%1", "a", "x", S("%1"))
    check("nothing was submitted: tried once more, and sent", until(lambda: not held("%1")) and times("a") == 2, (held("%1"), typed))

    # twice: stuck, not typed a third time; the sends after it go, in order; a new one goes straight in
    hold["%2"] = "it is showing a prompt"
    errs["b"] = [NOT_IN] * 5
    for t in ("b", "c", "d"):
        bw.sendq_add("%2", t, "x", S("%2"))
    hold.pop("%2")
    check("tried twice, then stuck", until(lambda: held("%2") == [("b", True)]), held("%2"))
    check("…never a third time", (time.sleep(0.2), times("b"))[1] == 2, times("b"))
    check("…the sends behind it went, in order, once each", [t for p, t in typed if p == "%2"] == ["b", "b", "c", "d"], typed)
    check("a new send passes the stuck one", bw.page_send("%2", S("%2"), "e") == {"done": "sent"} and held("%2") == [("b", True)], held("%2"))
    hold["%2"] = "its input box has text"
    r = bw.page_send("%2", S("%2"), "f")
    check("…unless the session can't take it: held for that reason", r.get("queued", {}).get("why") == "its input box has text", r)
    r = bw.page_send("%2", S("%2"), "g")
    check("…and one after that waits behind it, as before", r.get("queued", {}).get("why") == "behind an earlier held send", r)
    hold.pop("%2")
    check("…both go in order once it can", until(lambda: held("%2") == [("b", True)]) and [t for p, t in typed if p == "%2"][-2:] == ["f", "g"], typed)
    errs["b"] = []
    check("Send now on the stuck one still sends it", bw.sendq_now("%2", bw.sendq_of("%2")[0]["q"]) == "sent" and not held("%2"), held("%2"))

    # it may have gone in: never typed again by itself
    errs["h"] = [UNSURE] * 5
    bw.sendq_add("%3", "h", "x", S("%3"))
    check("one that may have gone in is stuck after one try", until(lambda: held("%3") == [("h", True)]) and (time.sleep(0.2), times("h"))[1] == 1, (held("%3"), times("h")))

    # the session ends with only a stuck one left; an empty pane list is not an ended session
    keep, bw.panes_info = bw.panes_info, lambda: {}
    live.discard("%3"); time.sleep(0.4)
    check("tmux not answering takes nothing out of the queue", held("%3") == [("h", True)], held("%3"))
    bw.panes_info = keep
    check("its session gone: the stuck send leaves the queue", until(lambda: not held("%3")), held("%3"))
    check("…into the ended log", [x["text"] for x in ended()] == ["h"], ended())

    # ledger reminders: a stuck or old one is dropped, a fresh one delivered; the owner's own old message never dropped
    led = bw.LEDGER_PRE + "your line a1"
    errs[led] = [NOT_IN] * 5
    bw.sendq_add("%4", led, "a ledger line woke", S("%4"))
    check("a ledger reminder that can't be confirmed is dropped, not held", until(lambda: times(led) == 2 and not held("%4")), held("%4"))
    hold["%5"] = "Claude Code isn't running there"
    bw.sendq_add("%5", led + " old", "x", S("%5")); bw.sendq_add("%5", "mine, old", "x", S("%5")); bw.sendq_add("%5", led + " new", "x", S("%5"))
    with bw._sendq_lock:
        for x in bw.sendq_all()["%5"][:2]:
            x["t"] -= bw.SENDQ_LEDGER_S + 60
    check("a reminder held too long is dropped; the owner's message and a fresh reminder stay",
          until(lambda: held("%5") == [("mine, old", False), (led + " new", False)]), held("%5"))
    check("…kept in the ended log, saying so", ended()[-1]["text"] == led + " old" and ended()[-1].get("dropped"), ended()[-1:])

    # after a restart: a stuck send of a session that is gone is cleared
    live.discard("%6")
    bw.sendq_all()["%6"] = [{"q": "q6", "text": "z", "t": time.time(), "why": "typed", "ppid": "9", "stuck": True},
                            {"q": "q7", "text": "y", "t": time.time(), "why": "x", "ppid": "9"}]
    bw.sendq_start()
    check("at start, a gone session's queue is cleared, stuck first or not", until(lambda: not held("%6")) and times("y") == 0, held("%6"))
finally:
    shutil.rmtree(T, ignore_errors=True)
print("FAILED: %d" % fails if fails else "all ok")
sys.exit(1 if fails else 0)
