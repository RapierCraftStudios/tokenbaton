#!/usr/bin/env python3
"""reads of the copilot's log: a time-limited read starts near its time and yields what a full read would; the patterns
section parses only new lines and says the same as a first read; the panes file is read once per section.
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
os.replace(shutil.copy(m.COP_LOG, m.COP_LOG + ".n"), m.COP_LOG)
open(m.COP_LOG, "w").write(json.dumps({"t": now, "ev": "wake"}) + "\n")
ok(m._pattern_log(0) == [], "a log replaced or cut starts over")
shutil.rmtree(T, ignore_errors=True)
print("\n" + ("ALL PASS" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
