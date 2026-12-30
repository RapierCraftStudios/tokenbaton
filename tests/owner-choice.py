#!/usr/bin/env python3
"""A choice a session puts to the owner in plain text at the end of its turn, and the wake of that turn end.

1. the detector (bin/ownerchoice.py) on messages shaped like real ones (their names and numbers are made up: this repo is
   public), and on plain summaries that must not trigger it
2. the real messages themselves, when this machine has them: ~/.cache/baton-owner-choice/real*.jsonl, one
   {"want": bool, "t": message, "q": part of the question, "options": n, "rec": key} a line (OWNERCHOICE_REAL names another file; never commit one)
3. the server: the item in the tray, the snapshot's line, the wake (at once, in quiet hours too), and what closes it
No tmux, no copilot turn.   python3 tests/owner-choice.py"""
import datetime, glob, importlib.machinery, importlib.util, json, os, sys, tempfile, threading, time, types

TMP = tempfile.mkdtemp(prefix="baton-ownerchoice-test-")
os.environ["TOKENBATON_HOME"] = TMP                 # never the real state dir
os.environ.pop("TOKENBATON_BOARD_TEST", None)
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
import ownerchoice as oc  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({str(detail)[:600]})" if detail != "" and not cond else ""))
    fails += not cond


# ── 1. the detector ──
# the message of 2026-12-23 00:51, sentence for sentence in its shape: a report, a table, bullets, the choice, a recommendation
# in a line of its own, and a last paragraph about something else
RELEASE = """I stopped the parser 9 upgrade, as the owner's rule says, because part of the regression can't be fixed with a wrapper. No PR is open and nothing was committed.

**What can't be wrapped:** parser 9 replaced the library it reads styles with, so the cascade now behaves differently from parser 7.
- For example, on `style="border:none"`, parser 7 gives an empty text; parser 9 gives `border: medium;`.

**Remaining differences (7.0.1 → 9.0.1):** 412 properties differ.

| What happened | Properties |
|---|---|
| parser 9 now matches | 300 |
| Regression | 112 |

**Decision for the owner:** the only clean option found keeps parser 7.0.1 and forces its dependency to `^4.1.1` with an `overrides` pin, which the owner ruled out. We tested it in a scratch install:
- the 9 flows all pass with no script errors;
- the behaviour check finds 0 differences.

It's a one-line change to `services/shop/package.json`, next to the existing override. The catch is that parser 7 then runs on a major version it doesn't officially support.

The owner can choose one of these:
- **(a)** Allow that one override; I'll open the PR into develop and set it to merge on green.
- **(b)** Keep the advisory accepted for now and wait for a version that fixes this.
- **(c)** Approve patching parser 9's internals (much bigger, and riskier).

I recommend (a).

The worktree is clean on `fix/parser-advisory`, with nothing pushed. Release 2 is next: I'll check whether develop is green and propose a cut time."""
c = oc.find(RELEASE)
check("the 00:51 shape is a choice", c and c["q"] == "The owner can choose one of these:", c)
check("…its three options, by their letters", c and [k for k, _ in c["options"]] == ["a", "b", "c"], c)
check("…quoted without the markdown", c and c["options"][0][1].startswith("Allow that one override; I'll open the PR"), c)
check("…and (a) is the recommended one", c and c["rec"] == "a", c)

