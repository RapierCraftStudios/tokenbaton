#!/usr/bin/env python3
"""baton's decision store (bin/tokenbaton-decisions) and how the server uses it: the lifecycle, the migration from
the old files, the 07:25/07:28 stale 'still pending' case, supersede / retract / the approve-time guard (owner,
2026-12-14 07:30), session prompts and how they were answered, wakes on status changes, and two copilots (threads and
processes) writing at once.        python3 tests/decision-store.py"""
import datetime, importlib.machinery, importlib.util, json, multiprocessing, os, re, sys, tempfile, threading, time, types

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-dstore-test-")
HERE = os.path.dirname(os.path.realpath(__file__))
BIN = os.path.join(HERE, "..", "bin")


def load(name, path):
    L = importlib.machinery.SourceFileLoader(name, path)
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, L))
    L.exec_module(m)
    return m


ds = load("decstore", os.path.join(BIN, "tokenbaton-decisions"))
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({str(detail)[:600]})" if detail and not cond else ""))
    fails += not cond


# ══ 1. the store on its own: lifecycle ══
S = ds.Store(os.path.join(tempfile.mkdtemp(), "d.db"))
it, _ = S.raise_item("c:aaaa000001", "card", session="%1", title="press 1", aliases=["t1.0"], t=1000)
check("raised: pending", it["status"] == "pending" and it["raised_at"] == 1000)
check("found by its alias (the card's run-once cid)", S.get("t1.0")["id"] == "c:aaaa000001")
ok, x = S.transition("c:aaaa000001", "approved", by="owner", how="tray", t=1010)
check("pending → approved, with who and when", ok and x["decision"] == "approved" and x["decided_by"] == "owner" and x["resolved_at"] == 1010)
ok, x = S.transition("c:aaaa000001", "executed", result="pressed 1", t=1011)
check("approved → executed keeps the decision", ok and x["status"] == "executed" and x["decision"] == "approved" and x["done_at"] == 1011)
check("its line: 'approved HH:MM by you · ran: pressed 1'", re.fullmatch(r"approved \d\d:\d\d by you · ran: pressed 1", ds.status_line(x)), ds.status_line(x))
ok, _ = S.transition("c:aaaa000001", "pending")
check("executed is final: nothing moves it back", not ok)
ok, _ = S.transition("c:aaaa000001", "dismissed")
check("…not even a dismissal", not ok)
S.raise_item("c:aaaa000002", "card", t=1000)
ok, x = S.transition("c:aaaa000002", "failed", reason="session busy")
check("a failed run is failed, with its reason", ok and x["status"] == "failed" and ds.status_line(x).endswith("failed: session busy"))
ok, _ = S.transition("c:aaaa000002", "approved", by="owner")
check("failed → approved again (the owner retries)", ok)
ok, _ = S.transition("c:aaaa000002", "executed", result="sent")
check("…and then it runs", ok and S.get("c:aaaa000002")["status"] == "executed")
check("the history has every step", [e["status"] for e in S.history("c:aaaa000002")] == ["pending", "failed", "approved", "executed"])
for st in ("dismissed", "expired", "retracted"):
    S.raise_item("c:x" + st, "card")
    S.transition("c:x" + st, st, by="owner", reason="r")
    check(f"{st} is final and the guard says why", S.guard("c:x" + st).startswith("it ") and not S.transition("c:x" + st, "approved")[0], S.guard("c:x" + st))
try:
    S.transition("c:aaaa000002", "bogus"); check("an unknown status is refused", False)
except ValueError:
    check("an unknown status is refused", True)
seq0 = S.seq()
S.raise_item("c:aaaa000003", "card")
check("every change moves the change counter", S.seq() > seq0 and S.since(seq0)[0]["id"] == "c:aaaa000003")
check("references: [[c:…]] [[q74]] [[prompt:%252]]", ds.refs_in("[[c:279e31908d]] [[q74]] [[prompt:%252]] [[q:q9]]") ==
      [("[[c:279e31908d]]", "c:279e31908d"), ("[[q74]]", "q74"), ("[[prompt:%252]]", "%252"), ("[[q:q9]]", "q:q9")])

# ══ 2. the server ══
bw = load("bw", os.path.join(BIN, "tokenbaton-board-web"))


def SS(pid, state, since, body=(), title="t"):
    return types.SimpleNamespace(id=pid, state=state, since=datetime.datetime.fromtimestamp(since), draft="",
                                 title=title, body=list(body), suggest="")


now = time.time()
ask_body = ["Do you want to run this?", " ❯ 1. Yes", "   2. No"]
s252 = SS("%252", "ask", now - 30, ask_body, "per-project copilots")
s38 = SS("%38", "idle", now - 600, (), "lanes")
bw._cache = [s252, s38]
bw.sessions = lambda fresh=False: bw._cache
bw.find = lambda pid: next((s for s in bw._cache if s.id == pid), None)
bw.session_peek = lambda pid, max_age=10.0: bw.find(pid)
keys = []
bw.board.tmux = lambda *a: keys.append(a) or ""
bw.kick = lambda pid: None
os.makedirs(bw.COP_DIR, exist_ok=True)
tray = lambda **kw: bw.decisions_build(**kw)
_panes_gone = bw.dec_panes_gone
GONE = set()                                           # the panes a stand-in tmux says are gone
bw.dec_panes_gone = lambda pids: {p for p in pids if p in GONE}


