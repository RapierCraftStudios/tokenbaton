#!/usr/bin/env bash
# idle steering vs cards waiting on the owner: a session whose send/key card or question is still pending in the
# copilot log (the Decisions tray) gets no IDLE wake until that card is dismissed/answered or has sat card_wait (60 min)
# unclicked; when every idle session has a card, one combined line ('N sessions idle, all have cards waiting for you')
# instead of N; the poll stamp carries when the oldest unclicked automatic-update card was proposed (stale_t) for the
# panel's badge. The idle scan stays under 1 ms with the tray cached. No server, no real tmux, no model calls.
set -euo pipefail
cd "$(dirname "$0")/.."
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/home/copilot"
TOKENBATON_HOME="$T/home" TOKENBATON_BOARD_TEST=1 TOKENBATON_TMUX_SOCKET=idle-cards-none python3 - <<'PY'
import datetime, importlib.machinery, importlib.util, json, time, types
L = importlib.machinery.SourceFileLoader("bw", "bin/tokenbaton-board-web")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
fails = []
ok = lambda c, msg: (print(("PASS " if c else "FAIL ") + msg), c or fails.append(msg))
m.board.tmux = lambda *a: ""
ago = lambda sec: datetime.datetime.now() - datetime.timedelta(seconds=sec)
A = types.SimpleNamespace(id="%1", state="idle", since=ago(400), body=["● Done."], title="Alpha", job="", draft="")
B = types.SimpleNamespace(id="%2", state="idle", since=ago(400), body=["● Done."], title="Beta", job="", draft="")
C = types.SimpleNamespace(id="%3", state="job", since=ago(10), body=["● Waiting on CI"], title="Gamma", job="the CI run", draft="")
SS = [A, B, C]
m._cache = SS
m.sessions = lambda fresh=False: SS
m.sessions_last = lambda: SS
m.find = lambda pid: next((s for s in SS if s.id == pid), None)
m.test_own = lambda add=None: {"%1", "%2", "%3"}
m.last_said = lambda pid, before=None: "Done."
m.goal_of = lambda pid: None
st = m.auto_settings({"quiet_from": "", "quiet_to": ""})

def turn(t, *cards):
    with open(m.COP_LOG, "a") as f:
        f.write(json.dumps({"t": t, "ev": "turn", "actions": list(cards)}) + "\n")
def dismiss(t, card):
    with open(m.COP_LOG, "a") as f:
        f.write(json.dumps({"t": t, "ev": "dismiss", "card": card}) + "\n")
def reset():
    m._auto_q.clear(); m._idle_woke.clear(); m._idle_seen.clear(); m._idle_card.clear()
    m._idle_all.update(ids=(), t=0.0)
ids = lambda h, kind="idle": sorted(e["id"] for e in h if e["kind"] == kind)

now = time.time()
# 1) no cards: both idle sessions wake as before
reset()
ok(ids(m.auto_idle(st, SS, now)) == ["%1", "%2"], "no cards: both idle sessions wake")

# 2) a pending send card for %1: %1 is held, %2 still wakes; no combined line while %2 has none
reset()
c1 = {"do": "send", "to": "%1", "text": "open the PR", "why": "it asked"}
turn(now - 120, c1)
ok(m.idle_cards(now).get("%1"), "the tray's pending send card is seen for %1")
h = m.auto_idle(st, SS, now)
ok(ids(h) == ["%2"], f"%1 has a send card waiting: skipped; %2 wakes ({ids(h)})")
ok(not ids(h, "idle_all"), "not every idle session has a card: no combined line")
m._auto_q.clear()
ok(not ids(m.auto_idle(st, SS, now + 601)) == ["%1"] and "%1" not in ids(m.auto_idle(st, SS, now + 1202)),
   "%1 stays held across the 10-min repeats while its card waits")

# 3) every idle session has a card: one combined line, not N
reset()
c2 = {"do": "key", "to": "%2", "key": "1", "why": "approve"}
turn(now - 60, c2)
B.state = "ask"; m._dec_cache["key"] = None; m._dec_cache["at"] = 0        # a key card stays pending only while its prompt is on screen
ok(m.idle_cards(now).get("%2"), "a pending key card counts")
B.state = "idle"; m._dec_cache["key"] = None; m._dec_cache["at"] = 0
# a key card on a session no longer in 'ask' has expired in the tray: use a question for %2 instead
m.cop_questions(lambda qs: qs.append({"id": "q1", "t": now - 60, "title": "Which branch?", "options": ["a", "b"],
                                       "state": "open", "to": "%2"}))
