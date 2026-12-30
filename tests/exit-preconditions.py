#!/usr/bin/env python3
"""Exit cards and their preconditions (owner's report 2026-12-16: an exit card for a session in ~/Projects or a dirty main
checkout sat in the Decisions tray as if waiting, and the copilot kept proposing it). On real git repos in a temp dir:
a worktree and a main checkout, clean and pushed, may end by itself; uncommitted, untracked, unpushed and a folder outside git
block the card at once, with the reason (these sessions' start isn't known, so everything counts: tests/exit-relaxed.py
has the rules by start); a busy session or text in its box only waits. Then the accounting: a blocked
card is out of the tray's count and approve-all, the learner holds it and never counts it (not 'ignored', its
dismissal no 'no'), the auto-mode 'cards waiting on you' badge skips it, and ACTIONS / DECISION CHANGES tell the
copilot BLOCKED with the reason. The git look never runs on the request path: a cached answer comes back at once.
   python3 tests/exit-preconditions.py"""
import datetime, importlib.machinery, importlib.util, json, os, re, subprocess, sys, tempfile, time, types

T = tempfile.mkdtemp(prefix="baton-exitpre-test-")
os.environ.update(TOKENBATON_HOME=os.path.join(T, "home"), TOKENBATON_TMUX_SOCKET="exitpre-none-%d" % os.getpid(),
                  TOKENBATON_BOARD_AUTOLABEL="0")
os.environ.pop("TMUX", None)
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]   # tests/typing.py must not stand in for typing
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else "")); fails += not cond


def git(d, *a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main", "-C", d, *a],
                          check=True, capture_output=True, text=True).stdout.strip()


# ── repos: a bare remote, a main checkout cloned from it, a worktree on a pushed branch, and a plain folder ──
R = os.path.join(T, "remote.git"); os.makedirs(R); git(R, "init", "-q", "--bare")
MAIN = os.path.join(T, "proj"); subprocess.run(["git", "clone", "-q", R, MAIN], check=True, capture_output=True)
open(os.path.join(MAIN, "f"), "w").write("x"); git(MAIN, "add", "-A"); git(MAIN, "commit", "-qm", "c"); git(MAIN, "push", "-q", "origin", "HEAD:main")
WT = os.path.join(T, "proj-wt", "lane"); git(MAIN, "worktree", "add", "-q", "-b", "lane", WT); git(WT, "push", "-q", "origin", "lane")
PLAIN = os.path.join(T, "Projects"); os.makedirs(PLAIN)
SUB = os.path.join(MAIN, "sub"); os.makedirs(SUB); open(os.path.join(SUB, ".keep"), "w").write("")
git(MAIN, "add", "-A"); git(MAIN, "commit", "-qm", "sub"); git(MAIN, "push", "-q", "origin", "HEAD:main")

# ── the precondition on its own (exit_git_why) ──
check("worktree, clean and pushed: may end", bw.exit_git_why(WT) == "", bw.exit_git_why(WT))
check("main checkout, clean and pushed: may end", bw.exit_git_why(MAIN) == "", bw.exit_git_why(MAIN))
check("a subfolder of a clean main checkout: may end", bw.exit_git_why(SUB) == "", bw.exit_git_why(SUB))
check("a folder outside git: 'not a git checkout: use archive instead'", bw.exit_git_why(PLAIN) == "not a git checkout: use archive instead", bw.exit_git_why(PLAIN))
check("a folder that doesn't exist: may end (nothing is left there)", bw.exit_git_why(os.path.join(T, "nope")) == "")
open(os.path.join(MAIN, "new.txt"), "w").write("u")
check("main checkout, untracked file: 'untracked files'", bw.exit_git_why(MAIN) == "untracked files", bw.exit_git_why(MAIN))
open(os.path.join(MAIN, "f"), "a").write("y")
check("main checkout, tracked change: 'uncommitted changes' (wins over untracked)", bw.exit_git_why(MAIN) == "uncommitted changes", bw.exit_git_why(MAIN))
git(MAIN, "checkout", "-q", "--", "f"); os.remove(os.path.join(MAIN, "new.txt"))
open(os.path.join(WT, "g"), "w").write("z"); git(WT, "add", "-A"); git(WT, "commit", "-qm", "local")
check("worktree, a commit not on any remote: '1 unpushed commit'", bw.exit_git_why(WT) == "1 unpushed commit", bw.exit_git_why(WT))
open(os.path.join(WT, "g"), "a").write("more")
check("worktree, both: 'uncommitted changes, 1 unpushed commit'", bw.exit_git_why(WT) == "uncommitted changes, 1 unpushed commit", bw.exit_git_why(WT))
git(WT, "checkout", "-q", "--", "g"); git(WT, "push", "-q", "origin", "lane")
check("pushed again: may end", bw.exit_git_why(WT) == "", bw.exit_git_why(WT))