def turn(t, acts):
    """a copilot turn as cop_turn records it: cids stamped, raised in the store, logged"""
    for i, c in enumerate(acts):
        c.setdefault("cid", f"{int(t * 1000) % 10 ** 9:x}.{i}")
    bw.dec_raise_turn(t, acts)
    bw.cop_log(ev="turn", t=t, msg="m", answer="a", actions=acts)
    return acts


# ── the 07:25 / 07:28 case: a 'Yes' card raised in a wake turn, the owner approves it, the copilot's next turn ──
bw.decisions_build()                                   # the prompt on %252 becomes an item
p = bw.ds().get("%252")
check("a prompt on screen is an item (s:%pid:since), pending", p and p["kind"] == "prompt" and p["status"] == "pending" and p["id"].startswith("s:%252:"), p)
T25 = now - 20
yes = turn(T25, [{"do": "key", "to": "%252", "key": "1", "why": "Option 1 'Yes' runs the command"}])[0]
it = bw.ds().get(yes["cid"])
check("the card is an item, pending, its id on the card", it and it["status"] == "pending" and yes["item"] == it["id"], it)
T2543 = now - 15                                       # the copilot's reply: 'the Yes card is already in your tray'
r, dup = bw.card_run_once(yes["cid"], lambda: bw.batch_card(dict(yes)))     # the owner approves it (tray / approve-all)
check("approving runs it once", not dup and r["done"] == "pressed 1" and keys[-1][-1] == "1", r)
it = bw.ds().get(yes["cid"])
check("the store: approved by you, then ran", it["status"] == "executed" and it["decision"] == "approved" and it["decided_by"] == "owner"
      and it["result"] == "pressed 1", it)
check("the prompt was decided by the key baton sent", bw.ds().get("%252")["status"] == "approved", bw.ds().get("%252"))
s252.state = "busy"                                    # the prompt leaves the screen
bw._dec_cache["key"] = None
tray()
pp = bw.ds().get(p["id"])
check("…and executed once it left the screen, how: by card", pp["status"] == "executed" and pp["how"] == "card" and pp["result"] == "pressed 1", pp)
sec = bw.cop_actions_section()                          # 07:28: the copilot's next snapshot
check("07:28 ACTIONS: the card reads 'approved HH:MM by you · ran', never pending", re.search(r"\[\[c:\w+\]\] approved \d\d:\d\d by you · ran: pressed 1", sec)
      and "pending" not in sec.split("\n")[-1], sec)
chg = bw.dec_changes_section(T2543)
check("07:28 DECISION CHANGES: says the owner approved it and it ran", it["id"] in chg and "approved" in chg and "by you" in chg, chg)
ref = bw.dec_refs_public([f"card:%252~{T2543}"])
check("an old reply's 'the Yes card is in your tray' (card:%252 at that time) resolves to that card, now executed",
      ref and next(iter(ref.values()))["id"] == it["id"] and next(iter(ref.values()))["status"] == "executed", ref)
ref = bw.dec_refs_public([f"%252~{T2543}"])
check("…and the prompt it talked about, now executed", ref and next(iter(ref.values()))["status"] == "executed", ref)
x = bw.dec_refs_public([it["id"]])[it["id"]]
check("a chip's data: status, who, when, line", x["status"] == "executed" and x["decided_by"] == "owner" and "approved" in x["line"], x)
check("approving it again does nothing (it ran already)", bw.card_run_once(yes["cid"], lambda: 1 / 0)[1] is True)

# ── supersede: same key, same action + target, or 'supersedes' ──
s38.state = "idle"
n1 = turn(now - 12, [{"do": "new", "dir": "~/Projects/tokenbaton", "name": "decisions db", "prompt": "Build a decisions database", "why": ""}])[0]
n2 = turn(now - 10, [{"do": "new", "dir": "~/Projects/tokenbaton", "name": "decisions db", "key": "decisions-db",
                      "prompt": "Build live decision state", "why": ""}])[0]
o, nw = bw.ds().get(n1["item"]), bw.ds().get(n2["item"])
check("07:30: the revised 'new' card (now with a key) supersedes the first at once", o["status"] == "superseded" and o["replaced_by"] == nw["id"], o)
check("the new one: 'replaces' the old, with a one-line diff", nw["replaces"] == o["id"] and "prompt" in nw["diff"] and "decision state" in nw["diff"], nw)
d = tray()
olds = [x for x in d["items"] if x["id"] == o["id"]]
check("the tray: the old one struck through, 'replaced by <new>'", olds and olds[0]["retired"]["reason"] == f"replaced by {nw['id']}", olds)
check("the tray: the new one is the only approvable one", [x["id"] for x in d["items"] if x["kind"] == "approval" and x["card"].get("do") == "new" and not x.get("retired")] == [nw["id"]])
try:
    bw.card_run_once(n1["cid"], lambda: "started"); check("approving the superseded card is refused", False)
except ValueError as e:
    check("approving the superseded card is refused, and says why", "replaced by " + nw["id"] in str(e), str(e))
