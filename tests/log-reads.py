#!/usr/bin/env python3
"""reads of the copilot's log: a time-limited read starts near its time and yields what a full read would; the patterns
and actions sections parse only new lines and say the same as a first read; the panes file is read once per section.
python3 tests/log-reads.py"""
import importlib.machinery, importlib.util, json, os, random, shutil, sys, tempfile, time

T = tempfile.mkdtemp(prefix="log-reads-")
sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != os.path.dirname(os.path.abspath(__file__))]   # tests/typing.py is not typing: a crash here would exit 0
os.environ.update(TOKENBATON_HOME=T, TOKENBATON_COPILOT_HOME=T + "/cophome", TOKENBATON_BOARD_TEST="1", TOKENBATON_TMUX_SOCKET="log-reads-none")
os.makedirs(T + "/copilot")
L = importlib.machinery.SourceFileLoader("bw", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "tokenbaton-board-web"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(m)
fails = []


def ok(c, msg):
    print(("PASS " if c else "FAIL ") + msg)
    c or fails.append(msg)


R, now = random.Random(5), time.time()
t0, N = now - 12 * 86400, 6000
os.makedirs(os.path.dirname(m.COP_LOG), exist_ok=True)
json.dump({"panes": {f"%{i}": {"group": f"G{i % 4}"} for i in range(20)}}, open(m.META_F, "w"))


def card(i):
    return {"do": R.choice(["send", "press", "tab"]), "to": f"%{i % 20}", "why": f"w{i % 700}", "text": f"do thing {i % 50}"}


def line(i, t):
    ev = R.choice(["turn", "turn", "approve", "dismiss", "wake"])
    d = {"t": t, "ev": ev, "pad": "é" * R.randint(0, 900)}
    if ev == "turn":
        d["actions"] = [card(i) for _ in range(R.randint(0, 2))]
    elif ev != "wake":
        d.update(card=card(i), edited=R.random() < .2, diff=f"diff {i}")
    return json.dumps(d) + "\n"


ts = [t0 + i * (now - 7200 - t0) / N for i in range(N)]
for i in range(50, N, 400):
    ts[i] -= 200 + 1.3 if i % 800 == 50 else 0               # a line far out of order only costs an earlier start
ts = [t if abs(t - (t0 + i * (now - 7200 - t0) / N)) < 2 else t + 200 for i, t in enumerate(ts)]     # swapped by 1.3 s
with open(m.COP_LOG, "w") as f:
    for i, t in enumerate(ts):
        f.write(line(i, t))
        if i % 1000 == 500:
            f.write("{broken\n")
full = [json.loads(x) for x in open(m.COP_LOG) if x.startswith('{"t"')]
for ago in (0, 60, 7300, 86400, 5 * 86400, 11.9 * 86400, 40 * 86400):
    since = now - ago
    ok(list(m._jsonl(m.COP_LOG, since)) == [d for d in full if d["t"] >= since], f"lines since {ago:.0f} s ago: the same as a full read")
ok(list(m._jsonl(m.COP_LOG, 0)) == full, "since 0: every line")
with open(m.COP_LOG, "rb") as f:
    m._jsonl_seek(f, now - 86400)
    ok(f.tell() > os.path.getsize(m.COP_LOG) * 0.8, "the last day of twelve starts near the end")

metas, parses, ml, jl = [], [], m.meta_load, m.json.loads
m.dec_card_status, m.decisions_public = lambda t, a, sync=True: None, lambda *a, **k: []
m.meta_load = lambda: (metas.append(1), ml())[1]
a = m.cop_patterns()
ok(a and len(metas) == 1, f"patterns: the panes file read {len(metas)}×, not once per card")
m.json.loads = lambda s, **k: (isinstance(s, bytes) and parses.append(1), jl(s, **k))[1]       # log lines are bytes; the panes file is text
ok(m.cop_patterns() == a and not parses, "again with nothing new: the same text, no line parsed")
with open(m.COP_LOG, "a") as f:
    for i in range(5):
        f.write(json.dumps({"t": now - 5000 + i, "ev": "approve", "card": {"do": "press", "to": "%1", "why": f"n{i}"}}) + "\n")
    f.write('{"t": 1, "ev": "tu')
b = m.cop_patterns()
ok(b != a and len(parses) == 5, f"five new lines and one half written: {len(parses)} parsed")
m.json.loads = jl
m._cpl.update(key=None)
ok(m.cop_patterns() == b, "the same as reading it all afresh")

# the actions section: the same text as from a full read of the log, for each copilot, with and without a known start
with open(m.COP_LOG, "a") as f:
    f.write("\n")                                             # ends the half-written line
    for i in range(300):
        c, tt = R.choice(["", "p1"]), now - 4000 + i * 10
        a_ = card(i)
        for d in ({"ev": "turn", "actions": [a_, {"do": "ask", "invalid": "a question needs a title", "q": "a12"}], "answer": "long " * 50},
                  R.choice([{"ev": "approve", "card": {**a_, "done": "sent"}, "edited": i % 3 == 0}, {"ev": "dismiss", "card": a_}, {"ev": "wake"}]),
                  {"ev": "asks", "notes": [{"id": f"a{i}", "text": "x"}, "old"]} if i % 40 == 0 else {"ev": "track"}):
            f.write(json.dumps({"t": tt, **d, **({"cop": c} if c and d["ev"] in ("turn", "asks") else {})}) + "\n")
        if i == 200:
            f.write(json.dumps({"t": tt, "ev": "reset", "cop": "p1"}) + "\n")
key, start = [""], [0]
m.cop_key, m.cop_state = lambda: key[0], lambda new=None: {"since": start[0]}
m.asks_note_line = lambda n: f"ledger {n['id']}"
inc, full_read = m._card_log, lambda since: list(m._jsonl(m.COP_LOG, since))
for key[0] in ("", "p1", "nobody"):
    for start[0] in (0, now - 40 * 86400, now - 5 * 86400, now - 3000, now):
        m._card_log = full_read
        want = m.cop_actions_section()
        m._card_log = inc
        got = m.cop_actions_section()
        ok(got == want and (bool(got) or key[0] == "nobody" or start[0] == now),
           f"actions of {key[0] or 'main'} since {(now - start[0]) / 86400:.2f} d: as from a full read ({len(got.splitlines())} lines)")
before = json.dumps(m._cpl["recs"])
parses.clear()
m.json.loads = lambda s, **k: (isinstance(s, bytes) and parses.append(1), jl(s, **k))[1]
key[0], start[0] = "p1", 0
m.cop_actions_section(), m.cop_patterns()
m.json.loads = jl
ok(not parses, "a wake with nothing new in the log parses none of it, also without a known start")
ok(json.dumps(m._cpl["recs"]) == before, "the shared records are left as they were")

os.replace(shutil.copy(m.COP_LOG, m.COP_LOG + ".n"), m.COP_LOG)
open(m.COP_LOG, "w").write(json.dumps({"t": now, "ev": "wake"}) + "\n" + json.dumps({"t": now, "ev": "reset", "cop": "x", "who": "o"}) + "\n")
ok(m._card_log(0) == [{"t": now, "ev": "reset", "cop": "x"}], "a log replaced or cut starts over")
shutil.rmtree(T, ignore_errors=True)
print("\n" + ("ALL PASS" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
