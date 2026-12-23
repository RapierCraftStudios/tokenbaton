#!/usr/bin/env python3
"""decision items: the copilot's "ask" action, its cards, pending questions and answers.   python3 tests/decisions.py"""
import importlib.machinery, importlib.util, os, re, sys, tempfile, time, types

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-dec-test-")
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


sess = types.SimpleNamespace(id="%38", state="ask", since=None, draft="", title="drain", body=[])
bw.sessions = lambda fresh=False: [sess]
reply = '''Two things need you: the merge and the backup gate.

```baton-action
{"do": "ask", "id": "q1", "title": "Merge #44037 now?", "context": "CI green, one review.", "recommend": "Squash-merge",
 "options": ["Squash-merge", "Wait"], "to": "%38",
 "cards": [{"do": "key", "to": "%38", "key": "1", "for": "Squash-merge"}, {"do": "send", "to": "%99", "text": "x"}]}
```
```baton-action
{"do": "ask", "id": "q2", "title": "Keep the 85% gate?", "options": ["Keep", "Raise to 88%"]}
```
```baton-action
{"do": "layout", "op": "retile"}
```
Background: the batch finished at 20:40.'''
acts = bw.cop_actions(reply)
asks = [c for c in acts if c["do"] == "ask"]
check("two asks parsed", [c["q"] for c in asks] == ["q1", "q2"], acts)
key = next((c for c in acts if c.get("q") == "q1" and c["do"] == "key"), None)
check("an ask's card is validated and tied to its option", key and key["for"] == "Squash-merge" and not key.get("invalid"), key)
bad = next((c for c in acts if c.get("q") == "q1" and c["do"] == "send"), None)
check("an ask's card to a missing session is invalid", bad and bad.get("invalid"), bad)
lay = next((c for c in acts if c["do"] == "layout"), None)
check("layout cards work again", lay and lay.get("op") == "retile" and not lay.get("invalid"), lay)
check("ordinary cards untouched", not any(c.get("q") for c in acts if c["do"] == "layout"))

bw.cop_questions_add(acts, "turn1")
qs = bw.cop_questions()
check("questions stored open", [q["id"] for q in qs] == ["q1", "q2"] and all(q["state"] == "open" for q in qs), qs)
sec = bw.cop_questions_section()
check("snapshot lists PENDING QUESTIONS", sec.startswith("PENDING QUESTIONS") and "q1" in sec and "Merge #44037" in sec, sec)

acts2 = bw.cop_actions('```baton-action\n{"do": "ask", "id": "q1", "title": "Another q1", "options": ["a", "b"]}\n'
                       '```\n```baton-action\n{"do": "ask", "id": "q1", "title": "Another q1", "options": ["a", "b"]}\n```')
bw.cop_questions_add(acts2, "turn2")
q1 = next(q for q in bw.cop_questions() if q["id"] == "q1")
check("re-asking an open id updates it in place (owner changed direction)", acts2[0]["q"] == "q1" and q1["title"] == "Another q1"
      and q1["options"] == ["a", "b"] and q1.get("upd") and "title" in q1.get("diff", ""), q1)
check("a second ask with that id in the same turn gets a suffix", acts2[1]["q"] == "q1-2" and any(q["id"] == "q1-2" for q in bw.cop_questions()), acts2)

got = bw.cop_answers("ANSWER [q2] Keep the 85% gate?: Keep\nANSWER [q1-2] Another q1: b\nnot an ANSWER [q9] line: x")
check("answers parsed from the message", got == [("q2", "Keep"), ("q1-2", "b")], got)
for qid, ans in got:
    bw.cop_question_close(qid, "answered", ans)
st = {q["id"]: q["state"] for q in bw.cop_questions()}
check("answers close their questions only", st == {"q1": "open", "q2": "answered", "q1-2": "answered"}, st)
bw.cop_question_close("q1", "dismissed")
check("dismissed leaves no pending questions", bw.cop_questions_section() == "")

