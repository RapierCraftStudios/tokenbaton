#!/usr/bin/env python3
"""While the owner works in a session themselves, its copilot stays out of its decision (owner, 2026-12-24).

What counts as the owner's input and what doesn't; a choice put while they are there is held (no tray item, no wake, the
snapshot says 'owner is in this session'); 15 minutes after their last input it is raised, with one wake; an open decision
is never raised twice, over any number of turn ends; once handled, the same words are a new one. No tmux (a name of its own that no server has), no copilot turn, no
waiting: the clock is moved.                                                       python3 tests/owner-in-session.py"""
import datetime, importlib.machinery, importlib.util, json, os, sys, tempfile, time, types

TMP = tempfile.mkdtemp(prefix="baton-owner-in-test-")
os.environ["TOKENBATON_HOME"] = TMP                 # never the real state dir
os.environ.pop("TOKENBATON_BOARD_TEST", None)
os.environ["TOKENBATON_TMUX_SOCKET"] = f"baton-unit-none-{os.getpid()}"
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({str(detail)[:700]})" if detail != "" and not cond else ""))
    fails += not cond


# ── the stage: a clock, sessions with transcripts, a copilot that is never run, and no tmux at all ──
real, skew = time.time, [0.0]
time.time = lambda: real() + skew[0]
iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat().replace("+00:00", "Z")
PROJ = os.path.join(TMP, "shop")
os.makedirs(PROJ)
SESS, SID = {}, {}
bw.board.tmux = lambda *a, **k: ""
bw.board.TMUX_ARGS = ["-L", os.environ["TOKENBATON_TMUX_SOCKET"]]
bw.sessions = lambda fresh=False: list(SESS.values())
bw.sessions_last = lambda: list(SESS.values())
bw.find = lambda pid: SESS.get(pid)
bw.session_id_for = lambda pid: SID.get(pid)
bw.transcript_path = lambda sid: os.path.join(TMP, f"{sid}.jsonl")
bw.panes_info = lambda *a: {p: {"cwd": PROJ, "session": "t"} for p in SESS}
bw.dec_panes_gone = lambda pids: {p for p in pids if p not in SESS}
bw._branch = lambda cwd: "main"
bw.type_wait = lambda *a, **k: "sent"
bw.type_soon = lambda *a, **k: None
bw.kick = lambda *a: None
bw.asks_capture_session = lambda *a, **k: None
COP = {"key": "shop-1", "name": "Shop", "rule": PROJ, "t": real()}
bw.pcops = lambda *a, **k: [COP]
bw.pcop_get = lambda key: COP if key == "shop-1" else None
bw._choice_boot[0] = []
n = [0]


def sess(state="idle"):
    """a new session, so no check leans on the one before"""
    n[0] += 1
    pid, sid = f"%{n[0]}", f"{n[0]:08d}-1"
    SID[pid] = sid
    SESS[pid] = types.SimpleNamespace(id=pid, state=state, title=sid, label=sid, since=datetime.datetime.fromtimestamp(time.time() - 60),
                                      body=[], job="", stuck="", draft="", suggest="", loc="", acct="1", ask_from="")
    open(bw.transcript_path(sid), "w").close()
    return pid


def say(pid, who, text):
    skew[0] += 2                                    # each thing said has a second of its own
    with open(bw.transcript_path(SID[pid]), "a") as f:
        f.write(json.dumps({"type": who, "timestamp": iso(time.time()), "message": {"role": who, "content": [{"type": "text", "text": text}]}}) + "\n")


def scan(*new):
    bw.choice_scan(bw.sessions(), list(new))


def ended(pid, text, words="<task-notification>\n<task-id>x</task-id>\n</task-notification>"):
    """a turn that ends with this text, as the monitor hands it on. It was started by words (a job's report, not the owner)"""
    say(pid, "user", words)
    scan({"id": pid, "from": "idle", "to": "busy"})
    say(pid, "assistant", text)
    e = {"t": time.time(), "id": pid, "from": "busy", "to": "idle", "label": pid}
    bw.auto_event(e)
    scan(e)


