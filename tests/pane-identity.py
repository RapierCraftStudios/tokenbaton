#!/usr/bin/env python3
"""A session is its pane id AND its tmux server (bin/paneid.py): an id stored under an earlier server never means the new
session tmux gave the same number. The ledger, its CLI and every store of baton's, in memory (no tmux, no server).
The restart itself, on a real tmux: tests/tmux-restart/run.sh.          python3 tests/pane-identity.py"""
import importlib.machinery, importlib.util, json, os, shutil, sys, tempfile, time, types

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != HERE]       # tests/typing.py is not typing
T = tempfile.mkdtemp(prefix="pane-identity-")
os.environ.update(TOKENBATON_HOME=T + "/home", TOKENBATON_COPILOT_HOME=T + "/copilot", TOKENBATON_TMUX_SOCKET="pane-identity-none")
os.environ.pop("TOKENBATON_BOARD_TEST", None)
os.makedirs(T + "/home/copilot")


def load(name, f):
    L = importlib.machinery.SourceFileLoader(name, os.path.join(HERE, "..", "bin", f))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, L))
    L.exec_module(m)
    return m


fails = []


def ok(c, msg, why=""):
    print(("PASS " if c else "FAIL ") + msg + (f"  ({why})" if why and not c else ""))
    c or fails.append(msg)


now = time.time()
S0, S1, S2 = (f"{int(now) - d}:{p}" for d, p in ((90000, 11), (600, 22), (5, 33)))      # three servers, one after another
OLD = "@" + S1.split(":")[0]

# ── the ledger alone ──
A = load("asks", "tokenbaton-asks")
P = A.paneid
ok(P.retire("%6", S1) == "%6" + OLD and P.retire("session:%6", S1) == "session:%6" + OLD, "an id is stamped with its server")
ok(P.retire("%6" + OLD, S2) == "%6" + OLD, "a stamped id is never stamped again, nor turned back")
ok(P.retire("see %6 there", S1) == "see %6 there", "text that mentions a pane is left as written")
ok(P.show("%6" + OLD + " closed") == "%6 (gone) closed", "people read '%6 (gone)'")
ok(not P.live("%6" + OLD) and P.live("%6") and P.gone("%6" + OLD), "live and gone ids are told apart")

srv = [S1]
L = A.Ledger(T + "/ledger/asks.json")
L.server, L.names = lambda: srv[0], lambda s: ({"%6": "no-ms drain"}, S1)
live = {"%6", "%7"}
alive = lambda p: p in live
a1 = A.capture(L, "drain the no-milestone issues", {"kind": "session", "pid": "%6", "name": "no-ms drain"}, "%6", "alter-1")["id"]
A.apply(L, {"id": a1, "state": "waiting", "until": "time:+1h"}, "%6", alive)
a2 = A.capture(L, "watch the other one", {"kind": "copilot", "cop": ""}, "copilot")["id"]
A.apply(L, {"id": a2, "state": "waiting", "until": "idle:%7"}, "copilot", alive)
ok(L.load()["srv"] == S1 and L.get(a1)["holder"] == "%6", "the ledger records the server its ids belong to")
srv[0] = S2                                                        # tmux restarts; %6 and %7 are new sessions, alive
L.sync()
x = L.get(a1)
ok(x["holder"] == "%6" + OLD and x["where"]["pid"] == "%6" + OLD, "restart: the holder is the old %6, not the new one", x)
ok("held by %6 (gone)" in A.line_text(x), "the line shows its holder as gone", A.line_text(x))
w = A.tick(L, lambda k, key: {"state": "gone"} if k == "idle" and P.gone(key) else {"state": "busy"}, now, alive)
x = L.get(a1)
g = next(y for y in w if y["id"] == a1)
ok(x["holder"] == "copilot:alter-1" and g["holder"] == "copilot:alter-1" and g["cop"] == "alter-1", "its copilot has it and is woken", w)
ok("%6 “no-ms drain” is gone" in g["why"], "the wake says which session is gone", g["why"])
ok("its session %6 “no-ms drain” is gone" in A.line_text(x), "the line still says whose it was", A.line_text(x))
ok(x["state"] == "waiting", "and it keeps its wait")
ok(L.get(a2)["state"] == "doing", "a wait on the old %7 going idle is over: it is gone, whatever the new %7 does", L.get(a2))
r = A.apply(L, {"id": a1, "take": True}, "%6", alive)
ok(L.get(a1)["holder"] == "%6" and "gone" not in L.get(a1), "the new %6 can take the line itself; then it is its holder")
L.sync()
ok(L.get(a1)["holder"] == "%6", "the same server: nothing is retired")
srv[0] = ""
A.apply(L, {"id": a1, "note": "x"}, "%6", alive)
ok(L.get(a1)["holder"] == "%6" and L.load()["srv"] == S2, "tmux gives no answer: nothing is retired")

# a ledger from before servers were recorded, already mixing both (the live one on 2026-12-22)
t1 = P.start(S2)
mk = lambda i, h, hs, t=now - 80000, **kw: {"id": i, "words": i, "t": t, "where": {"kind": "session", "pid": h, "name": "n " + i}, "by": "owner",
                                    "cop": "", "holder": h, "hsince": hs, "state": "doing", "until": None, "proof": [], "note": "",
                                    "upd": hs, "upd_by": h, "hist": [], **kw}
M = A.Ledger(T + "/mixed/asks.json")
os.makedirs(T + "/mixed")
json.dump({"seq": 9, "seen": 0, "lines": [mk("a4", "%6", t1 - 50), mk("a5", "%5", t1 + 2), mk("a6", "copilot", t1 - 50)]}, open(M.path, "w"))
M.server, M.names = lambda: S2, lambda s: ({"%6": "no-ms drain"}, S1)
M.sync()
ok(M.get("a4")["holder"] == "%6" + OLD and M.get("a4")["hname"] == "no-ms drain", "migration: a holder from before the restart is gone", M.get("a4"))
ok(M.get("a5")["holder"] == "%5" and M.get("a5")["where"]["pid"].startswith("%5@"), "... one set since is kept; where it was asked is not", M.get("a5"))
ok(M.get("a6")["holder"] == "copilot", "... a copilot's line is as it was")
b = open(M.path).read()
M.sync()
ok(open(M.path).read() == b, "... once")

shutil.rmtree(T)
print(f"\n{len(fails)} failure(s)")
sys.exit(bool(fails))
