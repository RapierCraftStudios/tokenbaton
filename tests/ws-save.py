#!/usr/bin/env python3
"""the shared layout (baton-ws.json) saved by many devices at once: no save fails, the file is always whole JSON, every
replaced layout is kept once in the history, no tmp file is left. No server.   python3 tests/ws-save.py"""
import importlib.machinery, importlib.util, json, os, shutil, sys, tempfile, threading

sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != os.path.dirname(os.path.abspath(__file__))]   # tests/typing.py is not typing: a crash here would exit 0
T = tempfile.mkdtemp(prefix="ws-save-")
os.environ.update(TOKENBATON_HOME=T + "/home", TOKENBATON_COPILOT_HOME=T + "/copilot", TOKENBATON_BOARD_TEST="1",
                  TOKENBATON_TMUX_SOCKET="ws-save-none")
os.makedirs(T + "/home", exist_ok=True)
L = importlib.machinery.SourceFileLoader("bw", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "tokenbaton-board-web"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(m)
fails = []


def ok(c, msg):
    print(("PASS " if c else "FAIL ") + msg)
    c or fails.append(msg)


N, EACH = 12, 25
errs, torn, stop, gate = [], [], threading.Event(), threading.Barrier(N)


def save(i):
    gate.wait()
    for n in range(EACH):
        try:
            m.ws_save({"tabs": [f"{i}-{n}"] * 200}, f"dev{i}")
        except Exception as ex:
            errs.append(repr(ex))


def read():
    while not stop.is_set():
        try:
            with open(m.WS_F) as f:
                json.load(f)
        except FileNotFoundError:
            pass
        except ValueError as ex:
            torn.append(repr(ex))


rd = threading.Thread(target=read)
rd.start()
ts = [threading.Thread(target=save, args=(i,)) for i in range(N)]
[t.start() for t in ts]
[t.join() for t in ts]
stop.set()
rd.join()
ok(not errs, f"{N * EACH} concurrent saves, none failed {errs[:2]}")
ok(not torn, f"a reader never sees half a file {torn[:2]}")
last = json.load(open(m.WS_F))
hist = [json.loads(x) for x in open(m.WS_HIST)]
seen = [h["ws"]["tabs"][0] for h in hist + [last]]
ok(len(seen) == N * EACH and len(set(seen)) == N * EACH, "every layout is in the history once, or is the current one")
stamps = [h["t"] for h in hist + [last]]
ok(stamps == sorted(stamps), "history in the order saved")
before = open(m.WS_F).read()
try:
    m.ws_save({"bad": object()})
    ok(False, "a layout that can't be written raises")
except TypeError:
    ok(open(m.WS_F).read() == before, "a failed save leaves the layout as it was")
left = [x for x in os.listdir(T + "/home") if x.endswith(".tmp")]
ok(not left, f"no tmp file left {left}")
shutil.rmtree(T, ignore_errors=True)
print("\n" + ("ALL PASS" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