def wake(pid):
    """every queued event, taken as a wake turn takes it: the lines the copilot would read about this session ([]: none)"""
    with bw._auto_lock:
        bw.pcop_tag_q()
        evs = bw.wq_take(lambda e: True)
    out = bw.auto_lines(evs, bw.auto_settings())[1]
    bw.wq_done(evs)
    return [x for x in out if f" {pid} \"" in x]


def tray(pid):
    bw._cache = bw.sessions()
    return [x for x in bw.decisions_build()["items"] if x["kind"] == "choice" and x["to"] == pid]


def line(pid):
    with bw.cop_in(COP):
        snap = bw.cop_snapshot()
    ls = snap.split("\n")
    i = next(i for i, l in enumerate(ls) if l.startswith(f"- {pid} "))
    return "\n".join([ls[i]] + [l for l in ls[i + 1:i + 8] if l.startswith("    ")])


later = lambda s: skew.__setitem__(0, skew[0] + s)
Q = "Which do you want?\n- **(a)** Ship now.\n- **(b)** Wait for Monday.\n\nI recommend (a)."
MIN = 60

# ── 1. what is the owner's input ──
check("the window is 15 minutes", bw.auto_t("owner_in") == 15 * MIN)
for name, do in {
    "keys in its terminal tile": lambda p: bw.term_input(p, []),
    "the reply box": lambda p: bw.page_send(p, SESS[p], "go on"),
    "a key button": lambda p: bw.card_act("/api/key", p, SESS[p], {"key": "Escape"}),
    "text put in its input box": lambda p: bw.card_act("/api/draft", p, SESS[p], {"text": "x"}),
}.items():
    p = sess()
    do(p)
    check("counts: " + name, bw.owner_in(p))
CARD = {"cid": "c1", "cop": {"why": "x", "user": ""}}
for name, do in {
    "a copilot's send card": lambda p: bw.card_act("/api/send", p, SESS[p], {"text": "go", **CARD}),
    "a copilot's draft card": lambda p: bw.card_act("/api/draft", p, SESS[p], {"text": "go", "cid": "c2"}),
    "a copilot's key card": lambda p: bw.card_act("/api/key", p, SESS[p], {"key": "1", "cid": "c3"}),
    "a card of an approve-all batch": lambda p: bw.batch_card({"do": "send", "to": p, "text": "go", "cop": CARD["cop"]}, seen=SESS[p]),
    "baton's own held send": lambda p: bw.sendq_add(p, "continue", "its account moved", SESS[p]),
    "a peer's message in its transcript": lambda p: say(p, "user", '<cross-session-message from="other">hello</cross-session-message>'),
}.items():
    p = sess()
    do(p)
    check("doesn't count: " + name, not bw.owner_in(p))


def by_rule(p):
    with bw.dec_as("auto", "standing approval"):
        bw.card_act("/api/send", p, SESS[p], {"text": "go"})


p = sess()
by_rule(p)
check("doesn't count: a card that runs by itself", not bw.owner_in(p))

# typing straight into tmux: a client's activity moves with its keys, never with send-keys
p, p2 = sess(), sess()
t = int(time.time())
C = lambda act, pane: bw.owner_clients([f"/dev/pts/9\t120\t40\t{act}\tmain\t{pane}"])
C(t - 50, p)
check("a client just seen: no input yet", not bw.owner_in(p))
C(t - 50, p)
check("…nor while its activity stands still (a script's send-keys)", not bw.owner_in(p))
C(t, p2)
check("switching windows is no input to either", not bw.owner_in(p) and not bw.owner_in(p2))
C(t + 1, p2)
check("keys in the window it shows are", bw.owner_in(p2) and not bw.owner_in(p))
bw.owner_clients(["/dev/pts/9\t120\t40\tx"])
check("a cut row is passed over", True)

