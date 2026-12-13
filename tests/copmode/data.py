#!/usr/bin/env python3
"""Seeded fake data for the copilot-mode mock (tests/copmode/mock.py): every item the copilot panel can show.
Nothing here is live: sessions, cards, trackers, watches, goals, tasks, memory, sketches and artifacts are made up, with
times relative to `now` so ages read the same on every run. The shapes match what a test instance's /api/* returns
(captured 2026-12-13 from tokenbaton-board-test seeded by tests/tray/seed.py, tests/trackers-seed, tests/phonecop/seed-extra.py).

  data.py              print the whole fixture as JSON (sessions payload, conversation, questions, memory, ...)
  import data; data.build(now)"""
import json, sys, time

ACCT = "account 2"


def _sess(pid, n, label, group, state, ago, cwd, branch="", said="", options=None, draft="", job=""):
    paras = [["text", "● " + (said or "Ready for the next step.")]]
    return {"id": pid, "loc": f"{n}.0", "title": label, "acct": ACCT, "state": state, "since": ago, "draft": draft, "suggest": "",
            "options": options or [], "ask_from": "", "paras": paras, "cwd": cwd, "dir": cwd.rsplit("/", 1)[-1], "branch": branch,
            "tmux": "main", "label": label, "group": group, "tags": [], "auto": False, "labeling": False, "fullscreen": False,
            "restart": "", "archived": False, "queue": 1, "hung": None, "job": job, "stuck": "", "unarchive_req": None}