YES = [  # (name, text, number of options, recommended key)
    ("which do you want, numbered", "The copy is done.\n\nWhich do you want?\n1. **Switch tomorrow morning** (my recommendation): ten minutes of downtime.\n2. **Hold until the pilot is agreed:** nothing changes.", 2, "1"),
    ("options and 'I recommend A', no question", "CI failed twice on the same flaky test.\n\nGetting this release out:\n- **A.** Deploy with the test skipped.\n- **B.** Dispatch again and hope it passes.\n- **C.** Fix the test first.\n\nI recommend A, because the test fails on main too.", 3, "A"),
    ("inline options", "The shard is full. Your call: (a) rerun just the failed job, then merge, or (b) ship a test-only fix first.", 2, ""),
    ("'I recommend option 2'", "Two options for the header:\n\n1. Keep the logo.\n2. Drop it.\n\nI recommend option 2.", 2, "2"),
    ("options for the owner, one marked", "**Options for the owner:**\n1. **Upgrade plus fixes (recommended):** I correct the values.\n2. **Pin the old one:** quick, but unsupported.\n3. **Take it as it is:** not recommended.", 3, "1"),
    ("your options, bullets without letters", "**Your options:**\n- **\"compact now\"** (recommended): I free the space when the task ends.\n- **\"wait\"**: do nothing for now.", 2, None),
    ("decision needed, one of", "**Decision needed, one of:**\n- **A (recommended):** allow the passphrase too, under the same rules.\n- **B:** I skip the rehearsal.", 2, None),
    ("a question with 'or'", "The fix is on the branch. Should I merge it now, or wait for the nightly run?", 2, ""),
    ("do you want A or B?", "The beat grid snaps now. Do you want the 120 BPM or the 96 BPM version for the ad?", 2, ""),
    ("your call, one sentence", "I haven't restarted the workers. That's your call, since it drops the open jobs.", 0, ""),
    ("needs your decision", "Everything else is merged. #812 still needs your decision on the retry limit.", 0, ""),
    ("decision for you, a heading over the question", "**Decision for you:**\nShould a first bill paid from the balance earn the bonus?", 2, ""),
    ("up to you", "Both versions pass the checks. Which one ships is up to you.", 0, ""),
    ("the options come first", "Three looks are on the review page:\n- **A:** walnut table.\n- **B:** black marble.\n- **C:** light oak.\n\nThe 4K render waits for your pick.", 3, ""),
]
# shaped after real messages of 27 and 28 December 2026 (ledger a1101): (name, text, its question, its options, recommended, plain text)
YN = ["Yes", "No"]
SHAPES = [
    ("the empty card: 'Your call:' in a numbered report, and no options", "1. **PR open:** #12 asks each new signup once, in a banner.\n2. **Tests:** the new tests passed. One unrelated test failed.\n3. **Your call:** nothing is merged or deployed, and the switch (`ASK_ENABLED`) is off; turning it on needs migration 68. While the question shows it hides the offer banner.",
     "Your call: nothing is merged or deployed, and the switch (ASK_ENABLED) is off; turning it on needs migration 68.", [], "", 3),
    ("a yes or no, with its recommendation", "**Your decision: can the page add one manual job to CI?** The page is built and switched off. I recommend yes; it doesn't approve publishing the package.", "Can the page add one manual job to CI?", YN, "Yes", 0),
    ("a yes or no after a condition", "**Your decision:** once the tests pass, may I push the fix to #12, rerun the checks, and merge if it's green? It changes one line.", "Once the tests pass, may I push the fix to #12, rerun the checks, and merge if it's green?", YN, "", 0),
    ("the bullets under a yes or no are no options", "**Your decision:** can I merge #12 into `develop`? Nothing goes live until the next release, and then:\n- **Alerts:** they stay on the old mailer.\n- **Bounces:** the longer block takes effect.\n\nThe full tests haven't run.", "Can I merge #12 into develop?", YN, "", 0),
    ("nor are its numbered steps", "**Your decision: can I do one fix round?** I recommend yes:\n1. Fix #1 and #2 on the branch.\n2. One full CI run.\n3. If it's green, deploy.\n\nReply \"yes, fix round\" to go ahead.", "Can I do one fix round?", YN, "Yes", 0),
    ("…unless one of them is the recommended choice", "**Your decision: do I merge now, without a backup?**\n\n1. **Merge now (my recommendation).** The last one is recent enough.\n2. **Run another backup first.** That takes 80 minutes.", "Do I merge now, without a backup?", ["Merge now. The last", "Run another"], "1", 0),
    ("two questions at once get no Yes button", "**Your decision:** do you approve the cleanup and one more backup? If it commits, may I then start the switch-on?", "Do you approve the cleanup and one more backup?", [], "", 1),
    ("a list of questions is no list of options", "5 of 8 lanes run.\n\n**Two decisions for you:**\n1. **Can #12 add the job?** I recommend yes.\n2. **Can I close #13?** #14 replaces it.\n\nThe next check is at 11:42.", "Two decisions for you:", [], "", 2),
    ("…nor under a list item", "4. **Gap:** the handle is wrong.\n5. **Decisions for you:**\n   - **Merge #12?** I recommend yes.\n   - **Publish the benchmark?** I'd wait.\n   - **Approve the plan?** Posts are yours.", "Decisions for you:", [], "", 3),
    ("things to do together are no options", "**Your decision: how to free disk space.** Before another backup, I recommend both of these:\n1. **Delete the 11:10 copy.** The newer one replaces it.\n2. **Free 1 GB more.** I can send a list.", "Your decision: how to free disk space.", [], "", 3),
    ("an open question keeps its recommendation", "**One question for you:** how should the job send its requests? I recommend sending them directly from our servers.", "How should the job send its requests?", [], "", 0),
    ("the same word starts both options", "**One choice for you, not urgent:** should the package's source live in our existing `sdks` repository, or in its own one? I'd use `sdks`.", "Should the package's source live in our existing sdks repository, or in its own one?", ["In our existing sdks repository", "In its own one"], "", 0),
    ("'Want me to X or Y?'", "The sample is small. Want me to draft that message, or wait a day for bigger samples?", "Want me to draft that message, or wait a day for bigger samples?", ["Draft that message", "Wait a day for bigger samples"], "", 0),
    ("A or B?", "**Your decision: A or B?** If you want A, I'll open the PR.", "Your decision: A or B?", ["A", "B"], "", 0),
    ("options as 'Option 1', asked for below them", "- **Option 1: deploy now.** Live in an hour.\n- **Option 2: fix the check first.** That needs another run.\n\nI still recommend option 1, because it saves minutes.\n\n**Which one do you want, 1 or 2?** I won't rerun anything until you answer.", "Which one do you want, 1 or 2?", ["deploy now.", "fix the check"], "1", 0),
    ("'1 (recommended):'", "**I still need your choice:**\n- **1 (recommended):** deploy now.\n- **2:** fix the check first.", "I still need your choice:", ["deploy now.", "fix the check"], "1", 0),
    ("bullets without letters, one 'my pick'", "**Your decision: how should I free up memory?**\n- **Close the browser (my pick).** It holds 6 GB.\n- **Or lower the limit to 5 GB.** It has 8 GB free.", "How should I free up memory?", ["Close the browser. It", "Or lower"], "Close the browser. It holds 6 GB.", 0),
    ("the question before a remark about a later decision", "**Can I open one lane for #7 now?** I recommend yes. Getting it live sooner would be a separate decision for you.", "Can I open one lane for #7 now?", YN, "Yes", 0),
    ("a question that quotes a text", "**Decision for you:** the customer wouldn't buy. While it's off, should checkout say \"Plans are paid by card. Your balance stays\"? I'd add it, because it answers the question.", "While it's off, should checkout say \"Plans are paid by card. Your balance stays\"?", YN, "", 0),
]
for name, t, q, opts, rec, n in SHAPES:
    c = oc.find(t) or {"q": "", "options": [], "rec": ""}
    o = [x for _, x in c["options"]]
    check("shape: " + name, c["q"].endswith(q) and len(o) == len(opts) and all(a.startswith(b) for a, b in zip(o, opts)) and c["rec"] == rec and len(c.get("text", [])) == n, c)
    check("…its card is never empty", c["options"] or c.get("text") or c.get("say"), c)
