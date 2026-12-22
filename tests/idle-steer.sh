#!/usr/bin/env bash
# idle steering: a session left in 'your move' 3+ min with no open copilot task, or 'waiting on its own job' 30+ min
# with no screen change, becomes an IDLE event for the copilot (one per session per 10 min, from the scan the monitor
# already did); the 'steer' standing approval (off by default) lets send cards to an idle session run after the undo
# window unless they touch merges, deploys, production, deletion or secrets; automatic-update cards nobody clicked
# for 5+ min are counted for the panel's badge. No server, no real tmux (stubbed), no model calls.
set -euo pipefail
cd "$(dirname "$0")/.."
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/home/copilot"
TOKENBATON_HOME="$T/home" TOKENBATON_BOARD_TEST=1 TOKENBATON_TMUX_SOCKET=idle-unit-none python3 - <<'PY'
import datetime, importlib.machinery, importlib.util, time, types
L = importlib.machinery.SourceFileLoader("bw", "bin/tokenbaton-board-web")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
fails = []
ok = lambda c, msg: (print(("PASS " if c else "FAIL ") + msg), c or fails.append(msg))
calls = []
m.board.tmux = lambda *a: calls.append(a) or ""
m.kick = lambda pid: None
m.type_text = lambda s, text, enter, **k: calls.append(("type", s.id, text))
ago = lambda sec: datetime.datetime.now() - datetime.timedelta(seconds=sec)
A = types.SimpleNamespace(id="%1", state="idle", since=ago(200), body=["● Done. Want me to open the PR?"], title="Auth refactor", job="")
B = types.SimpleNamespace(id="%2", state="job", since=ago(10), body=["● Waiting on the CI run"], title="CI drain", job="the CI run")
C = types.SimpleNamespace(id="%3", state="idle", since=ago(60), body=[], title="Fresh", job="")
D = types.SimpleNamespace(id="%4", state="idle", since=ago(900), body=[], title="Tasked", job="")
SS = [A, B, C, D]
ORIG = (m.sessions, m.sessions_last)
m.sessions = lambda fresh=False: SS
m.sessions_last = lambda: SS
m.find = lambda pid: next((s for s in SS if s.id == pid), None)
m.test_own = lambda add=None: {"%1", "%2", "%3", "%4"}
m.meta_load = lambda: {"panes": {"%1": {"label": "Auth refactor"}}}
m.last_said = lambda pid, before=None: {"%1": "Done. Want me to open the PR?", "%2": "Waiting on the CI run."}.get(pid, "")
m.goal_of = lambda pid: None
m.cop_tasks(lambda t: t.append({"id": "t1", "to": "%4", "q": "x", "t": time.time(), "state": "asked"}))
st = m.auto_settings({"quiet_from": "", "quiet_to": ""})
ok(st["classes"]["steer"] is False and "steer" in m.AUTO_CLASSES, "'steer' is a standing-approval type, off by default")

# 1) the idle scan
m._auto_q.clear()
now = time.time()
h = m.auto_idle(st, SS, now)
ok([e["id"] for e in h] == ["%1"], f"your move 3+ min, no open task: only %1 wakes ({[e['id'] for e in h]})")
ok(h and h[0]["kind"] == "idle" and h[0]["mins"] == 3 and "open the PR" in h[0]["said"], "the event carries minutes and what it last said")
_, lines = m.auto_lines(list(m._auto_q), st)
ok(lines and "IDLE 3m: %1 \"Auth refactor\", your move" in lines[0] and "last said: \"Done. Want me to open the PR?\"" in lines[0],
   f"wake line reads 'IDLE 3m: <name>, … last said: …' ({lines[:1]})")
m._auto_q.clear()
ok(not any(e["id"] == "%1" for e in m.auto_idle(st, SS, now + 300)), "no second wake for the same session within 10 min")
ok([e["id"] for e in m.auto_idle(st, SS, now + 601)] == ["%1"], "…and again after 10 min if still idle")
m._auto_q.clear(); m.auto_idle(st, SS, now + 1202); m._auto_q.clear()
ok(not any(e["id"] == "%1" for e in m.auto_idle(st, SS, now + 1803)), "at most 3 wakes per idle stretch")
A.since = ago(190); m._auto_q.clear()
ok(any(e["id"] == "%1" for e in m.auto_idle(st, SS, now + 1804)), "a new turn end starts a new stretch")
A.since = ago(200)
m._auto_q.clear()
B.body = ["● Waiting on the CI run"]
m.auto_idle(st, SS, now + 1000)
ok(not any(e["id"] == "%2" for e in m._auto_q), "own job, screen unchanged under 30 min: no wake")
h = m.auto_idle(st, SS, now + 1000 + 1801)
ok(any(e["id"] == "%2" and e.get("job") == "the CI run" for e in h), "own job, screen unchanged 30+ min: wakes")
_, lines = m.auto_lines([e for e in h if e["id"] == "%2"], st)
ok(lines and "IDLE 46m" in lines[0] and "waiting on its own job (the CI run)" in lines[0], f"job wake line ({lines[:1]})")
m._idle_woke.clear(); m._auto_q.clear()
B.body = ["● Waiting on the CI run", "  ⎿ step 3/9"]
m.auto_idle(st, SS, now + 4000)
ok(not any(e["id"] == "%2" for e in m._auto_q), "a screen change restarts the job clock")
A.since = ago(5)
m._idle_woke.clear(); m._auto_q.clear()
ok(not any(e["id"] == "%1" for e in m.auto_idle(st, SS)), "a new turn end restarts the your-move clock")
A.since = ago(400)
m.auto_settings({"paused": True}); m._idle_woke.clear()
ok(not m.auto_idle(m.auto_settings(), SS), "paused: no idle wakes")
m.auto_settings({"paused": False, "wake": False})
ok(not m.auto_idle(m.auto_settings(), SS), "wake turns off: no idle wakes")
m.auto_settings({"wake": True})
m.goal_of = lambda pid: {"id": "g1", "status": "active"} if pid == "%1" else None
ok(not any(e["id"] == "%1" for e in m.auto_idle(m.auto_settings(), SS)), "a session of an active goal is left to the goal loop")
m.goal_of = lambda pid: None