# ── sessions: stand-ins on those folders ──
def S(pid, state="idle", draft=""):
    return types.SimpleNamespace(id=pid, state=state, draft=draft, since=datetime.datetime.now(), title=pid, body=[],
                                 suggest="", harness="claude")


CWD = {"%1": WT, "%2": MAIN, "%3": PLAIN, "%4": MAIN, "%5": WT, "%6": WT}
SS = {"%1": S("%1"), "%2": S("%2"), "%3": S("%3"), "%4": S("%4"), "%5": S("%5", "busy"), "%6": S("%6", "idle", "half typed")}
bw.panes_info = lambda: {p: {"cwd": d} for p, d in CWD.items()}
bw._cache = list(SS.values())
bw.sessions = lambda fresh=False: bw._cache
bw.find = lambda pid: SS.get(pid)
bw.dec_panes_gone = lambda pids: {p for p in pids if p not in SS}
typed = []
bw.type_text = lambda s, text, enter, hold=False: typed.append((s.id, text))
bw.sessions_stale = lambda: None
bw.exit_ended = lambda pid: None                   # seeing the session end: tests/exit-click.py, tests/winboard.py
os.makedirs(bw.COP_DIR, exist_ok=True)

check("busy session: transient 'it is working'", bw.exit_transient("%5", SS["%5"]) == "it is working")
check("text in its box: transient 'its input box has text'", bw.exit_transient("%6", SS["%6"]) == "its input box has text")
check("exit_block (the run check): busy first, before git", bw.exit_block("%5", SS["%5"]) == "it is working")
check("exit_block: a clean main checkout may end", bw.exit_block("%2", SS["%2"]) == "", bw.exit_block("%2", SS["%2"]))
check("exit_block: ~/Projects-like folder refused without a click", bw.exit_block("%3", SS["%3"]) == bw.EXIT_NOT_GIT)


# ── proposed: what stays in the folder is said and blocks nothing, transient reasons wait ──
def propose(pid, why="done"):
    return bw.cop_card({"do": "exit", "to": pid, "why": why}, SS)


c = propose("%2")
check("proposed for a clean main checkout: neither blocked nor invalid", c and not c.get("blocked") and not c.get("invalid") and not c.get("waits"), c)
c = propose("%1")
check("proposed for a clean pushed worktree: runnable", c and not c.get("blocked") and not c.get("invalid"), c)
c = propose("%3")
check("proposed for a folder outside git: said, neither blocked nor invalid", c.get("leaves") == "not a git checkout; everything stays in the folder" and not c.get("blocked") and not c.get("invalid"), c)
c = propose("%5")
check("proposed for a busy session: waits (no blocked, no invalid)", c.get("waits") == "it is working" and not c.get("blocked") and not c.get("invalid"), c)
c = propose("%6")
check("proposed with text in its box: waits", c.get("waits") == "its input box has text" and not c.get("blocked") and not c.get("invalid"), c)
open(os.path.join(MAIN, "dirty"), "w").write("d")
bw._exit_git.clear()
c = propose("%4")
check("proposed for a main checkout with an untracked file: said, not blocked", c.get("leaves") == "1 file not committed; everything stays in the folder" and not c.get("blocked"), c)
os.remove(os.path.join(MAIN, "dirty"))

# ── the cache: never git on the caller's thread when asked not to wait ──
bw._exit_git.clear()
t0 = time.time(); first = bw.exit_git(MAIN); took = time.time() - t0
check("an unknown folder: None at once (looked up in the background)", first is None and took < 0.05, (first, took))
for _ in range(100):
    if bw.exit_git(MAIN) is not None:
        break
    time.sleep(0.02)
check("…the background look lands in the cache", bw.exit_git(MAIN) == "", bw.exit_git(MAIN))
t0 = time.time()
for _ in range(1000):
    bw.exit_git(MAIN)
per = (time.time() - t0) / 1000
check("a cached answer costs well under a millisecond", per < 0.001, per)
v0 = bw._exit_git_v[0]
open(os.path.join(MAIN, "dirty"), "w").write("d")
check("the run check sees a change at once and bumps the tray's version", bw.exit_block("%2", SS["%2"]) == "untracked files" and bw._exit_git_v[0] > v0)
check("…and the cache now says so too", bw.exit_git(MAIN) == "untracked files")
try:
    bw.exit_session("%2"); check("exit_session without a click on a dirty checkout raises", False)