m._dec_cache["key"] = None; m._dec_cache["at"] = 0
ok(m.idle_cards(now).get("%2"), "an open question for the owner about %2 counts")
h = m.auto_idle(st, SS, now)
ok(not ids(h), f"both held: no per-session IDLE lines ({ids(h)})")
al = [e for e in h if e["kind"] == "idle_all"]
ok(len(al) == 1 and al[0]["n"] == 2, f"one combined event for 2 sessions ({al})")
_, lines = m.auto_lines(al, st)
ok(lines and "2 sessions idle, all have cards waiting for you" in lines[0] and "%1" in lines[0] and "%2" in lines[0],
   f"combined line reads 'N sessions idle, all have cards waiting for you' ({lines[:1]})")
ok("oldest 2m" in lines[0], f"…and names the oldest card's wait ({lines[:1]})")
m._auto_q.clear()
ok(not m.auto_idle(st, SS, now + 30) and not m.auto_idle(st, SS, now + 900),
   "the same set: no repeat of the combined line within 60 min")
h = m.auto_idle(st, SS, now + 3600)
ok({"%1", "%2"} <= set(ids(h)) and not ids(h, "idle_all"), f"60 min past both cards, no click: each wakes again ({ids(h)})")
m._auto_q.clear()
_, lines = m.auto_lines([{"t": now, "kind": "idle", "id": "%3", "mins": 40, "said": "x", "job": "CI"}] + al, st)
ok(len(lines) == 1 and "IDLE" in lines[0], "a real IDLE event in the same batch drops the stale combined line")

# 4) a dismissed card frees the session at once (the stretch count restarts too)
reset()
m.auto_idle(st, SS, now)
m._idle_woke["%1"] = (now - 30, 3)                  # even after the per-stretch cap
dismiss(now + 5, c1)
h = m.auto_idle(st, SS, now + 10)
ok("%1" in ids(h), f"%1's card dismissed: it wakes again ({ids(h)})")
ok("%2" not in ids(h), "%2 (question still open) stays held")

# 5) 60 min past the card with no click: wakes again
reset()
B2 = {"do": "send", "to": "%1", "text": "try again", "why": "second"}
turn(now + 20, B2)
m._dec_cache["key"] = None; m._dec_cache["at"] = 0
h = m.auto_idle(st, SS, now + 30)
ok("%1" not in ids(h), "a new pending card holds %1 again")
h = m.auto_idle(st, SS, now + 20 + 3600 - 5)
ok("%1" not in ids(h), "…59 min 55 s past the card: still held")
h = m.auto_idle(st, SS, now + 20 + 3601)
ok("%1" in ids(h), "…60 min past the card with no click: wakes again")

# 6) every card that targets the session holds it, whatever its type; cards for other sessions don't
reset()
m.cop_questions(lambda qs: [q.update(state="answered", tc=now) for q in qs])
dismiss(now + 40, B2)
turn(now + 50, {"do": "label", "to": "%1", "label": "x", "why": "tidy"})
m._dec_cache["key"] = None; m._dec_cache["at"] = 0
ok("%1" in m.idle_cards(now + 60), "a label card for %1 holds it too (every card that targets the session)")
ok(ids(m.auto_idle(st, SS, now + 60)) == ["%2"], "an answered question frees %2; %1 held by its label card")
dismiss(now + 61, {"do": "label", "to": "%1", "label": "x", "why": "tidy"})

# 6b) exit, goal close / stop, archive by "id": the live miss of 7582e09 (13:48-13:50: exit and goal close cards)
reset()
C.state = "idle"; C.since = ago(400)
turn(now + 70, {"do": "exit", "to": "%1", "why": "its work is pushed"},
     {"do": "close", "goal": "g1", "to": "%2", "why": "goal sub-task done"},
     {"do": "stop", "goal": "g1", "to": "%3", "why": "off track"})