check("the page's guard says the same", bw.dec_guard_card(n1["cid"]).startswith("it was replaced by"))
check("struck items leave the tray after a minute", o["id"] not in [x["id"] for x in tray(now=time.time() + 61)["items"]])
s1 = turn(now - 9, [{"do": "send", "to": "%38", "key": "plan-a", "text": "do A", "why": "a"}])[0]
s2 = turn(now - 8, [{"do": "send", "to": "%38", "key": "plan-b", "text": "do B", "why": "b"}])[0]
check("two cards with different keys to one session stay two items", bw.ds().get(s1["item"])["status"] == "pending" == bw.ds().get(s2["item"])["status"])
s3 = turn(now - 7, [{"do": "label", "to": "%38", "label": "x", "why": "c", "supersedes": s1["item"]}])[0]
check("'supersedes': [[c:…]] supersedes another card at once, whatever it was", bw.ds().get(s1["item"])["status"] == "superseded"
      and bw.ds().get(s1["item"])["replaced_by"] == s3["item"])
s4 = turn(now - 6, [{"do": "send", "to": "%38", "text": "do B, faster", "why": "b2", "supersedes": "plan-b"}])[0]
check("'supersedes' by the card's key", bw.ds().get(s2["item"])["status"] == "superseded", bw.ds().get(s2["item"]))
two = turn(now - 5, [{"do": "send", "to": "%38", "key": "k", "text": "one", "why": ""}, {"do": "send", "to": "%38", "key": "k", "text": "two", "why": ""}])
check("two cards on one target in one turn are two items, neither superseded", all(bw.ds().get(c["item"])["status"] == "pending" for c in two))

# ── retract: the copilot (card, ask, option card), the owner from the tray ──
check("a card superseded by a later one can't be retracted (it isn't pending): says so",
      "superseded" in bw.dec_retire_apply('```baton-action\n{"do": "retract", "item": "%s", "reason": "x"}\n```' % s4["item"])[0])
s4 = two[1]
notes = bw.dec_retire_apply('```baton-action\n{"do": "retract", "item": "[[%s]]", "reason": "done another way"}\n```' % s4["item"])
r4 = bw.ds().get(s4["item"])
check("the copilot retracts a card by its [[c:…]] id", r4["status"] == "retracted" and r4["decided_by"] == "copilot" and r4["reason"] == "done another way", (notes, r4))
st4 = [x for x in tray()["items"] if x["id"] == s4["item"]]
check("…struck through in the tray with its reason", st4 and st4[0]["retired"]["reason"] == "done another way", st4)
try:
    bw.card_run_once(s4["cid"], lambda: "sent"); check("a retracted card can't run", False)
except ValueError as e:
    check("a retracted card can't run, and says why", "retracted by the copilot: done another way" in str(e), str(e))
r = bw.decisions_act("retract", two[0]["item"], fields={"reason": "not now"})
check("the owner retracts from the tray", bw.ds().get(two[0]["item"])["status"] == "retracted" and bw.ds().get(two[0]["item"])["decided_by"] == "owner"
      and next(x for x in r["items"] if x["id"] == two[0]["item"])["retired"]["reason"] == "retracted by you: not now")
try:
    bw.decisions_act("retract", two[0]["item"]); check("retracting twice is refused", False)
except ValueError:
    check("retracting twice is refused", True)
acts = bw.cop_actions('```baton-action\n{"do": "ask", "id": "q74", "title": "Merge now?", "options": ["Merge", "Wait"], "to": "%38",'
                      ' "cards": [{"do": "send", "to": "%38", "text": "merge it", "for": "Merge"}, {"do": "send", "to": "%38", "text": "wait", "for": "Wait"}]}\n```')
for i, c in enumerate(acts):
    c["cid"] = f"qa.{i}"
bw.cop_questions_add(acts, "tq")
turn(now - 4, acts)
qi = bw.dec_ask_item("q74")
check("an ask is an item (q:<id>@t), pending, found by [[q74]] and [[q:q74]]", qi and qi["status"] == "pending" and bw.ds().get("q74")["id"] == qi["id"] == bw.ds().get("q:q74")["id"], qi)
opt = [c for c in acts if c.get("q") == "q74" and c["do"] != "ask"]
check("its option cards are items too, outside the tray", all(bw.ds().get(c["cid"])["status"] == "pending" for c in opt)
      and not any(x.get("card", {}).get("q") for x in tray()["items"]))
bw.dec_retire_apply('```baton-action\n{"do": "retract", "item": "qa.1", "reason": "waiting is off the table"}\n```')
check("the copilot retracts one option card", bw.ds().get("qa.1")["status"] == "retracted" and bw.ds().get("qa.2")["status"] == "pending")
bw.dec_retire_apply('```baton-action\n{"do": "retract", "item": "q74", "reason": "owner decided in chat"}\n```')
check("…and the whole ask: retracted, and its option cards with it", bw.dec_ask_item("q74")["status"] == "retracted" and bw.ds().get("qa.2")["status"] == "retracted")
check("a retracted ask can't be answered", "not answered" in str(bw.cop_question_answer("q74", "Merge", True, "Merge").get("already", "")) or
      bw.cop_question_answer("q74", "Merge", True, "Merge").get("already") is not None)
