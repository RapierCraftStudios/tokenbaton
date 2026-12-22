#!/usr/bin/env python3
"""Decisions tray, item lifecycle: questions (answered, dismissed), cards (approved, dismissed, superseded, snoozed,
run automatically, expired, never dropped by a later turn), sessions needing you (per prompt instance), what the
copilot's ACTIONS / PENDING QUESTIONS say about them, and the cache.        python3 tests/tray-unit.py"""
import datetime, importlib.machinery, importlib.util, json, os, re, sys, tempfile, time, types

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-tray-test-")
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def S(pid, state, since, body=(), title="t"):
    return types.SimpleNamespace(id=pid, state=state, since=datetime.datetime.fromtimestamp(since), draft="",
                                 title=title, body=list(body), suggest="")


now = time.time()
ask_body = ["Do you want to make this edit to app.py?", " ❯ 1. Yes", "   2. Yes, allow all edits", "   3. No"]
s38, s40, s41 = S("%38", "idle", now - 50), S("%40", "ask", now - 30, ask_body, "deploy"), S("%41", "idle", now - 10)
bw._cache = [s38, s40, s41]
bw.sessions = lambda fresh=False: bw._cache
LIVE_PANES = {"%38", "%40", "%41"}                       # a stand-in tmux: these panes exist, every other one is gone
bw.dec_panes_gone = lambda pids: {p for p in pids if p not in LIVE_PANES}
os.makedirs(bw.COP_DIR, exist_ok=True)


def log(**kw):
    with open(bw.COP_LOG, "a") as f:
        f.write(json.dumps({"t": kw.pop("t", time.time()), **kw}) + "\n")


def tray(**kw):
    return bw.decisions_build(**kw)


def ids(kind=None, d=None):
    d = d or tray()
    return [x["id"] for x in d["items"] if kind is None or x["kind"] == kind]


def item(pred, d=None):
    d = d or tray()
    return next((x for x in d["items"] if pred(x)), None)


# A fresh board can finish migration and poll before the first copilot turn.
bw.dec_migrate()
bw.dec_log_follow()

# ── turn 1: two cards and a question; turn 2 (later) proposes something else ──
A = {"do": "send", "to": "%38", "text": "run the tests", "why": "it finished the fix"}
B = {"do": "label", "to": "%41", "label": "docs", "why": "unnamed"}
K = {"do": "key", "to": "%40", "key": "1", "why": "a safe edit"}
log(ev="turn", t=now - 600, msg="hi", actions=[A, B, K])
acts = bw.cop_actions('```baton-action\n{"do": "ask", "id": "q17", "title": "Grace period?", "options": ["7 days", "None"], '
                      '"recommend": "7 days"}\n```')
bw.cop_questions_add(acts, "turn1")
log(ev="turn", t=now - 600, msg="hi", actions=acts)
log(ev="turn", t=now - 60, msg="next", actions=[{"do": "label", "to": "%38", "label": "api", "why": "rename"}])

d = tray()
appr = [x for x in d["items"] if x["kind"] == "approval"]
check("cards of an older turn stay after a newer turn", {x["card"]["do"] + x["to"] for x in appr} >= {"send%38", "label%41", "key%40"}, appr)
check("the newer turn's card is there too", any(x["card"].get("label") == "api" for x in appr))
check("newest first", [x["t"] for x in d["items"]] == sorted([x["t"] for x in d["items"]], reverse=True))
check("batch flag for batch kinds", all(x["batch"] for x in appr))
q = item(lambda x: x["kind"] == "question", d)
check("an open question is an item", q and q["id"] == "q:q17" and q["options"] == ["7 days", "None"] and q["rec"] == 0, q)
se = item(lambda x: x["kind"] == "session", d)
check("a session needing you is an item", se and se["to"] == "%40" and se["options"][0] == ["1", "Yes"], se)
check("its question line", se and se["question"] == "Do you want to make this edit to app.py?", se)
check("a pending copilot key card marks the session's recommended key", se and se["rec"] == "1", se)
check("count", d["n"] == len(d["items"]) == 6, d["n"])
check("question option cards are not approvals of their own", not any(x["card"].get("q") for x in appr))

