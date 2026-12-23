#!/usr/bin/env python3
"""a learned card its busy session held runs once the session is free (2026-12-23: a card held at 19:21 with 'session is on
   a prompt' read 'taken' at every later sweep and never ran; one still waiting 15 min after it was proposed was dropped).
   The real decision store, sweep and run path on a clock the test moves; only the terminal is a stand-in.
   nice -n19 python3 tests/learned-retry.py"""
import importlib.machinery, importlib.util, datetime, json, os, shutil, subprocess, sys, tempfile, time, types

T = tempfile.mkdtemp(prefix="baton-learned-retry-")
os.environ.update(TOKENBATON_HOME=os.path.join(T, "home"), TOKENBATON_TMUX_SOCKET="learned-retry-none")   # never the real state dir
os.environ.pop("TOKENBATON_BOARD_TEST", None)
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail != "" and not cond else ""), flush=True)
    fails += not cond


class Clock:
    """the time module, with a clock the test can move on"""
    off = 0.0

    def time(self):
        return time.time() + self.off

    def __getattr__(self, k):
        return getattr(time, k)


clock = bw.time = Clock()

# ── a git checkout with a remote, for the exit cards ──
REMOTE, WORK = os.path.join(T, "remote.git"), os.path.join(T, "work")


def git(*a):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a], check=True, capture_output=True)


git("init", "-q", "--bare", REMOTE)
git("init", "-q", "-b", "main", WORK)
open(os.path.join(WORK, "f"), "w").write("x")
git("-C", WORK, "add", "-A"); git("-C", WORK, "commit", "-qm", "one"); git("-C", WORK, "remote", "add", "origin", REMOTE)
git("-C", WORK, "push", "-q", "origin", "HEAD:main")

# ── sessions, the terminal, the settings ──
SS = {}


def sess(pid, state="idle", body=("all tests pass",)):
    SS[pid] = types.SimpleNamespace(id=pid, state=state, draft="", since=datetime.datetime.now(), title=pid, body=list(body),
                                    suggest="", harness="claude")
    bw._cache = list(SS.values())
    return SS[pid]


bw.find = lambda pid: SS.get(pid)
bw.sessions = lambda fresh=False: list(SS.values())
bw.sessions_stale = lambda: None
bw.panes_info = lambda: {p: {"cwd": WORK} for p in SS}
bw.dec_panes_gone = lambda pids: {p for p in pids if p not in SS}
bw.cop_task_add = lambda *a, **k: None
bw.auto_quiet = lambda st=None: False
typed, lines = [], []
bw.type_text = lambda s, text, enter=True, **k: typed.append((s.id, text))
bw.learn_tick_log = lambda now, line: lines.append(line)
os.makedirs(bw.COP_DIR, exist_ok=True)


def learned(*cards):
    """every class of these cards learned from 10 as-is answers"""
    bw._learn["events"] = [(1000.0 + i, bw.learn_class(c), "as-is") for c in cards for i in range(10)]
    bw._learn["events"].sort(key=lambda e: e[0])
    bw.learn_update()


n_ = [0]


def propose(c):
    """the copilot proposes a card now; its id in the store"""
    n_[0] += 1
    c = {**c, "why": c.get("why") or f"reason {n_[0]}", "cid": f"t{n_[0]}.0"}
    bw.cop_log(ev="turn", t=clock.time(), msg="m", answer="a", actions=[c])
    bw._dec_cache["key"] = None
    it = next((x for x in bw.decisions_build()["items"] if x["kind"] == "approval" and x["card"].get("cid") == c["cid"]), None)
    assert it, f"not in the tray: {c}"
    return it["id"]


def tick(secs, step=30):
    """the server's loop for this long: a sweep, then what is due runs"""
    end = clock.time() + secs
    while clock.time() < end:
        clock.off += step
        bw._dec_cache["key"] = None
        bw.learn_sweep()
        bw.auto_execute()


def pending(iid):
    bw._dec_cache["key"] = None
    return next((x for x in bw.decisions_build()["items"] if x.get("id") == iid and not x.get("retired")), None)


queued = lambda iid: [a for w in bw.auto_feed()["wakes"] for a in w.get("actions", []) if a.get("dec") == iid and a.get("auto") == "queued"]
sent = lambda pid: [t for p, t in typed if p == pid]
SEND = lambda pid, text="add a unit test for the parser": {"do": "send", "to": pid, "text": text}
EXIT = lambda pid: {"do": "exit", "to": pid}
learned(SEND("%1"), EXIT("%1"))
assert len(bw._learn["promoted"]) == 2, bw._learn["promoted"]

# ── 1) free: runs after the undo window, once ──
sess("%1")
propose(SEND("%1"))
tick(300)
check("a free session: the card runs, once", len(sent("%1")) == 1, typed)

# ── 2) busy, then free: runs once ──
for pid, state in (("%2", "busy"), ("%3", "ask"), ("%4", "job")):
    sess(pid, state)
    iid = propose(SEND(pid))
    tick(300)
    check(f"{state}: held, still in the tray, nothing queued", not sent(pid) and pending(iid) and not queued(iid), lines[-1])
    check(f"{state}: the log says it waits, and why", f"waits for its session ({bw.SEND_BUSY[state]})" in lines[-1], lines[-1])
    SS[pid].state = "idle"
    tick(30)
    check(f"{state}, then free: queued with a 60 s undo window", len(queued(iid)) == 1 and queued(iid)[0]["aa"]["wait"] == 60 and not sent(pid), (queued(iid), typed))
    tick(600)
    check(f"{state}, then free: ran once", len(sent(pid)) == 1 and not pending(iid), sent(pid))

