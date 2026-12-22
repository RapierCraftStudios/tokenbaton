#!/usr/bin/env python3
"""what a scan of every pane costs, and that it reads the same: captures come in batches, equal to one capture per pane; a
pane that is gone doesn't lose the others; Claude's session registry is parsed once per change; a pane's owner is found
without a tmux call. A tmux server of its own.   python3 tests/scan-cost.py"""
import importlib.machinery, importlib.util, json, os, shutil, subprocess, sys, tempfile, time

sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != os.path.dirname(os.path.abspath(__file__))]   # tests/typing.py is not typing: a crash here would exit 0
T, SOCK = tempfile.mkdtemp(prefix="scan-cost-"), f"scan-cost-{os.getpid()}"
os.environ.update(HOME=T, TOKENBATON_HOME=T + "/home", TOKENBATON_COPILOT_HOME=T + "/copilot", TOKENBATON_BOARD_TEST="1",
                  TOKENBATON_TMUX_SOCKET=SOCK)
os.environ.pop("TMUX", None)
os.environ.pop("TMUX_PANE", None)
REG = T + "/.claude/sessions"
os.makedirs(T + "/home")
os.makedirs(REG)
L = importlib.machinery.SourceFileLoader("bw", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "tokenbaton-board-web"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(m)
b, fails, N = m.board, [], 30


def ok(c, msg):
    print(("PASS " if c else "FAIL ") + msg)
    c or fails.append(msg)


calls, real = [], b.tmux
b.tmux = lambda *a: (calls.append(a), real(*a))[1]
try:
    for i in range(N):                     # colours, wide characters, blank lines inside and at the end, more than a screen
        sh = (f"printf '\\033[31mpane {i}\\033[0m\\n\\n❯ héllo 日本 ✢\\n'; seq {i * 9}; printf '\\n\\n'; exec sleep 300")
        subprocess.run(["tmux", "-L", SOCK, "-f", "/dev/null", "new-session" if i == 0 else "new-window", "-d", sh], check=True)
    ids = real("list-panes", "-a", "-F", "#{pane_id}").split()
    one = lambda p: real("capture-pane", "-p", "-e", "-S", "-120", "-t", p)
    for _ in range(100):
        if all("pane" in one(p) and "❯" in one(p) for p in ids):
            break
        time.sleep(0.1)
    time.sleep(0.5)
    norm = lambda s: s.rstrip("\n").split("\n")              # what scan() makes of a capture
    calls.clear()
    got = b.capture_panes(ids)
    ok(len(ids) == N and len(calls) == -(-N // b.CAP_BATCH), f"{N} panes read with {len(calls)} tmux calls")
    ok(all(norm(got[p]) == norm(one(p)) for p in ids), "each pane's text is what its own capture-pane gives")
    got = b.capture_panes(ids[:2] + ["%9999"] + ids[2:])
    ok("%9999" not in got and all(norm(got[p]) == norm(one(p)) for p in got) and set(ids[b.CAP_BATCH:]) <= set(got),
       "a pane that is gone: no text under a wrong pane, the other batches whole")

    # scan(): the same sessions whether the batch works or every pane falls back to its own capture
    hook = lambda p: open(os.path.join(b.PANES, p[1:]), "w").write(f"idle {int(time.time())} - {b.socket_path()}\n")
    os.makedirs(b.PANES, exist_ok=True)
    [hook(p) for p in ids]
    calls.clear()
    fast = [dict(s.__dict__) for s in b.scan()]
    n = len(calls)
    b._caps.clear()
    cp, b.capture_panes = b.capture_panes, lambda pids: {}
    slow = [dict(s.__dict__) for s in b.scan()]
    b.capture_panes = cp
    ok(len(fast) == N and fast == slow, f"scan: the same {len(fast)} sessions as with one capture per pane")
    ok(n <= 4, f"scan: {n} tmux calls for {N} panes")

    # panes nothing happened in aren't captured again, and whatever happens in one is seen at the next scan
    whole = lambda: (b._caps.clear(), [dict(s.__dict__) for s in b.scan()])[1]
    b.scan()
    time.sleep(1.2)
    b.scan()                                                  # its captures are later than any output's second
    calls.clear()
    again = [dict(s.__dict__) for s in b.scan()]
    ok(len(calls) == 1 and all(c.same for c in b._caps.values()), f"a scan with nothing new: {len(calls)} tmux call, no capture")
    ok(again == whole(), "... and the same sessions as a scan that reads everything")
    t = lambda *a: subprocess.run(["tmux", "-L", SOCK, *a], check=True, capture_output=True)
    tty = lambda p: real("display-message", "-p", "-t", p, "#{pane_tty}").strip()
    say = lambda p, x: open(tty(p), "w").write(x)
    steps = {"output in a hidden window": lambda: say(ids[4], "● new words\r\n❯ x\r\n"),
             "one character overwritten in place": lambda: say(ids[5], "\x1b7\x1b[1;1HZ\x1b8"),
             "a colour only": lambda: say(ids[6], "\x1b7\x1b[1;1H\x1b[2mZ\x1b[0m\x1b8"),
             "a narrower window": lambda: t("resize-window", "-t", ids[7], "-x", "9", "-y", "12"),
             "a reset screen": lambda: t("send-keys", "-R", "-t", ids[8]),
             "a cleared history": lambda: t("clear-history", "-t", ids[N - 1]),
             "a pane replaced by another program": lambda: t("respawn-pane", "-k", "-t", ids[9], "printf 'other\\n❯ y\\n'; exec sleep 300"),
             "a split": lambda: t("split-window", "-d", "-t", ids[10], "printf 'half\\n'; exec sleep 300"),
             "a closed pane": lambda: t("kill-pane", "-t", ids[11])}
    for name, do in steps.items():
        time.sleep(1.1)
        b.scan()
        do()
        time.sleep(0.4 if "pane" in name or "split" in name else 0.05)
        got = [dict(s.__dict__) for s in b.scan()]
        ok(got == whole(), f"seen at the next scan: {name}")
    miss = 0
    for i in range(25):                                       # output right around a capture, inside one second
        say(ids[12], f"tick {i}\r\n")
        b.scan()
        say(ids[12], f"tock {i}\r\n")
        time.sleep(0.03)
        miss += [s.body for s in b.scan() if s.id == ids[12]] != [s["body"] for s in whole() if s["id"] == ids[12]]
    ok(not miss, f"output in the same second as a capture is never missed ({miss} of 25)")
    b._caps[ids[13]].at -= b.CAP_AGE
    b.scan()
    ok(not b._caps[ids[13]].same, "a pane is read again after a minute whatever tmux says")

    # tmux cuts a row short when it takes too long: asked again, and never read as it is (a pid's first digits)
    good, tries = b.look(), []
    def cutter(times, tail):
        def f(*a):
            x = real(*a)
            tries.append(1)
            if a[0] != "list-sessions" or len(tries) > times:
                return x
            ls = x.split("\n")
            for kind in "PIC":
                for i in [i for i, l in enumerate(ls) if l.startswith(kind + "\t")][3:4]:
                    ls[i] = ls[i][:-tail]
            return "\n".join(ls)
        return f
    full = b.tmux
    for tail in (3, 5, 40):
        tries.clear()
        b.tmux = cutter(1, tail)
        ok(b.look() == good and len(tries) == 2, f"a row cut {tail} characters short is asked for again")
    tries.clear()
    b.tmux = cutter(99, 4)
    lk = b.look()
    p3 = good["P"][3][1]
    ok(len(tries) == 3 and [len(r) for r in lk["P"]].count(7) == len(good["P"]) - 1, "cut every time: that row is left out, the others stand")
    m.panes_info(good["I"])
    ok(m.panes_info(lk["I"]) == m.panes_info(good["I"]), "... and the snapshot keeps the pane's last folder and size")
    b.tmux = full

    # another tmux server than the one the stored pane ids belong to: nothing is read from it until baton says so
    asked, b.SRV_OK = [], lambda srv: (asked.append(srv), False)[1]
    held = b.scan()
    b.SRV_OK = None
    ok(held == [] and held.look is None and asked == [real("display-message", "-p", "#{start_time}:#{pid}").strip()], f"a new tmux server's panes wait for baton's word ({asked})")
    ok(len(b.scan()) > 0, "... and show at the next scan after it")

    # a pane without an agent: its processes are walked again only once something is printed in it
    bare = real("new-window", "-d", "-P", "-F", "#{pane_id}", "printf 'just a shell\\n'; exec sleep 300").strip()
    time.sleep(1.2)
    b.scan()
    time.sleep(1.1)
    walks, rc = [], b.runs_claude
    b.runs_claude = lambda p, *a: (walks.append(p), False)[1]
    b.scan()
    quiet = len(walks)
    b.scan()
    say(bare, "claude starts\r\n")
    time.sleep(0.05)
    b.runs_claude = lambda p, *a: True
    ok(any(s.id == bare for s in b.scan()), "an agent that starts in a plain shell shows at its first output")
    b.runs_claude = rc
    ok(quiet <= 1 and len(walks) == quiet, f"a quiet shell's processes aren't walked at every scan ({len(walks)})")
    ids = [p for p in ids if p not in (ids[11], ids[9])][:]
    N = len(ids)

    # the snapshot: the same text as serializing everything, from the scan's own look; the gzip body is plain gzip
    import gzip
    m.AUTOLABEL = False
    for k in range(3):
        ss = b.scan()
        calls.clear()
        frag = m._snap_build(ss, ss.look)
        ok(not calls, "the snapshot asks tmux nothing after the scan's look") if k == 0 else None
        ok(frag == json.dumps(m._snap_part(ss), ensure_ascii=False)[1:-1], f"the snapshot's text is the plain serialization ({k + 1})")
        say(ids[1], f"more {k}\r\n")
        time.sleep(0.05)
    items = [{"id": f"%{i}", "text": "é words " * (i % 90)} for i in range(400)]
    for k in range(6):
        items.insert(k * 37, {"id": f"new{k}", "text": "x" * 300})
        raw = json.dumps({"now": k, "a": items}, ensure_ascii=False).encode()
        had = set(m._gz_was)
        z = m._gz(raw)
        good = gzip.decompress(z) == raw and subprocess.run(["gzip", "-dc"], input=z, capture_output=True).stdout == raw
    ok(good and len(z) < 1.3 * len(gzip.compress(raw, 5)), "the pieced gzip body unpacks to the body, at about the size")
    ok(len(m._gz_was) > 5 and len(set(m._gz_was) - had) <= 3, f"one more item: {len(set(m._gz_was) - had)} of {len(m._gz_was)} pieces compressed again")
    ok(gzip.decompress(m._gz(b"{}")) == b"{}", "a body with nothing to cut")

    # the registry
    ps = dict(l.split() for l in real("list-panes", "-a", "-F", "#{pane_id} #{pane_pid}").splitlines())
    put = lambda proc, pane, sid: json.dump({"tmux": f"0:@1.{pane}", "sessionId": sid, "updatedAt": 1}, open(f"{REG}/{proc}.json", "w"))
    for i, p in enumerate(ids):
        put(ps[p], p, f"sid-{i}")
    open(f"{REG}/1.json", "w").write('{"half')
    loads, jl = [], m.json.load
    m._cache = b.scan()
    m.json.load = lambda f, **k: (loads.append(1), jl(f, **k))[1]
    calls.clear()
    ok([m.session_id_for(p) for p in ids] == [f"sid-{i}" for i in range(N)], "every pane finds its session")
    ok(len(loads) == N + 1, f"{N + 1} registry files parsed once each for {N} panes ({len(loads)} parses)")
    ok(not calls, f"no tmux call to find who owns a pane ({len(calls)})")
    put(ps[ids[3]], ids[3], "sid-new-one")
    ok(m.session_id_for(ids[3]) == "sid-new-one" and len(loads) == N + 2, "a changed file is read again, only that one")
    os.remove(f"{REG}/{ps[ids[4]]}.json")
    ok(m.session_id_for(ids[4]) is None and f"{ps[ids[4]]}.json" not in m._sreg, "a removed file is forgotten")
    put(ps[ids[5]], ids[6], "sid-wrong")
    os.remove(f"{REG}/{ps[ids[6]]}.json")
    ok(m.session_id_for(ids[6]) is None, "a process of another pane never owns this one")
    next(s for s in m._cache if s.id == ids[7]).ppid = "1"
    calls.clear()
    ok(m.session_id_for(ids[7]) == "sid-7" and calls, "the last scan's pane process is outdated (respawned): tmux is asked")
    m.json.load = jl
finally:
    subprocess.run(["tmux", "-L", SOCK, "kill-server"], capture_output=True)
    shutil.rmtree(T, ignore_errors=True)
print("\n" + ("ALL PASS" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