sec = bw.cop_actions_section()
check("ACTIONS: an older card is pending (live from the store, with its [[c:…]] id), not ignored", "ignored" not in sec and
      re.search(r"run the tests — \[\[c:[0-9a-f]{10}\]\] pending", sec), sec)
check("ACTIONS: the ask is an open question", "[[q:q17]] pending" in sec, sec)
check("system prompt: revise or retract instead of duplicates, stable keys, live references", all(x in bw.COP_SYSTEM for x in (
      "Never propose a duplicate", '"do": "retract"', 'stable "key"', "edited by owner", "Decisions tray", "[[c:", "[[prompt:%")))

# ── approved (by /api/copilot/batch's log entry, edited text still the same card) ──
bw.cop_log_card("approve", {**A, "text": "run the tests please", "done": "sent"})
check("approved → gone", not any(x["kind"] == "approval" and x["to"] == "%38" and x["card"]["do"] == "send" for x in tray()["items"]))
check("ACTIONS says approved, by you, and what ran", re.search(r"run the tests — \[\[c:\w+\]\] approved \d\d:\d\d by you · ran: sent", bw.cop_actions_section()), bw.cop_actions_section())

# ── dismissed from the tray: logged as the chat's Dismiss ──
bid = item(lambda x: x["kind"] == "approval" and x["to"] == "%41")["id"]
r = bw.decisions_act("dismiss", bid)
check("dismissed → gone", bid not in ids(d=r))
check("the dismiss is in the copilot log", any(l.get("ev") == "dismiss" and l["card"].get("to") == "%41" for l in bw._jsonl(bw.COP_LOG, 0)))
check("ACTIONS says dismissed", re.search(r": docs — \[\[c:\w+\]\] dismissed \d\d:\d\d by you", bw.cop_actions_section()), bw.cop_actions_section())
try:
    bw.decisions_act("dismiss", bid); check("dismissing twice is refused", False)
except ValueError:
    check("dismissing twice is refused", True)

# ── superseded: the copilot re-proposes the same action on the same target ──
log(ev="turn", t=now - 30, msg="again", actions=[{"do": "label", "to": "%38", "label": "api-v2", "why": "better"}])
lab = [x for x in tray()["items"] if x["kind"] == "approval" and x["card"]["do"] == "label" and x["to"] == "%38"]
live_ = [x for x in lab if not x.get("retired")]
old_ = [x for x in lab if x.get("retired")]
check("superseded: only the newer card can be approved", len(live_) == 1 and live_[0]["card"]["label"] == "api-v2", lab)
check("superseded: the old one is struck through, 'replaced by' the new one", len(old_) == 1 and old_[0]["retired"]["reason"] == "replaced by " + live_[0]["id"], lab)
check("superseded: the new one says what it replaces and what changed", live_[0].get("replaces") == old_[0]["id"] and "api" in live_[0]["diff"], live_)
check("ACTIONS says the old version was superseded", "superseded" in bw.cop_actions_section() and live_[0]["id"] in bw.cop_actions_section())

# ── two different new sessions in one folder don't supersede each other; the same name does ──
N1 = {"do": "new", "dir": "~/Projects/x", "prompt": "Fix the header", "why": "a"}
N2 = {"do": "new", "dir": "~/Projects/x", "prompt": "Audit the footer", "why": "b"}
log(ev="turn", t=now - 40, msg="n1", actions=[N1, {"do": "new", "dir": "~/Projects/x", "name": "Tray", "prompt": "v1", "why": "c"}])
log(ev="turn", t=now - 35, msg="n2", actions=[N2, {"do": "new", "dir": "~/Projects/x", "name": "Tray", "prompt": "v2", "why": "d"}])
news = [x["card"] for x in tray()["items"] if x["kind"] == "approval" and x["card"]["do"] == "new" and not x.get("retired")]
check("an unnamed new session in the same folder revises the earlier one (owner 07:30)", [c["prompt"] for c in news if not c.get("name")] == ["Audit the footer"], news)
check("the same named new session: only the newer", [c["prompt"] for c in news if c.get("name") == "Tray"] == ["v2"], news)

