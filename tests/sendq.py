#!/usr/bin/env python3
"""Sends from the page to a session that can't take them now are held, never refused (owner, 2026-12-16: a dictated
send to a working session said 'busy' and was dropped). A stand-in Claude (tests/sendq/fake-claude.py) in a private
tmux server: working (typed now: Claude Code queues it), a permission prompt on screen (held, no key reaches the
prompt, delivered once it's answered, in order, exactly once), text already in its box (held, never overwritten or
mixed, delivered once the box is empty), held sends kept on disk across a restart, and ✕ (cancel) taking one back.
Then a stand-in Codex (tests/codex/fake-codex.py): held while it works, delivered within 1 s of its turn's end, never
mid-turn; Codex dying mid-turn and started again in its pane, and the pane's process replaced (a new pid): delivered to
the session there; Send now.
   python3 tests/sendq.py"""
import importlib.machinery, importlib.util, json, os, subprocess, sys, tempfile, time, types

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]
T = tempfile.mkdtemp(prefix="baton-sendq-test-")
SOCK = "baton-sendq-%d" % os.getpid()
os.makedirs(os.path.join(T, "panes"))
os.environ.update(TOKENBATON_HOME=T, TOKENBATON_TMUX_SOCKET=SOCK, TOKENBATON_BOARD_AUTOLABEL="0", TOKENBATON_SENDQ_POLL_S="0.2")
os.environ.pop("TMUX", None)
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
bw.sessions_stale = lambda: None           # no background scans of every pane: this test looks at one
fails = 0
CTL, OUT = os.path.join(T, "ctl.json"), os.path.join(T, "out.log")


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else "")); fails += not cond


def tmux(*a):
    return subprocess.run(["tmux", "-L", SOCK, *a], capture_output=True, text=True).stdout


V = [0]


def ctl(state, draft=None):
    d = {"state": state}
    if draft is not None:
        V[0] += 1; d.update(draft=draft, v=V[0])
    json.dump(d, open(CTL + ".tmp", "w")); os.replace(CTL + ".tmp", CTL)


def log():
    return open(OUT).read().splitlines() if os.path.exists(OUT) else []


def until(cond, t=8):
    end = time.time() + t
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.1)
    return cond()


def state_is(p, want, t=6):
    return until(lambda: (bw.find(p) or types.SimpleNamespace(state=None)).state == want, t)


def held(p):
    return [x["text"] for x in bw.sendq_of(p)]