# ── regression (2026-12-10 22:26): an ask's four option cards (same do/to, no why) must not read as one card, and
# auto mode must never take them: only the owner's pick runs an option's cards ──
opt_reply = """```baton-action
{"do": "ask", "id": "qc", "title": "Which concept?", "options": ["A + B", "A", "B", "C"], "recommend": "A + B", "to": "%38",
 "cards": [{"do": "send", "to": "%38", "text": "pick A+B", "for": "A + B"}, {"do": "send", "to": "%38", "text": "pick A", "for": "A"},
           {"do": "send", "to": "%38", "text": "pick B", "for": "B"}, {"do": "send", "to": "%38", "text": "pick C", "for": "C"}]}
```"""
oacts = bw.cop_actions(opt_reply)
ocards = [c for c in oacts if c.get("q") and c["do"] == "send"]
check("four option cards, each tied to its option", [c.get("for") for c in ocards] == ["A + B", "A", "B", "C"], ocards)
check("option cards have distinct identities", len({bw._card_id(c) for c in ocards}) == 4, [bw._card_id(c) for c in ocards])
called = []
fake = lambda p: (called.append(p), ('{"decision": "approve", "reason": "routine", "confidence": 0.99}', 0.0))[1]
bw.aa_settings = lambda: {"on": True, "types": {}}
bw.aa_type_on = lambda k, st=None, types=None: True
res = [bw.aa_decide(c, classify=fake, types={}) for c in oacts]
check("auto mode never approves an ask or its option cards", all(r["decision"] == "ask" for r in res), res)
check("the classifier is not even asked about them", not called, len(called))
check("their reason says only the pick runs them", all(r["rule"] == "question" for r in res), [r["rule"] for r in res])
plain = bw.aa_decide({"do": "label", "label": "x"}, classify=fake, types={})
check("an ordinary card still reaches the classifier", plain["decision"] == "approve" and len(called) == 1, plain)
check("the run-time recheck holds an option card too", bw.aa_recheck(ocards[3]).startswith("always asks: question"), bw.aa_recheck(ocards[3]))
# the copilot's ACTIONS section: approving C must not report A+B, A and B as approved
bw.cop_log(ev="reset")
bw.cop_log(ev="turn", msg="w", actions=oacts)
bw.cop_log(ev="approve", card={**ocards[3], "done": "sent"})
sec = bw.cop_actions_section()
lines = [l for l in sec.splitlines() if l.startswith("- ") and " send " in l]
check("ACTIONS shows exactly one option sent", sum("approved" in l for l in lines) == 1 and "pick C" in next((l for l in lines if "approved" in l), ""), sec)
check("the other options are not reported as sent", all("approved" not in l for l in lines if "pick C" not in l), sec)
check("the edit check compares with the same option's card", (bw.cop_proposed({**ocards[1], "text": "pick A"}, time.time() + 1) or {}).get("text") == "pick A")

# ── the decision card: options with a one-line description, one recommended option ──
r2 = bw.cop_actions("""```baton-action
{"do": "ask", "id": "qd", "title": "Which concept?", "context": "why it matters", "recommend": "A + B's shot",
 "options": [{"label": "A + B's shot", "desc": "two visitors, plus the exploded shot"}, {"label": "A", "desc": "two visitors only"}, "C", {"label": "A"}, {"desc": "no label"}]}
```""")
q = r2[0]
check("options may carry a description", q["options"] == ["A + B's shot", "A", "C"] and q["descs"] == ["two visitors, plus the exploded shot", "two visitors only", ""], q)
check("the recommended option is the exact label, not a prefix of it", q["rec"] == 0, q["rec"])
check("a recommendation that names an option first", bw.ask_rec("A, plus B's exploded-layer shot", ["A + B's shot", "A", "B"]) == 1)
check("a recommendation that is no option", bw.ask_rec("Neither", ["A", "B"]) == -1 and bw.ask_rec("", ["A"]) == -1)
check("no false match inside a word", bw.ask_rec("Approve later", ["A", "Approve later"]) == 1 and bw.ask_rec("Abc", ["A"]) == -1)
bw.cop_questions_add(r2, "turn3")
sq = next(x for x in bw.cop_questions() if x["id"] == "qd")
check("stored questions keep descriptions and the recommended option", sq["descs"][1] == "two visitors only" and sq["rec"] == 0, sq)
check("the copilot is told how to write options", '"desc"' in bw.COP_SYSTEM and "Option cards never run on their own" in bw.COP_SYSTEM)

