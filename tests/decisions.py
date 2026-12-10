#!/usr/bin/env python3
"""decision items: the copilot's "ask" action, its cards, pending questions and answers.   python3 tests/decisions.py"""
import importlib.machinery, importlib.util, os, sys, tempfile, time, types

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

acts2 = bw.cop_actions('```baton-action\n{"do": "ask", "id": "q1", "title": "Another q1", "options": ["a", "b"]}\n```')
bw.cop_questions_add(acts2, "turn2")
check("a reused open id gets a suffix, also on the card", acts2[0]["q"] == "q1-2" and any(q["id"] == "q1-2" for q in bw.cop_questions()), acts2)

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

print(f"\n{'all passed' if not fails else str(fails) + ' failed'}")
sys.exit(1 if fails else 0)
