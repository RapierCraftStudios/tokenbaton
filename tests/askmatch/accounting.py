#!/usr/bin/env python3
"""own-words answers, server side: an ask's option cards left unrun by a free-text answer are 'superseded' (reason
'free-text answer') in the decision store, never 'dismissed by you', and they count nowhere in the learner's history
or the copilot's pattern counts (also legacy log lines that called them dismissals). No server, no model calls.
   nice -n19 python3 tests/askmatch/accounting.py"""
import importlib.machinery, importlib.util, json, os, re, tempfile, time, types

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-askmatch-test-")
os.environ["TOKENBATON_TMUX_SOCKET"] = "askmatch-unit-none"
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
ds = bw.decstore
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


# ── the store's own words ──
S = ds.Store(os.path.join(os.environ["TOKENBATON_HOME"], "unit.db"))
S.raise_item("c:aaaaaaaaaa", "card", title="send cut", body={"q": "q89", "for": "Cut now, subs off"})
ok, it = S.transition("c:aaaaaaaaaa", "superseded", by="owner", how="answer", reason="free-text answer")
check("pending → superseded with a reason, no replacement", ok and it["status"] == "superseded" and it["replaced_by"] == "", it)
check("status line: 'superseded HH:MM (free-text answer)', not 'dismissed … by you'",
      re.fullmatch(r"superseded \d\d:\d\d \(free-text answer\)", ds.status_line(it)) is not None, ds.status_line(it))
check("guard: 'it was superseded (free-text answer)'", S.guard("c:aaaaaaaaaa") == "it was superseded (free-text answer)", S.guard("c:aaaaaaaaaa"))
S.raise_item("c:bbbbbbbbbb", "card", title="v1")
S.raise_item("c:cccccccccc", "card", title="v2", supersedes=["c:bbbbbbbbbb"])
check("a revision still reads 'superseded … by <newer>'", ds.status_line(S.get("c:bbbbbbbbbb")).endswith("by c:cccccccccc"), ds.status_line(S.get("c:bbbbbbbbbb")))

# ── the server's answer path (the page has no cards: the record's cards) ──
sess = types.SimpleNamespace(id="%51", state="idle", since=None, draft="", title="rel", body=[])
bw.sessions = lambda fresh=False: [sess]
bw.find = lambda pid: sess if pid == "%51" else None
typed = []
bw.type_soon = lambda pid, text, enter, done=None, s=None, **kw: (typed.append((pid, text)), done and done(""))
bw.cop_task_add = lambda *a, **k: None
r = bw.cop_actions("""```baton-action
{"do": "ask", "id": "q89", "title": "Cut a release now, without the redesign?", "recommend": "Cut now, subs off",
 "options": ["Cut now, subs off", "Wait for the redesign"], "to": "%51",
 "cards": [{"do": "send", "to": "%51", "text": "cut release, subs dark", "for": "Cut now, subs off", "why": "q89 cut"},
           {"do": "send", "to": "%51", "text": "hold for the redesign", "for": "Wait for the redesign", "why": "q89 wait"}]}
```""")
bw.cop_questions_add(r, "turn1"); bw.cop_log(ev="turn", msg="w1", actions=r)
cards = [c for c in r if c.get("q") == "q89" and c["do"] != "ask"]
bw.decisions_public()                                        # the store follows the log (as the tray's draw does)
cids = [x["id"] for x in bw.ds().pending(kind="card") if x["body"].get("q") == "q89"]
check("both option cards are pending in the store", len(cids) == 2 and all((bw.ds().get(c) or {}).get("status") == "pending" for c in cids), [bw.ds().get(c) for c in cids])
res = bw.cop_question_answer("q89", "yeah, we can probably cut, subs can remain off", True, "")
check("an own-words answer runs no card", res == {"ran": []} and typed == [], (res, typed))
st = [bw.ds().get(c) for c in cids]
check("its option cards are 'superseded', reason 'free-text answer'", all(x["status"] == "superseded" and x["reason"] == "free-text answer" for x in st), st)
check("…decided by the owner's answer, never 'dismissed'", all(x["decision"] == "superseded" and x["how"] == "answer" for x in st), st)
log = [json.loads(l) for l in open(bw.COP_LOG)]
check("the log says supersede, not dismiss", [d["ev"] for d in log if isinstance(d.get("card"), dict) and d["card"].get("q") == "q89"] == ["supersede", "supersede"], [d.get("ev") for d in log])
sec = bw.cop_actions_section()
check("the copilot's ACTIONS read 'superseded … (free-text answer)', not dismissed",
      len(re.findall(r"\[\[c:\w+\]\] superseded \d\d:\d\d \(free-text answer\)", sec)) == 2 and "dismissed" not in sec, sec)

# ── the page's path: it logs the dropped cards itself (/api/copilot/log, ev "supersede") ──
r2 = bw.cop_actions("""```baton-action
{"do": "ask", "id": "q90", "title": "Merge #12?", "options": ["Merge now", "Wait"], "to": "%51",
 "cards": [{"do": "send", "to": "%51", "text": "merge it", "for": "Merge now", "why": "q90 merge"}]}
```""")
bw.cop_questions_add(r2, "turn2"); bw.cop_log(ev="turn", msg="w2", actions=r2)
c90 = next(c for c in r2 if c.get("q") == "q90" and c["do"] != "ask")
bw.decisions_public()
i90 = next(x["id"] for x in bw.ds().pending(kind="card") if x["body"].get("q") == "q90")
bw.cop_log_card("supersede", dict(c90, item=i90))             # the page sends the store id it has as card.item
x = bw.ds().get(i90)
check("page path: ev 'supersede' → store 'superseded' (free-text answer)", x["status"] == "superseded" and x["reason"] == "free-text answer", x)

# ── the learner's history and the pattern counts ──
# legacy lines (before this change) called them dismissals: the page's, with no pick, and the server's "(own words)"
old = dict(c90, why="legacy")
bw.cop_log(ev="dismiss", card=old)                          # the 2026-12-16 q89 line had exactly this shape
bw.cop_log(ev="dismiss", card=dict(old, why="legacy2"), pick="(own words)")
plain = {"do": "send", "to": "%51", "text": "status?", "why": "a plain card"}
bw.cop_log(ev="turn", msg="w3", actions=[plain])
bw.cop_log(ev="dismiss", card=plain)                        # a real dismissal of a plain card still counts
hist = bw.aa_history()
check("aa_history: no option card counted (superseded, legacy dismiss, own words)", not any(c.get("q") for _, c, _ in hist), hist)
check("aa_history: a plain card's dismissal still counts", any(c.get("why") == "a plain card" and o == "dismissed" for _, c, o in hist), hist)
outs = [bw.learn_outcome(d) for d in (json.loads(l) for l in open(bw.COP_LOG))]
check("learner: no outcome from any option-card line", sum(1 for o in outs if o) == 1 and outs[-1] and outs[-1][1] == "dismissed", [o for o in outs if o])
pat = bw.cop_patterns()
check("patterns: the dismissed counts come from the plain card only", "dismissed" not in pat or all("send · " in l for l in pat.splitlines() if "dismissed" in l), pat)
n = sum(int(m) for m in re.findall(r"(\d+) dismissed", pat))
check("patterns: exactly one dismissal counted", n <= 1, pat)
print(f"\n{'all passed' if not fails else f'{fails} failed'}")
raise SystemExit(1 if fails else 0)
