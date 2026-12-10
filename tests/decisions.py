#!/usr/bin/env python3
"""decision items: the copilot's "ask" action, its cards, pending questions and answers.   python3 tests/decisions.py"""
import importlib.machinery, importlib.util, os, sys, tempfile, types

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

for qid, ans in __import__("re").findall(r"^ANSWER \[([A-Za-z0-9_-]{1,20})\][^:\n]*:\s*(.*)$",
                                         "ANSWER [q2] Keep the 85% gate?: Keep\nANSWER [q1-2] Another q1: b", __import__("re").M):
    bw.cop_question_close(qid, "answered", ans)
st = {q["id"]: q["state"] for q in bw.cop_questions()}
check("answers close their questions only", st == {"q1": "open", "q2": "answered", "q1-2": "answered"}, st)
bw.cop_question_close("q1", "dismissed")
check("dismissed leaves no pending questions", bw.cop_questions_section() == "")

print(f"\n{'all passed' if not fails else str(fails) + ' failed'}")
sys.exit(1 if fails else 0)