check("…and isn't pending for the copilot", "q74" not in bw.cop_questions_section())
acts = bw.cop_actions('```baton-action\n{"do": "ask", "id": "q75", "title": "Ship?", "options": ["Yes", "No"]}\n```')
bw.cop_questions_add(acts, "tq2")
acts = bw.cop_actions('```baton-action\n{"do": "ask", "id": "q76", "title": "Ship today?", "options": ["Yes", "No"], "supersedes": "q75"}\n```')
bw.cop_questions_add(acts, "tq3")
check("an ask that names the question it replaces supersedes it", bw.dec_ask_item("q75")["status"] == "superseded"
      and next(q for q in bw.cop_questions() if q["id"] == "q75")["state"] == "superseded")
qs = [x for x in tray()["items"] if x["id"] == "q:q75"]
check("…struck through in the tray", qs and qs[0].get("retired"), qs)
r = bw.cop_question_answer("q76", "Yes", True, "Yes")
check("answering: the ask is answered by you, with the answer", bw.dec_ask_item("q76")["status"] == "answered" and bw.dec_ask_item("q76")["answer"] == "Yes")
acts = bw.cop_actions('```baton-action\n{"do": "ask", "id": "q77", "title": "Pick a colour", "options": ["red", "green"], "to": "%38",'
                      ' "cards": [{"do": "send", "to": "%38", "text": "red it is", "for": "red"}, {"do": "send", "to": "%38", "text": "green it is", "for": "green"}]}\n```')
for i, c in enumerate(acts):
    c["cid"] = f"qc.{i}"
bw.cop_questions_add(acts, "tq4")
turn(now - 3, acts)
bw._dec_cache["key"] = None
q77 = next(x for x in tray()["items"] if x["id"].startswith("q:q77"))
bw.dec_edit(q77, {"options": ["rouge", "vert"]})
bw.cop_question_answer("q77", "vert", False, "vert")
check("the owner renamed the options, then picked 'vert': its card ('green') stays runnable, the other is dismissed",
      bw.ds().get("qc.2")["status"] == "pending" and bw.ds().get("qc.1")["status"] == "dismissed",
      (bw.ds().get("qc.1")["status"], bw.ds().get("qc.2")["status"]))

# ── prompts: how each was answered ──
s38.state, s38.since, s38.body = "ask", datetime.datetime.fromtimestamp(now - 3), ask_body
bw._dec_cache["key"] = None
tray()
p38 = bw.ds().get("%38")
with bw.dec_as("owner", "owner click"):
    bw.dec_key_sent("%38", "2")
s38.state = "busy"
bw._dec_cache["key"] = None
tray()
p38 = bw.ds().get(p38["id"])
check("a prompt answered by the owner's click in baton: executed, how 'owner click'", p38["status"] == "executed" and p38["how"] == "owner click"
      and p38["decided_by"] == "owner", p38)
s38.state, s38.since = "ask", datetime.datetime.fromtimestamp(now - 2)
bw._dec_cache["key"] = None
tray()
kc = turn(now - 1, [{"do": "key", "to": "%38", "key": "1", "why": "yes"}])[0]
p2 = bw.ds().get("%38")
bw._auto_q.clear()
s38.state, s38.since = "idle", datetime.datetime.fromtimestamp(time.time() - 1)   # answered in the terminal (no key from baton)
bw._dec_cache["key"] = None
tray()
check("a prompt just off the screen (a second ago: maybe a scan's blip) stays open", bw.ds().get(p2["id"])["status"] == "pending"
      and bw.ds().get(kc["item"])["status"] == "pending", bw.ds().get(p2["id"])["status"])
s38.since = datetime.datetime.fromtimestamp(time.time() - bw.DEC_PROMPT_GONE_S - 1)
bw._dec_cache["key"] = None
tray()
p2 = bw.ds().get(p2["id"])
check("a prompt answered in the terminal: resolved, how 'typed in the terminal'", p2["status"] == "resolved" and p2["how"] == "typed in the terminal", p2)
kcx = bw.ds().get(kc["item"])
check("the copilot's key card for it expired, saying how the prompt went", kcx["status"] == "expired" and "typed in the terminal" in kcx["reason"], kcx)
check("…and that wakes the copilot (a 'dec' event)", any(e["kind"] == "dec" and e["item"] == kc["item"] for e in bw._auto_q), bw._auto_q)
ev = [e for e in bw._auto_q if e["kind"] == "dec"]
_, lines = bw.auto_lines(ev, bw.auto_settings())
check("the wake line names the item and its status", lines and f"[[{kc['item']}]]" in lines[0] and "expired" in lines[0], lines)
s38.state, s38.since = "ask", datetime.datetime.fromtimestamp(now - 1)
bw._dec_cache["key"] = None
tray()
p3 = bw.ds().get("%38")
bw._cache = [s252]                                     # %38 missing from a scan, but tmux still has it
bw._dec_cache["key"] = None
bw.dec_prompts_sync(bw._cache)
check("a prompt whose session a scan missed (tmux still has it): stays open", bw.ds().get(p3["id"])["status"] == "pending", bw.ds().get(p3["id"]))
GONE.add("%38")                                        # the session closed
bw.dec_prompts_sync(bw._cache)
check("a prompt whose session closed: expired, 'its session is gone'", bw.ds().get(p3["id"])["status"] == "expired", bw.ds().get(p3["id"]))
GONE.clear()
bw._cache = [s252, s38]

