#!/usr/bin/env python3
"""The ledger's quiet lines (audit of 2026-12-22, item 11: 156 'no update for 12 h' reminders in 3.5 days): one digest a day
per holder, however many lines it holds; the owner's 'stale' flag still comes at 48 h, line by line.
   nice -n19 python3 tests/asks-digest.py"""
import os, sys
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [p for p in sys.path if os.path.realpath(p or ".") != HERE]      # tests/typing.py is not the stdlib's
import importlib.machinery, importlib.util, json, shutil, tempfile, time

T = tempfile.mkdtemp(prefix="baton-asks-digest-")
os.environ.update(TOKENBATON_HOME=os.path.join(T, "home"), TOKENBATON_COPILOT_HOME=os.path.join(T, "copilot"),
                  TOKENBATON_BOARD_TEST="1", TOKENBATON_TMUX_SOCKET="asks-digest-none")
L_ = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L_))
L_.exec_module(m)
A, L = m.askstore, m.ASKS
H, T0, fails = 3600, time.time(), 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({str(detail)[:600]})" if not cond else ""), flush=True)
    fails += not cond


ALIVE, sent = {"%5", "%6"}, []
m.asks_alive = lambda pid: pid in ALIVE
m.sendq_add = lambda pid, text, why, s=None: sent.append((pid, text, why)) or {"q": "x"}
m.pcop_get = lambda k: {"key": k} if k == "p1a2b" else None
m.asks_look = lambda kind, key: None


def new(text, holder, at=0.0, **op):
    return A.apply(L, {"new": text, "holder": holder, **op}, "copilot", now=T0 + at * H)["id"]


def tick(h):
    """the ledger's tick h hours in → [(who hears, text)]"""
    sent.clear(); m._auto_q.clear()
    m.asks_tick(T0 + h * H)
    return [(p, t) for p, t, _ in sent] + [(e.get("cop", "") or "main", e["text"]) for e in m._auto_q]


X = L.get
# ── three holders, many lines, five days: a tick every half hour, as if nobody did anything ──
five = [new(f"job {i} of the session", "%5", i) for i in range(6)]
cop = [new(f"thing {i} for the copilot", "copilot", i / 2) for i in range(12)]
proj = new("the project's line", "copilot:p1a2b", 0, cop="p1a2b")
timed = new("wait for a day", "%6", 0, state="waiting", until="time:+400h")
words = new("wait in words", "%6", 0, state="waiting", until="after the release")
heard, stale_at = [], {}
for n in range(0, 5 * 48):
    h = n / 2
    heard += [(h, who, text) for who, text in tick(h)]
    for x in L.load()["lines"]:
        if x.get("stale"):
            stale_at.setdefault(x["id"], h)
by = {}
for h, who, text in heard:
    by.setdefault(who, []).append((h, text))
check("everyone who holds a quiet line hears of it", set(by) == {"%5", "%6", "main", "p1a2b"}, set(by))
check("nobody hears before 12 h, and the first digest comes right then", min(h for h, _, _ in heard) == 12.5, sorted(h for h, _, _ in heard)[:3])
gaps = [b[0] - a[0] for v in by.values() for a, b in zip(v, v[1:])]
check("a holder's digests are a day apart", gaps and all(g >= 24 for g in gaps), gaps)
check("21 lines quiet for five days: at most 3 messages a holder, not one a line", len(heard) <= 9 and max(map(len, by.values())) <= 3, [(h, w) for h, w, _ in heard])
check("every quiet line was named to its holder before the owner saw it as stale",
      all(any(who == w and h < 48 + 6 and i in text for h, who, text in heard) for w, ids in (("%5", five), ("main", cop), ("p1a2b", [proj]), ("%6", [words])) for i in ids))
check("a line that waits on a condition baton checks is in no digest, and never stale", timed not in stale_at and not any(timed + " " in t for _, _, t in heard))
upd = {x["id"]: (x["upd"] - T0) / H for x in L.load()["lines"]}
check("the owner's flag comes at 48 h, for each line by itself", all(48 < stale_at.get(i, 0) - upd[i] <= 48.5 for i in five + cop + [proj, words]),
      {i: stale_at.get(i, 0) - upd[i] for i in five + cop})
check("once every line is the owner's (stale), its holder is left alone", max(h for h, _, _ in heard) < 48 + 6, max(h for h, _, _ in heard))
hist = [y["text"] for y in X(five[0])["hist"] if "12 h" in y["text"]]
check("a line's history says it once", hist == ["no update for 12 h: in its holder's daily digest"], hist)

# ── the text ──
t = by["%5"][-1][1]
check("a session gets one line of text, marked as the ledger's", t.startswith(m.LEDGER_PRE) and "\n" not in t and "tokenbaton-asks" in t, t)
t = by["main"][-1][1]
check("past eight lines the rest is named by id", "12 open lines" in t and "and 4 more: " in t and all(i in t for i in cop) and len(t) < 1600, t)
x = {"id": "a900", "words": "w" * 900, "t": T0, "upd": T0, "state": "doing"}
check("long asks are cut", len(A.digest_text([x] * 200)) < 1600, len(A.digest_text([x] * 200)))
m.sessions = lambda fresh=False: []
ev = {"t": T0, "kind": "ledger", "id": "", "task": "a1@1", "line": "a1", "text": t, "digest": 1}
one = {"t": T0, "kind": "ledger", "id": "", "task": "a2@1", "line": "a2", "text": "a2 “x”: its wait is over"}
got = m.auto_lines([ev, one], m.auto_settings())[1]
check("a copilot reads it as the day's digest, and a single line as before", len(got) == 2 and "LEDGER, once a day: you hold 12 open lines" in got[0]
      and "LEDGER line a2 “x”: its wait is over (its line in OWNER ASKS" in got[1], got)

# ── touching a line, a new line, a restart ──
A.apply(L, {"id": five[0], "note": "still at it"}, "%5", now=T0 + 130 * H)
check("an update makes the line fresh again", not X(five[0]).get("stale") and not tick(141))
got = tick(142.5)
check("... and 12 h later its holder hears of it, with the stale ones named as the owner's", [w for w, _ in got] == ["%5"] and five[0] in got[0][1]
      and got[0][1].count("the owner sees it") == 5, got)
late = new("came later", "%5", 143)
again = A.Ledger(L.path)
check("a restart of baton sends nothing twice: the last digest's time is in the file", A.digests(again, T0 + 156 * H, lambda p: True) == [], again.load().get("digest"))
check("a line quiet since the last digest waits for the next one", not tick(156) and [w for w, _ in tick(167)] == ["%5"])
check("... and it is not stale by then", not X(late).get("stale"))
d = json.load(open(L.path))
A.retire(d, "1800000000:1")
check("after a tmux restart another session's %5 doesn't inherit the pause", not [h for h in d["digest"] if h.startswith("%")], d["digest"])

ALIVE.discard("%5")
got = tick(200)
check("a holder that closed gets no digest: its lines go back to the copilot", not any(w == "%5" for w, _ in got) and X(late)["holder"] == "copilot", got)
shutil.rmtree(T)
print("asks digest: " + ("all passed" if not fails else f"{fails} failed"))
sys.exit(1 if fails else 0)