except ValueError as ex:
    check("exit_session on a dirty checkout raises 'not ending it: untracked files'", str(ex) == "not ending it: untracked files" and not typed, (str(ex), typed))
os.remove(os.path.join(MAIN, "dirty"))
check("exit_session on a clean main checkout sends /exit", bw.exit_session("%2") == "ended" and typed == [("%2", "/exit")], typed)
typed.clear()


# ── the tray: a card says what stays in the folder, and counts; the learner holds it back from running by itself ──
def turn(t, acts):
    for i, c in enumerate(acts):
        c.setdefault("cid", f"{int(t * 1000) % 10 ** 9:x}.{i}")
    bw.dec_raise_turn(t, acts)
    bw.cop_log(ev="turn", t=t, msg="m", answer="a", actions=acts)
    return acts


bw.dec_migrate(); bw.dec_log_follow()
bw._exit_git.clear()
for d in (WT, MAIN, PLAIN):                       # warm the cache, as a proposal does
    bw.exit_git(d, wait=5)
now = time.time()
A = turn(now - 20, [propose("%3", "update codex done"), propose("%1", "lane shipped"), propose("%5", "busy lane done")])
check("every card is raised in the store (so a re-proposal supersedes it)", all(x.get("item") for x in A), A)
d = bw.decisions_build()
ex = {x["to"]: x for x in d["items"] if x["kind"] == "approval"}
check("tray: the ~/Projects card says so and isn't blocked", ex.get("%3", {}).get("leaves", "").startswith("not a git checkout;") and not ex["%3"].get("blocked"), ex.get("%3"))
check("tray: the clean worktree card has nothing to say", "%1" in ex and not ex["%1"].get("leaves"), ex.get("%1"))
check("tray: the busy session's card waits", ex.get("%5", {}).get("waits", "").startswith("it is working: once you approve"), ex.get("%5"))
check("tray count: all three are yours to decide", d["n"] == 3, d["n"])

# the folder becomes dirty after the card was proposed: the tray marks it at its next build (cache only)
open(os.path.join(WT, "late"), "w").write("l")
bw.exit_git(WT, wait=0)                            # fresh in the cache: no look yet
bw._exit_git[WT]["t"] = 0                          # stale: the next tray build looks again, in the background
t0 = time.time(); d = bw.decisions_build(); took = time.time() - t0
check("tray build with a stale git look doesn't wait for git", took < 0.5, took)
for _ in range(100):
    if bw.exit_git(WT) == "untracked files":
        break
    time.sleep(0.02)
d = bw.decisions_build()
ex = {x["to"]: x for x in d["items"] if x["kind"] == "approval"}
check("…after the background look, the worktree card says '1 file not committed'", ex["%1"].get("leaves") == "1 file not committed; everything stays in the folder", ex["%1"])
check("…and still counts, as does the busy one in that worktree", d["n"] == 3 and "1 file" in ex["%5"].get("leaves", ""), (d["n"], ex["%5"]))
t0 = time.time()
for _ in range(20):
    bw._dec_cache["key"] = None; bw.decisions_build()
check("a full tray rebuild stays fast (< 100 ms)", (time.time() - t0) / 20 < 0.1, (time.time() - t0) / 20)
os.remove(os.path.join(WT, "late")); bw._exit_git[WT]["t"] = 0; bw.exit_git(WT, wait=5)
d = bw.decisions_build()
ex = {x["to"]: x for x in d["items"] if x["kind"] == "approval"}
check("cleaned up: it has nothing to say any more", not ex["%1"].get("leaves") and d["n"] == 3, (ex["%1"], d["n"]))

# nothing else changes: the tray still looks again once the look is stale, not only at its next build (a minute away)
open(os.path.join(WT, "late"), "w").write("l"); bw._exit_git[WT]["t"] = 0
for _ in range(150):
    ex = {x["to"]: x for x in bw.decisions_build()["items"] if x["kind"] == "approval"}
    if ex["%1"].get("leaves"):
        break
    time.sleep(0.02)
check("a quiet tray says within seconds that the folder changed", ex["%1"].get("leaves") == "1 file not committed; everything stays in the folder", ex["%1"])
os.remove(os.path.join(WT, "late")); bw._exit_git[WT]["t"] = 0; bw.exit_git(WT, wait=5)