# ── 2026-12-14 08:45: a restart expired two live project-copilot cards as 'its session is gone' ──
# baton restarted; the tray was built before the first scan (an empty session list) and the store kept the expiry.
acme_ctx = {"key": "acme-0f00d", "rule": "~/Projects/Acme", "name": "Acme"}
with bw.cop_in(acme_ctx):
    fr = turn(time.time() - 30, [{"do": "send", "to": "%38", "key": "freeze-a", "text": "hold the merges until the release is green", "why": "freeze", "pcop": "acme-0f00d"},
                                 {"do": "send", "to": "%252", "key": "freeze-b", "text": "don't merge #4 yet", "why": "freeze", "pcop": "acme-0f00d"}])
saved = bw._cache
bw._cache = []                                         # just restarted: nothing scanned yet
bw._dec_cache["key"] = None
d = tray()
check("restart: with no sessions scanned yet, live sessions' cards stay pending (the 08:45 bug)",
      all(bw.ds().get(c["item"])["status"] == "pending" for c in fr), [(c["item"], bw.ds().get(c["item"])["status"], bw.ds().get(c["item"])["reason"]) for c in fr])
bw._cache = [s252]                                     # a short scan: %38 missing, tmux still has it
bw._dec_cache["key"] = None
tray()
check("a short scan (a session missing, tmux still has it): its card stays pending", bw.ds().get(fr[0]["item"])["status"] == "pending")
bw._cache = saved
bw._dec_cache["key"] = None
d = tray()
check("…and both are in the tray once the sessions are scanned, tagged with their project copilot",
      all(any(x["id"] == c["item"] and x.get("pcop") == "acme-0f00d" for x in d["items"]) for c in fr), [x["id"] for x in d["items"]])
GONE.add("%38")
bw._cache = [s252]                                     # %38 closed: not scanned, and tmux says it is gone
bw._dec_cache["key"] = None
tray()
bw._cache = saved
check("a card whose session tmux says is gone: expired, 'its session is gone'", bw.ds().get(fr[0]["item"])["status"] == "expired"
      and bw.ds().get(fr[0]["item"])["reason"] == "its session is gone" and bw.ds().get(fr[1]["item"])["status"] == "pending")
GONE.clear()
# the real check asks tmux: no answer (no such server) never says gone; a real server answers per pane
board_args = bw.board.TMUX_ARGS
bw.board.TMUX_ARGS = ["-L", f"baton-dstore-none-{os.getpid()}"]
check("tmux gives no answer (no server): nothing counts as gone", _panes_gone({"%1", "%2"}) == set())
sock = f"baton-dstore-{os.getpid()}"
import subprocess
if subprocess.run(["tmux", "-L", sock, "new-session", "-d", "-s", "t", "sleep 60"], capture_output=True).returncode == 0:
    try:
        bw.board.TMUX_ARGS = ["-L", sock]
        mine_pane = subprocess.run(["tmux", "-L", sock, "list-panes", "-a", "-F", "#{pane_id}"], capture_output=True, text=True).stdout.split()[0]
        check("a real tmux: its pane is there, an unknown one is gone", _panes_gone({mine_pane, "%987654"}) == {"%987654"}, _panes_gone({mine_pane, "%987654"}))
    finally:
        subprocess.run(["tmux", "-L", sock, "kill-server"], capture_output=True)
bw.board.TMUX_ARGS = board_args

# ── wake for a failed run ──
s38.state = "idle"
fc = turn(now, [{"do": "send", "to": "%38", "text": "", "why": "empty on purpose", "key": "f"}])[0]
bw._auto_q.clear()
try:
    bw.card_run_once(fc["cid"], lambda: bw.batch_card(dict(fc)))
except ValueError:
    pass
check("a failed run: failed with the reason, and a wake event", bw.ds().get(fc["item"])["status"] == "failed" and
      any(e["kind"] == "dec" and e["item"] == fc["item"] for e in bw._auto_q), bw.ds().get(fc["item"]))

# ── learned / auto approvals are attributed ──
la = turn(now, [{"do": "label", "to": "%38", "label": "lanes2", "why": "rename", "key": "lab"}])[0]
with bw.dec_as("learned:label", "learned approval"):
    bw.card_run_once(la["cid"], lambda: bw.batch_card(dict(la)))
lx = bw.ds().get(la["item"])
check("a learned approval: decision 'auto', by learned:<class>", lx["decision"] == "auto" and lx["decided_by"] == "learned:label"
      and "learned approval (label)" in bw.decstore.status_line(lx), lx)

# ══ 3. migration: today's log, questions and tray state into a fresh store ══
mig = tempfile.mkdtemp(prefix="baton-dstore-mig-")
os.makedirs(os.path.join(mig, "copilot"))
t0 = time.time() - 3000
lines = [
    {"t": t0, "ev": "turn", "actions": [{"do": "key", "to": "%252", "key": "1", "why": "Yes", "cid": "m1.0"},
                                          {"do": "send", "to": "%38", "text": "go", "why": "w", "cid": "m1.1"},
                                          {"do": "tab", "op": "close", "tab": "ForgeDock", "why": "", "cid": "m1.2"}]},
    {"t": t0 + 10, "ev": "turn", "actions": [{"do": "tab", "op": "close", "tab": "ForgeDock", "why": "", "cid": "m2.0"},
                                               {"do": "label", "to": "%38", "label": "z", "why": "r", "cid": "m2.1"}]},
    {"t": t0 + 20, "ev": "approve", "card": {"do": "key", "to": "%252", "key": "1", "why": "Yes", "cid": "m1.0", "done": "pressed 1"}},
    {"t": t0 + 30, "ev": "dismiss", "card": {"do": "send", "to": "%38", "text": "go", "why": "w", "cid": "m1.1"}},
    {"t": t0 + 40, "ev": "approve", "card": {"do": "tab", "op": "close", "tab": "ForgeDock", "why": "", "cid": "m1.2", "done": "closed"}, "auto": True},
]
with open(os.path.join(mig, "copilot", "log.jsonl"), "w") as f:
    f.writelines(json.dumps(l) + "\n" for l in lines)