# several questions, each with buttons of its own (ledger a1163): (name, text, [(key, question's start, options, recommended, part of what it says)])
MANY = "The sweep is done.\n\nQuestions for you:\n1. Can I close the 6 finished tickets, plus 2 leftovers they cover? The shop can't prove them until they're switched on.\n2. Can I start work on the 4 that don't build? Most are labelled as done. I'd leave out #21, which waits on #22."
QS = [
    ("two yes-or-no questions, no options written out", MANY,
     [("1", "Can I close the 6 finished", YN, "", "The shop can't prove"), ("2", "Can I start work on the 4", YN, "", "I'd leave out #21")]),
    ("each with its recommendation", "**Two decisions for you:**\n1. **Can #12 add the job?** I recommend yes.\n2. **Can I close #13?** I recommend waiting: #14 isn't in yet.\n\nThe next check is at 11:42.",
     [("1", "Can #12 add", YN, "Yes", "I recommend yes"), ("2", "Can I close #13?", YN, "No", "#14 isn't in yet")]),
    ("bullets, and a question that starts with its verb", "Decisions for you:\n- **Merge #12?** I recommend yes.\n- **Publish the benchmark?** I'd wait.",
     [("", "Merge #12?", YN, "Yes", ""), ("", "Publish the benchmark?", YN, "", "I'd wait")]),
    ("one of them names its options", "Two questions for you:\n1. Should I ship it now, or wait for Monday?\n2. Retry limit: 3 or 5?",
     [("1", "Should I ship", ["Ship it now", "Wait for Monday"], "", ""), ("2", "Retry limit", ["3", "5"], "", "")]),
    ("text before the question, and bullets under it", "Questions for you:\n1. The index is stale. Can I rebuild it?\n   - It takes 4 minutes.\n2. Can I drop the old one?",
     [("1", "Can I rebuild it?", YN, "", "The index is stale. It takes 4 minutes."), ("2", "Can I drop", YN, "", "")]),
    ("two in a row, in prose", "**Your decision:** do you approve the cleanup and one more backup? If it commits, may I then start the switch-on?",
     [("", "Do you approve", YN, "", ""), ("", "If it commits, may I", YN, "", "")]),
]
for name, t, want in QS:
    c = oc.find(t) or {}
    q = c.get("qs") or []
    check("questions: " + name, len(q) == len(want) and not c["options"] and c.get("text") and all(
        x["k"] == k and x["q"].startswith(s) and [o[1] for o in x["options"]] == o_ and x["rec"] == r and p in x.get("say", "") for x, (k, s, o_, r, p) in zip(q, want)), c)
for name, t in (("one is open", "Two decisions for you:\n1. Can I close #12?\n2. How should the job run?"),
                ("one asks two things", "Two questions for you:\n1. Can I close #12? And may I drop the branch?\n2. Can I merge #13?"),
                ("one is no question", "Questions for you:\n1. Can I close #12?\n2. Can I merge #13?\n3. The label on #14."),
                ("one has options of its own", "Questions for you:\n1. Can I move the page?\n   a) to the blue shop\n   b) to the green shop\n2. Can I merge #13?"),
                ("'which' inside", "Questions for you:\n1. Can I close #12?\n2. On which day do we ship?")):
    c = oc.find(t)
    check("no buttons that would be wrong: " + name, c and not c.get("qs") and not c["options"] and c.get("text"), c)
for name, t, n, rec in YES:
    c = oc.find(t)
    check("a choice: " + name, c and len(c["options"]) == n and (rec is None or c["rec"] == rec), c)