# ── a pick from the question's record (the page has no cards for it: after a reload, or an old turn) ──
typed = []
bw.type_soon = lambda pid, text, enter, done=None, s=None, **kw: (typed.append((pid, text, enter)), done and done(""))   # done: typed and confirmed
bw.cop_task_add = lambda *a, **k: None
idle = types.SimpleNamespace(id="%51", state="idle", since=None, draft="", title="ep1", body=[])
bw.sessions = lambda fresh=False: [sess, idle]
bw.find = lambda pid: next((x for x in (sess, idle) if x.id == pid), None)
r3 = bw.cop_actions("""```baton-action
{"do": "ask", "id": "qp", "title": "Say ~18 or around twenty?", "options": ["Around twenty", "About  18"], "to": "%51",
 "cards": [{"do": "send", "to": "%51", "text": "keep twenty", "for": "Around twenty"}, {"do": "send", "to": "%51", "text": "say 18", "for": "about 18"}]}
```""")
check("an option card's 'for' is matched like the option's label (spacing, case)", [c.get("for") for c in r3[1:]] == ["Around twenty", "About 18"], r3)
bw.cop_questions_add(r3, "turn4"); bw.cop_log(ev="turn", msg="w2", actions=r3)
qp = next(x for x in bw.cop_questions() if x["id"] == "qp")
check("the record keeps its option cards whole", [c.get("text") for c in qp["cards"]] == ["keep twenty", "say 18"] and all(c.get("q") == "qp" for c in qp["cards"]), qp["cards"])
ran = bw.cop_question_answer("qp", "About 18", True, "About 18")
check("a pick runs exactly that option's card, now", ran == {"ran": [{"do": "send", "to": "%51", "done": "sent"}]} and typed == [("%51", "say 18", True)], (ran, typed))
again = bw.cop_question_answer("qp", "About 18", True, "About 18")
check("a second pick runs nothing and returns the first answer and what it did", again == {"already": "About 18", "prev": [{"do": "send", "to": "%51", "done": "sent"}]} and len(typed) == 1, again)
check("a different later answer doesn't replace the first", bw.cop_question_answer("qp", "Around twenty", True, "Around twenty")["already"] == "About 18" and len(typed) == 1)
sec = bw.cop_actions_section()
check("ACTIONS reports the picked card approved and the other dismissed", re.search(r"say 18 — \[\[c:\w+\]\] (approved|answered) \d\d:\d\d by you · ran: sent", sec)
      and re.search(r"keep twenty — \[\[c:\w+\]\] dismissed", sec), sec)
r4 = bw.cop_actions("""```baton-action
{"do": "ask", "id": "qf", "title": "Counts?", "options": ["Show", "Round"], "to": "%51",
 "cards": [{"do": "send", "to": "%51", "text": "show", "for": "Show"}, {"do": "send", "to": "%51", "text": "round", "for": "Round"}]}
```""")
bw.cop_questions_add(r4, "turn5")
check("an answer in the owner's own words runs no card", bw.cop_question_answer("qf", "round, roughly", True, "") == {"ran": []} and len(typed) == 1)
gone = bw.cop_actions("""```baton-action
{"do": "ask", "id": "qg", "title": "Go?", "options": ["Yes"], "to": "%51", "cards": [{"do": "send", "to": "%51", "text": "go", "for": "Yes"}]}
```""")
bw.cop_questions_add(gone, "turn6")
bw.find = lambda pid: None
r = bw.cop_question_answer("qg", "Yes", True, "Yes")["ran"]
check("a card whose session is gone reports why", r == [{"do": "send", "to": "%51", "error": "that session is gone"}], r)

