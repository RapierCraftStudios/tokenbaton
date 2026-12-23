#!/usr/bin/env python3
"""the kept copilot conversation is built from the new end of its files, and is always what a full read gives: appended lines,
half a last line, a file cut, replaced or rewritten in place, a missing one, many sessions.
   python3 tests/history-tail.py [a copied transcript ...]       with files: each is also replayed in steps, read-only"""
import builtins, importlib.machinery, importlib.util, json, os, random, shutil, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != HERE]        # tests/typing.py is not the stdlib's
FILES = [os.path.abspath(f) for f in sys.argv[1:]]
T = tempfile.mkdtemp(prefix="history-tail-")
os.environ.update(HOME=T, TOKENBATON_HOME=T + "/home", TOKENBATON_COPILOT_HOME=T + "/cophome", TOKENBATON_BOARD_TEST="1",
                  TOKENBATON_TMUX_SOCKET=f"history-tail-{os.getpid()}")
os.environ.pop("TMUX", None)
os.makedirs(T + "/home/copilot")
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(m)
fails = 0


def ok(c, msg, got=""):
    global fails
    print(("ok   " if c else "FAIL ") + msg + ("" if c else f"  · {str(got)[:300]}"), flush=True)
    fails += not c


def forget():
    m._hist_cache.clear()
    m._conv.clear()
    m._log_tails.clear()


def both(path):
    """(items and conversation as they are now, the same read from nothing); what was kept is put back after"""
    m.cop_transcript = lambda: path
    now = json.dumps([m.transcript_items(path), m.cop_history()])
    kept = dict(m._hist_cache), dict(m._conv), dict(m._log_tails)
    forget()
    full = json.dumps([m.transcript_items(path), m.cop_history()])
    forget()
    for d, k in zip((m._hist_cache, m._conv, m._log_tails), kept):
        d.update(k)
    return now, full


def same(path):
    a, b = both(path)
    return a == b


class Count:
    """bytes read from a file through open(), while this is on"""
    def __init__(self, path):
        self.path, self.n = path, 0

    def __enter__(self):
        me, self.real = self, builtins.open

        class F:
            def __init__(self, f): self.f = f
            def __enter__(self): return self
            def __exit__(self, *a): self.f.close()
            def __getattr__(self, k): return getattr(self.f, k)

            def __iter__(self):
                for x in self.f:
                    me.n += len(x)
                    yield x

            def read(self, *a):
                x = self.f.read(*a)
                me.n += len(x)
                return x
        builtins.open = lambda p, *a, **k: F(self.real(p, *a, **k)) if p == self.path else self.real(p, *a, **k)
        return self

    def __exit__(self, *a):
        builtins.open = self.real


R = random.Random(7)
clock = [time.time() - 90000]


def row(ty, content, **k):
    clock[0] += 1
    ts = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(clock[0]))
    return json.dumps({"type": ty, "timestamp": ts, "message": {"role": ty, "content": content}, **k}, separators=(",", ":"), ensure_ascii=False) + "\n"


def turn(i, log=True):
    """a copilot turn's lines; its activity record and what became of its card go to the logs"""
    msg = R.choice([f"question {i} é", "ok", f"BATON WAKE w{i}: news", f"CORRECTION (x): {i}", f"FROM SESSION %{i}: hi", "go on"])
    out = [row("user", msg if R.random() < .3 else f"BATON SNAPSHOT\nsnap {i}\n---\nUSER: {msg}")]
    for n in range(R.randint(0, 3)):
        out.append(row("assistant", [{"type": "tool_use", "id": "x", "name": f"T{n}", "input": {"command": f"ls {i}"}}]))
        out.append(row("user", [{"type": "tool_result", "content": "x"}]))
    out.append(row("assistant", [{"type": "text", "text": f"answer {i}"}]))
    if R.random() < .3:
        out += [row("user", "BATON READ RESULTS (now answer)"), row("assistant", [{"type": "text", "text": f"more {i}"}])]
    if R.random() < .1:
        out.append(json.dumps({"type": "system", "subtype": "compact_boundary"}) + "\n")
    if log and R.random() < .9:
        card = {"do": "send", "to": f"%{i % 9}", "text": f"do  {i % 5}"}
        with open(m.COP_ACT_F, "a") as f:
            f.write(json.dumps({"id": f"r{i}", "t": clock[0], "msg": msg, "cop": R.choice(["", "", "", "other-1"]), "cards": [card]}) + "\n")
        with open(m.COP_LOG, "a") as f:
            f.write(json.dumps({"t": clock[0], "ev": "turn", "msg": 'say "approve"'}) + "\n")
            f.write(json.dumps({"t": clock[0] + 1, "ev": R.choice(["approve", "dismiss"]), "card": card, "edited": R.random() < .3}) + "\n")
    return "".join(out).encode()