NO = {
    "a plain summary": "Merged as 9c1f2ab. The strip is collapsed by default and remembers its state per browser. All suites pass.",
    "a numbered report": "Done:\n1. **Release:** v2.4.1 is live.\n2. **Checks:** all green.\n3. **Left:** the docs page.\n\nNothing else is open.",
    "numbered steps with a recommendation about something else": "How it works now:\n1. The hook writes the state.\n2. The board reads it.\n3. The page draws it.\n\nI recommend a restart after the deploy.",
    "a lettered plan": "What I did:\n(a) moved the table, (b) rebuilt the index, (c) dropped the old column. The migration took 40 s.",
    "no decision for the owner": "All five lanes merged. There is no decision for the owner in this batch.",
    "nothing needs your decision": "The queue is empty and nothing needs your decision right now.",
    "doesn't need your call": "The rename doesn't need your call: it follows the rule you set.",
    "the owner's past decision": "Per your decision on the retry limit, I set it to 3 and merged #812.",
    "a decision recorded": "I recorded the owner's decision (option b) in the ledger and closed the ticket.",
    "it was your call": "Dropping the banner was your call last week, so I left it out.",
    "'which would' in a sentence": "The backup drops a 1.7 GB file into the folder, which would eat most of that margin. I moved it.",
    "a question quoted from a tool": "The dialog now reads as it should:\n\n> Which do you want? (a) Keep (b) Drop\n\nBoth buttons work.",
    "options in a code block": "The help text is updated:\n```\nchoose one of these:\n  (a) keep\n  (b) drop\nI recommend (a)\n```\nTests pass.",
    "a choice for later": "Raising it to 100% is your call after 24 h of results. It runs at 25% now.",
    "if you need to choose": "The page has a picker. If you need to choose a region, it remembers the last one.",
    "'or so'": "I have 70 pages left. Should I run the remaining 70 or so?",
    "a choice that was recorded": "Your choice is recorded on both issues. All three are in the queue now.",
    "none right now": "The test is still running.\n\n**Decisions for you:** none right now. The rest waits for tomorrow.",
    "other people's decisions": "Each needs its author or a rebuild. Others are drafts, have failing checks or wait for an owner decision.",
    "another session's decision": "Release 4 isn't live. The release session says the check expects two old phrases. It's waiting for your decision on the next step.",
    "a step for later, nothing to do now": "What's left:\n1. **Fix:** the other session merges it.\n2. **Release:** it ships in the next one, which is your call.\n\nYou don't need to do anything until the release.",
    "a label and nothing else": "The page is up.\n\nYour call:",
    "a status line": "Waiting on you: the label on #12, the merge method and the disk clean-up.",
    "a call letter": "Your call letter is for the April course. Resend it from your phone.",
    "an artifact line": "The report is up.\nBATON: ARTIFACT: /tmp/x/ | Your call: A or B",
    "still waiting on its own job": "Still waiting on the build. I'll report when it finishes.",
    "empty": "",
}
for name, t in NO.items():
    c = oc.find(t)
    check("not a choice: " + name, c is None, c)
t0 = time.time()
oc.find(("- a line of a long report, with (a) and (b) in it, or something: " * 30 + "\n") * 400)
check("a very long message is read in well under a second", time.time() - t0 < 1.0, time.time() - t0)

# ── 2. the real ones ──
REAL = os.environ.get("OWNERCHOICE_REAL") or os.path.expanduser("~/.cache/baton-owner-choice/real*.jsonl")
if glob.glob(REAL):
    rows = [json.loads(l) for f in sorted(glob.glob(REAL)) for l in open(f) if l.strip()]
    bad = []
    for r in rows:
        c = oc.find(r["t"])
        if bool(c) != r["want"] or c and ("options" in r and len(c["options"]) != r["options"] or "rec" in r and c["rec"] != r["rec"]
                                       or r.get("q", "").lower() not in c["q"].lower() or not (c["options"] or c.get("text") or c.get("say"))):
            bad.append((r["want"], c and c["q"][:80], r["t"][-120:]))
    check(f"{len(rows)} real final messages ({sum(r['want'] for r in rows)} choices) read right", not bad, bad)
else:
    print("skip the real messages: no " + REAL)

# ── 3. the server ──
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
NOW = time.time()
iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat().replace("+00:00", "Z")
rec = lambda who, t, text: {"type": who, "timestamp": iso(t), "message": {"role": who, "content": [{"type": "text", "text": text}]}}
PROJ = os.path.join(TMP, "shop")
os.makedirs(PROJ)
SID, PATHS, CWD = {}, {}, {}


def sess(pid, sid, state="idle", cwd=PROJ, label=""):
    SID[pid], CWD[pid] = sid, cwd
    PATHS.setdefault(sid, os.path.join(TMP, sid + ".jsonl"))
    SESS[pid] = types.SimpleNamespace(id=pid, state=state, title=label or sid, label=label or sid, since=datetime.datetime.fromtimestamp(NOW - 60),
                                      body=[], job="", stuck="", draft="", suggest="", loc="", acct="1", ask_from="")


def say(sid, *recs):
    with open(PATHS[sid], "a") as f:
        f.writelines(json.dumps(r) + "\n" for r in recs)


SESS = {}
bw.sessions = lambda fresh=False: list(SESS.values())
bw.sessions_last = lambda: list(SESS.values())
bw.session_id_for = lambda pid: SID.get(pid)
bw.transcript_path = lambda sid: PATHS.get(sid)
bw.panes_info = lambda *a: {p: {"cwd": c, "session": "t"} for p, c in CWD.items()}
bw.dec_panes_gone = lambda pids: {p for p in pids if p not in SESS}
bw._branch = lambda cwd: "main"
COP = {"key": "shop-1", "name": "Shop", "rule": PROJ, "t": NOW}
bw.pcops = lambda *a, **k: [COP]
bw.pcop_get = lambda key: COP if key == "shop-1" else None
turns = []
bw.cop_turn = lambda msg, *a, **k: turns.append((bw.cop_key(), msg))
bw.cop_cost = lambda: 0.0
sess("%1", "aaaaaaaa-1", label="launch plan")
sess("%2", "bbbbbbbb-2", cwd=TMP + "/other", label="elsewhere")
sess("%3", "cccccccc-3", label="summary")
bw._choice_boot[0] = []


def ended(pid, text, t, frm="busy", to="idle"):
    """a turn end as the monitor hands it on: the event first, then the choice"""
    say(SID[pid], rec("user", t - 5, "go on"), rec("assistant", t, text))
    SESS[pid].state = to
    e = {"t": time.time(), "id": pid, "from": frm, "to": to, "label": SESS[pid].label}
    bw.auto_event(e)
    bw.choice_scan(bw.sessions(), [e])