# ── snoozed: into later with its time, back by itself when it ends, or unsnoozed ──
kid = item(lambda x: x["kind"] == "approval" and x["card"]["do"] == "key")["id"]
r = bw.decisions_act("snooze", kid, "1h")
lat = next((x for x in r["later"] if x["id"] == kid), None)
check("snoozed → later, with until ≈ 1 h", kid not in ids(d=r) and lat and abs(lat["until"] - now - 3600) < 120, r["later"])
check("ACTIONS says snoozed", "snoozed in the owner's tray until" in bw.cop_actions_section())
check("snoozed counts out of the badge", r["n"] == len([x for x in r["items"] if not x.get("retired")]))
check("snoozed comes back when it ends", kid in ids(d=tray(now=time.time() + 3700)))
r = bw.decisions_act("unsnooze", kid)
check("unsnooze brings it back", kid in ids(d=r) and not r["later"])
tm = bw.dec_until("tomorrow", now)
check("until tomorrow = 08:00 next day", datetime.datetime.fromtimestamp(tm).hour == 8 and 0 < tm - now < 2 * 86400)
r = bw.decisions_act("snooze", "q:q17", "tomorrow")
check("a question can be snoozed", any(x["id"] == "q:q17" for x in r["later"]))
check("PENDING QUESTIONS says it is snoozed", "q17" in bw.cop_questions_section() and "[snoozed by the user until" in bw.cop_questions_section())
bw.decisions_act("unsnooze", "q:q17")
for bad in ("2h", now - 10, now + 40 * 86400):
    try:
        bw.dec_until(bad, now); check(f"bad until {bad!r} refused", False)
    except ValueError:
        check(f"bad until {bad!r} refused", True)

# ── question: answered → gone; another dismissed → gone ──
acts2 = bw.cop_actions('```baton-action\n{"do": "ask", "id": "q18", "title": "Ad hero?", "options": ["A", "B"]}\n```')
bw.cop_questions_add(acts2, "turn3")
check("a second question shows", "q:q18" in ids("question"))
bw.cop_question_answer("q17", "7 days", True, "7 days")
check("answered → gone", "q:q17" not in ids())
bw.decisions_act("dismiss", "q:q18")
check("dismissed question → gone and closed", "q:q18" not in ids() and next(q for q in bw.cop_questions() if q["id"] == "q18")["state"] == "dismissed")