# ── each answer reaches the copilot once ──
r5 = bw.cop_actions("""```baton-action
{"do": "ask", "id": "qo", "title": "Re-run?", "options": ["A: re-run now", "B: hold"], "to": "%51"}
```""")
bw.cop_questions_add(r5, "turn7")
m, ids = bw.cop_answers_once("ANSWER [qo] Re-run?: A: re-run now (I approved the card for it)\n- [answer qo] ANSWER [qo] Re-run?: A: re-run now (no card)\nthanks")
check("a second copy in the same message is dropped", m == "ANSWER [qo] Re-run?: A: re-run now (I approved the card for it)\nthanks" and ids == {"qo"}, m)
bw.cop_answers_mark(ids)
m2, ids2 = bw.cop_answers_once("ANSWER [qo] Re-run?: A: re-run now\n\nCORRECTION (I stopped your previous answer to add this; it wins where it conflicts):\n- go on")
check("an answer the copilot already has is dropped from a later turn (a restart after a correction)", "ANSWER" not in m2 and "- go on" in m2 and not ids2, m2)
m3, ids3 = bw.cop_answers_once("ANSWER [qo] Re-run?: B: hold")
check("a later, different answer to a delivered question is dropped too", ids3 == set() and m3 == "", (m3, ids3))
bw.cop_question_close("qo", "answered", "A: re-run now")
bw.cop_questions_add(bw.cop_actions("""```baton-action
{"do": "ask", "id": "qo", "title": "Again?", "options": ["Yes", "No"], "to": "%51"}
```"""), "turn8")
m4, ids4 = bw.cop_answers_once("ANSWER [qo] Again?: Yes")
check("a new question reusing a closed id is answered normally", ids4 == {"qo"} and m4 == "ANSWER [qo] Again?: Yes", (m4, ids4))
check("the newest record is the one looked up", bw.cop_question_rec("qo")["title"] == "Again?")

# concurrent answers (two tabs, a double click under lag): exactly one wins, its cards run once
import threading
rc = bw.cop_actions("""```baton-action
{"do": "ask", "id": "qc", "title": "Both?", "options": ["Both", "One"], "to": "%51", "cards": [{"do": "send", "to": "%51", "text": "do both", "for": "Both"}]}
```""")
bw.cop_questions_add(rc, "turn9")
bw.find = lambda pid: next((x for x in (sess, idle) if x.id == pid), None)
n0, outs = len(typed), []
th = [threading.Thread(target=lambda: outs.append(bw.cop_question_answer("qc", "Both", True, "Both"))) for _ in range(5)]
[t.start() for t in th]; [t.join() for t in th]
check("five concurrent picks: one runs, four are repeats", sum("ran" in o for o in outs) == 1 and sum("already" in o for o in outs) == 4, outs)
check("its card ran exactly once", typed[n0:] == [("%51", "do both", True)], typed[n0:])

# ── an option without a card (audit 2026-12-22, item 8: 31 of 294 answers said "no card was tied to this option: nothing was
# sent", for "Later" as for work the copilot then did itself) ──
import json


def ask(qid, **kw):
    acts = bw.cop_actions("```baton-action\n" + json.dumps({"do": "ask", "id": qid, "title": "Now?", **kw}) + "\n```")
    bw.cop_questions_add(acts, "turn-" + qid)
    bw.cop_log(ev="turn", msg="w", actions=acts)
    return acts