def queue():
    with bw._auto_lock:
        bw.pcop_tag_q()
        return list(bw._auto_q)


def drain():
    with bw._auto_lock:
        bw._auto_q.clear()


def tray():
    bw._dec_cache["key"] = None
    bw._cache = bw.sessions()
    return {x["to"]: x for x in bw.decisions_build()["items"] if x["kind"] == "choice"}


night = {**bw.auto_settings(), "quiet_from": "00:00", "quiet_to": "23:59"}      # quiet hours, now
if time.strftime("%H:%M") >= "23:58":
    night.update(quiet_from="12:00", quiet_to="11:59")

# the missing wake: a plain turn end of a project's session in quiet hours
ended("%3", "Merged as 9c1f2ab. All suites pass.", NOW - 60)
ended("%2", "The docs page is up.", NOW - 60)
q = queue()
mine, main = [e for e in q if e["cop"]], [e for e in q if not e["cop"]]
check("a turn end is routed by its folder", [e["id"] for e in mine] == ["%3"] and [e["id"] for e in main] == ["%2"], q)
due, why = bw.auto_next(mine, night, last=0, runs=[])
check("a project session's turn end isn't held for the quiet hours", due and due - NOW < 60 and why != "quiet hours", (due and due - NOW, why))
check("the main copilot's other updates still wait for the morning", bw.auto_next(main, night, last=0, runs=[])[1] == "quiet hours")
check("a plain summary puts nothing in the tray", not tray(), tray())
e1 = {"t": NOW - 40, "kind": "idle", "id": "%3", "label": "x", "mins": 5, "said": "", "cop": "shop-1"}
check("an idle reminder does wait", bw.auto_next([e1], night, last=0, runs=[])[1] == "quiet hours")
bw.pcop_loop_tick(night, time.time() + 60, mine)
for _ in range(100):
    if turns:
        break
    time.sleep(0.05)
check("the project copilot's wake runs, with the session's words", turns and turns[0][0] == "shop-1" and "Merged as 9c1f2ab" in turns[0][1], turns)
drain()

# two turn ends of one session in one batch: both final messages are told
say("cccccccc-3", rec("user", NOW - 50, "next"), rec("assistant", NOW - 45, "First report: the index is rebuilt."), rec("user", NOW - 30, "next"), rec("assistant", NOW - 20, "Second report: the page is live."))
two = [{"t": NOW - 44, "kind": "move", "id": "%3", "label": "x"}, {"t": NOW - 19, "kind": "move", "id": "%3", "label": "x"}, {"t": NOW - 18, "kind": "move", "id": "%3", "label": "x"}]
_, ls = bw.auto_lines(two, night)
check("two turn ends in one batch keep both reports, a repeat of the last one none", len(ls) == 2 and "First report" in ls[0] and "Second report" in ls[1], ls)

# the choice
T1 = NOW - 40
ended("%1", RELEASE, T1)
it = tray().get("%1")
check("the choice is in the tray, on its session", it and it["src"] == "launch plan" and it["title"] == "The owner can choose one of these:" and it["pcop"] == "shop-1", it)
check("…with its options quoted and the recommended one", it and [o[0] for o in it["options"]] == ["a", "b", "c"] and it["rec"] == "a", it)
check("…and counted", bw.decisions_build()["n"] == 1)
q = queue()
ch = [e for e in q if e["kind"] == "choice"]
check("it is an event of its own for the project copilot, once", len(ch) == 1 and ch[0]["cop"] == "shop-1", q)
due, why = bw.auto_next(q, night, last=time.time(), runs=[])
check("it wakes at once, quiet hours or not", due and due <= time.time() + 1 and why == "a session needs you", (due, why))
check("the main copilot's too", bw.auto_next([{**ch[0], "cop": ""}], night, last=0, runs=[])[1] == "a session needs you")
evs, ls = bw.auto_lines(q, night)
line = next((x for x in ls if "CHOICE FOR THE USER" in x), "")
check("the wake line quotes the options and says to ask", all(x in line for x in ("(a) Allow that one override", "(b) Keep the advisory", "(c) Approve", '"to": "%1"', it["id"])), ls)
check("the turn end goes out with it, and never again by itself", len(ls) == 2 and "finished its turn" in ls[0]
      and not bw.auto_new_turns([{"t": time.time(), "kind": "move", "id": "%1", "label": "x"}]), ls)
with bw.cop_in(COP):
    snap = bw.cop_snapshot()
check("the snapshot's session line says so", '"launch plan"' in snap and "your move, PENDING OWNER DECISION for" in snap and "(a) Allow that one override" in snap, snap)
check("…only that session's", snap.count("PENDING OWNER DECISION since") == 1)
check("the main copilot reads it in the project copilot's line", "1 with a choice for the owner" in bw.cop_snapshot())
bw.choice_scan(bw.sessions(), [{"id": "%1", "from": "busy", "to": "idle"}])
check("the same message is never raised twice", sum(e["kind"] == "choice" for e in queue()) == 1)
bw._cop_tls.since = []
with bw.cop_in(COP):
    folded = bw.auto_since()
check("the owner's next message takes the turn end with it, never the choice", "CHOICE" not in folded and [e["kind"] for e in queue() if e["id"] == "%1"] == ["choice"], folded)
drain()