# 2) the 'steer' standing approval
m._auto_q.clear(); m._auto_acts.clear(); m._touch.clear()
card = lambda text, to="%1": {"do": "send", "to": to, "text": text, "why": "it asked"}
st = m.auto_settings({"quiet_from": "", "quiet_to": ""})
ok(m.auto_class(card("Yes, open the PR and run the tests first")) == "steer", "a send to an idle session is a steer card")
ok(m.auto_class(card("carry on", "%2")) is None, "a send to a session on its own job is not")
ok(m.auto_block(card("Yes, open the PR and run the tests first"), st) == "standing approval off", "off by default: it waits")
st = m.auto_settings({"classes": {"steer": True}})
ok(m.auto_block(card("Yes, open the PR and run the tests first"), st) == "", "switched on: it may run")
ok(m.auto_block(card("what's the status?"), st) == "", "a status question to an idle session runs under 'steer' too")
for t, word in (("then merge it", "merge"), ("deploy it", "deploy"), ("restart the production API", "production"),
                ("delete the old branch", "delet"), ("rotate the secret", "secret")):
    ok(word in m.auto_block(card(t), st).lower(), f"guarded: '{t}' waits")
# a risky word waits only when the card asks for it (2026-12-12; tests/intent-rule.py)
for t in ("check production logs", "watch the next deploy run and report", "don't delete anything"):
    ok("mentions" not in m.auto_block(card(t), st), f"read-only or ruled out: '{t}' is not guarded by its words")
m.auto_touch("%1")
ok("typed" in m.auto_block(card("open the PR"), st), "you typed into it in the last 2 min: it waits")
m._touch.clear()
A.state = "busy"
ok(m.auto_block(card("open the PR"), st) != "", "no longer idle: it waits")
A.state = "idle"
# through a wake: queued with the 60 s undo, sent after it, re-checked first
m.cop_cost = lambda: 0.0
m.cop_turn = lambda msg, focus, ids, emit, standing="", **k: (calls.append(("standing", standing)), emit({"t": "done", "text": "nudged", "actions": [
    card("Yes, open the PR and run the tests first"), card("then merge to main")]}))
m.aa_annotate = lambda pend, wake=None: None
m.auto_wake([{"t": time.time(), "kind": "idle", "id": "%1", "label": "", "mins": 4, "said": "x"}])
w = m.auto_feed()["wakes"][-1]
ok(any(c[0] == "standing" and "steer" in c[1] for c in calls), "the wake tells the copilot 'steer' is on")
ok(w["actions"][0]["auto"] == "queued" and 59 <= w["actions"][0]["due"] - time.time() <= 60.5, "steer card queued with the 60 s undo window")
ok(w["actions"][1]["auto"] == "needs you", "the merge card waits for the owner")
m.auto_execute(); ok(not any(c[0] == "type" for c in calls), "nothing sent inside the undo window")
def due_now(f):
    for w in f["wakes"]:
        for c in w.get("actions", []):
            if c.get("auto") == "queued":
                c["due"] = time.time() - 1
A.state = "busy"; m.auto_feed(due_now); m.auto_execute()
ok(not any(c[0] == "type" for c in calls) and m.auto_feed()["wakes"][-1]["actions"][0]["auto"] == "needs you",
   "re-checked at run time: the session got busy, so it waits")
A.state = "idle"
m.auto_wake([{"t": time.time(), "kind": "idle", "id": "%1", "label": "", "mins": 4, "said": "x"}])
m.auto_feed(due_now); m.auto_execute()
ok(("type", "%1", "Yes, open the PR and run the tests first") in calls, "after the window: sent")

# 3) cards waiting on the owner for 5+ min
f = m.auto_feed()
ok(m.auto_stale_cards(f) == 0, "fresh cards are not stale")
ok(m.auto_stale_cards(f, time.time() + 301) == 3, f"5+ min later: the unclicked ones count ({m.auto_stale_cards(f, time.time() + 301)})")
m.auto_mark(w["id"], 1, "dismiss")
ok(m.auto_stale_cards(None, time.time() + 301) == 2, "a dismissed card no longer counts")
SS.remove(A)
ok(m.auto_stale_cards(None, time.time() + 301) == 0, "cards for a closed session no longer count")
ok("stale" in m.auto_stamp(), "the poll stamp carries the count")
# cheap: the stamp and the idle scan ride on the monitor's last scan, even when it is old; they never scan tmux again
m.sessions, m.sessions_last = ORIG
scans = []
m.board.scan = lambda *a, **k: scans.append(1) or []
m._cache, m._cache_t = list(SS), 0.0
m.auto_stamp(); m.auto_stale_cards(); m.auto_idle(m.auto_settings(), m.sessions_last())
ok(not scans, f"the stamp and the idle scan never start a tmux scan of their own ({len(scans)})")
import sys; sys.exit(1 if fails else 0)
PY