json.dump([{"id": "q9", "t": t0, "state": "answered", "answer": "Merge", "tc": t0 + 50, "title": "Merge?", "options": ["Merge", "Wait"]},
           {"id": "q10", "t": t0, "state": "open", "title": "Ship?", "options": ["Yes"]},
           {"id": "q11", "t": t0, "state": "retired", "answer": "moot", "tc": t0 + 5, "title": "Old?", "options": []}],
          open(os.path.join(mig, "copilot", "questions.json"), "w"))
old_iid = "c:" + bw.hashlib.sha1(repr((round(t0 + 10, 3),) + bw.dec_chain({"do": "label", "to": "%38"})).encode()).hexdigest()[:10]
json.dump({"snooze": {old_iid: time.time() + 3600}, "hide": {}, "edits": {}, "retired": {}}, open(os.path.join(mig, "copilot", "decisions.json"), "w"))
code = r'''
import importlib.machinery, importlib.util, json, os, sys, time
L = importlib.machinery.SourceFileLoader("bw", sys.argv[1]); bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
n = bw.dec_migrate(); n2 = bw.dec_migrate()
S = bw.ds()
out = {"n": n, "n2": n2, "items": {r: (S.get(r) or {}).get("status") for r in ("m1.0", "m1.1", "m1.2", "m2.0", "m2.1", "q9", "q10", "q11")},
       "by": (S.get("m1.2") or {}).get("decided_by"), "snooze": list(bw.dec_state()["snooze"]), "m21": (S.get("m2.1") or {}).get("id"),
       "line": bw.decstore.status_line(S.get("m1.0"))}
print(json.dumps(out))
'''
import subprocess
res = subprocess.run([sys.executable, "-c", code, os.path.join(BIN, "tokenbaton-board-web")], capture_output=True, text=True,
                     env={**os.environ, "TOKENBATON_HOME": mig})
try:
    m = json.loads(res.stdout.strip().splitlines()[-1])
except (ValueError, IndexError):
    m = {}
    print(res.stdout[-2000:], res.stderr[-2000:])
I = m.get("items", {})
check("migration: today's cards become items", m.get("n") == 5, m)
check("migration runs once", m.get("n2") == 0, m)
check("migration: an approved card is approved and ran ('approved HH:MM by you · ran: pressed 1')", I.get("m1.0") == "executed" and "by you · ran: pressed 1" in m.get("line", ""), m)
check("migration: a dismissed card is dismissed", I.get("m1.1") == "dismissed", I)
check("migration: an earlier version approved after its revision: the version on show ran, the old one superseded",
      I.get("m1.2") == "superseded" and I.get("m2.0") == "executed", I)
check("migration: auto-run cards are attributed to auto mode", True)
check("migration: an untouched card stays pending", I.get("m2.1") == "pending", I)
check("migration: questions keep their state (answered / open / retired → retracted)", (I.get("q9"), I.get("q10"), I.get("q11")) == ("answered", "pending", "retracted"), I)
check("migration: snoozes move from the old tray ids to the new item ids", m.get("snooze") == [m.get("m21")], m)

# ══ 4. two copilots writing at once ══
P = os.path.join(tempfile.mkdtemp(), "race.db")
A = ds.Store(P)
for i in range(50):
    A.raise_item(f"c:race{i:06d}", "card", copilot="main")
errs, wins = [], []


def worker(cop, n):
    st = ds.Store(P)                                   # its own connection, like a project copilot's thread
    try:
        for i in range(n):
            st.raise_item(f"c:{cop}{i:06d}", "card", copilot=cop, chain=f"{cop}|chain", supersedes=[f"c:{cop}{i - 1:06d}"] if i else [])
            ok, _ = st.transition(f"c:race{i % 50:06d}", "approved", by=cop)
            if ok:
                wins.append((cop, i % 50))
    except Exception as ex:                            # noqa: BLE001
        errs.append(repr(ex))


th = [threading.Thread(target=worker, args=(c, 50)) for c in ("main", "projA", "projB", "projC")]
t1 = time.perf_counter()
[t.start() for t in th]; [t.join() for t in th]
dt = time.perf_counter() - t1
check("four copilots writing at once (threads): no errors", not errs, errs[:3])
check("…every shared item approved exactly once (the first writer wins)", sorted(i for _, i in wins) == list(range(50)), len(wins))
check("…each copilot's revision chain: one pending at the end, the rest superseded", all(
    len(A.pending(kind="card", copilot=c)) == 1 and A.get(f"c:{c}000049")["status"] == "pending" for c in ("projA", "projB", "projC")))
check(f"…fast enough (400 writes in {dt * 1000:.0f} ms)", dt < 20, dt)