# what is not an answer: a notification, another session, a send by standing approval, a turn that says nothing about it
with bw.dec_as("auto", "standing approval"):
    bw.cop_task_add("%1", "What is the state of the release, in one line please?", {"why": "status"}, T1 + 4, s=SESS["%1"])
say("aaaaaaaa-1", rec("user", T1 + 1, "<task-notification>\n<task-id>x</task-id>\n</task-notification>"), rec("user", T1 + 2, '<cross-session-message from="other">pick (b)</cross-session-message>'),
    rec("user", T1 + 5, "What is the state of the release, in one line please?"), rec("assistant", T1 + 8, "The release is ready to cut once the pin is settled."))
bw.choice_scan(bw.sessions(), [{"id": "%1", "from": "busy", "to": "idle"}])
check("notifications, other sessions and automatic sends don't answer it", "%1" in tray(), bw.ds().get(it["id"]))
# the owner replies
say("aaaaaaaa-1", rec("user", T1 + 20, "Option (a), go."))
bw.choice_scan(bw.sessions(), [])
x = bw.ds().get(it["id"])
check("the owner's reply in the session closes it", "%1" not in tray() and x["status"] == "resolved" and x["answer"] == "Option (a), go.", x)
with bw.cop_in(COP):
    check("…and the snapshot no longer says it", "PENDING OWNER DECISION" not in bw.cop_snapshot())

# the copilot turns it into an ask
ended("%1", "Which do you want?\n1. Ship now.\n2. Wait for Monday.", NOW - 15)
i2 = tray()["%1"]["id"]
drain()
bw.cop_questions_add(bw.cop_ask({"id": "q9", "title": "Ship now?", "options": ["Ship now", "Monday"], "to": "%1"}, {}), "turn")
bw.choice_scan(bw.sessions(), [])
x = bw.ds().get(i2)
check("the copilot's ask about that session replaces it", x["status"] == "superseded" and "q9" in x["reason"] and "%1" not in tray()
      and any(y["kind"] == "question" for y in bw.decisions_build()["items"]), x)
_, ls = bw.auto_lines([{"t": NOW, "kind": "choice", "id": "%1", "item": i2, "text": "x", "label": ""}], night)
check("a wake still queued for it says nothing", not ls, ls)

# dismissed, retracted, replaced by a newer choice, session moved, session gone
ended("%3", "Should I merge it now, or wait for the nightly run?", NOW - 12)
i3 = tray()["%3"]["id"]
ended("%3", "Which one should we ship, the blue or the green page?", NOW - 9)
i4 = tray()["%3"]["id"]
check("a newer choice of the session replaces the older", i3 != i4 and bw.ds().get(i3)["status"] == "superseded" and len(tray()) == 1)
bw.decisions_act("dismiss", i4)
check("the owner can dismiss it, and it stays gone", not tray() and bw.ds().get(i4)["status"] == "dismissed")
bw.choice_scan(bw.sessions(), [{"id": "%3", "from": "busy", "to": "idle"}])
check("…also when the same turn end is read again", not tray())
ended("%3", "Your call: keep the log for 30 days or 90.", NOW - 6)
i5 = tray()["%3"]["id"]
sess("%8", "cccccccc-3", label="summary")
SESS.pop("%3"); SID.pop("%3")
bw.choice_scan(bw.sessions(), [])
check("it follows its session to a new pane", "%8" in tray(), bw.ds().get(i5))
notes = bw.dec_retire_apply('```baton-action\n{"do": "retract", "item": "%s", "reason": "decided already"}\n```' % i5)
check("the copilot can retract it", notes == [f"retired {i5}: decided already"] and not tray(), notes)
ended("%8", "Shall I drop the old table, or keep it a week?", NOW - 3)
i6 = tray()["%8"]["id"]
SESS.pop("%8"); SID.pop("%8")
bw.choice_scan(bw.sessions(), [])
check("a session that is gone: out of the tray at once, kept for a while in case it is resumed", not tray() and bw.ds().get(i6)["status"] == "pending")
bw.choice_scan(bw.sessions(), [], now=time.time() + bw.CHOICE_GONE_S + 1)
check("…then expired", bw.ds().get(i6)["status"] == "expired")

# baton was down when the turn ended
sess("%5", "dddddddd-5", label="overnight")
say("dddddddd-5", rec("user", NOW - 900, "go"), rec("assistant", NOW - 800, "Your call: ship it tonight, or tomorrow at nine."))
bw._choice_boot[0] = None
bw._choice_due.clear()
for _ in range(4):
    bw.choice_scan(bw.sessions(), [])
check("a choice made while baton was down is found at its start", "%5" in tray(), tray())
SESS["%5"].state = "busy"
check("a session at work keeps its choice until somebody answers it", "%5" in tray())

# ── 4. the owner taps an option in the tray ──
r = oc.reply
check("a numbered option is typed as its number", r(["2", "Wait"]) == "2")
check("…with its text once the session's last message no longer lists it", r(["2", "Wait"], False) == "(2) Wait")
check("a lettered or plain option is typed as its text", r(["b", "Keep it"]) == "(b) Keep it" and r(["", "Blue"]) == "Blue")
check("a yes is typed as Yes, and says to what once the last message is another one", r(["", "Yes"]) == "Yes" and r(["", "Yes"], False, "Can I merge #12?") == 'Yes, about your question "Can I merge #12?"')
check("no option is typed as a command", all(r(["", t]) == "My choice: " + t for t in ("/clear it", "!rm -rf x", "# note", "@file")))
OWNER, PEER = {"owner": True, "why": "test"}, {"owner": False, "pane": "%9", "why": "inside a session"}
typed, fail = [], [None]