try:
    tmux("-f", "/dev/null", "new-session", "-d", "-s", "t", "-x", "160", "-y", "45", "sleep 3600")
    ctl("busy")
    p = tmux("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "t:",
             f"env FAKE_CTL={CTL} FAKE_OUT={OUT} python3 {HERE}/sendq/fake-claude.py").strip()
    check("the stand-in reads as a working Claude", state_is(p, "busy"))

    # 1) working, empty box: typed now (Claude Code queues it), not held
    t0 = time.time(); r = bw.page_send(p, bw.find(p), "first while working")
    check("a send to a working session is typed at once, not refused", r.get("done") == "sent", r)
    check("…and reaches it exactly once", log().count("SUBMIT first while working") == 1, log())
    check("…within the budget (< 2 s)", time.time() - t0 < 2, time.time() - t0)

    # 2) a permission prompt on screen: held, in order, nothing typed into the prompt, delivered once it's answered
    ctl("ask"); check("the stand-in shows a permission prompt", state_is(p, "ask"))
    t0 = time.time(); r2 = bw.page_send(p, bw.find(p), "second, during the prompt")
    took = time.time() - t0
    r3 = bw.page_send(p, bw.find(p), "third, behind it")
    check("a send during a prompt is held, not refused", "queued" in r2 and r2["queued"]["why"] == "it is showing a prompt", r2)
    check("…and the queued state comes back at once (< 0.5 s)", took < 0.5, took)
    check("a later send waits behind it", "queued" in r3 and held(p) == ["second, during the prompt", "third, behind it"], held(p))
    time.sleep(1.5)
    check("no key reaches the prompt while it is on screen", not [l for l in log() if l.startswith("PROMPTKEY")], log())
    check("held sends are on disk (a reload or a restart keeps them)",
          [x["text"] for x in json.load(open(bw.SENDQ_F)).get(p, [])] == ["second, during the prompt", "third, behind it"])
    ctl("busy")                                 # answered: the turn goes on
    check("once the prompt is gone both are delivered", until(lambda: not held(p)), held(p))
    subs = [l for l in log() if l.startswith("SUBMIT")]
    check("…in order, each exactly once", subs == ["SUBMIT first while working", "SUBMIT second, during the prompt", "SUBMIT third, behind it"], subs)
    check("…and still no key into the prompt", not [l for l in log() if l.startswith("PROMPTKEY")], log())

    # 3) text already in its input box: held, never overwritten or mixed; sent once the box is empty
    ctl("idle", draft="half typed by hand"); check("the stand-in is idle with a draft", state_is(p, "idle"))
    until(lambda: bw.send_look(p)[0] == "half typed by hand", 3)
    r4 = bw.page_send(p, bw.find(p), "fourth, after the draft")
    check("a send to a session with text in its box is held", "queued" in r4 and r4["queued"]["why"] == "its input box has text", r4)
    time.sleep(1.2)
    check("…the box's text is left as it was", bw.send_look(p)[0] == "half typed by hand", bw.send_look(p))
    check("…and nothing was submitted meanwhile", not [l for l in log() if "fourth" in l or "half typed" in l], log())
    ctl("idle", draft="")                       # the owner clears it (or sends it themselves)
    check("once the box is empty it is delivered", until(lambda: not held(p)), held(p))
    check("…exactly once, never mixed with the draft", [l for l in log() if "fourth" in l] == ["SUBMIT fourth, after the draft"], log())

    # 4) idle and empty: typed at once (no added wait)
    t0 = time.time(); r5 = bw.page_send(p, bw.find(p), "fifth, idle")
    check("an idle session takes a send at once", r5.get("done") == "sent" and log().count("SUBMIT fifth, idle") == 1, (r5, log()))
    check("…within the budget (< 1.5 s)", time.time() - t0 < 1.5, time.time() - t0)

    # 5) a restart keeps held sends, and ✕ takes one back so it is never sent
    ctl("ask"); state_is(p, "ask")
    r6 = bw.page_send(p, bw.find(p), "sixth, cancelled")
    r7 = bw.page_send(p, bw.find(p), "seventh, kept")
    until(lambda: not bw._sendq_run, 3) or time.sleep(0.5)
    bw._sendq = None                             # what a restarted baton reads back
    check("a restart reads the held sends back", held(p) == ["sixth, cancelled", "seventh, kept"], held(p))
    check("cancel gives the text back", bw.sendq_cancel(p, r6["queued"]["q"]) == "sixth, cancelled")
    check("cancelling one already gone gives nothing", bw.sendq_cancel(p, r6["queued"]["q"]) == "")
    bw.sendq_start()
    ctl("idle")
    check("the rest is delivered after the restart", until(lambda: not held(p)), held(p))
    check("…the cancelled one never", "SUBMIT sixth, cancelled" not in log() and log().count("SUBMIT seventh, kept") == 1, log())

    # 6) Codex and pi: held while they work (their own mid-turn queueing isn't relied on); a menu / no box: held
    S = lambda **k: types.SimpleNamespace(**{"id": p, "state": "idle", "harness": "claude", **k})
    check("a working Codex session is held", bw.send_hold(S(harness="codex", state="busy")) == "it is working")
    check("a working pi session is held", bw.send_hold(S(harness="pi", state="busy")) == "it is working")
    check("a session on tokenbaton's own prompt is held", bw.send_hold(S(tb_prompt={"why": "limit"})) == "Claude Code isn't running there")
    orig = bw.send_look; bw.send_look = lambda pid: (None, False)
    check("no input box on screen (a menu): held", bw.send_hold(S()) == "a prompt or menu is on screen")
    bw.send_look = orig
    check("the pane's typing log has no key into a prompt, all test long", not [l for l in log() if l.startswith("PROMPTKEY")], log())

    # 7) the session ends with a send held: it leaves the queue for a log, never typed into whatever gets the pane id
    ctl("ask"); state_is(p, "ask")
    bw.page_send(p, bw.find(p), "eighth, the session ends")
    r9 = bw.page_send(p, bw.find(p), "ninth, the session ends")
    bw.sendq_all()[p][0]["ppid"] = "1"                     # as if tmux, started again, gave this pane id to another one
    real_started = bw._tmux_started; bw._tmux_started = lambda: time.time()
    bw.sendq_kick(p)
    check("a held send for a session that ended leaves the queue", until(lambda: not held(p)), held(p))
    ended = [json.loads(l)["text"] for l in open(bw.SENDQ_F + ".ended.jsonl")] if os.path.exists(bw.SENDQ_F + ".ended.jsonl") else []
    check("…kept in the ended log, text and all, in order", ended == ["eighth, the session ends", "ninth, the session ends"], ended)
    ctl("idle"); time.sleep(1.5)
    check("…and never typed", not [l for l in log() if "session ends" in l], log())
    bw._tmux_started = real_started

    # 8) Codex (live 2026-12-16: a held send waited while Codex sat idle, then went in mid-turn). A stand-in Codex
    # (tests/codex/fake-codex.py): its status line is the model's own header, cut by the pane's width so that no timer
    # shows, and its turn writes more tool output than the last 256 kB of its rollout hold
    CX, SUB, CXH = os.path.join(T, "cx.ctl"), os.path.join(T, "cx.out"), os.path.join(T, "codex")
    os.makedirs(os.path.join(CXH, "sessions")); open(CX, "w").close()
    cxsub = lambda: open(SUB).read().splitlines() if os.path.exists(SUB) else []
    cx = lambda *c: open(CX, "a").write("".join(x + "\n" for x in c))
    SID = "01a279f2-f976-7d60-a2b9-3fe8352c5cd5"
    fake = f"python3 {HERE}/codex/fake-codex.py"
    env = f"env CODEX_HOME={CXH} FAKE_CTL={CX} FAKE_SUBMITS={SUB} FAKE_SID={SID}"
    # the shell stays; Codex runs in it, and runs again (resumed) when it ends: a restart in the same pane
    c = tmux("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "t:",
             f"sh -c '{env} {fake}; {env} {fake} resume {SID}; sleep 3600'").strip()
    check("the stand-in reads as an idle Codex", until(lambda: (bw.find(c) or types.SimpleNamespace(harness="", state="")).harness == "codex"
                                                        and bw.find(c).state == "idle", 10))
    LONG = "Investigating where the upload section belongs and whether it should move into quickstart " * 2
    cx("work " + LONG, "spam 400")
    check("Codex working (its header cut, no timer on screen; 400 kB of output since its turn began)", state_is(c, "busy"))
    r = bw.page_send(c, bw.find(c), "codex: one, while it works")
    check("a send to a working Codex is held", "queued" in r and r["queued"]["why"] == "it is working", r)
    time.sleep(2)
    check("…nothing is typed into its running turn", not [l for l in cxsub() if l.startswith(("KEY_", "SUBMIT"))], cxsub())
    cx("spam 300"); time.sleep(1.5)
    check("…still nothing as the turn writes on", not [l for l in cxsub() if l.startswith(("KEY_", "SUBMIT"))], cxsub())
    t0 = time.time(); cx("done")
    check("its turn ends: delivered", until(lambda: "SUBMIT codex: one, while it works" in cxsub(), 5), cxsub())
    took = time.time() - t0
    check(f"…within 1 s of the turn's end ({took:.2f} s)", took < 1.0, took)
    check("…exactly once, never mid-turn", cxsub().count("SUBMIT codex: one, while it works") == 1
          and not [l for l in cxsub() if l.startswith("KEY_")], cxsub())
    until(lambda: bw.find(c).state == "idle", 5)

    # Codex dies mid-turn and is started again in its pane (resumed): the rollout's last turn never ended
    cx("work Running the upload tests")
    state_is(c, "busy")
    r = bw.page_send(c, bw.find(c), "codex: two, across a restart")
    check("held while it works", "queued" in r, r)
    old_cpid = bw.find(c).cpid
    time.sleep(1); cx("die")
    check("Codex started again in the same pane, the send delivered to it",
          until(lambda: "SUBMIT codex: two, across a restart" in cxsub(), 8), (cxsub(), bw.sendq_of(c)))
    check("…by the new Codex (not the one that died)", bw.find(c).cpid != old_cpid)
    until(lambda: bw.find(c).state == "idle", 5)

    # a new process in the pane (tmux respawn: the pane's pid changes); the same tmux server, so the same pane
    cx("work Checking the build")
    state_is(c, "busy")
    r = bw.page_send(c, bw.find(c), "codex: three, after a respawn")
    old_ppid = r["queued"]["ppid"]
    time.sleep(0.5)
    tmux("respawn-pane", "-k", "-t", c, f"{env} {fake} resume {SID}")
    check("the pane's process changed", until(lambda: (bw.find(c) or types.SimpleNamespace(ppid=old_ppid)).ppid != old_ppid, 8))
    check("…the held send goes to the session started again there, not to the ended log",
          until(lambda: "SUBMIT codex: three, after a respawn" in cxsub(), 8), (cxsub(), bw.sendq_of(c)))
    check("…once", cxsub().count("SUBMIT codex: three, after a respawn") == 1, cxsub())
    ended = [json.loads(l)["text"] for l in open(bw.SENDQ_F + ".ended.jsonl")] if os.path.exists(bw.SENDQ_F + ".ended.jsonl") else []
    check("…and it never went to the ended log", "codex: three, after a respawn" not in ended, ended)

    # 9) one that can't go says why on the page, with Send now; Send now types it at once
    until(lambda: bw.find(c).state == "idle", 5)
    cx("work Long refactor of the upload module")
    state_is(c, "busy")
    r = bw.page_send(c, bw.find(c), "codex: four, sent now")
    q = r["queued"]["q"]
    check("the page gets each held send's reason", [x["why"] for x in bw.sendq_of(c)] == ["it is working"], bw.sendq_of(c))
    t0 = time.time(); done = bw.sendq_now(c, q)
    check("Send now types it at once, though Codex works (Codex takes it mid-turn)", done == "sent"
          and "SUBMIT codex: four, sent now" in cxsub() and not bw.sendq_of(c), (done, cxsub()[-3:], bw.sendq_of(c)))
    check(f"…in time ({time.time() - t0:.2f} s < 3)", time.time() - t0 < 3)
    check("…a second Send now of the same: nothing (already sent)", bw.sendq_now(c, q) == "")
    cx("done"); until(lambda: bw.find(c).state == "idle", 5)
    tmux("send-keys", "-t", c, "-l", "my own words")
    until(lambda: bw.send_look(c)[0] == "my own words", 3)
    r = bw.page_send(c, bw.find(c), "codex: five, behind a draft")
    try:
        bw.sendq_now(c, r["queued"]["q"]); refused = ""
    except ValueError as e:
        refused = str(e)
    check("Send now never overwrites text in its box: refused, saying why", "other text" in refused, refused)
    check("…the send stays held, the draft as it was", [x["text"] for x in bw.sendq_of(c)] == ["codex: five, behind a draft"]
          and bw.send_look(c)[0] == "my own words", (bw.sendq_of(c), bw.send_look(c)))
    bw.sendq_cancel(c, r["queued"]["q"])
    tmux("kill-pane", "-t", c)
finally:
    tmux("kill-server"); __import__("shutil").rmtree(T, ignore_errors=True)
print("FAILED: %d" % fails if fails else "all ok")
sys.exit(1 if fails else 0)
