#!/usr/bin/env python3
"""a click on an ask's option ALWAYS runs that option's cards (2026-12-16 q102-q104: b937980 let the server mark them
'superseded (free-text answer)' when the page, which runs a click's cards itself, sent the answer without a pick; the
page's run then hit the store guard). Only an answer from the free-text box (words: true) supersedes. Covers the
page path (new payload: pick + words false; an open older page: no pick, no words) and the server path, the main and
a project copilot, a re-asked id, and text left in the free-text box (never sent with a click). No server, no model.
   nice -n19 python3 tests/askmatch/click.py"""
import importlib.machinery, importlib.util, json, os, tempfile, types

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-askclick-test-")
os.environ["TOKENBATON_TMUX_SOCKET"] = "askclick-unit-none"
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


sess = types.SimpleNamespace(id="%51", state="idle", since=None, draft="", title="rel", body=[])
bw.sessions = lambda fresh=False: [sess]
bw.find = lambda pid: sess if pid == "%51" else None
typed = []
bw.type_soon = lambda pid, text, enter, done=None, s=None, **kw: (typed.append((pid, text)), done and done(""))
bw.cop_task_add = lambda *a, **k: None
N = [0]


def ask(qid, pcop=""):
    """a fresh ask with two option cards, as a copilot's turn (pcop: a project copilot's), raised in the store"""
    N[0] += 1
    extra = f', "proj": "~/Projects/X", "pcop": "{pcop}"' if pcop else ""
    r = bw.cop_actions(f"""```baton-action
{{"do": "ask", "id": "{qid}", "title": "Template OK? {N[0]}", "options": ["Template OK", "Changes needed"], "to": "%51",
 "cards": [{{"do": "send", "to": "%51", "text": "QCARD ok {qid} {N[0]}", "for": "Template OK", "why": "ok {N[0]}"{extra}}},
           {{"do": "send", "to": "%51", "text": "QCARD changes {qid} {N[0]}", "for": "Changes needed", "why": "chg {N[0]}"{extra}}}]}}
```""")
    aid = f"turn{N[0]}"
    for i, c in enumerate(r):                        # the cids a turn stamps (the page sends them to the guard)
        c.setdefault("cid", f"{aid}.{i}")
    bw.cop_questions_add(r, aid); bw.cop_log(ev="turn", msg=f"w{N[0]}", actions=r)
    bw.decisions_public()
    return [c for c in r if c.get("q") == qid and c["do"] != "ask"]


def store(c):
    x = next((i for i in bw.ds().pending(kind="card") if i["body"].get("cid") == c.get("cid")), None)
    return x


def page_click(qid, label, payload):
    """the page path: the answer, then (as copApprove does) the guard for the picked card before it runs"""
    return bw.cop_question_answer(qid, label, False, payload.get("pick", ""), payload.get("words"))


for name, pcop in (("main copilot", ""), ("project copilot", "alterlab-f9b2e")):
    for pay, how in (({"pick": "Template OK", "words": False}, "new page"), ({}, "older page, no pick")):
        qid = f"k{N[0] + 1}"
        cards = ask(qid, pcop)
        ok_c, chg = cards
        check(f"{name}, {how}: both option cards pending", all(store(c) for c in cards), [store(c) for c in cards])
        page_click(qid, "Template OK", pay)
        g = bw.dec_guard_card(ok_c["cid"])
        check(f"{name}, {how}: the clicked option's card may run (guard '')", g == "", g)
        x = store(ok_c)
        check(f"{name}, {how}: it is still pending for the page's run, never superseded", x and x["status"] == "pending", x)
        st = bw.dec_guard_card(chg["cid"])
        check(f"{name}, {how}: the other option's card is dismissed (you picked), not superseded",
              "superseded" not in st and st != "", st)

# a re-asked id: the first k-ask is answered, the copilot asks the same id again; a click on the new one runs its cards
qid = "kre"
first = ask(qid)
bw.cop_question_answer(qid, "Changes needed", False, "Changes needed", False)
again = ask(qid)
bw.cop_question_answer(qid, "Template OK", False, "Template OK", False)
check("re-asked id: the new ask's clicked card may run", bw.dec_guard_card(again[0]["cid"]) == "", bw.dec_guard_card(again[0]["cid"]))
check("re-asked id: the first ask's picked card was never superseded", "superseded" not in bw.dec_guard_card(first[1]["cid"]), bw.dec_guard_card(first[1]["cid"]))

# the server path (an ask shown from its record): a click with pick runs the card, words false or absent
for pay, how in (({"words": False}, "new page"), ({}, "older page")):
    qid = f"ks{N[0] + 1}"
    cards = ask(qid, "alterlab-f9b2e")
    typed.clear()
    res = bw.cop_question_answer(qid, "Template OK", True, "Template OK", pay.get("words"))
    check(f"server path, {how}: the click's card ran", [r.get("done") is not None and not r.get("error") for r in res.get("ran", [])] == [True]
          and any("QCARD ok" in t for _, t in typed), (res, typed))

# text left in the free-text box is never part of a click: the click sends the label (the page test checks that)
qid = "kbox"
cards = ask(qid)
bw.cop_question_answer(qid, "Template OK", False, "Template OK", False)
check("a click with words in the box (not sent): its card may run", bw.dec_guard_card(cards[0]["cid"]) == "", bw.dec_guard_card(cards[0]["cid"]))

# own words still supersede: page path (words true) and server path
qid = "kw"
cards = ask(qid)
bw.cop_question_answer(qid, "let us talk tomorrow", False, "", True)
check("own words (page, words true): every option card superseded (free-text answer)",
      all(bw.dec_guard_card(c["cid"]) == "it was superseded (free-text answer)" for c in cards), [bw.dec_guard_card(c["cid"]) for c in cards])
qid = "kw2"
cards = ask(qid)
typed.clear()
res = bw.cop_question_answer(qid, "Template OK", False, "", True)       # the owner TYPED the label and chose 'Just send my text'
check("own words that equal a label, words true: superseded, nothing run", res == {} and
      all(bw.dec_guard_card(c["cid"]) == "it was superseded (free-text answer)" for c in cards), [bw.dec_guard_card(c["cid"]) for c in cards])
qid = "kw3"
cards = ask(qid)
typed.clear()
res = bw.cop_question_answer(qid, "later", True, "", None)
check("own words, server path (older page): superseded, nothing run", res == {"ran": []} and not typed and
      all(bw.dec_guard_card(c["cid"]) == "it was superseded (free-text answer)" for c in cards), [bw.dec_guard_card(c["cid"]) for c in cards])
print(f"\n{'all passed' if not fails else f'{fails} failed'}")
raise SystemExit(1 if fails else 0)