def add(path, data):
    with open(path, "ab") as f:
        f.write(data)


try:
    p = T + "/a.jsonl"
    add(p, b"".join(turn(i) for i in range(150)))
    ok(same(p), "a first read")
    ok(any(x.get("activity") for x in m.cop_history()), "... with its turns' records")
    r = []
    for i in range(150, 260):
        add(p, turn(i))
        r.append(same(p))
    ok(all(r), "110 turns appended one by one: each time what a full read gives", r.count(False))
    held = m.transcript_items(p)
    snap = json.dumps(held)
    data = turn(260)
    with Count(p) as c:
        add(p, data)
        m.cop_history()
    ok(len(data) <= c.n - 0 and c.n < len(data) + 1024, "only the new end is read", (c.n, len(data), os.path.getsize(p)))
    ok(json.dumps(held) == snap, "a list handed out before didn't change")
    with Count(p) as c:
        m.cop_history()
    ok(c.n == 0, "nothing new: nothing read", c.n)

    # ── half a last line, cut anywhere (inside é too)
    r, before = [], json.dumps(m.transcript_items(p))
    line = row("assistant", [{"type": "text", "text": "é" * 40}]).encode()
    for k in range(0, len(line) - 1, 7):
        add(p, line[k:k + 7] if k + 7 < len(line) else line[k:-1])
        r.append(same(p) and json.dumps(m.transcript_items(p)) == before)
    ok(all(r), "half a line: waits for its end", r.count(False))
    add(p, b"\n")
    ok(same(p) and "é" * 40 in m.transcript_items(p)[-1]["t"], "... and is there with its newline")

    # ── cut, replaced, rewritten in place, touched
    whole = open(p, "rb").read()
    os.truncate(p, len(whole) // 2)
    ok(same(p), "cut to half: read again")
    add(p, turn(300))
    ok(same(p), "... and goes on from there")
    with open(p + ".new", "wb") as f:
        f.write(whole + turn(301))
    os.replace(p + ".new", p)
    ok(same(p), "replaced by a longer file")
    with open(p, "r+b") as f:                            # the same inode, longer, other content
        f.truncate(0)
        f.write(b"".join(turn(i) for i in range(400, 700)))
    ok(os.path.getsize(p) > len(whole) and same(p), "rewritten in place, and longer")
    one = open(p, "rb").read()
    with open(p, "r+b") as f:
        f.write(one.replace(b"answer 5", b"ANSWER 5"))
    os.utime(p, (time.time() + 5,) * 2)
    ok(same(p) and "ANSWER 5" in json.dumps(m.transcript_items(p)), "rewritten to the same size")
    open(p, "wb").close()
    ok(same(p) and m.transcript_items(p) == [], "emptied")
    add(p, turn(701))
    ok(same(p) and m.transcript_items(p), "... and written again")

    # ── missing
    os.rename(p, p + ".away")
    try:
        m.transcript_items(p)
        ok(False, "a missing file is an error, as before")
    except OSError:
        ok(True, "a missing file is an error, as before")
    m.cop_transcript = lambda: None
    ok(m.cop_history() == [], "no transcript: no conversation")
    add(p, b"".join(turn(i) for i in range(710, 730)))
    ok(same(p), "back as another file")

    # ── the logs: the same as reading them whole, half a line and all
    def logs():
        a = json.dumps([m.cop_acts_recent(""), m.cop_acts_recent("other-1"), m.cop_log_tail(), m.cop_log_tail(3), m.cop_log_tail(50)])
        kept = dict(m._log_tails)
        m._log_tails.clear()
        b = json.dumps([m.cop_acts_load(cop=""), m.cop_acts_load(cop="other-1"), m.cop_log_tail(), m.cop_log_tail(3), m.cop_log_tail(50)])
        m._log_tails.clear()
        m._log_tails.update(kept)
        return a == b
    ok(logs(), "the logs' tails")
    r = []
    for i in range(1000, 1060):
        turn(i)
        r.append(logs())
        x = json.dumps({"t": i, "ev": "dismiss", "card": {"do": "x"}, "id": "h", "cop": ""}).encode()
        for f in (m.COP_LOG, m.COP_ACT_F):
            for y in (x[:9], x[9:], b"\n"):
                add(f, y)
                r.append(logs())
    ok(all(r), "... as they grow", r.count(False))
    for i in range(1700):
        turn(2000 + i)
    ok(logs(), "... by more than is kept")
    turn(3999)
    real, m._grown_mark = m._grown_mark, lambda *a: 1 / 0
    try:
        m.cop_log_tail()
    except ZeroDivisionError:
        pass
    m._grown_mark = real
    ok(logs(), "... after a read that failed half way")
    lines = open(m.COP_ACT_F).readlines()
    with open(m.COP_ACT_F + ".tmp", "w") as f:
        f.writelines(lines[len(lines) // 2:])
    os.replace(m.COP_ACT_F + ".tmp", m.COP_ACT_F)
    ok(logs(), "... and when baton halves one")
    os.remove(m.COP_ACT_F)
    ok(m.cop_acts_recent("") == [] and same(p), "... or it is gone")

    # ── many sessions: more than are kept; a copilot's own stays
    forget()
    ps = [f"{T}/s{i}.jsonl" for i in range(40)]
    for i, f in enumerate(ps):
        add(f, b"".join(turn(i * 50 + j, log=False) for j in range(6)))
    m.cop_transcript = lambda: p
    m.cop_history()
    [m.transcript_items(f) for f in ps]
    ok(len(m._hist_cache) <= 25 and p in m._hist_cache, "40 other sessions read: at most 24 are kept, the copilot's among them", len(m._hist_cache))
    data = turn(5000)
    add(p, data)
    with Count(p) as c:
        m.cop_history()
    ok(c.n < len(data) + 1024, "... and its next turn reads only the new end", (c.n, len(data)))
    r = []
    for _ in range(6):
        for f in ps:
            add(f, turn(R.randint(0, 99), log=False))
        for f in R.sample(ps, 40):
            r.append(same(f))
    ok(all(r), "40 sessions growing side by side: each as a full read", r.count(False))

    # ── real files, copied: grown in steps cut at any byte
    for n, src in enumerate(FILES):
        size, dst = os.path.getsize(src), f"{T}/real{n}.jsonl"
        steps = sorted(R.sample(range(size // 2, size), 6)) + [size]
        forget()
        r, at = [], 0
        with open(src, "rb") as a:
            for end in steps:
                with open(dst, "ab") as b:
                    while at < end:
                        x = a.read(min(1 << 22, end - at))
                        b.write(x)
                        at += len(x)
                r.append(same(dst))
        os.remove(dst)
        ok(all(r), f"real file {n + 1}, {size / 1e6:.1f} MB: {len(steps)} steps, each as a full read", r)
finally:
    shutil.rmtree(T, ignore_errors=True)
print("\nhistory tail: " + ("all passed" if not fails else f"{fails} failed"))
sys.exit(1 if fails else 0)