# ── 2. it suppresses ──
p = sess()
bw.term_input(p, [])
ended(p, Q)
check("no tray item while the owner is there", not tray(p) and not bw.ds().pending(kind="choice", session=p), tray(p))
ls = wake(p)
check("no copilot is woken, not by the turn end either", not ls, ls)
l = line(p)
check("the snapshot says 'owner is in this session'", "your move, owner is in this session for" in l, l)
check("…and doesn't tell the copilot of a pending decision", "PENDING OWNER DECISION" not in l and "Decisions tray" not in l, l)
check("the main copilot's count leaves it out", "with a choice for the owner" not in bw.pcop_status(COP), bw.pcop_status(COP))
real_quiet, bw.auto_quiet = bw.auto_quiet, lambda *a: False
idles = lambda p: [e for e in bw.auto_idle(bw.auto_settings(), [SESS[p]]) if e["id"] == p]
bw.auto_idle(bw.auto_settings(), [SESS[p]])
later(5 * MIN)
check("no idle reminder about it", not idles(p))
ended(p, "The index is rebuilt. All 40 checks pass.")
ls = wake(p)
check("a turn end that puts no decision still wakes, as before", len(ls) == 1 and "The index is rebuilt" in ls[0], ls)
check("the decision is still held after that turn", p in bw.choices_held())

# an item that was there before the owner came
p = sess()
ended(p, Q)
check("without the owner it is raised at once, as before", len(tray(p)) == 1 and not tray(p)[0].get("here"), tray(p))
bw.term_input(p, [])
scan()
check("the owner comes before its wake ran: no wake", not wake(p))
check("the item stays, marked", len(tray(p)) == 1 and tray(p)[0].get("here") is True, tray(p))
check("…and so does its line in the snapshot", "owner is in this session" in line(p) and "PENDING OWNER DECISION" not in line(p), line(p))
later(15 * MIN + 1)
scan()
ls = wake(p)
check("they left it open: its one wake comes then", len(ls) == 1 and "CHOICE FOR THE USER" in ls[0], ls)
check("…the mark is gone and the line is back", not tray(p)[0].get("here") and "PENDING OWNER DECISION since" in line(p), (tray(p), line(p)))

# ── 3. a copilot's or a card's input doesn't suppress ──
p = sess()
bw.card_act("/api/send", p, SESS[p], {"text": "status?", **CARD})
by_rule(p)
ended(p, Q)
ls = wake(p)
check("after a copilot's card the decision is raised and wakes at once", len(tray(p)) == 1 and sum("CHOICE FOR THE USER" in x for x in ls) == 1, ls)
check("…and the snapshot says it is pending", "PENDING OWNER DECISION" in line(p), line(p))

# ── 4. the 15 minutes, and one wake ──
p = sess()
bw.term_input(p, [])
t0 = time.time()
ended(p, Q)
later(10 * MIN)
bw.term_input(p, [])                                # still there: the 15 minutes start again
later(14 * MIN)
scan()
check("14 minutes after the last input: nothing", not tray(p) and not wake(p))
later(MIN + 1)
scan()
check("15 minutes after it: raised, from when the session put it", len(tray(p)) == 1 and 0 < tray(p)[0]["t"] - t0 < 30, tray(p))
ls = wake(p)
check("…with one wake that quotes it", len(ls) == 1 and "CHOICE FOR THE USER" in ls[0] and "(a) Ship now" in ls[0], ls)
got = []
for _ in range(4):
    later(5 * MIN)
    scan()
    got += wake(p)
    got += idles(p)
check("…and never another one, nor an idle reminder", not got, got)

# answered while held
p = sess()
bw.term_input(p, [])
ended(p, Q)
say(p, "user", "(a), go.")
scan()
later(16 * MIN)
scan()
check("a decision the owner answered there is never raised", not tray(p) and not wake(p) and p not in bw.choices_held())

# baton restarts meanwhile
p = sess()
bw.term_input(p, [])
ended(p, Q)
bw._owner_at.clear(); bw._choice_held.clear()
bw.owner_load()
scan()
check("a restart keeps who is where and what is held", bw.owner_in(p) and p in bw.choices_held() and not tray(p), bw.choices_held())
later(16 * MIN)
scan()
check("…and it is raised in time", len(tray(p)) == 1 and len(wake(p)) == 1)

# ── 5. one decision, several turn ends ──
p = sess()
ended(p, Q)
i1 = tray(p)[0]["id"]
check("raised, one wake", sum("CHOICE FOR THE USER" in x for x in wake(p)) == 1)
got = []
for i in range(3):
    later(2 * MIN)
    ended(p, f"The job reported again, pass {i}.\n\n" + Q.replace("Which", "**Which**"))
    got += wake(p)