def build(now=None):
    now = now or time.time()
    T = lambda s: now - s                     # s seconds ago
    S = [
        _sess("%11", 1, "auth-redirect", "web", "idle", T(240), "~/work/shopfront-wt/auth-redirect", "fix/login-redirect",
              "Tests pass. The redirect now keeps the ?next= path. Ready to open the PR."),
        _sess("%12", 2, "billing-webhooks", "api", "busy", T(60), "~/work/ledger-wt/webhooks", "feat/stripe-retry",
              "Running the webhook replay suite (412 of 1,180)."),
        _sess("%13", 3, "invoice-export", "api", "idle", T(900), "~/work/ledger-wt/invoice-csv", "feat/invoice-csv",
              "CSV export is done; the PDF path is still stubbed.", draft="also add the VAT column"),
        _sess("%14", 4, "deploy-check", "ops", "ask", T(300), "~/work/shopfront", "main", "CI is green. Merging now.",
              options=[["1", "Yes"], ["2", "Yes, and don't ask again for gh pr merge"], ["3", "No"]]),
        _sess("%15", 5, "docs-site", "web", "busy", T(30), "~/work/docs", "chore/search-index", "Rebuilding the search index."),
        _sess("%16", 6, "flaky-tests", "ci", "idle", T(1800), "~/work/shopfront-wt/flaky", "fix/flaky-cart",
              "Found it: the cart test races the price cache. Fix is in, 50/50 green runs."),
        _sess("%17", 7, "mobile-nav", "web", "busy", T(120), "~/work/shopfront-wt/mobile-nav", "feat/bottom-nav",
              "Screenshotting the nav at 390 and 360 px."),
        _sess("%18", 8, "release-notes", "ops", "idle", T(3600), "~/work/shopfront-wt/release", "release/2.8",
              "Draft notes for 2.8 are in RELEASE.md."),
    ]
    ids = {s["label"]: s["id"] for s in S}
    AR, BW, IE, DC, DS, FT, MN, RN = (ids[k] for k in ("auth-redirect", "billing-webhooks", "invoice-export", "deploy-check",
                                                         "docs-site", "flaky-tests", "mobile-nav", "release-notes"))

    # ── the Decisions tray: a session asking, questions, approvals (one updated, one edited), a retired one, a snoozed one ──
    dec_items = [
        {"id": f"s:{DC}:{int(T(300))}", "kind": "session", "t": T(300), "to": DC, "options": S[3]["options"], "src": "deploy-check",
         "question": "Bash command: gh pr merge 2291 --squash. Do you want to proceed?", "title": "Do you want to proceed?", "rec": "1"},
        {"id": "q:q7", "kind": "question", "t": T(420), "q": "q7", "title": "Ship 2.8 tonight or hold for the cart fix?",
         "context": "flaky-tests has a fix with 50/50 green runs; release-notes is ready. The cart fix is not reviewed yet.",
         "options": ["Ship tonight without it", "Hold 2.8 for the cart fix", "Ship tonight, hotfix tomorrow"],
         "descs": ["2.8 as it is", "review + merge first, ship tomorrow", "2.8.0 now, 2.8.1 with the fix"], "rec": 2,
         "recommend": "Ship tonight, hotfix tomorrow", "sketch": "", "src": "copilot", "to": ""},
        {"id": "q:q8", "kind": "question", "t": T(1500), "q": "q8", "title": "Which account runs the nightly import?",
         "context": "", "options": ["Account 2", "Account 4"], "descs": ["", ""], "rec": -1, "recommend": "",
         "sketch": "", "src": "copilot", "to": ""},
        {"id": "c:a1", "kind": "approval", "t": T(200), "turn": T(200),
         "card": {"do": "send", "to": AR, "text": "Open the PR against main, title 'Keep ?next= through the login redirect', and request review from the web team.", "why": "tests pass and it is waiting on you", "state": "idle"},
         "batch": True, "title": "tests pass and it is waiting on you", "what": "Open the PR against main, title 'Keep ?next= through the login redirect', and request review from the web team.", "src": "copilot", "to": AR, "target": "auth-redirect"},
        {"id": "c:a2", "kind": "approval", "t": T(700), "turn": T(200),
         "card": {"do": "send", "to": IE, "text": "Add the VAT column to the CSV export, then stub the PDF path behind a flag.", "why": "the CSV ships with 2.8", "state": "idle"},
         "batch": True, "title": "the CSV ships with 2.8", "what": "Add the VAT column to the CSV export, then stub the PDF path behind a flag.", "src": "copilot", "to": IE, "target": "invoice-export",
         "upd": T(200), "diff": "text: 'Stub the PDF path behind a flag.' → 'Add the VAT column to the CSV export, then stub the PDF path behind a flag.'"},
        {"id": "c:a3", "kind": "approval", "t": T(650), "turn": T(650),
         "card": {"do": "label", "to": FT, "label": "cart-race-fix", "group": "ci", "why": "the name says what it fixed", "state": "idle"},
         "batch": True, "title": "the name says what it fixed", "what": "cart-race-fix ci", "src": "copilot", "to": FT, "target": "flaky-tests",
         "edited": {"diff": "label: 'flaky-cart' → 'cart-race-fix'"}},
        {"id": "c:a4", "kind": "approval", "t": T(640), "turn": T(650),
         "card": {"do": "new", "dir": "~/work/shopfront", "prompt": "Write the 2.8.1 hotfix plan for the cart race: branch off release/2.8, cherry-pick the fix, run the cart suite 20 times.", "name": "hotfix-2.8.1", "group": "ops", "worktree": True, "why": "ready if you pick the hotfix route"},
         "batch": False, "title": "ready if you pick the hotfix route", "what": "start hotfix-2.8.1 in ~/work/shopfront", "src": "copilot", "to": ""},
        {"id": "c:a5", "kind": "approval", "t": T(2400), "turn": T(2400), "retired": {"reason": "superseded: the copilot re-proposed it with the VAT column"},
         "card": {"do": "send", "to": IE, "text": "Stub the PDF path behind a flag."}, "title": "PDF stub first", "what": "Stub the PDF path behind a flag.", "src": "copilot", "to": IE, "target": "invoice-export"},
    ]
    dec_later = [{"id": "c:z1", "kind": "approval", "t": T(5400), "turn": T(5400), "until": now + 5400,
                  "card": {"do": "archive", "to": RN, "why": "notes are drafted"}, "title": "notes are drafted", "what": "archive release-notes", "src": "copilot", "to": RN}]

    trackers = [
        {"id": "k1", "title": "shopfront 2.8 release", "stages": ["freeze", "notes", "CI", "tag", "deploy"], "stage": "CI", "status": "on track",
         "eta": "21:30", "eta_t": now + 4200, "note": "CI 6/9 jobs green, e2e running", "upd": T(180), "upd_by": "copilot", "since": T(7200), "ended": None,
         "links": {"sessions": [RN, DC], "tasks": ["t3"], "watches": ["w1"], "prs": ["https://github.com/example/shopfront/pull/2291"], "runs": [], "urls": []}, "blocked_by": "",
         "hist": [{"t": T(7200), "text": "Release branch cut", "by": "copilot"}, {"t": T(180), "text": "CI 6/9 jobs green, e2e running", "by": "baton"}]},
        {"id": "k2", "title": "Stripe webhook retries", "stages": ["fix", "replay", "review", "merge"], "stage": "replay", "status": "waiting",
         "eta": "", "note": "Replay suite 412/1,180", "upd": T(60), "upd_by": "baton", "since": T(5400), "ended": None, "links": {"sessions": [BW]}, "blocked_by": "", "hist": []},
        {"id": "k3", "title": "Cart race fix", "stages": ["repro", "fix", "review", "merge"], "stage": "review", "status": "blocked",
         "eta": "", "note": "Needs a reviewer from the cart team", "upd": T(1200), "upd_by": "copilot", "since": T(9000), "ended": None, "links": {"sessions": [FT]},
         "blocked_by": "session flaky-tests", "hist": []},
        {"id": "k4", "title": "Docs search index", "stages": ["crawl", "index", "deploy"], "stage": "deploy", "status": "done", "eta": "",
         "note": "Live, 2,340 pages", "upd": T(900), "upd_by": "baton", "since": T(4000), "ended": T(900), "links": {}, "blocked_by": "", "hist": []},
        {"id": "k5", "title": "Nightly import on account 4", "stages": ["dry run", "run"], "stage": "dry run", "status": "failed", "eta": "",
         "note": "Dry run hit the 2 GB memory cap", "upd": T(1500), "upd_by": "baton", "since": T(3000), "ended": T(1500), "links": {}, "blocked_by": "", "hist": []},
    ]
    watches = [
        {"id": "w1", "kind": "session", "target": RN, "until": "idle", "why": "tell me when the notes are final", "source": "copilot", "since": T(1200),
         "expires": now + 6000, "state": "active", "status": "busy 2 min", "outcome": None, "text": None, "ended": None, "script": None, "every": None, "turn": None},
        {"id": "w2", "kind": "script", "target": "ci-status.sh shopfront#2291", "until": "green or red", "why": "CI on the release PR", "source": "copilot", "since": T(900),
         "expires": now + 3000, "state": "active", "status": "6/9 green", "outcome": None, "text": None, "ended": None, "script": "~/bin/ci-status.sh", "every": 60, "turn": None},
        {"id": "w3", "kind": "timer", "target": "docs deploy check", "until": "20:10", "why": "", "source": "copilot", "since": T(3600),
         "expires": T(900), "state": "done", "status": "", "outcome": "fired", "text": None, "ended": T(900), "script": None, "every": None, "turn": None},
    ]
    lim = {"max_live": 3, "max_total": 8, "budget": 15.0, "hours": 8, "overnight": False}
    goals = [
        {"id": "g1", "title": "Ship invoice export in 2.8", "text": "", "status": "active", "paused_why": "", "limits": lim, "started": T(10800), "ended": None, "report": "",
         "usage": {"live": 2, "total": 3, "spent": 9.40, "hours": 3.0},
         "log": [{"t": T(3000), "text": "CSV path merged"}, {"t": T(700), "text": "VAT column requested"}],
         "tasks": [{"id": "g1t1", "text": "CSV export", "status": "done", "attempts": 1, "owner_name": "invoice-export"},
                   {"id": "g1t2", "text": "VAT column", "status": "running", "attempts": 1, "owner_name": "invoice-export"},
                   {"id": "g1t3", "text": "PDF behind a flag", "status": "todo", "attempts": 1, "owner_name": ""}],
         "sessions": [{"pid": IE, "name": "invoice-export", "state": "idle", "task": "g1t2", "cost": 6.1}, {"pid": BW, "name": "billing-webhooks", "state": "busy", "task": "", "cost": 3.3}]},
        {"id": "g2", "title": "Bottom nav on phones", "text": "", "status": "paused", "paused_why": "budget 80% used", "limits": lim, "started": T(20000), "ended": None, "report": "",
         "usage": {"live": 1, "total": 1, "spent": 12.2, "hours": 5.5}, "log": [], "tasks": [{"id": "g2t1", "text": "nav component", "status": "done", "attempts": 1},
                                                                                       {"id": "g2t2", "text": "screenshots 390/360", "status": "running", "attempts": 2}],
         "sessions": [{"pid": MN, "name": "mobile-nav", "state": "busy", "task": "g2t2", "cost": 12.2}]},
    ]
    coptasks = [
        {"id": "t1", "to": FT, "label": "flaky-tests", "q": "what caused the cart flake?", "why": "find the root cause", "user": "", "t": T(2400), "state": "answered",
         "answer": "The cart test races the **price cache** warm-up. Fixed by awaiting `priceCache.ready()`; 50/50 green runs.", "ta": T(400), "tc": 0, "waiting": ""},
        {"id": "t2", "to": DS, "label": "docs-site", "q": "is the search index live?", "why": "release checklist", "user": "", "t": T(1800), "state": "answered",
         "answer": "Yes: 2,340 pages indexed, deployed at 19:58.", "ta": T(900), "tc": 0, "waiting": ""},
        {"id": "t3", "to": RN, "label": "release-notes", "q": "finalise the 2.8 notes", "why": "for the release tracker", "user": "", "t": T(600), "state": "asked",
         "answer": "", "ta": 0, "tc": 0, "waiting": "busy"},
        {"id": "t4", "to": BW, "label": "billing-webhooks", "q": "how far is the replay?", "why": "status", "user": "", "t": T(1500), "state": "reported",
         "answer": "About a third through; no failures so far.", "ta": T(1300), "tc": T(1200), "waiting": ""},
    ]
    sessions_payload = {
        "now": now, "ver": "copmode-mock", "https": "", "events": [], "coptasks": coptasks, "ws": None,
        "copauto": {"seq": 4, "v": 4, "queued": 1, "waiting": 2, "stale": 1, "stale_t": T(840), "on": True, "quiet": False, "due": now + 420, "why": "spacing between updates",
                    "learn": {"v": 1, "note": "", "kind": "backfill"}},
        "goals": goals, "sketch": {"t": T(500), "id": "release-flow", "v": 2}, "arts": 0, "watches": watches, "trackers": trackers,
        "decisions": {"items": dec_items, "later": dec_later, "n": len(dec_items)},
        "sessions": S, "clients": [], "groups": ["web", "api", "ops", "ci"], "tags": [], "dirs": ["~/work/shopfront", "~/work/ledger", "~/work/docs"], "tmux": ["main"],
    }

    # ── the conversation: what /api/copilot/history can't carry (cards live on the page), so the mock's page script builds it ──
    reply1 = """**Three things need you, in this order:**

1. **deploy-check** is asking to merge PR #2291 (`gh pr merge 2291 --squash`). CI is green; it's the release PR, so it waits for you.
2. **auth-redirect** finished: the redirect keeps `?next=`. I drafted the PR message below.
3. **invoice-export** has your unsent draft *"also add the VAT column"*: my card folds it in.

Everything else is moving: billing-webhooks is replaying (412/1,180), docs-site is rebuilding its index, mobile-nav is taking screenshots.

The release page is up: [shopfront 2.8 release checklist](http://100.105.62.23:7460/release-2.8-2026-12-13/)

```baton-sketch
{"id": "release-flow", "title": "2.8 release flow"}
```"""
    reply2 = """Done: tabs per project and the panes evened out. Two cards are for you; the rest ran or were auto-approved.

| tab | sessions |
|---|---|
| web | auth-redirect, docs-site, mobile-nav |
| api | billing-webhooks, invoice-export |
| ops | deploy-check, release-notes |"""
    reply3 = """**One call to make before tonight:** ship 2.8 with or without the cart fix.

The cart fix (flaky-tests) is green 50/50 but unreviewed. Shipping tonight and following with 2.8.1 keeps the date and the fix.

Background: the cart team's reviewer is out until tomorrow; release-notes already lists the fix as "known issue"."""
    conv = [
        {"k": "you", "t": "What needs me right now, in order?", "at": T(1260)},
        {"k": "ai", "t": reply1, "at": T(1250), "doneAt": 1,
         "mem": [{"op": "remembered", "name": "owner-prefers-squash-merges"}],
         "trk": [{"op": "updated", "title": "shopfront 2.8 release"}],
         "activity": {"id": "a1", "snap_tok": 18400, "sections": [["sessions", 9100], ["decisions", 2100], ["trackers", 1400], ["memory", 900]],
                      "reads": [{"kind": "screen", "target": AR}, {"kind": "screen", "target": DC}], "tools": [{"name": "Bash", "what": "gh pr checks 2291", "ok": True}],
                      "cards": [{"do": "send", "to": AR, "what": "open the PR"}, {"do": "draft", "to": IE, "what": "VAT column"}, {"do": "new", "to": "", "what": "hotfix"}, {"do": "exit", "to": DS, "what": "end"}],
                      "outcomes": ["open", "open", "open", "open"], "watches": []},
         "acts": [
             {"do": "send", "to": AR, "text": "Open the PR against main, title 'Keep ?next= through the login redirect', and request review from the web team.", "why": "tests pass and it is waiting on you", "state": "idle"},
             {"do": "draft", "to": IE, "text": "Add the VAT column to the CSV export, then stub the PDF path behind a flag.", "why": "folds in your unsent draft", "state": "idle"},
             {"do": "new", "dir": "~/work/shopfront", "prompt": "Write the 2.8.1 hotfix plan for the cart race: branch off release/2.8, cherry-pick the fix, run the cart suite 20 times.", "name": "hotfix-2.8.1", "group": "ops", "worktree": True, "why": "ready if you pick the hotfix route"},
             {"do": "exit", "to": DS, "why": "its index is live and its work is pushed", "state": "busy"},
         ]},
        {"k": "you", "t": "Tidy up: a tab per project, even the panes, and open the release sketch.", "at": T(1000)},
        {"k": "ai", "t": reply2, "at": T(990), "doneAt": 1,
         "acts": [
             {"do": "tab", "op": "create", "name": "web", "kind": "group", "rule": "web", "why": "one tab per project", "done": "tab web made"},
             {"do": "tab", "op": "create", "name": "api", "kind": "group", "rule": "api", "why": "one tab per project", "aauto": "ran", "done": "tab api made",
              "aa": {"decision": "approve", "reason": "a tab change only", "model": "haiku", "conf": 0.97}},
             {"do": "layout", "op": "equalize", "why": "panes evened out", "dismissed": True},
             {"do": "open", "kind": "sketch", "target": "release-flow", "title": "2.8 release flow", "tab": "ops", "why": "you asked for it", "aauto": "queued", "adue": 0,
              "aa": {"decision": "approve", "reason": "opens a tile", "model": "haiku", "conf": 0.93}},
             {"do": "label", "to": FT, "label": "cart-race-fix", "group": "ci", "why": "the name says what it fixed", "state": "idle"},
             {"do": "archive", "to": RN, "why": "notes are drafted", "invalid": "release-notes is busy: it would lose its turn"},
             {"do": "key", "to": DC, "key": "1", "why": "the merge is the release you approved", "state": "ask", "aa": {"decision": "ask", "reason": "merge to main always asks"}},
             {"do": "watch", "kind": "session", "target": RN, "until": "idle", "shown": "release-notes until it is idle", "why": "tell you when the notes are final"},
         ]},
        {"k": "wake", "kind": "", "at": T(840), "id": 31, "t": "",
         "lines": ["- 20:02 task t1 to flaky-tests answered", "- 20:03 deploy-check needs you (permission prompt)", "- 20:04 billing-webhooks: no progress for 20 min"]},
        {"k": "ai", "t": "flaky-tests found the cart race and fixed it (50/50 green). deploy-check is still waiting on the merge prompt. billing-webhooks is slow, not stuck: the replay is CPU-bound.",
         "at": T(830), "doneAt": 1,
         "acts": [
             {"do": "send", "to": BW, "text": "Post a one-line progress note every 100 events so I can tell slow from stuck.", "why": "no progress for 20 min", "state": "busy", "wake": 31, "wi": 0, "auto": "done", "done": "sent"},
             {"do": "send", "to": FT, "text": "Push the fix and open a PR; ask the cart team for review.", "why": "the fix is green", "state": "idle", "wake": 31, "wi": 1, "why_not": "a PR to main is never automatic"},
         ]},
        {"k": "wake", "kind": "tempclean", "at": T(700), "id": 32, "t": "", "lines": ["- 20:05 mobile-nav: pressed 1 on 'rm -rf /tmp/claude-1000/shots-*' (safe temp cleanup)"]},
        {"k": "ai", "t": "Cleared 38 MB of old screenshots in mobile-nav's temp folder.", "at": T(700), "doneAt": 1, "acts": []},
        {"k": "you", "t": "Should we ship tonight?", "at": T(430)},
        {"k": "ai", "t": reply3, "at": T(420), "doneAt": 0,
         "acts": [
             {"do": "ask", "q": "q7", "t": T(420), "title": "Ship 2.8 tonight or hold for the cart fix?",
              "context": "flaky-tests has a fix with 50/50 green runs; release-notes is ready. The cart fix is not reviewed yet.",
              "options": ["Ship tonight without it", "Hold 2.8 for the cart fix", "Ship tonight, hotfix tomorrow"],
              "descs": ["2.8 as it is", "review + merge first, ship tomorrow", "2.8.0 now, 2.8.1 with the fix"], "recommend": "Ship tonight, hotfix tomorrow", "rec": 2},
             {"do": "key", "to": DC, "key": "1", "q": "q7", "for": "Ship tonight without it", "why": "merge the release PR"},
             {"do": "key", "to": DC, "key": "1", "q": "q7", "for": "Ship tonight, hotfix tomorrow", "why": "merge the release PR"},
             {"do": "send", "to": FT, "q": "q7", "for": "Ship tonight, hotfix tomorrow", "text": "Open the fix as 2.8.1 against release/2.8.", "why": "the hotfix route"},
             {"do": "ask", "q": "q6", "t": T(3000), "title": "Squash or merge-commit for the webhooks PR?", "options": ["Squash", "Merge commit"], "descs": ["", ""], "rec": 0, "answered": "Squash"},
         ]},
        {"k": "you", "t": "and check the docs deploy", "at": T(60), "corr": True},
        {"k": "ai", "t": "", "at": T(50), "status": "reading docs-site…", "live": True, "tl": [], "acts": []},
    ]
    questions = {"questions": [
        {"id": "q8", "t": T(1500), "state": "open", "turn": "aq8", "title": "Which account runs the nightly import?", "context": "Account 4's dry run hit the 2 GB cap.",
         "recommend": "", "rec": -1, "options": ["Account 2", "Account 4"], "descs": ["more memory, shared with billing", "as before, raise the cap"], "to": "", "sketch": "", "cards": []},
        {"id": "q7", "t": T(420), "state": "open", "turn": "a7", "title": "Ship 2.8 tonight or hold for the cart fix?", "context": "", "recommend": "Ship tonight, hotfix tomorrow", "rec": 2,
         "options": ["Ship tonight without it", "Hold 2.8 for the cart fix", "Ship tonight, hotfix tomorrow"], "descs": ["", "", ""], "to": "", "sketch": "", "cards": []}],
        "closed": [{"id": "q6", "state": "answered", "answer": "Squash"}]}
    memory = {"memories": [
        {"name": "owner-prefers-squash-merges", "type": "feedback", "description": "squash-merge PRs unless told otherwise", "text": "Squash.\n**Why:** linear history.\n**How to apply:** merge cards use --squash."},
        {"name": "release-night-rules", "type": "project", "description": "no deploys after 23:00 IST", "text": ""},
        {"name": "owner-on-phone-evenings", "type": "user", "description": "short answers after 19:00, phone first", "text": ""}], "dir": "/mock/memory"}
    artifacts = {"artifacts": [{"id": "a-rel", "url": "http://100.105.62.23:7460/release-2.8-2026-12-13/", "title": "shopfront 2.8 release checklist", "tab": "ops", "dir": "~/work/shopfront",
                                "src": RN, "v": 1, "p": T(1250), "pt": T(1250)}], "stamp": 1, "now": now, "reports": "http://100.105.62.23:7460/"}
    sketches = {"sketches": [{"id": "release-flow", "title": "2.8 release flow", "v": 2, "t": T(500)}], "stamp": {"t": T(500), "id": "release-flow", "v": 2}}
    return {"sessions": sessions_payload, "conv": conv, "questions": questions, "memory": memory, "artifacts": artifacts, "sketches": sketches, "now": now}


if __name__ == "__main__":
    json.dump(build(), sys.stdout, indent=1)