m._dec_cache["key"] = None; m._dec_cache["at"] = 0
cs = m.idle_cards(now + 80)
ok("%1" in cs, "a pending exit card holds %1")
ok("%2" in cs, "a pending goal close card holds %2 (via its 'to')")
ok("%3" in cs, "a pending goal stop card holds %3")
h = m.auto_idle(st, SS, now + 80)
ok(not ids(h) and ids(h, "idle_all") == [""], f"no IDLE wake for any of them; one combined line ({ids(h)}, {ids(h, 'idle_all')})")
for c_ in ({"do": "exit", "to": "%1", "why": "its work is pushed"}, {"do": "close", "goal": "g1", "to": "%2", "why": "goal sub-task done"},
           {"do": "stop", "goal": "g1", "to": "%3", "why": "off track"}):
    dismiss(now + 85, c_)
turn(now + 90, {"do": "archive", "id": "%2", "why": "finished"}, {"do": "draft", "to": "%1", "text": "next", "why": "d"})
m._dec_cache["key"] = None; m._dec_cache["at"] = 0
cs = m.idle_cards(now + 95)
ok("%2" in cs and "%1" in cs and "%3" not in cs, f"an archive card naming the session by 'id' and a draft card hold too; %3 freed ({sorted(cs)})")
h = m.auto_idle(st, SS, now + 95)
ok(ids(h) == ["%3"], f"only %3 (its stop card dismissed) wakes ({ids(h)})")
dismiss(now + 96, {"do": "archive", "id": "%2", "why": "finished"}); dismiss(now + 96, {"do": "draft", "to": "%1", "text": "next", "why": "d"})
C.state = "job"; C.since = ago(10)

# 7) the stamp: count and when the oldest automatic-update card was proposed
m.auto_feed(lambda f: f["wakes"].extend([
    {"id": "w1", "t": now - 2520, "actions": [{"do": "send", "to": "%1", "text": "a", "auto": "needs you"}]},
    {"id": "w2", "t": now - 400, "actions": [{"do": "send", "to": "%2", "text": "b", "auto": "needs you"}]}]))
n, t0 = m.auto_stale_cards(None, now, st, oldest=True)
ok(n == 2 and t0 == round(now - 2520), f"stale count and the oldest card's time ({n}, {t0})")
s_ = m.auto_stamp()
ok(s_["stale"] == 2 and s_["stale_t"] == round(now - 2520), "the poll stamp carries stale and stale_t")
ok(m.auto_stale_cards(None, now, st) == 2, "the old call (no oldest) still answers a count")

# 7b) a session named in the wake turn still running (its cards not logged yet) gets no second wake
reset(); m.cop_questions(lambda qs: qs.clear())
m._wake_ids.add("%1")
h = m.auto_idle(st, SS, now + 400)
ok("%1" not in ids(h) and "%2" in ids(h), f"in a running wake turn: held ({ids(h)})")
m._wake_ids.clear()

# 8) cost: the idle scan over 40 sessions with the tray cached stays under 1 ms
many = [types.SimpleNamespace(id=f"%{i}", state="idle" if i % 2 else "busy", since=ago(400), body=["x"], title=f"s{i}", job="", draft="")
        for i in range(10, 50)]
m._cache = SS + many
m.sessions_last = lambda: SS + many
m.test_own = lambda add=None: {s.id for s in SS + many}
m.decisions_public()
reset()
m.auto_idle(st, SS + many, now + 100)
ts = []
for k in range(200):
    t1 = time.perf_counter(); m.auto_idle(st, SS + many, now + 100 + k * 0.01); ts.append(time.perf_counter() - t1)
ts.sort()
ok(ts[len(ts) // 2] < 0.001, f"idle scan, 43 sessions, tray cached: median {ts[len(ts) // 2] * 1e3:.3f} ms (< 1 ms)")
m.auto_idle(st, SS, now + 1)                    # a new card is seen with no page polling (no rebuild by anyone else)
turn(now + 200, {"do": "send", "to": "%1", "text": "fresh", "why": "no page open"})
ok("%1" in m.idle_cards(now + 201), "a new card is seen by the next scan with no page open")
t1 = time.perf_counter()
for _ in range(200): m.idle_cards(now + 100)
ok((time.perf_counter() - t1) / 200 < 0.0005, f"the pending-card lookup: {(time.perf_counter() - t1) / 200 * 1e3:.3f} ms a scan (3 stats when nothing changed)")
import sys; sys.exit(1 if fails else 0)
PY
