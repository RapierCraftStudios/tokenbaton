#!/usr/bin/env python3
"""Sends approved at the same moment never cross (live 2026-12-19 09:39: two send cards approved in the same second;
both pastes loaded the one shared tmux buffer name, so %340 got %299's text, %299's paste found no buffer, and both
cards said 'sent'). Stand-in Claudes (tests/sendq/fake-claude.py) in a private tmux server, one per window:
  1. 2, 5 and 10 send cards to different sessions, released in the same tick (multi-line pastes and one-liners mixed):
     each lands in its own pane, with its own text, exactly once
  2. a card whose pane is no longer the session it was proposed for (another session id, another working directory,
     a window renamed after it was queued) is refused before any key: nothing typed, the card fails with the reason
  3. sends to the same target stay in order and never interleave, an automatic send from another thread included
  4. what the fix adds to a send (the pane's identity twice, the look at the box before Enter): under 50 ms at p50
   nice -n19 python3 tests/send-race.py"""
import importlib.machinery, importlib.util, json, os, statistics, subprocess, sys, tempfile, threading, time, types

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]
T = tempfile.mkdtemp(prefix="baton-send-race-test-")
SOCK = "baton-send-race-%d" % os.getpid()
os.makedirs(os.path.join(T, "panes"))
os.environ.update(TOKENBATON_HOME=T, TOKENBATON_TMUX_SOCKET=SOCK, TOKENBATON_BOARD_AUTOLABEL="0")
os.environ.pop("TMUX", None)
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
bw.sessions_stale = lambda: None
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({str(detail)[:600]})" if detail and not cond else "")); fails += not cond


def tmux(*a):
    return subprocess.run(["tmux", "-L", SOCK, *a], capture_output=True, text=True).stdout


def until(cond, t=8):
    end = time.time() + t
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


PANES = {}                      # pid -> {"ctl", "out", "name"}


def spawn(name, cwd=None):
    n = len(PANES)
    ctl, out = os.path.join(T, f"ctl{n}.json"), os.path.join(T, f"out{n}.log")
    json.dump({"state": "idle"}, open(ctl, "w"))
    pid = tmux("new-window", "-d", "-P", "-F", "#{pane_id}", "-n", name, "-c", cwd or T, "-t", "t:",
               f"env FAKE_CTL={ctl} FAKE_OUT={out} python3 {HERE}/sendq/fake-claude.py").strip()
    tmux("set-option", "-w", "-t", pid, "automatic-rename", "off")
    open(os.path.join(T, "panes", pid.lstrip("%")), "w").write(f"idle {int(time.time())} sid-{n}-0000 x\n")
    PANES[pid] = {"ctl": ctl, "out": out, "name": name}
    return pid


def subs(pid):
    f = PANES[pid]["out"]
    return [l[7:] for l in open(f).read().splitlines() if l.startswith("SUBMIT ")] if os.path.exists(f) else []


def box(pid):
    return bw.send_look(pid)[0]


def wire(text):
    return text.replace("\n", "↵")      # how the stand-in records a pasted newline


def approve_together(cards):
    """run each (pid, text) as a page-approved send card, all released by one barrier; returns {pid: result}"""
    res, gate = {}, threading.Barrier(len(cards))
    stamped = [(pid, text, bw.card_ident(pid)) for pid, text in cards]      # as proposed

    def one(i, pid, text, ident):
        s = bw.find(pid)
        gate.wait()
        try:
            r, _dup = bw.card_run_once(f"race{len(cards)}.{i}", lambda: {"done": bw.card_act(
                "/api/send", pid, s, {"text": text, "ident": ident, "cid": f"race{len(cards)}.{i}"})})
            res[pid] = r["done"]
        except Exception as e:          # noqa: BLE001
            res[pid] = "ERROR " + str(e)
    th = [threading.Thread(target=one, args=(i, *c)) for i, c in enumerate(stamped)]
    for t in th:
        t.start()
    for t in th:
        t.join(60)
    return res