send = {"do": "send", "to": "%51", "text": "go on", "for": "Now"}
a8 = ask("qt", options=[{"label": "Now"}, {"label": "Later", "then": "nothing"}, {"label": "You do it", "then": "copilot"}, "Hm"], cards=[send])
check("an option says what its pick sets off", a8[0]["then"] == ["", "none", "copilot", ""], a8[0])
check("only an option with neither a card nor \"then\" is a gap", a8[0].get("gaps") == ["Hm"], a8[0].get("gaps"))
check("ACTIONS tells the copilot which option that is", re.search(r'no card and no "then" for: Hm \(', bw.cop_actions_section()), bw.cop_actions_section())
check("the owner gets that question all the same", any(q["id"] == "qt" and q["state"] == "open" for q in bw.cop_questions()))
check("a pick that needs no action says so", bw.cop_question_answer("qt", "Later", True, "Later") == {"ran": [], "then": "none"})
ask("qt2", options=[{"label": "Later", "then": "nothing"}, {"label": "You do it", "then": "copilot"}])
check("...on the page's own path too", bw.cop_question_answer("qt2", "Later", False, "Later", False) == {"then": "none"})
ask("qt3", options=[{"label": "Later", "then": "nothing"}, {"label": "You do it", "then": "copilot"}])
check("one the copilot carries out itself doesn't", bw.cop_question_answer("qt3", "You do it", True, "You do it") == {"ran": []})
bad8 = ask("qt4", options=["Now"], cards=[dict(send, to="%99")])
check("a card that can't run is no card for its option", bad8[0].get("gaps") == ["Now"], bad8[0])
r = bw.cop_question_answer("qt4", "Now", True, "Now")["ran"]
check("...and its pick says why it didn't run", r and "gone" in r[0].get("error", ""), r)
check("the copilot is told: a card, or \"then\"", '"then": "nothing"' in bw.COP_SYSTEM and '"then": "copilot"' in bw.COP_SYSTEM
      and "the copilot takes it from here" in bw.COP_SYSTEM)

# ── a message to another copilot as an option's card ──
sent8 = []
real_mto, real_msg = bw.pcop_mto, bw.pcop_message
bw.pcop_mto = lambda to: {"key": "k-acme", "name": "Acme"} if to in ("Acme", "k-acme") else (_ for _ in ()).throw(ValueError(f"no open project copilot {to!r}"))
bw.pcop_message = lambda frm, to, text, hop=0: sent8.append((frm, to, text)) or "message 1 to Acme queued: ..."
msg8 = {"do": "copilot", "op": "message", "to": "Acme", "text": "start  the\nrelease", "for": "Tell Acme"}
opts8 = ["Tell Acme", {"label": "Later", "then": "nothing"}]
a9 = ask("qm", options=opts8, cards=[msg8])
check("a copilot message can be an option's card", a9[1]["for"] == "Tell Acme" and a9[1]["dest"] == "k-acme" and not a9[1].get("invalid") and not a9[0].get("gaps"), a9)
check("nothing goes out before the pick", not sent8)
check("...and it goes out with it, once, also when the page runs the other cards", bw.cop_question_answer("qm", "Tell Acme", False, "Tell Acme", False)
      == {"ran": [{"do": "copilot", "to": "Acme", "done": "message queued"}]} and sent8 == [(None, "k-acme", "start the release")], sent8)
bw.cop_question_answer("qm", "Tell Acme", False, "Tell Acme", False)
check("a repeat sends nothing", len(sent8) == 1)
ask("qm2", options=opts8, cards=[msg8])
check("another pick doesn't send it", bw.cop_question_answer("qm2", "Later", False, "Later", False) == {"ran": [], "then": "none"} and len(sent8) == 1)
ask("qm3", options=opts8, cards=[msg8])
check("nor do own words", bw.cop_question_answer("qm3", "not yet", False, "", True) == {} and len(sent8) == 1)
check("a message to nobody can't run, and says why", "no open project copilot" in ask("qm4", options=["x"], cards=[dict(msg8, to="Nope")])[1].get("invalid", ""))
check("auto mode never sends it", bw.aa_decide(a9[1], classify=fake, types={})["rule"] == "question")
bw.pcop_mto, bw.pcop_message = real_mto, real_msg

print(f"\n{'all passed' if not fails else str(fails) + ' failed'}")
sys.exit(1 if fails else 0)