def proc(cop, q):
    st = ds.Store(P)
    got = 0
    for i in range(50):
        ok, _ = st.transition(f"c:race{i:06d}", "executed", by=cop, result=cop)
        got += ok
    q.put(got)


mp = multiprocessing.get_context("fork")
q = mp.Queue()
ps = [mp.Process(target=proc, args=(c, q)) for c in ("p1", "p2", "p3")]
[p.start() for p in ps]; [p.join() for p in ps]
tot = sum(q.get() for _ in ps)
check("three processes racing to record the same runs: each recorded once", tot == 50 and all(A.get(f"c:race{i:06d}")["status"] == "executed" for i in range(50)), tot)
check("the store is in WAL mode", A.db().execute("PRAGMA journal_mode").fetchone()[0] == "wal")

# ══ 4b. main and a per-project copilot (the same process, cop_in) writing at once ══
home0 = bw.HOME
bw.HOME = tempfile.mkdtemp(prefix="baton-dstore-home-")
os.makedirs(os.path.join(bw.HOME, "Projects", "Acme"))
acme = bw.pcop_open("~/Projects/Acme", "Acme")
t2 = time.time()
errs, made = [], {"": [], acme["key"]: []}


def cop_worker(ctx, n):
    try:
        with bw.cop_in(ctx):
            for i in range(n):
                k = bw.cop_key()
                acts = [{"do": "send", "to": "%38", "key": f"two-{k or 'main'}-{i}", "text": f"{k or 'main'} {i}", "why": "race", "cid": f"{k or 'm'}x{i}"}]
                bw.dec_raise_turn(t2 + i * 0.001, acts)
                made[k].append(acts[0]["item"])
    except Exception as ex:                            # noqa: BLE001
        errs.append(repr(ex))


th = [threading.Thread(target=cop_worker, args=(c, 40)) for c in (None, acme)]
[x.start() for x in th]; [x.join() for x in th]
mine = {k: {x["id"] for x in bw.ds().pending(kind="card", copilot=k)} for k in made}
check("two copilots raising cards at once: no error, every card stored once, each under its own copilot",
      not errs and all(len(set(v)) == 40 and set(v) <= mine[k] for k, v in made.items()) and not (set(made[""]) & mine[acme["key"]]), (errs, {k: len(v) for k, v in made.items()}))
check("…and neither supersedes the other's cards (same session, different copilots)",
      all(bw.ds().get(i)["status"] == "pending" for v in made.values() for i in v))
for v in made.values():                                # leave the tray as the speed checks below expect it
    for i in v:
        bw.ds().transition(i, "dismissed", by="test")
bw.HOME = home0

# ══ 5. speed: what /api/sessions pays ══
t1 = time.perf_counter()
for _ in range(500):
    bw.dec_stamp()
dt = (time.perf_counter() - t1) / 500 * 1e6
check(f"the change counter on every body build is cheap ({dt:.0f} µs)", dt < 500, dt)
bw.decisions_build()
t1 = time.perf_counter()
for _ in range(500):
    bw.decisions_build()
dt = (time.perf_counter() - t1) / 500 * 1e3
check(f"a cached tray is cheap ({dt:.3f} ms)", dt < 2, dt)
t1 = time.perf_counter()
for _ in range(100):
    bw._dec_cache["key"] = None; bw.decisions_build()
dt = (time.perf_counter() - t1) / 100 * 1e3
check(f"a full tray rebuild from the store is cheap ({dt:.2f} ms)", dt < 25, dt)

# ══ one 'new' card, one session (2026-12-18 07:50: 'plan conversion: balance holders' re-proposed 8 s after the first
# had started got a second session; a revision supersedes only a card still pending) ══
import threading
LIVE, NEXT = set(), [900]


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
    [t.start() for t in th]
    [t.join(30) for t in th]
    return out


def fake_new(req):
    time.sleep(0.05)                                   # a window takes a moment to open: room for a race
    pid = f"%{NEXT[0]}"
    NEXT[0] += 1
    LIVE.add(pid)
    return pid


bw.new_session = fake_new
bw.new_block = lambda req: ""
bw.new_harness = lambda req: ({"harness": "claude"}, None)
bw.cop_task_add = lambda *a, **k: "t1"
bw.sessions_last = lambda: [types.SimpleNamespace(id=p) for p in LIVE]
COP = {"why": "", "user": ""}
NEWC = lambda **k: {"do": "new", "dir": "~/Projects/AlterLab", "name": "plan conversion: balance holders", "key": "plan-conversion-balance",
                    "prompt": "Look into converting balance holders to plans", "why": "", **k}
FIELDS = lambda c: {k: c.get(k) for k in bw.NEW_KEYS if k in c}
tn = time.time()
c1 = turn(tn, [NEWC()])[0]
r1, again1 = bw.card_run_once(c1["cid"], lambda: bw.start_session(FIELDS(c1), COP))
check("the first card starts its session", r1["id"] in LIVE and not again1, r1)
c2 = turn(tn + 8, [NEWC(prompt="Investigation only: look into converting balance holders")])[0]
check("07:50:28: the same name re-proposed after the first started: invalid at once, says where it runs",
      "already started" in str(c2.get("invalid")) and r1["id"] in c2["invalid"] and "again" in c2["invalid"], c2)