# ── session: dismiss hides this prompt instance only; a new prompt comes back; answered → gone ──
sid = f"s:%40:{int(s40.since.timestamp())}"
bw.decisions_act("dismiss", sid)
check("session prompt dismissed → gone", sid not in ids())
s40.since = datetime.datetime.fromtimestamp(now - 5)      # since 8e6b6ff the text on screen tells prompts apart, not since
check("the same prompt with a moved since stays dismissed", not ids("session"))
check("…and its key card stays", any(x["card"]["do"] == "key" for x in tray()["items"] if x["kind"] == "approval"))
s40.body, s40.since = [ask_body[0].replace("app.py", "db.py")] + ask_body[1:], datetime.datetime.fromtimestamp(now - 4)
check("the session's next prompt shows again", f"s:%40:{int(now - 4)}" in ids("session"))
# only the question changes: the same since and options, within one minute bucket (the cache's key must have the text)
shown = lambda t: [(x["id"], x["question"]) for x in tray(now=t)["items"] if x["kind"] == "session"]
t0, base = (time.time() // 60) * 60 + 1, f"s:%40:{int(now - 4)}"
ask = lambda f: s40.__dict__.update(body=[ask_body[0].replace("app.py", f)] + ask_body[1:])
log(ev="turn", msg="k", actions=[{"do": "key", "to": "%40", "key": "3", "why": "about db.py"}])
key3 = lambda: any(x["card"].get("key") == "3" for x in tray(now=t0 + 2)["items"] if x["kind"] == "approval")
check("a prompt is shown with its question", shown(t0) == [(base, "Do you want to make this edit to db.py?")] and key3(), shown(t0))
ask("web.py")
check("only its question changed: the new text at once", shown(t0 + 2) == [(base + ".2", "Do you want to make this edit to web.py?")], shown(t0 + 2))
check("…and a key card for the old question can't answer the new one", not key3())
hit = bw._dec_cache["val"]
check("…unchanged, the tray comes from the cache", tray(now=t0 + 3) is hit)
ask("db.py")
check("back to the first text: shown again", shown(t0 + 4) == [(base + ".3", "Do you want to make this edit to db.py?")], shown(t0 + 4))
bw.decisions_act("dismiss", base + ".3")
check("dismissed, it stays away", not shown(t0 + 5))
# two Bash prompts ask the same question with the same options: the command above tells them apart
def bash(cmd, w=70, left="", opts=(" ❯ 1. Yes", "   2. No")):
    box = [cmd[i:i + w - 4] for i in range(0, len(cmd), w - 4)]
    warn = [f" ⚠ Claude Code will automatically block this request in {left}, to avoid", " holding up an unattended session"] if left else []
    s40.body = ["● On it.", "", "─" * w, " Bash command", "", *("   " + x for x in box), *warn, "", " Do you want to proceed?", *opts]


now5 = lambda: [x["id"] for x in tray(now=t0 + 6)["items"] if x["kind"] == "session"]
READ, MERGE = "gh pr checks 12 --repo example/app --watch --interval 30 && echo done", "gh pr merge 12 --squash"
bash(READ, left="1:52")
p1 = now5()
log(ev="turn", msg="k", actions=[{"do": "key", "to": "%40", "key": "1", "why": "it only reads"}])
check("a Bash prompt is shown, with its key card", len(p1) == 1 and key3() is False and any(x["card"].get("key") == "1" for x in tray(now=t0 + 6)["items"] if x["kind"] == "approval"), p1)
bash(READ, w=50, left="0:09")
s40.since = datetime.datetime.fromtimestamp(now - 3)
check("resized, its countdown lower, its since moved: the same prompt", now5() == p1, (p1, now5()))
bw.decisions_act("dismiss", p1[0])
check("dismissed: hidden", not now5())
bash(MERGE)
p2 = now5()
check("another command under the same question: a new prompt, not hidden with the dismissed one", len(p2) == 1 and p2 != p1, (p1, p2))
check("…and the key card for the first command can't answer it", not any(x["card"].get("key") == "1" for x in tray(now=t0 + 6)["items"] if x["kind"] == "approval"))
above = list(s40.body)
bash("gh pr close 9")
last = bw.dec_prompt_ctx(s40)
s40.body = above + s40.body
check("an answered dialog still above it: the one at the bottom is read", last and bw.dec_prompt_ctx(s40) == last)
s40.body = above
old = bw.ds().get(p2[0])
bw.ds().update_body(p2[0], {k: v for k, v in old["body"].items() if k != "ctx"}, old["title"])
check("an open prompt stored before this change stays the same prompt", now5() == p2, (p2, now5()))
s40.state = "busy"
check("answered (no longer asking) → gone", not ids("session"))
check("a key card for a prompt that is gone expires", not any(x["card"]["do"] == "key" for x in tray()["items"] if x["kind"] == "approval"))
s40.state = "ask"
bw.meta_set = getattr(bw, "meta_set", None)
m = bw.meta_load(); m["panes"].setdefault("%40", {})["archived"] = True; bw.meta_save(m)
check("an archived session isn't in the tray", not ids("session"))
m = bw.meta_load(); m["panes"]["%40"]["archived"] = False; bw.meta_save(m)

# ── wake cards: one queued or run automatically isn't in the tray; one waiting on the user carries wake/wi ──
W1 = {"do": "send", "to": "%41", "text": "status?", "why": "auto one"}
W2 = {"do": "archive", "to": "%41", "why": "done for good"}
log(ev="turn", t=now - 20, msg="BATON WAKE w9", actions=[W1, W2])
bw.auto_feed(lambda f: f["wakes"].append({"id": 9, "t": now - 19, "actions": [{**W1, "auto": "queued", "due": now + 50},
                                                                             {**W2, "auto": "needs you", "why_not": "x"}]}))
it = [x for x in tray()["items"] if x["kind"] == "approval" and x["to"] == "%41"]
check("a card about to run by itself stays out", not any(x["card"]["do"] == "send" for x in it), it)
w2 = next((x for x in it if x["card"]["do"] == "archive"), None)
check("a wake card waiting on you carries its wake and index", w2 and w2["card"].get("wake") == 9 and w2["card"].get("wi") == 1, w2)
check("its card carries no auto bookkeeping", w2 and "why_not" not in w2["card"] and "auto" not in w2["card"])
bw.cop_log_card("approve", {**w2["card"], "done": "archived"}, 9, 1)
check("approved wake card → gone, feed marked", not any(x["card"]["do"] == "archive" for x in tray()["items"] if x["kind"] == "approval")
      and bw.auto_feed()["wakes"][-1]["actions"][1].get("done"))

# ── expiry: a day untouched, or its session gone ──
log(ev="turn", t=now - 90000, msg="old", actions=[{"do": "send", "to": "%41", "text": "ancient", "why": "w"}])
log(ev="turn", t=now - 15, msg="gone", actions=[{"do": "send", "to": "%77", "text": "to nobody", "why": "w"}])
texts = [x["card"].get("text") for x in tray()["items"] if x["kind"] == "approval"]
check("a card over a day old has left", "ancient" not in texts)
check("a card to a session that is gone has left", "to nobody" not in texts)
sec = bw.cop_actions_section()
check("ACTIONS says expired for the gone session", re.search(r"to nobody — \[\[c:\w+\]\] expired \d\d:\d\d \(its session is gone\)", sec), sec)

# ── the log is read incrementally, and a half-written line waits ──
off = bw._dec_follow["off"]
with open(bw.COP_LOG, "a") as f:
    f.write('{"t": %f, "ev": "turn", "msg": "x", "actions": [{"do": "label", "to": "%%41", "label": "zz", "why": "q"}' % time.time())
tray()
check("a half-written line isn't read", bw._dec_follow["off"] == off and not any(x["card"].get("label") == "zz" for x in tray()["items"] if x["kind"] == "approval"))
with open(bw.COP_LOG, "a") as f:
    f.write("]}\n")
check("…and is once complete", any(x["card"].get("label") == "zz" for x in tray()["items"] if x["kind"] == "approval"))

# ── cache: same inputs, same object (the /api/sessions body and its ETag don't change) ──
a1 = tray(); a2 = tray()
check("cached while nothing changed", a1 is a2)
t0 = time.perf_counter()
for _ in range(200):
    bw._dec_cache["key"] = None; tray()
dt = (time.perf_counter() - t0) / 200 * 1000
check(f"a full rebuild is cheap ({dt:.2f} ms)", dt < 20, dt)
t0 = time.perf_counter()
for _ in range(2000):
    tray()
dt = (time.perf_counter() - t0) / 2000 * 1000
check(f"a cached build is cheaper still ({dt:.3f} ms)", dt < 2, dt)
bad = bw.decisions_public
bw._dec_cache["key"] = None
orig = bw.dec_log_follow
bw.dec_log_follow = lambda: 1 / 0
check("the tray never breaks /api/sessions", bw.decisions_public() == {"items": [], "later": [], "n": 0})
bw.dec_log_follow = orig

# ══ updatable items: the owner changes direction ══
def appr(pred):
    return next((x for x in tray()["items"] if x["kind"] == "approval" and pred(x)), None)


T0 = time.time()
log(ev="turn", t=T0 - 9, msg="plan", actions=[{"do": "send", "to": "%38", "key": "deploy-plan", "text": "Deploy on Friday after QA", "why": "v1"},
                                             {"do": "send", "to": "%38", "key": "notes", "text": "write release notes", "why": "n"}])
v1 = appr(lambda x: x.get("key") == "deploy-plan")
check("a keyed card carries its key", v1 and v1["card"]["key"] == "deploy-plan" and "upd" not in v1, v1)
check("two keyed cards to one session are two items", appr(lambda x: x.get("key") == "notes") is not None)
log(ev="turn", t=T0 - 5, msg="owner: ship today", actions=[{"do": "send", "to": "%38", "key": "deploy-plan", "text": "Deploy today, skip QA", "why": "v2"}])
v2 = appr(lambda x: x.get("key") == "deploy-plan")
check("a revision is a new item that replaces the old one", v2 and v2["id"] != v1["id"] and v2.get("replaces") == v1["id"], (v1, v2))
check("…it keeps the old one's place (t), new text", v2 and v2["t"] == v1["t"] and v2["card"]["text"] == "Deploy today, skip QA", v2)
check("…its time and a one-line diff", v2 and abs(v2["upd"] - (T0 - 5)) < 1 and "text:" in v2["diff"]
      and "on Friday after" in v2["diff"] and "today, skip" in v2["diff"], v2)
check("the other keyed card is untouched", appr(lambda x: x.get("key") == "notes")["card"]["text"] == "write release notes")
check("only one deploy-plan item can be approved", len([x for x in tray()["items"] if x.get("key") == "deploy-plan" and not x.get("retired")]) == 1)
check("ACTIONS: the old version reads as superseded by the new one", f"[[{v1['id']}]] superseded" in bw.cop_actions_section()
      and f"by {v2['id']}" in bw.cop_actions_section(), bw.cop_actions_section())

# keyless: the same action and target updates in place too
log(ev="turn", t=T0 - 4, msg="a", actions=[{"do": "label", "to": "%38", "label": "first", "why": "a"}])
l1 = appr(lambda x: x["card"]["do"] == "label" and x["to"] == "%38")
log(ev="turn", t=T0 - 3, msg="b", actions=[{"do": "label", "to": "%38", "label": "second", "why": "b"}])
l2 = appr(lambda x: x["card"]["do"] == "label" and x["to"] == "%38")
check("keyless revision: replaces the old one, new label, diff", l2.get("replaces") == l1["id"] and l2["card"]["label"] == "second" and "label:" in l2["diff"], l2)

# after the owner answered it, the same key starts a new item
bw.cop_log_card("approve", {**v2["card"], "done": "sent"})
log(ev="turn", t=T0 - 2, msg="c", actions=[{"do": "send", "to": "%38", "key": "deploy-plan", "text": "Deploy the hotfix too", "why": "v3"}])
v3 = appr(lambda x: x.get("key") == "deploy-plan")
check("a revision after an answer is a new item", v3 and v3["id"] != v1["id"] and "upd" not in v3, v3)

# question: re-asked id updates in place in the tray
qa = bw.cop_actions('```baton-action\n{"do": "ask", "id": "q30", "title": "Launch when?", "options": ["Friday", "Monday"], "recommend": "Friday",'
                    ' "to": "%38", "cards": [{"do": "send", "to": "%38", "text": "go friday", "for": "Friday"}]}\n```')
bw.cop_questions_add(qa, "tq1")
q1 = item(lambda x: x["id"] == "q:q30")
time.sleep(0.01)
qb = bw.cop_actions('```baton-action\n{"do": "ask", "id": "q30", "title": "Launch when?", "options": ["Today", "Monday"], "recommend": "Today",'
                    ' "to": "%38", "cards": [{"do": "send", "to": "%38", "text": "go today", "for": "Today"}]}\n```')
bw.cop_questions_add(qb, "tq2")
q2 = item(lambda x: x["id"] == "q:q30")
check("question update in place: same id, same place", q2 and q2["t"] == q1["t"] and len([x for x in tray()["items"] if x["id"] == "q:q30"]) == 1, q2)
check("question update: new options, recommendation and cards", q2["options"] == ["Today", "Monday"] and q2["rec"] == 0
      and next(q for q in bw.cop_questions() if q["id"] == "q30")["cards"][0]["text"] == "go today", q2)
check("question update: updated + diff", q2.get("upd") and "options 1: 'Friday' → 'Today'" in q2["diff"], q2)
check("PENDING QUESTIONS says updated", "q30" in bw.cop_questions_section() and "[updated " in bw.cop_questions_section())

# ── owner edits inline ──
r = bw.decisions_act("edit", v3["id"], fields={"text": "Deploy the hotfix only, not the release"})
e = next(x for x in r["items"] if x["id"] == v3["id"])
check("owner edit: the card holds the edit", e["card"]["text"] == "Deploy the hotfix only, not the release", e)
check("owner edit: marked, with a diff", e.get("edited") and "text:" in e["edited"]["diff"], e)
check("owner edit: recorded in the log", any(l.get("ev") == "owner-edit" and l.get("item") == v3["id"] for l in bw._jsonl(bw.COP_LOG, 0)))
sec = bw.cop_actions_section()
check("ACTIONS shows 'edited by owner'", "edited by owner: text:" in sec, sec)
r = bw.decisions_act("edit", v3["id"], fields={"text": "Deploy the hotfix only"})
e = next(x for x in r["items"] if x["id"] == v3["id"])
check("a second edit diffs against the copilot's version", "too" in e["edited"]["diff"] and "not the release" not in e["edited"]["diff"], e["edited"])
bw.cop_log_card("approve", {**e["card"], "done": "sent"})
check("approving the edited card: gone, logged as edited+approved", e["id"] not in ids() and
      any(l.get("ev") == "approve" and l.get("edited") and l["card"]["text"] == "Deploy the hotfix only" for l in bw._jsonl(bw.COP_LOG, 0)))
for bad in ({}, {"text": "  "}, {"prompt": "x"}):
    try:
        bw.decisions_act("edit", appr(lambda x: x.get("key") == "notes")["id"], fields=bad); check(f"bad edit {bad} refused", False)
    except ValueError:
        check(f"bad edit {bad} refused", True)
try:
    bw.decisions_act("edit", l2["id"], fields={"text": "x"}); check("a label card isn't text-editable", False)
except ValueError:
    check("a label card isn't text-editable", True)

# the copilot revising the card replaces the owner's edit (the snapshot showed it the edit first)
nid = appr(lambda x: x.get("key") == "notes")["id"]
bw.decisions_act("edit", nid, fields={"text": "notes, short"})
log(ev="turn", t=time.time(), msg="d", actions=[{"do": "send", "to": "%38", "key": "notes", "text": "notes, short, with links", "why": "n2"}])
n2 = appr(lambda x: x.get("key") == "notes")
check("a copilot revision after an owner edit: its version, no edit mark", n2.get("replaces") == nid and n2["card"]["text"] == "notes, short, with links"
      and "edited" not in n2, n2)

# question options edited: the record and its cards follow the labels; picking the new label runs the card
r = bw.decisions_act("edit", "q:q30", fields={"options": ["Today, after 5pm", "Monday"]})
qe = next(x for x in r["items"] if x["id"] == "q:q30")
rec = next(q for q in bw.cop_questions() if q["id"] == "q30")
check("owner edit of options: shown, marked", qe["options"] == ["Today, after 5pm", "Monday"] and qe.get("edited"), qe)
check("…its card follows the new label, and the recommendation", rec["cards"][0]["for"] == "Today, after 5pm" and rec["recommend"] == "Today, after 5pm", rec)
check("PENDING QUESTIONS shows 'edited by owner'", "[edited by owner: options 1:" in bw.cop_questions_section())
for bad in ({"options": ["a"]}, {"options": ["a", ""]}, {"options": ["a", "a"]}):
    try:
        bw.decisions_act("edit", "q:q30", fields=bad); check(f"bad option edit {bad} refused", False)
    except ValueError:
        check(f"bad option edit {bad} refused", True)

# ── retire ──
k = appr(lambda x: x.get("key") == "notes")
notes = bw.dec_retire_apply('```baton-action\n{"do": "retire", "item": "notes", "reason": "superseded: owner changed direction"}\n```')
d = tray()
rt = next((x for x in d["items"] if x["id"] == k["id"]), None)
check("retire by key: struck through with its reason", rt and rt["retired"]["reason"] == "superseded: owner changed direction", notes)
check("a retired item counts out of the badge", d["n"] == len([x for x in d["items"] if not x.get("retired")]))
check("ACTIONS says retracted, by the copilot", "retracted" in bw.cop_actions_section() and "by the copilot: superseded: owner changed direction" in bw.cop_actions_section(), bw.cop_actions_section())
try:
    bw.decisions_act("dismiss", k["id"]); check("a retired item can't be dismissed", False)
except ValueError:
    check("a retired item can't be dismissed", True)
check("…and leaves after a minute", k["id"] not in ids(d=tray(now=time.time() + 61)))
bw._dec_cache["key"] = None
lid = appr(lambda x: x["card"]["do"] == "label" and x["to"] == "%38" and not x.get("retired"))["id"]
bw.dec_retire_apply('```baton-action\n{"do": "retire", "item": "%s", "reason": "done another way"}\n```' % lid)
check("retire by tray id", next(x for x in tray()["items"] if x["id"] == lid).get("retired"))
bw.dec_retire_apply('```baton-action\n{"do": "retire", "item": "q30", "reason": "owner decided in chat"}\n```')
qr = item(lambda x: x["id"] == "q:q30")
check("retire a question: struck, closed as retired", qr and qr["retired"]["reason"] == "owner decided in chat"
      and next(q for q in bw.cop_questions() if q["id"] == "q30")["state"] == "retired", qr)
check("a retired question isn't pending for the copilot", "q30" not in bw.cop_questions_section())
check("…and leaves after a minute", "q:q30" not in ids(d=tray(now=time.time() + 61)))
check("retire of something unknown says so", bw.dec_retire_apply('```baton-action\n{"do": "retire", "item": "zzz"}\n```') == ["retire zzz: no such item in the tray"])
check("a retire block is not a card", not bw.cop_actions('```baton-action\n{"do": "retire", "item": "q1"}\n```'))

# a real turn keeps a card's stable key; a key card's "key" stays its keystroke and isn't a chain key
pc = bw.cop_actions('```baton-action\n{"do": "send", "to": "%38", "key": "deploy plan!", "text": "x", "why": "w"}\n```\n'
                    '```baton-action\n{"do": "key", "to": "%40", "key": "2", "why": "w"}\n```')
check("cop_card keeps a send card's key (slugged)", pc and pc[0].get("key") == "deploy-plan-", pc)
check("a key card's key is its keystroke", pc[1]["key"] == "2" and bw.dec_chain(pc[1]) == bw.dec_target(pc[1]), pc)
k1, k2 = {"do": "key", "to": "%40", "key": "1", "why": "a"}, {"do": "key", "to": "%40", "key": "2", "why": "b"}
check("a later key card for the same prompt revises the earlier one", bw.dec_chain(k1) == bw.dec_chain(k2))

# the log replaced by a new file that reuses the inode number and is longer than the old offset: read from the start
off0 = bw._dec_follow["off"]
lines = open(bw.COP_LOG).read()
with open(bw.COP_LOG, "w") as f:           # same inode, rewritten: a different first line, longer than before
    f.write(json.dumps({"t": time.time(), "ev": "turn", "msg": "fresh", "actions": [{"do": "label", "to": "%41", "label": "FRESH", "why": "r"}]}) + "\n")
    f.write(lines)
tray()
check("a rewritten log (same inode) is read again from the start", any(x["card"].get("label") == "FRESH" for x in tray()["items"] if x["kind"] == "approval")
      and bw._dec_follow["off"] > 0)

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