# ── 3) it got busy during the undo window (the 19:21 case): held, back in the tray, then runs once ──
sess("%5")
iid = propose(SEND("%5"))
tick(120)
check("queued while its session was free", len(queued(iid)) == 1, lines[-1])
SS["%5"].state = "job"
tick(90)
check("busy when its undo window ended: held and back in the tray", not sent("%5") and pending(iid) and not queued(iid), lines[-1])
check("…it waits, it isn't 'taken'", "waits for its session" in lines[-1] and "taken" not in lines[-1], lines[-1])
tick(3600)
SS["%5"].state = "idle"
tick(600)
check("free an hour later: ran once", len(sent("%5")) == 1 and not pending(iid), sent("%5"))

# ── 4) past its 15 min window ──
sess("%6", "busy")
iid = propose(SEND("%6"))
tick(2 * 3600)
bw._learn["waits"] = {}
bw.learn_load()                                    # a restart in between: the wait is on disk
learned(SEND("%1"), EXIT("%1"))
SS["%6"].state = "idle"
tick(300)
check("busy for two hours (and over a restart), then free: ran once", len(sent("%6")) == 1, (sent("%6"), lines[-1]))
sess("%7")
bw._learn["promoted"] = {}                         # the class isn't learned yet
iid = propose(SEND("%7"))
tick(1200)
learned(SEND("%1"), EXIT("%1"))
tick(300)
check("a free session's card older than 15 min is still never run by a class learned later", not sent("%7") and pending(iid), typed)
sess("%8", "busy")
bw._learn["promoted"] = {}
iid = propose(SEND("%8"))
tick(1200)
learned(SEND("%1"), EXIT("%1"))
tick(60)
SS["%8"].state = "idle"
tick(300)
check("…nor a busy session's", not sent("%8") and pending(iid), typed)

# ── 5) the safety rules hold while it waits and after ──
sess("%9", "busy")
iid = propose(SEND("%9", "Push one commit to origin main"))
tick(300)
SS["%9"].state = "idle"
tick(300)
check("a risky card stays held once its session is free", not sent("%9") and pending(iid) and "always asks: merge to main" in lines[-1], lines[-1])
check("…and never counted as waiting", iid not in bw._learn["waits"], bw._learn["waits"])
sess("%10", "busy")
iid = propose(SEND("%10"))
tick(300)
SS["%10"].body, SS["%10"].state = ["running the deploy to production"], "idle"
tick(600)
check("its session turned to something risky while it waited: held", not sent("%10") and pending(iid) and "flagged risky" in lines[-1], lines[-1])
sess("%11", "busy")
iid = propose(SEND("%11"))
tick(300)
bw.learn_demote_now({"ev": "dismiss", "card": SEND("%1")})
SS["%11"].state = "idle"
tick(300)
check("its class demoted by a dismissal while it waited: held", not sent("%11") and pending(iid) and "not learned" in lines[-1], lines[-1])
learned(SEND("%1"), EXIT("%1"))
sess("%12", "busy")
iid = propose(SEND("%12"))
tick(60)
SS["%12"].state = "idle"
tick(60)
w = next(w for w in bw.auto_feed()["wakes"] if any(a.get("dec") == iid for a in w["actions"]))
check("undone in its undo window…", bw.auto_undo(w["id"], 0))
tick(600)
check("…it never runs", not sent("%12"), sent("%12"))
bw._learn["events"] = []; learned(SEND("%1"), EXIT("%1"))

# ── 6) exit cards: git is looked at when it runs ──
sess("%20", "busy")
iid = propose(EXIT("%20"))
tick(3600)
check("exit, busy session: waits", "waits for its session" in lines[-1] and not sent("%20"), lines[-1])
SS["%20"].state = "idle"
tick(30)
check("exit, free after an hour: queued", len(queued(iid)) == 1, lines[-1])
open(os.path.join(WORK, "f"), "a").write("y")      # not committed: changed after it was queued
tick(120)
check("exit: uncommitted changes when it would run: not ended", not sent("%20") and not queued(iid), typed)
git("-C", WORK, "checkout", "-q", "--", "f")
bw._exit_git.clear()
sess("%21", "busy")
iid = propose(EXIT("%21"))
tick(1800)
SS["%21"].state = "idle"
tick(300)
check("exit, clean and pushed once free: ended, once", len(sent("%21")) == 1, (typed, lines[-1]))
sess("%22", "busy")
iid = propose(EXIT("%22"))
clock.off += 5
bw._touch["%22"] = clock.time()                    # the owner gave it more work
tick(1800)
SS["%22"].state = "idle"
tick(300)
check("exit, the owner typed into the session since: not ended an hour later", not sent("%22"), typed)

check("nothing ran twice", len(typed) == len(set(typed)), typed)
shutil.rmtree(T, ignore_errors=True)
print("learned retry: all passed" if not fails else f"learned retry: {fails} failed")
sys.exit(1 if fails else 0)
