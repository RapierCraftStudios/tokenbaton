#!/usr/bin/env python3
"""learned approvals, unit: promotion thresholds, demotion (dismiss / edit / undo, at once), revoke, the never-learnable
list, aa_decide on a learned class (no model call, 60 s undo), the snapshot's STANDING APPROVALS, and the backfill on
a copy of the live history (LEARN_LIVE=0 skips it). No server, no model calls.
   nice -n19 python3 tests/learned.py"""
import importlib.machinery, importlib.util, json, os, shutil, sys, tempfile, time, types

T = tempfile.mkdtemp()
os.makedirs(f"{T}/home/copilot")
LIVE = os.path.expanduser("~/.claude-accounts")
if os.environ.get("LEARN_LIVE", "1") == "1" and os.path.exists(f"{LIVE}/copilot/log.jsonl"):
    for f in ("copilot/log.jsonl", "copilot/autoapprove.jsonl", "board-web.json"):       # a copy: the live files are only read
        if os.path.exists(f"{LIVE}/{f}"):
            shutil.copy(f"{LIVE}/{f}", f"{T}/home/{f}")
os.environ.update(TOKENBATON_HOME=f"{T}/home", TOKENBATON_BOARD_TEST="1", TOKENBATON_TMUX_SOCKET="learn-unit-none")
L = importlib.machinery.SourceFileLoader("bw", os.path.join(os.path.dirname(__file__), "..", "bin", "tokenbaton-board-web"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
fails = []


def ok(c, msg):
    print(("PASS " if c else "FAIL ") + msg, flush=True)
    if not c:
        fails.append(msg)


# ── 0) the backfill on a copy of the live history (before the unit cases touch the logs) ──
if os.path.exists(f"{T}/home/copilot/log.jsonl"):
    t0 = time.perf_counter()
    m.learn_read()
    m.learn_update(first=True)
    ms = (time.perf_counter() - t0) * 1000
    cl = m._learn["classes"]
    pro = sorted(((k, v) for k, v in cl.items() if v["on"]), key=lambda kv: -kv[1]["n"])
    print(f"   backfill: {len(m._learn['events'])} owner decisions in {len(cl)} classes, {ms:.0f} ms")
    for k, v in pro:
        print(f"   PROMOTED {k}: {v['as-is']}/{v['n']} as-is, {v['edited']} edited, last 8 {''.join(o[0] for o in v['last8'])}")
    for k, v in sorted(cl.items(), key=lambda kv: -kv[1]["n"]):
        if not v["on"] and v["n"] >= 5:
            why = v["never"] or ("demoted (" + v["demoted"]["why"] + ")" if v["demoted"] else
                                 f"{v['n']} < {m.LEARN_MIN_N}" if v["n"] < m.LEARN_MIN_N else
                                 f"{round(v['pct'] * 100)}% as-is" if v["pct"] < m.LEARN_MIN_PCT else "dismissed/undone in last 8")
            print(f"   not      {k}: {v['as-is']}/{v['n']} as-is — {why}")
    ok(len(m._learn["events"]) > 0 and m._learn["backfill"] and m._learn["notes"][-1]["kind"] == "backfill",
       "backfill: every decision on disk read, one note for it")
    ok(all(v["n"] >= 8 and v["pct"] >= 0.95 and not v["never"] for _, v in pro), "backfill: every promoted class meets the thresholds")
    ok(not any(k.startswith(("goal_done", "goal ", "ask")) or (k.startswith("key") and not k.endswith("· Copilot")) for k, _ in pro),
       "backfill: nothing from the never list promoted")
    json.dump({"promoted": {k: {x: v[x] for x in ("n", "as-is", "edited", "dismissed", "undone")} for k, v in pro},
               "events": len(m._learn["events"])}, open(os.environ.get("LEARN_OUT", f"{T}/backfill.json"), "w"), indent=1)
    if os.environ.get("LEARN_OUT"):
        print("   backfill written to", os.environ["LEARN_OUT"])

# ── 1) promotion thresholds (the replay is a pure function of the history) ──
R = m.learn_replay
ev = lambda seq, cls="draft · Infra", t0=1000.0: [(t0 + i, cls, {"a": "as-is", "e": "edited", "d": "dismissed", "u": "undone"}[o]) for i, o in enumerate(seq)]
on = lambda seq, **k: R(ev(seq), **k)[0]["draft · Infra"]["on"]
ok(not on("a" * 7), "7 as-is: not yet (needs 8)")
ok(on("a" * 8), "8 as-is: promoted")
ok(on("e" + "a" * 19), "1 edit then 19 as-is (95 %): promoted")
ok(not on("ee" + "a" * 18), "2 edits + 18 as-is (90 %): not promoted")
ok(not on("a" * 12 + "d" + "a" * 7), "a dismissal among the last 8: not promoted")
ok(on("d" + "a" * 21), "a dismissal long before (21 as-is after, 95.5 %): promoted")
ok(not on("u" + "a" * 7), "an undo among the last 8: not promoted")
ok(R(ev("a" * 8, cls="goal_done"))[0]["goal_done"]["on"] is False, "goal_done is never learned, whatever the history")
ok(R(ev("a" * 9, cls="key · Content"))[0]["key · Content"]["on"] is False, "key on a non-Copilot group is never learned")
ok(R(ev("a" * 9, cls="key · Copilot"))[0]["key · Copilot"]["on"] is True, "key on a Copilot session can be")
ok(R(ev("a" * 9, cls="ask"))[0]["ask"]["on"] is False, "decision asks are never learned")

# ── 2) demotion: any dismissal, edit or undo of a learned class, at once; 8 fresh answers to come back ──
for o, name in (("d", "dismissal"), ("e", "edit before approving"), ("u", "undo")):
    cl, tr = R(ev("a" * 10 + o))
    x = cl["draft · Infra"]
    ok(not x["on"] and x["demoted"]["why"] == {"d": "dismissed", "e": "edited", "u": "undone"}[o]
       and [k for _, _, k, _ in tr] == ["promoted", "demoted"], f"{name} of a learned class demotes it")
ok(not on("a" * 10 + "e" + "a" * 7), "after a demotion 7 fresh as-is: still asks")
cl, tr = R(ev("a" * 10 + "e" + "a" * 8))
ok(cl["draft · Infra"]["on"] and cl["draft · Infra"]["n"] == 8 and [k for _, _, k, _ in tr] == ["promoted", "demoted", "promoted"],
   "after a demotion 8 fresh as-is: learned again (counted from the demotion)")
ok(not R(ev("a" * 10), revoked={"draft · Infra": 5000})[0]["draft · Infra"]["on"], "revoked: off whatever the history")

# ── 3) the live path: a negative answer takes the class off in memory at once, before the replay ──
m._learn.update(events=[], promoted={}, classes={}, revoked={}, notes=[], backfill={"t": 1}, seen=0)
m.meta_load = lambda: {"panes": {"%1": {"label": "infra box", "group": "Infra"}, "%2": {"label": "cop", "group": "Copilot"},
                                 "%3": {"label": "old", "group": "Infra", "archived": True}, "%4": {"label": "content", "group": "Content"}}}
m._learn["events"] = ev("a" * 9)
m.learn_update()
ok("draft · Infra" in m._learn["promoted"], "draft · Infra learned after 9 as-is")
m.learn_demote_now({"ev": "dismiss", "card": {"do": "draft", "to": "%1", "text": "x"}, "grp": "Infra"})
ok("draft · Infra" not in m._learn["promoted"], "a dismissal takes it off at once (in memory)")
m._learn["events"] += [(5000.0, "draft · Infra", "dismissed")]
m.learn_update()
ok(not m._learn["classes"]["draft · Infra"]["on"] and m._learn["notes"][-1]["kind"] == "demoted"
   and "asks again" in m._learn["notes"][-1]["text"], f"the replay keeps it off and notes it ({m._learn['notes'][-1]['text']})")
m._learn["events"] += ev("a" * 8, t0=6000.0)
m.learn_update()
ok(m._learn["classes"]["draft · Infra"]["on"] and m._learn["notes"][-1]["kind"] == "promoted"
   and "8/8 as-is" in m._learn["notes"][-1]["text"], f"promotion noted ({m._learn['notes'][-1]['text']})")
m.learn_demote_now({"ev": "approve", "edited": True, "card": {"do": "draft", "to": "%1", "text": "y"}, "grp": "Infra"})
ok("draft · Infra" not in m._learn["promoted"], "an edit before approving takes it off at once")
m._learn["events"] += [(7000.0, "draft · Infra", "edited")] + ev("a" * 8, t0=8000.0)
m.learn_update()
m.learn_demote_now({"ev": "undone", "aa_ev": True, "card": {"do": "draft", "text": "y"}, "to": "%1", "grp": "Infra"})
ok("draft · Infra" not in m._learn["promoted"], "an undo takes it off at once")
ok(m.learn_outcome({"ev": "approve", "auto": True, "aa": True, "card": {"do": "draft", "to": "%1"}}) is None
   and m.learn_outcome({"ev": "dismiss", "auto_undo": True, "card": {"do": "draft", "to": "%1"}}) is None
   and m.learn_outcome({"ev": "approve", "pick": "Yes", "card": {"do": "send", "to": "%1"}}) is None,
   "baton's own runs, its undo echo and question picks are not the owner's answers")
m._learn["events"] = [e for e in m._learn["events"] if e[0] < 9000] + [(9000.0, "draft · Infra", "undone")] + ev("a" * 8, t0=9100.0)
m.learn_update()
m.learn_revoke("draft · Infra")
ok("draft · Infra" not in m._learn["promoted"] and m._learn["notes"][-1]["kind"] == "revoked", "revoke: off at once, noted")
m.learn_revoke("draft · Infra", allow=True)
ok("draft · Infra" in m._learn["promoted"], "allow again: learned again from the same history")

# ── 4) never learnable, card by card (hard deny, whatever the class's history) ──
S = lambda state="idle", body=(), title="sess", pid="%1": types.SimpleNamespace(id=pid, state=state, body=list(body), title=title, draft="", since=None)
calm = S(body=["all tests pass"])
meta1 = {"label": "infra box", "group": "Infra"}
blk = lambda c, s=calm, meta=meta1, pid="%1": m.learn_block(c, s, meta, pid)
ok(blk({"do": "draft", "to": "%1", "text": "add a unit test for the parser"}) == "", "a calm draft to Infra: learnable")
for text in ("check the production logs", "watch the next production deploy run and report", "don't delete anything"):   # 2026-12-12
    ok(blk({"do": "send", "to": "%1", "text": text}) == "", f"read-only or ruled out: learnable ({text!r})")
for text, what in (("merge the PR when green", "merges"), ("run the deploy", "deploys"), ("cut the release", "releases"),
                   ("restart the production API", "production"), ("delete the old rows", "deleting data"),
                   ("remove the old docker images", "deleting images"), ("clean the images with docker rmi", "deleting images (rmi)"),
                   ("put the API key in .env", "secrets"), ("rotate the credentials", "secrets"),
                   ("refund the payment", "risky (existing classifier list)"), ("run the migration", "risky (migration)")):
    ok(blk({"do": "send", "to": "%1", "text": text}) != "", f"never: {what} (“{text}”) -> {blk({'do': 'send', 'to': '%1', 'text': text})}")
perm = S("ask", ["Bash command", "  npm test", "Do you want to proceed?", "❯ 1. Yes", "  2. No"], pid="%4")
ok(blk({"do": "key", "to": "%4", "key": "1"}, s=perm, meta={"group": "Content"}, pid="%4").startswith("never learned"),
   "never: a permission-prompt key card on a non-Copilot session")
ok(blk({"do": "key", "to": "%2", "key": "1"}, s=S("ask", ["Do you want to proceed?", "❯ 1. Yes"], pid="%2"), meta={"group": "Copilot"}, pid="%2") != "",
   "a permission prompt still asks on a Copilot session (the existing hard rule)")
ok(blk({"do": "key", "to": "%2", "key": "1"}, s=S("ask", ["Which layout?", "❯ 1. Grid", "  2. List"], pid="%2"), meta={"group": "Copilot"}, pid="%2") == "",
   "a plain menu key card on a Copilot session: learnable")
ok(blk({"do": "ask", "q": "q1", "title": "which?"}) != "" and blk({"do": "send", "to": "%1", "text": "go", "q": "q1", "for": "Yes"}) != "",
   "never: decision asks and their option cards")
ok(blk({"do": "goal_done", "goal": "g1", "text": "done"}) != "", "never: goal_done")
ok(blk({"do": "send", "to": "%1", "text": "add a test"}, meta={**meta1, "tags": ["risky"]}) != "", "never: a session flagged risky")
ok(blk({"do": "send", "to": "%1", "text": "add a test"}, s=S(body=["about to run the migration"])) != "", "never: a session showing risky work")
ok(blk({"do": "send", "to": "%3", "text": "add a test"}, meta={"group": "Infra", "archived": True}, pid="%3") == "its session is archived",
   "never: sends to archived sessions")
m.exit_block = lambda pid, s: "2 unpushed commits"
ok(blk({"do": "exit", "to": "%1"}) != "", "exit keeps its own safety checks (unpushed work asks)")

# ── 5) aa_decide: a learned class approves with no model call, after a 60 s undo window ──
m.find = lambda pid: calm if pid == "%1" else None
m.test_own = lambda add=None: {"%1", "%2", "%3", "%4"}
m.aa_settings = lambda new=None: {"on": True, "types": {}}
def boom(prompt):
    raise AssertionError("the classifier must not be called for a learned class")
r = m.aa_decide({"do": "draft", "to": "%1", "text": "add a unit test"}, boom)
ok(r["decision"] == "approve" and r["rule"] == "learned" and r["wait"] == 60 and "draft · Infra" in r["reason"], f"learned class: approve, 60 s ({r['reason']})")
acts = [{"do": "draft", "to": "%1", "text": "add a second test"}]
m.aa_annotate(acts, classify=boom)
ok(55 < acts[0]["aa"]["due"] - time.time() <= 60, "its undo window is 60 s")
r = m.aa_decide({"do": "draft", "to": "%1", "text": "now merge it"}, boom)
ok(r["decision"] == "ask" and r["rule"] == "merge to main", "a learned class still asks on a hard rule")
called = []
r = m.aa_decide({"do": "send", "to": "%1", "text": "add a unit test"}, lambda p: (called.append(1), ('{"decision": "ask", "reason": "x", "confidence": 0.9}', 0))[1])
ok(r["decision"] == "ask" and r["rule"] != "learned", "a class that isn't learned is left to the per-type switch / classifier")
m.aa_settings = lambda new=None: {"on": True, "types": {m.card_key({"do": "draft", "text": "x"}): False}}
ok(m.aa_decide({"do": "draft", "to": "%1", "text": "x"}, boom)["rule"] == "type off", "the owner's explicit per-type off wins")
m.aa_settings = lambda new=None: {"on": False, "types": {}}
ok(m.aa_decide({"do": "draft", "to": "%1", "text": "x"}, boom)["decision"] == "ask", "the kill switch wins")
m.aa_settings = lambda new=None: {"on": True, "types": {}}
ok(m.aa_recheck({"do": "draft", "to": "%1", "text": "x", "aa": {"rule": "learned"}}) == "", "recheck: still learned -> runs")
m.learn_revoke("draft · Infra")
ok("no longer a learned approval" in m.aa_recheck({"do": "draft", "to": "%1", "text": "x", "aa": {"rule": "learned"}}),
   "recheck: revoked between queueing and running -> held")
m.learn_revoke("draft · Infra", allow=True)

# ── 6) the snapshot's STANDING APPROVALS lists learned classes, marked learned ──
sec = m.learn_standing("")
ok(sec.startswith("STANDING APPROVALS") and "- draft · Infra (learned: " in sec, "user turn: a STANDING APPROVALS section with the learned classes")
sec = m.learn_standing("STANDING APPROVALS (...):\n- status: x")
ok("- status: x\n- draft · Infra (learned:" in sec, "wake turn: learned classes added to the standing list")

# ── 7) a page countdown claims its card; baton's sweep then leaves it alone (and the other way round) ──
c = {"do": "draft", "to": "%1", "text": "z", "why": "w"}
ok(m.learn_page_claim(c) == "" and m._learn["page"][m._card_id(c)] == "claimed", "the page claims a learned card before running it")
c2 = {"do": "draft", "to": "%1", "text": "zz", "why": "w"}
m._learn["taken"].add(m._card_id(c2))
ok(m.learn_page_claim(c2) != "", "a card baton already queued is not run by the page too")
ok(m.learn_page_claim(c) != "", "a second page does not run a card another page claimed")

# ── 8) an auto-approved page card ('open') no panel took goes back to the tray, saying why (audit 2026-12-22, #3) ──
m._learn["classes"]["open"] = m._learn["promoted"]["open"] = dict(x, **{"as-is": 23, "n": 23}) if isinstance(x, dict) else {"n": 23, "as-is": 23, "edited": 0, "dismissed": 0, "undone": 0, "pct": 1.0}
m.auto_quiet = lambda st: False
retired = lambda iid: m.dec_state()["retired"].get(iid)
card = lambda: m.auto_feed()["wakes"][-1]["actions"][0]
due = lambda ago: m.auto_feed(lambda f: f["wakes"][-1]["actions"][0].update(due=time.time() - ago))
m.learn_queue({"id": "c:open1"}, {"do": "open", "to": "%1", "why": "look at it"}, "open", m._learn["promoted"]["open"], time.time())
ok(card()["auto"] == "page" and (retired("c:open1") or {}).get("learned") == "open", "a learned open card leaves the tray and waits for a panel")
due(m.AA_PAGE_WAIT - 30); m.auto_execute()
ok(card()["auto"] == "page" and retired("c:open1"), "…still waiting inside the panel's time")
due(m.AA_PAGE_WAIT + 1); m.auto_execute()
ok(card()["auto"] == "needs you" and card()["why_not"] == "no panel was open to run it", "no panel took it: back to the owner, with the reason")
ok(retired("c:open1") is None, "…and back in the tray")
ok(m.aa_claim(m.auto_feed()["wakes"][-1]["id"], 0) is None, "…and no panel runs it by itself any more")
m.learn_queue({"id": "c:open2"}, {"do": "open", "to": "%1", "why": "again"}, "open", m._learn["promoted"]["open"], time.time())
due(1); wid = m.auto_feed()["wakes"][-1]["id"]
ok(m.aa_claim(wid, 0) is not None, "a panel takes the next one")
m.aa_page_done(wid, 0, "run", "opened"); due(m.AA_PAGE_WAIT + 1); m.auto_execute()
ok(card()["auto"] == "done" and retired("c:open2"), "one a panel ran stays out of the tray")

shutil.rmtree(T, ignore_errors=True)
print()
print("learned approvals: all passed" if not fails else f"learned approvals: {len(fails)} failed: {fails}")
sys.exit(1 if fails else 0)