check("three more turn ends with the same decision: no wake", not got, got)
check("…and the same item, not a new one", [x["id"] for x in tray(p)] == [i1], tray(p))
later(1)
bw.decisions_act("dismiss", i1)
bw._choice_due[p] = time.time() + 20
scan()
check("dismissed: the turn end from before that doesn't bring it back", not tray(p) and not wake(p), tray(p))
ended(p, "Which do you want?\n- **(a)** Blue.\n- **(b)** Green.")
check("another decision of the session is raised", len(tray(p)) == 1 and sum("CHOICE FOR THE USER" in x for x in wake(p)) == 1)
p2 = sess()
ended(p2, Q)
check("the same words of another session are its own decision", len(tray(p2)) == 1 and sum("CHOICE FOR THE USER" in x for x in wake(p2)) == 1)
p = sess()
got = []
for i in range(3):                                  # the owner talks it over; the session puts it again each time
    bw.page_send(p, SESS[p], f"and what about {i}?")
    ended(p, Q, words=f"and what about {i}?")
    got += wake(p)
check("the owner talking it over in three turns: no item, no wake", not got and not tray(p), got)
later(16 * MIN)
scan()
ls = wake(p)
check("…then one item and one wake", len(tray(p)) == 1 and len(ls) == 1 and "CHOICE FOR THE USER" in ls[0], ls)

# ── 6. handled, and then asked again in the same words: a new decision ──
def answered(p, i):
    bw.page_send(p, SESS[p], "(a), go.")
    say(p, "user", "(a), go.")


def retracted(p, i):
    check("  the copilot retracts it", bw.dec_retract(i, "settled")[0] == i)


ask_n = [0]


def asked(p, i):
    """the copilot asks the user about it: the same decision, open as a question until that is settled"""
    ask_n[0] += 1
    q = f"q{ask_n[0]}"
    later(1)
    bw.cop_questions_add(bw.cop_ask({"id": q, "title": "Ship now?", "options": ["Ship now", "Monday"], "to": p}, {}), "turn")
    scan()
    check("  the copilot's question replaces it", bw.ds().get(i)["how"] == "asked", bw.ds().get(i))
    ended(p, Q)
    check("  a turn end while that question is open: nothing", not tray(p) and not wake(p), tray(p))
    later(1)
    bw.cop_question_close(next(a["ref"] for a in bw.ds().pending(kind="ask", session=p)), "dismissed")
    scan()
    check("  nor does the same turn end after it is settled", not tray(p) and not wake(p), tray(p))


for name, do, there in (("answered in the session", answered, True), ("dismissed", lambda p, i: bw.decisions_act("dismiss", i), False),
                        ("retracted", retracted, False), ("asked by the copilot and settled", asked, False)):
    p = sess()
    ended(p, Q)
    i1 = tray(p)[0]["id"]
    wake(p)
    later(5)
    do(p, i1)
    ended(p, Q, **({"words": "(a), go."} if there else {}))
    if there:
        scan()
        check(f"{name}, asked again while the owner is there: held", not tray(p) and not wake(p) and p in bw.choices_held(), tray(p))
        later(15 * MIN + 1)
        scan()
    its, ls = tray(p), wake(p)
    check(f"{name}, asked again: a new item and one wake", len(its) == 1 and its[0]["id"] != i1 and sum("CHOICE FOR THE USER" in x for x in ls) == 1, (its, ls))
    i2, got = its[0]["id"] if its else "", []
    for i in range(2):
        later(2 * MIN)
        ended(p, f"Pass {i}.\n\n" + Q)
        got += wake(p)
    check("…and its repeats add nothing", not got and [x["id"] for x in tray(p)] == [i2], (got, tray(p)))

# the owner replied and the session asked again before one scan saw either
p = sess()
ended(p, Q)
wake(p)
say(p, "user", "(b).")
ended(p, Q, words="and now?")
scan()
check("a reply and the next ask within one scan: raised as new", len(tray(p)) == 1 and sum("CHOICE FOR THE USER" in x for x in wake(p)) == 1, tray(p))

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