# learner: never runs one by itself that the strict check refuses
held = []
bw.learn_tick_log = lambda now, line: held.append(line)
bw._learn["promoted"] = {"exit": {"on": True}}
bw.learn_is = lambda c, grp=None: ("exit", {"on": True})
bw.learn_wait = lambda: 0.0
bw.aa_settings = lambda new=None: {"on": True, "types": {}}
bw.auto_settings = lambda new=None: {"paused": False, "wake": True, "scale": 1.0}
bw.auto_quiet = lambda st=None: False
qd = []
bw.learn_queue = lambda it, c, cls, x, now: qd.append(c.get("to"))
bw.learn_block = lambda c, s=None, meta=None, pid="": ""
try:
    bw.learn_sweep(time.time())
except Exception as ex_:
    held.append(f"error {ex_!r}")
check("learner: that card is held with its reason, never queued", "%3" not in qd and any("yours to click: not a git checkout" in l for l in held), (qd, held[-1:] if held else held))

# ACTIONS and DECISION CHANGES tell the copilot
sec = bw.cop_actions_section()
check("ACTIONS: the user's click ends it, and what its card says", re.search(r"exit → %3.*the user's click ends it \(its card says: not a git checkout; everything stays", sec) and "BLOCKED" not in sec, sec)
inv = {"do": "send", "to": "%1", "text": "", "why": "x", "invalid": "empty prompt", "cid": "inv.0"}
bw.cop_log(ev="turn", t=now - 10, msg="m", answer="a", actions=[inv])
sec = bw.cop_actions_section()
check("ACTIONS: an invalid card says couldn't run, never 'pending in the owner's Decisions tray'",
      re.search(r"couldn't run: empty prompt \(never in the owner's Decisions tray\)", sec), sec)

# the learner's history: a card blocked before 2026-12-30 is nobody's answer
blk = next(a for a in A if a["to"] == "%3")
old = dict(blk); old.pop("item", None); old.pop("cid", None)
bw.cop_log(ev="turn", t=time.time() - 7200, msg="m", answer="a", actions=[{**old, "why": "an old blocked one", "blocked": bw.EXIT_NOT_GIT}])
bw._aa_cache["types"] = (None, 0)
hist = bw.aa_history()
check("history: a card blocked when proposed is never 'ignored'", not any(c.get("why") == "an old blocked one" for _, c, _o in hist), hist[-3:])
late = {"do": "exit", "to": "%1", "why": "blocked later", "cid": "late.0"}
bw.cop_log(ev="turn", t=time.time() - 7200, msg="m", answer="a", actions=[late])
bw.cop_log(ev="blocked", cop="", item="c:x", cid=list(bw._card_id(late)), reason="untracked files")
check("history: a card blocked later (logged by the tray) is never 'ignored'", not any(c.get("why") == "blocked later" for _, c, _o in bw.aa_history()))
check("learner: dismissing a blocked card is no 'no' to the exit class", bw.learn_outcome({"ev": "dismiss", "card": {**blk, "blocked": "x"}}) is None)
check("learner: dismissing a runnable exit card still counts", bw.learn_outcome({"ev": "dismiss", "card": {"do": "exit", "to": "%1"}}) is not None)
x3 = next(x for x in bw.decisions_build()["items"] if x.get("to") == "%3")
bw.decisions_act("dismiss", x3["id"])
dl = [json.loads(l) for l in open(bw.COP_LOG) if '"dismiss"' in l]
check("tray dismiss of a card that could have been clicked is a plain no", dl and "blocked" not in dl[-1]["card"], dl[-1:])

# the auto-mode badge ('cards waiting on you'): invalid and blocked cards wait on nobody
feed = {"wakes": [{"t": time.time() - 900, "id": 1, "actions": [
    {"do": "exit", "to": "%3", "auto": "needs you", "blocked": bw.EXIT_NOT_GIT},
    {"do": "exit", "to": "%2", "auto": "needs you", "invalid": "can't end it now: uncommitted changes"},
    {"do": "exit", "to": "%1", "auto": "needs you"}]}]}
check("auto-mode stale count: only the card that really waits on you", bw.auto_stale_cards(feed, st={"scale": 1.0}) == 1,
      bw.auto_stale_cards(feed, st={"scale": 1.0}))

P = " ".join(bw.COP_SYSTEM.split())
check("the copilot's prompt: the click is enough, nothing is deleted, stricter without it", all(x in P for x in (
      "The user's own click on the card is enough", "/exit deletes nothing", "everything stays in the folder", "Without the user's click", "a new one for the same session replaces it"))
      and "propose archive instead" not in P)

print(); print("all passed" if not fails else f"{fails} failed"); sys.exit(1 if fails else 0)