try:
    tmux("-f", "/dev/null", "new-session", "-d", "-s", "t", "-x", "160", "-y", "45", "sleep 3600")
    pids = [spawn(f"session {i}") for i in range(10)]
    check("10 stand-in Claudes read as idle", until(lambda: all((bw.find(p) or types.SimpleNamespace(state="")).state == "idle"
                                                                 for p in pids), 15))

    # 1) 2, 5 and 10 sends to different sessions in the same tick
    for n in (2, 5, 10):
        before = {p: len(subs(p)) for p in pids[:n]}
        cards = [(p, (f"round {n}: for {PANES[p]['name']} ({p})\nline two of {p}\nline three" if i % 3 != 2
                      else f"round {n}: one line for {PANES[p]['name']} ({p})")) for i, p in enumerate(pids[:n])]
        t0 = time.time()
        res = approve_together(cards)
        check(f"{n} sends approved in one tick: every card says sent", all(v == "sent" for v in res.values()), res)
        until(lambda: all(len(subs(p)) > before[p] for p in pids[:n]), 5)
        got = {p: subs(p)[before[p]:] for p in pids[:n]}
        check(f"…each landed in its own pane with its own text, exactly once ({time.time() - t0:.2f} s)",
              all(got[p] == [wire(t)] for p, t in cards), {p: g for p, g in got.items() if g != [wire(dict(cards)[p])]})
        check(f"…and no other pane got anything", all(len(subs(p)) == 0 for p in pids[n:]) if n == 2 else True)
        check("…no tmux buffer left behind", tmux("list-buffers", "-F", "#{buffer_name}").strip() == "",
              tmux("list-buffers", "-F", "#{buffer_name}"))

    # 2) a stale pane: the card was proposed for one session, the pane is another now
    p, q, r = pids[0], pids[1], pids[2]
    ident = bw.card_ident(p)
    check("a card keeps its session's id, window and directory", ident.get("sid") == "sid-0-0000" and ident.get("win")
          and ident.get("cwd") == T, ident)
    open(os.path.join(T, "panes", p.lstrip("%")), "w").write(f"idle {int(time.time())} sid-0-NEW x\n")   # another session
    n0 = len(subs(p))
    try:
        bw.card_run_once("stale.1", lambda: {"done": bw.card_act("/api/send", p, bw.find(p),
                                                                   {"text": "for the old session", "ident": ident})})
        out = "sent"
    except ValueError as e:
        out = str(e)
    check("a send to a pane now holding another session is refused", out.startswith("not sent: pane") and "session id" in out, out)
    time.sleep(0.4)
    check("…nothing was typed into it", len(subs(p)) == n0 and not box(p), (subs(p), box(p)))
    check("…and the card is marked failed, with the reason", (bw._claims.get("stale.1") is None and
          any(json.loads(l).get("cid") == "stale.1" and json.loads(l).get("st") == "failed" and "session id" in json.loads(l).get("err", "")
              for l in open(bw._claims_f()))), open(bw._claims_f()).read()[-400:])

    ident_q = bw.card_ident(q)
    tmux("respawn-pane", "-k", "-c", "/", "-t", q,
         f"env FAKE_CTL={PANES[q]['ctl']} FAKE_OUT={PANES[q]['out']} python3 {HERE}/sendq/fake-claude.py")
    until(lambda: (bw.find(q) or types.SimpleNamespace(state="")).state == "idle", 8)
    try:
        bw.type_wait(q, "for the session that was in that directory", True, expect=ident_q); out = "sent"
    except ValueError as e:
        out = str(e)
    check("a pane started again in another directory is refused", "working directory" in out, out)

    # renamed between being queued and being typed: held behind a send that is still going in
    first = threading.Thread(target=lambda: bw.type_wait(r, "a long one ahead\n" + "x" * 50, True))
    first.start(); time.sleep(0.05)
    ev, res2 = threading.Event(), []
    bw.type_soon(r, "queued for 'session 2'", True, done=lambda e: (res2.append(e), ev.set()))
    tmux("rename-window", "-t", r, "someone else")
    ev.wait(15); first.join(15)
    check("a window renamed after the send was queued: refused", res2 and "window name" in str(res2[0]), res2)
    check("…only the send ahead of it went in", subs(r)[-1] == wire("a long one ahead\n" + "x" * 50), subs(r)[-2:])

    # 3) the same target: in order, never interleaved, the automatic path (type_text straight) included
    t = pids[3]
    n0 = len(subs(t))
    texts = [f"ordered {i}" + ("\nsecond line\nthird line" if i % 2 else "") for i in range(8)]
    evs = []
    for i, x in enumerate(texts):
        e = threading.Event(); evs.append(e)
        bw.type_soon(t, x, True, done=lambda err, e=e: e.set())
        if i == 3:                                   # an automatic send, from another thread, mid-way
            auto = threading.Thread(target=lambda: bw.auto_run_card({"do": "send", "to": t, "text": "auto, whole\nand intact"}))
            auto.start()
    for e in evs:
        e.wait(30)
    auto.join(30)
    got = subs(t)[n0:]
    check("8 queued sends to one target land in order, each whole", [g for g in got if g.startswith("ordered")] == [wire(x) for x in texts], got)
    check("…and an automatic send from another thread went in whole, between them, never mixed",
          got.count(wire("auto, whole\nand intact")) == 1 and len(got) == 9, got)

    # 4) what the fix adds to a send that goes at once, at p50: the pane's identity right before typing, checked against
    # the card's, and the look at the box before Enter (the stand-in's box holds text, as after real typing)
    m = pids[4]
    json.dump({"state": "idle", "draft": "typed", "v": 1}, open(PANES[m]["ctl"], "w"))
    until(lambda: box(m) == "typed", 4)
    stamp, ms = bw.card_ident(m), []
    for _ in range(25):
        t0 = time.perf_counter()
        assert bw.pane_mismatch(m, stamp) == ""
        assert bw.typed_in(m)
        ms.append((time.perf_counter() - t0) * 1000)
    p50 = statistics.median(ms)
    check(f"added per send: p50 {p50:.1f} ms, max {max(ms):.1f} ms (budget 50 ms at p50)", p50 < 50, ms)
finally:
    subprocess.run(["tmux", "-L", SOCK, "kill-server"], capture_output=True)

print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