def type_wait(pid, text, enter, s=None, hold=False, expect=None):
    assert enter and hold and expect == {"sid": SID[pid]}
    if fail[0]:
        raise fail[0]
    time.sleep(0.15)
    typed.append((pid, text))
    return "sent"


bw.type_wait, bw.find = type_wait, lambda pid: SESS.get(pid)
bw.sendq_of = lambda pid: HELD
HELD = []


def tap(iid, i, o=OWNER):
    bw._origin_tls.h, bw._origin_tls.o = None, o
    try:
        return bw.choice_pick(iid, i)
    except ValueError as ex:
        return str(ex)
    finally:
        bw._origin_tls.o = None


sess("%6", "eeeeeeee-6", label="pricing")
ASKN = "Which do you want?\n1. Ship now.\n2. Wait for Monday.\n\nI recommend 1."
ended("%6", ASKN, NOW - 2)
it = tray()["%6"]
iid = it["id"]
still = lambda: not typed and "%6" in tray() and bw.ds().get(iid)["status"] == "pending"

# owner only: a session's request, and everything baton or a copilot runs by itself, never gets there
x = tap(iid, 0, PEER)
check("a session's request is refused", "only the owner" in x and still(), x)
x = tap(iid, 0, None)
check("without a request (a wake turn, auto mode, a rule) it is refused", "only the owner" in x and still(), x)
for by, how in (("auto", "standing approval"), ("learned:send", "learned"), ("copilot", "card")):
    with bw.dec_as(by, how):
        x = tap(iid, 0, None)
    check(f"…run as {by} too", "only the owner" in x and still(), x)
check("the route is one only the owner's browser may use", "/api/choice" in bw.TYPING and bw.typing_refused(PEER, "/api/choice"))
WORDS = ("choice", "pick", "choose", "option", "choice_pick")
check("it is no card: not one a copilot can write", all(bw.cop_card({"do": d, "to": "%6", "id": iid, "item": iid, "i": 0}, SESS) is None for d in WORDS)
      and not bw.cop_actions("".join('```baton-action\n{"do": "%s", "to": "%%6", "item": "%s", "i": 0}\n```\n' % (d, iid) for d in WORDS)))
check("…nor one a batch, a rule or a learned class can run", not set(WORDS) & (set(bw.COP_ACTIONS) | set(bw.BATCH_DO) | set(bw.LEARN_GROUPED)) and "/api/choice" not in bw.CARD_PATHS)
src = open(os.path.join(HERE, "..", "bin", "tokenbaton-board-web")).read()
check("only that route calls it", src.count("choice_pick(") == 2 and src.count("choice_type(") == 2, (src.count("choice_pick("), src.count("choice_type(")))
for op in ("approve", "answer", "pick"):
    try:
        bw.decisions_act(op, iid)
        x = "ran"
    except ValueError as ex:
        x = str(ex)
    check(f"the tray's own {op} doesn't answer it", x != "ran" and still(), x)

# never into a session that can't take it
for st, w in (("busy", "working now"), ("ask", "showing a prompt"), ("job", "its own job")):
    SESS["%6"].state = st
    x = tap(iid, 0)
    check(f"a session that is {st}: a note, nothing typed", w in x and still(), x)
SESS["%6"].state = "idle"
fail[0] = bw.SendHold("its input box has text")
x = tap(iid, 0)
check("text in its reply box: a note, nothing typed", x == "Nothing was sent: its reply box already has text." and still(), x)
fail[0] = ValueError("unconfirmed: typed and Enter pressed once")
x = tap(iid, 0)
check("typed but not seen to go in: it says so and stays", "didn't see it go in" in x and still(), x)
fail[0] = None
HELD.append({"q": "1"})
check("an earlier reply still held: a note", "earlier reply" in tap(iid, 0) and still())
HELD.clear()
SID["%6"] = "ffffffff-0"
check("another session in that pane: a note", "isn't in that pane" in tap(iid, 0) and not typed)
SID["%6"] = "eeeeeeee-6"
check("no such option", all("no such option" in tap(iid, i) for i in (2, -1, "0", True, None)) and still())

# the tap, four at once and once more
got = []
ths = [threading.Thread(target=lambda: got.append(tap(iid, 1))) for _ in range(4)]
[t.start() for t in ths]
bw.choice_sync(bw.sessions(), time.time())
[t.join() for t in ths]
x = bw.ds().get(iid)
check("four taps at once type it once", typed == [("%6", "2")] and sum(isinstance(g, dict) and not g.get("dup") for g in got) == 1, (typed, got))
check("the item is closed as answered with that option", x["status"] == "resolved" and x["decided_by"] == "owner" and x["how"] == "in the tray" and x["answer"] == "(2) Wait for Monday." and "%6" not in tray(), x)
check("the same tap again (its answer was lost) says sent and types nothing", (tap(iid, 1) or {}).get("dup") and len(typed) == 1)
x = tap(iid, 0)
check("another option after that is refused", "already answered" in x and len(typed) == 1, x)

