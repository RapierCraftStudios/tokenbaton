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
    cp, b.capture_panes = b.capture_panes, lambda pids: {}
    slow = [dict(s.__dict__) for s in b.scan()]
    b.capture_panes = cp
    ok(len(fast) == N and fast == slow, f"scan: the same {len(fast)} sessions as with one capture per pane")
    ok(n <= 6, f"scan: {n} tmux calls for {N} panes")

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