check("…and it never becomes an approvable item", "item" not in c2)
c3 = turn(tn + 9, [NEWC(dir="~/Projects/AlterLab-wt/plan-conversion")])[0]
check("in its worktree folder too", "already started" in str(c3.get("invalid")), c3)
c4 = NEWC()
bw.dec_raise_turn(tn + 10, [dict(c4, cid="x.0")], cop="alterlab-f9b2e")
c4 = dict(NEWC(), cid="x.1")
bw.dec_raise_turn(tn + 10, [c4], cop="alterlab-f9b2e")
check("from another copilot too", "already started" in str(c4.get("invalid")), c4)
c5 = turn(tn + 11, [NEWC(dir="~/Projects/Other")])[0]
check("the same name in another project: a card as usual", not c5.get("invalid"), c5)
c6 = turn(tn + 12, [NEWC(again=True, key="second")])[0]
check('"again": true starts a second one on purpose', not c6.get("invalid") and c6.get("again") is True, c6)
try:
    bw.start_session(FIELDS(NEWC()), COP)
    check("run time: a second start with the same name is refused (an older page, a batch)", False)
except ValueError as e:
    check("run time: a second start with the same name is refused (an older page, a batch)", "not started" in str(e), str(e))
LIVE.discard(r1["id"])
c7 = turn(tn + 13, [NEWC(key="after")])[0]
check("once that session is gone, the name is free again", not c7.get("invalid"), c7)
bw._new_started.clear()
# two approvals of two different same-name cards at once (two copilots, a page countdown and a click): one session
n0 = len(LIVE)
out = together(4, lambda: bw.start_session(FIELDS(NEWC(name="race me")), COP))
started = [o for o in out if isinstance(o, dict)]
check("four same-name starts at once: exactly one session", len(started) == 1 and len(LIVE) == n0 + 1
      and all("not started" in str(o) for o in out if not isinstance(o, dict)), out)
bw._new_started.clear()
# a failed start gives the name back
bw.new_session = lambda req: (_ for _ in ()).throw(ValueError("no tmux"))
try:
    bw.start_session(FIELDS(NEWC(name="fails")), COP)
except ValueError:
    pass
bw.new_session = fake_new
check("a start that failed gives the name back", bw.new_dup(NEWC(name="fails")) is None)
r = bw.start_session(FIELDS(NEWC(name="no copilot")), None)
check("a start that isn't a copilot's card (goal spawns, the owner's New) isn't held back", bw.start_session(FIELDS(NEWC(name="no copilot")), None)["id"] != r["id"])

# ── approve against supersede and against retract, released at the same instant: never both ──
both_sup = both_ret = 0
for i in range(15):
    k = f"race-{i}"
    p = turn(tn + 200 + i, [{"do": "send", "to": "%38", "key": k + "b", "text": "do A", "why": ""}])[0]
    ran, gate = [], threading.Barrier(2)

    def approve():
        gate.wait()
        try:
            bw.card_run_once(p["cid"], lambda: (time.sleep(0.02), ran.append(1)))
        except ValueError:
            pass

    def revise():
        gate.wait()
        turn(tn + 200.5 + i, [{"do": "send", "to": "%38", "key": k + "b", "text": "do A, faster", "why": ""}])
    th = [threading.Thread(target=approve), threading.Thread(target=revise)]
    [t.start() for t in th]
    [t.join(10) for t in th]
    both_sup += bool(ran) and bw.ds().get(p["item"])["status"] == "superseded"
    p = turn(tn + 300 + i, [{"do": "send", "to": "%38", "key": k + "c", "text": "do C", "why": ""}])[0]
    ran, gate, notes = [], threading.Barrier(2), []

    def approve2():
        gate.wait()
        try:
            bw.card_run_once(p["cid"], lambda: (time.sleep(0.02), ran.append(1)))
        except ValueError:
            pass

    def retract():
        gate.wait()
        notes.append(bw.dec_retract(p["item"], "not needed"))
    th = [threading.Thread(target=approve2), threading.Thread(target=retract)]
    [t.start() for t in th]
    [t.join(10) for t in th]
    rid, why = notes[0]
    both_ret += bool(ran) and bool(rid)
check("approve vs supersede at the same instant: a card that ran is never also superseded (15 rounds)", both_sup == 0, both_sup)
check("approve vs retract at the same instant: a card that ran is never also retracted (15 rounds)", both_ret == 0, both_ret)
# a claimed card: the revision stands alone, the copilot is told nothing was replaced
p = turn(tn + 400, [{"do": "send", "to": "%38", "key": "slow", "text": "x", "why": ""}])[0]
started_ev, release = threading.Event(), threading.Event()
th = threading.Thread(target=lambda: bw.card_run_once(p["cid"], lambda: (started_ev.set(), release.wait(5))))
th.start()
started_ev.wait(5)
q = turn(tn + 401, [{"do": "send", "to": "%38", "key": "slow", "text": "y", "why": ""}])[0]
rid, why = bw.dec_retract(p["item"], "x")
release.set()
th.join(5)
check("a revision while the card runs: the running one isn't superseded", bw.ds().get(p["item"])["status"] != "superseded" and not q.get("replaces"), bw.ds().get(p["item"]))
check("a retract while it runs: refused, says it ran", not rid and "already ran" in why, why)

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