# its last message no longer lists the options: the number alone would say nothing
typed.clear()
ended("%6", ASKN, time.time() + 1)
iid = tray()["%6"]["id"]
say("eeeeeeee-6", rec("user", time.time() + 20, "<task-notification>x</task-notification>"), rec("assistant", time.time() + 30, "The job reported: all green."))
tap(iid, 0)
check("a number the last message doesn't list goes with its text", typed == [("%6", "(1) Ship now.")], typed)


# no options in it: the tray gets its words, the copilot's line too, and another list under the same heading is another decision
typed.clear()
sess("%7", "abababab-7", label="signup question")
TWO = "Two decisions for you:\n1. Can I close #12?\n2. How should the job run?"
ended("%7", "1. Built.\n2. Tested.\n3. **Your call:** nothing is merged, and the switch is off.", time.time() - 4)
x = tray()["%7"]
check("no options were found: it says that choices are being prepared, and nothing of the raw message", x.get("prep") and x["title"] == "Preparing choices…" and "text" not in x and "merged" not in json.dumps(x), x)
drain()
tray_at = lambda t: (bw._dec_cache.update(key=None), {x["to"]: x for x in bw.decisions_build(bw.sessions(), t)["items"] if x["kind"] == "choice"})[1]
check("…still so after 50 s", tray_at(time.time() + 50)["%7"].get("prep"))
n0 = bw.decisions_build(bw.sessions(), time.time())
x = {y["to"]: y for y in bw.decisions_build(bw.sessions(), time.time() + bw.CHOICE_PREP_S + 1)["items"]}["%7"]      # the tray's cache must not hold it back
check("no ask within a minute: the item carries the message's last lines", not x.get("prep") and not x["options"] and x["text"] == ["1. Built.", "2. Tested.", "3. Your call: nothing is merged, and the switch is off."], x)
check("…and so does the copilot's line", "2. Tested. / 3. Your call: nothing is merged" in bw.choice_text(bw.ds().get(x["id"])["body"]), bw.choice_text(bw.ds().get(x["id"])["body"]))
check("two lists of questions under one heading are two decisions", bw.choice_words(oc.find(TWO)) != bw.choice_words(oc.find(TWO.replace("#12", "#13"))) and bw.choice_words(oc.find(TWO)) == bw.choice_words(oc.find("Hello.\n\n" + TWO)))
ended("%7", "**Your decision:** can I merge #12? I recommend yes, because the checks are green.", time.time() + 2)
x = tray()["%7"]
check("a yes or no: two options, the recommended one and why", [o[1] for o in x["options"]] == ["Yes", "No"] and x["rec"] == "Yes" and x["say"].startswith("I recommend yes, because"), x)
tap(x["id"], 0)
check("…a tap types Yes", typed == [("%7", "Yes")], typed)

# with nobody to write the ask there is nothing to wait for
bw.auto_settings({"paused": True})
ended("%7", "Your call: keep the log for a month, as the plan says.", time.time() + 4)
x = tray()["%7"]
check("automatic updates are paused: its words at once", not x.get("prep") and x["text"], x)
bw.auto_settings({"paused": False})
# the copilot's ask comes while it is being prepared: the raw words were never shown
sess("%11", "cdcdcdcd-1", label="log question")
ended("%11", "Your call: keep the log for a year, as the plan says.", time.time() - 1)
i8 = tray()["%11"]["id"]
check("preparing again", tray()["%11"].get("prep"))
bw.cop_questions_add(bw.cop_ask({"id": "q10", "title": "Keep the log for a year?", "options": ["A year", "A month"], "to": "%11"}, {}), "turn")
bw.choice_scan(bw.sessions(), [])
check("…the ask takes its place", bw.ds().get(i8)["status"] == "superseded" and "%11" not in tray(), bw.ds().get(i8))

# several questions: a block each at once, answered in one reply
typed.clear()
drain()
sess("%10", "bcbcbcbc-1", label="ticket sweep")
ended("%10", MANY, time.time() - 3)
x = tray()["%10"]
check("two questions: their buttons are there at once, not the raw text", [q["k"] for q in x["qs"]] == ["1", "2"] and not x.get("prep") and "text" not in x and x["title"] == "Questions for you:", x)
_, ls = bw.auto_lines([e for e in queue() if e["kind"] == "choice" and e["id"] == "%10"], night)
check("the copilot is told, and told not to ask them again", len(ls) == 1 and "don't ask them again" in ls[0] and "Ask the user now" not in ls[0] and "retract the item" in ls[0], ls)
bad = [tap(x["id"], i) for i in (0, [0], [0, 2], [0, 1, 0], [0, True], [0, None], [-1, 0])]
check("an answer is missing or no such option: refused", all("no such option" in b for b in bad) and not typed, bad)
check("a session's request is refused here too", "only the owner" in tap(x["id"], [0, 1], PEER) and not typed)
tap(x["id"], [0, 1])
y = bw.ds().get(x["id"])
check("both answers go as one reply, and the item is closed with them", typed == [("%10", "1. Yes; 2. No")] and y["status"] == "resolved" and y["answer"] == "1. Yes; 2. No" and "%10" not in tray(), (typed, y))
check("the same answers again: sent once", (tap(x["id"], [0, 1]) or {}).get("dup") and len(typed) == 1)
qs = oc.find(MANY)["qs"]
check("once its last message is another one, each answer names its question", oc.reply_all(qs, [0, 1], False).startswith('About "Can I close the 6 finished tickets') and oc.reply_all(qs, [0, 1], False).endswith('": No'), oc.reply_all(qs, [0, 1], False))

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
