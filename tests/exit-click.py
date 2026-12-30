#!/usr/bin/env python3
"""An exit card the owner clicks (2026-12-30: six of seven were blocked for good by 'uncommitted changes' or 'N unpushed
commits'). The click is enough whatever the folder holds, and the card says in one line what stays there; without it the
strict check is as before. A session at work, on its own job, on a prompt or with typed text is refused either way, looked at
again right before /exit. Afterwards the session must really have ended, tokenbaton's prompt gets its q, and nothing is
deleted. Real git repos in a temp dir, stand-in sessions.   python3 tests/exit-click.py   (also on Windows: py -3)"""
import datetime, importlib.machinery, importlib.util, os, subprocess, sys, tempfile, time, types

T = os.path.realpath(tempfile.mkdtemp(prefix="baton-exitclick-"))
os.environ.update(TOKENBATON_HOME=os.path.join(T, "home"), TOKENBATON_TMUX_SOCKET="exitclick-none-%d" % os.getpid(), TOKENBATON_BOARD_AUTOLABEL="0")
os.environ.pop("TMUX", None)
os.makedirs(os.environ["TOKENBATON_HOME"], exist_ok=True)
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]   # tests/typing.py must not stand in for typing
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail != "" and not cond else "")); fails += not cond


def git(d, *a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main", "-c", "core.autocrlf=false", "-C", d, *a],
                          check=True, capture_output=True, text=True).stdout


def put(d, name, text="x"):
    p = os.path.join(d, name); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)


def raises(f):
    try:
        f(); return ""
    except ValueError as ex:
        return str(ex)


# ── folders: 23 commits not pushed and 2 files; no git; clean; no remote; a worktree of the first ──
R, A, PLAIN, CLEAN, ALONE, WT = (os.path.join(T, x) for x in ("remote.git", "work", "plain", "clean", "alone", "wt"))
for d in (R, PLAIN, ALONE):
    os.makedirs(d)
git(R, "init", "-q", "--bare")
for d in (A, CLEAN):
    subprocess.run(["git", "clone", "-q", R, d], check=True, capture_output=True)
put(A, "f"); git(A, "add", "-A"); git(A, "commit", "-qm", "c"); git(A, "push", "-q", "origin", "HEAD:main")
git(CLEAN, "pull", "-q", "origin", "main")
git(A, "worktree", "add", "-q", "-b", "side", WT)
for i in range(23):
    git(A, "commit", "-q", "--allow-empty", "-m", str(i))
put(A, "f", "changed"); put(A, "new.txt")
git(ALONE, "init", "-q"); put(ALONE, "a"); git(ALONE, "add", "-A"); git(ALONE, "commit", "-qm", "c")

STAY = "; everything stays in the folder"
line = lambda d: bw.exit_left(bw.exit_look(d))
check("the line: commits and files", line(A) == "23 commits not on a remote, 2 files not committed" + STAY, line(A))
git(A, "remote", "set-url", "origin", "https://github.com/x/y.git")
check("…'not on GitHub' when that is the remote", line(A) == "23 commits not on GitHub, 2 files not committed" + STAY, line(A))
git(A, "remote", "set-url", "origin", R)
check("clean and pushed: nothing to say", line(CLEAN) == "", line(CLEAN))
check("no git checkout", line(PLAIN) == "not a git checkout" + STAY, line(PLAIN))
check("no remote", line(ALONE) == "1 commit only in this folder (no remote)" + STAY, line(ALONE))
check("folder gone", line(os.path.join(T, "gone")) == "its folder is gone", line(os.path.join(T, "gone")))
for i in range(5):
    put(CLEAN, f"out/deep/{i}")
put(CLEAN, "out/repo/.git/x"); put(CLEAN, "out/repo/y")
check("an untracked folder counts its files, not a repository's own", line(CLEAN) == "6 files not committed" + STAY, line(CLEAN))
import shutil; shutil.rmtree(os.path.join(CLEAN, "out"))

# ── sessions on them ──
CWD, SS, typed, ended = {"%1": A, "%2": PLAIN, "%3": CLEAN, "%4": ALONE, "%5": WT}, {}, [], []


def S(pid, state="idle", draft=""):
    SS[pid] = types.SimpleNamespace(id=pid, state=state, draft=draft, since=datetime.datetime.now(), title=pid, body=[], suggest="", harness="claude", ppid="")
    return SS[pid]


for p in CWD:
    S(p)
bw.panes_info = lambda: {p: {"cwd": d} for p, d in CWD.items()}
bw.find = lambda pid: SS.get(pid)
bw.session_peek = lambda pid, max_age=10.0: SS.get(pid)
bw.sessions = lambda fresh=False: list(SS.values())
bw._cache = list(SS.values())
bw.dec_panes_gone = lambda pids: {p for p in pids if p not in SS}
bw.type_text = lambda s, text, enter, hold=False: typed.append((s.id, text))
bw.sessions_stale = lambda: None
bw.pane_ident = bw.card_ident = lambda pid: {"sid": "s" + pid}
bw.session_id_for = lambda pid: "00000002-aaaa-4000-8000-00000000000b"
bw.transcript_path = lambda sid: ""
real_ended, bw.exit_ended = bw.exit_ended, lambda pid: ended.append(pid)
BOX = {}
real_box, bw.exit_box = bw.exit_box, lambda pid: BOX.get(pid, "")
os.makedirs(bw.COP_DIR, exist_ok=True)
bw.dec_migrate(); bw.dec_log_follow()


def tree(*ds):
    return {(p, f) for d in ds for p, _, fs in os.walk(d) for f in fs if ".git" not in p}, [git(A, x) for x in ("branch", "worktree")[:1]], git(A, "worktree", "list")


was = tree(A, PLAIN, CLEAN, ALONE, WT)
for p, why in (("%1", "uncommitted changes, 24 unpushed commits"), ("%2", bw.EXIT_NOT_GIT)):
    got = raises(lambda: bw.exit_session(p))
    check(f"{p} without a click: refused as before", got.startswith("not ending it: ") and (got.endswith(why) or p == "%1" and "uncommitted changes, 23 unpushed" in got) and not typed, got)
for p, said in (("%1", "23 commits not on a remote, 2 files not committed" + STAY), ("%2", "not a git checkout" + STAY), ("%4", "1 commit only in this folder (no remote)" + STAY), ("%3", "")):
    typed.clear(); ended.clear()
    r = bw.exit_session(p, click=True)
    check(f"{p} clicked: ended, saying what stays and the conversation's ID", typed == [(p, "/exit")] and ended == [p] and r == "ended" + (f" · {said}" if said else "")
          + " · conversation 00000002-aaaa-4000-8000-00000000000b", (r, typed))
check("no file, branch or worktree is touched", tree(A, PLAIN, CLEAN, ALONE, WT) == was)

# ── protected either way ──
for click in (True, False):
    for state, why in (("busy", "it is working"), ("job", "it is waiting on its own job"), ("ask", "it is showing a prompt")):
        S("%3", state); typed.clear()
        got = raises(lambda: bw.exit_session("%3", click))
        check(f"{state}, click={click}: refused, nothing typed", got == "not ending it: " + why and not typed, got)
    S("%3", draft="half typed")
    got = raises(lambda: bw.exit_session("%3", click))
    check(f"typed text, click={click}: refused", got == "not ending it: its input box has text" and not typed, got)
S("%3", draft="/exit"); BOX["%3"] = "/exit"
check("a box that holds only /exit is no text of the owner's when they click", bw.exit_session("%3", True).startswith("ended") and typed == [("%3", "/exit")], typed)
typed.clear()
check("…and still is one without a click", "has text" in raises(lambda: bw.exit_session("%3")) and not typed)
BOX.clear()

# it changes while git is being read: looked at again right before the command
for click in (True, False):
    for change, why in ((dict(state="busy"), "it is working"), (dict(state="ask"), "it is showing a prompt"), (dict(draft="wait"), "its input box has text"), (None, "that session is gone")):
        S("%3"); typed.clear(); real = bw.exit_look

        def slow(d, ch=change):
            if ch is None:
                SS.pop("%3", None)
            else:
                S("%3", **ch)
            return real(d)
        bw.exit_look = slow; bw._exit_git.clear()
        got = raises(lambda: bw.exit_session("%3", click)); bw.exit_look = real
        check(f"changed meanwhile ({why}), click={click}: refused, nothing typed", got == "not ending it: " + why and not typed, (got, typed))
S("%3"); BOX["%3"] = "a second line"
check("text the scan didn't see (another line of the box): refused", "has text" in raises(lambda: bw.exit_session("%3", True)) and not typed)
BOX.clear()

# ── what counts as typed ──
E = "\x1b"
for name, l, want in (("empty", " ", ""), ("a dim suggestion", f" {E}[2mfix the tests{E}[0m", ""), ("…under the cursor", f" {E}[7mf{E}[0m{E}[2mix the tests{E}[0m", ""),
                      ("…with a colour", f" {E}[0;2;38;5;246mfix{E}[0m", ""), ("typed", " deploy it", "deploy it"), ("typed in a colour whose number is 2", f" {E}[38;5;2mdeploy{E}[39m", "deploy"),
                      ("typed, with a suggestion after it", f" /com{E}[7mp{E}[0m{E}[2mact{E}[0m", "/com"), ("typed, the cursor on a letter", f" de{E}[7mp{E}[27mloy", "deploy")):
    check(f"box: {name}", bw.box_typed(l) == want, bw.box_typed(l))
RULE = "─" * 40
bw.board.tmux = lambda *a: "\n".join(["● done", "", RULE, f"❯ {E}[2mfix it{E}[0m", RULE, "  ? for shortcuts"])
check("a screen with only a suggestion: nothing typed", real_box("%3") == "", real_box("%3"))
bw.board.tmux = lambda *a: "\n".join(["● done", "", RULE, "❯ ", "  second line", RULE, "  ? for shortcuts"])
check("a screen whose second line is typed", real_box("%3") == "second line", real_box("%3"))


# ── after /exit: did it end? ──
class Pane:
    """claude until t0, then tokenbaton's prompt until it reads a line that is 'q', then the shell"""
    def __init__(self, claude=0.0, prompt=True, stays=False):
        self.t, self.prompt, self.stays, self.keys, self.gone = time.time() + claude, prompt, stays, [], False

    def now(self):
        return "gone" if self.gone else "claude" if time.time() < self.t else "prompt" if self.prompt else "shell"

    def tmux(self, *a):
        if a[0] == "display-message":
            return "" if self.gone else "7\n"
        if a[0] == "capture-pane":
            return "Resume this session with:\nclaude --resume 00000002\ntokenbaton: [Enter] continue 00000002\non next account, q to quit:" if self.now() == "prompt" else "$"
        if a[0] == "send-keys":
            self.keys += [x for x in a if x not in ("send-keys", "-t", "%3", ";")]
            if self.keys[-2:] == ["q", "Enter"] and not self.stays:
                self.prompt = False
        if a[0] == "kill-window":
            self.gone = True
        return ""


def after(p, s=2.5):
    bw.EXIT_END_S = s
    bw.board.tmux, bw.board.runs_claude = p.tmux, lambda ppid: p.now() == "claude"
    bw.board.agent_of = lambda ppid: (None, None)
    bw.board.tb_waiting = lambda ppid: p.now() in ("claude", "prompt")
    bw.pane_bare = lambda pid: p.now() == "shell"
    return raises(lambda: real_ended("%3"))


p = Pane(claude=0.6); r = after(p)
check("Claude shuts down, tokenbaton's prompt comes: q, once, and never a bare Enter", r == "" and [k for k in p.keys if k not in ("BSpace", "C-u")] == ["q", "Enter"], (r, p.keys))
check("…on Windows without Ctrl-U, which a console puts in the line, and its window is closed", ("C-u" not in p.keys and p.gone) if bw.WIN else not p.gone, (p.keys, p.gone))
p = Pane(prompt=False); check("no prompt, the shell is back: ended, no key", after(p) == "" and not p.keys, p.keys)
p = Pane(); p.gone = True; check("the window closed with it: ended", after(p) == "" and not p.keys)
S("%3"); r = after(Pane(claude=99), 1)
check("Claude still runs: said, not 'ended'", "it didn't end: /exit was sent, but Claude Code still runs" in r, r)
S("%3", "ask"); r = after(Pane(claude=99), 1)
check("Claude asks something first (a worktree, a job): said, and not answered", "asking something first" in r, r)

class Deep(Pane):                                # a Claude the process walk doesn't find
    def now(self):
        return "deep" if time.time() < self.t else super().now()


p = Deep(claude=99)
bw.EXIT_QUIET_S, bw.EXIT_END_S = 0.3, 1.2
bw.board.tmux, bw.board.runs_claude, bw.board.tb_waiting, bw.pane_bare = p.tmux, lambda ppid: False, lambda ppid: True, lambda pid: False
S("%3"); r = raises(lambda: real_ended("%3"))
check("Claude not found, but its tokenbaton still waits for it: not 'ended'", "it didn't end" in r, r)
S("%3"); r = after(Pane(stays=True), 1)
check("the prompt stays: said", "press q there" in r, r)

# a session Claude has left already, on tokenbaton's prompt: the click finishes it
S("%3").tb_prompt = {"why": "exit", "typed": "", "sid": "00000002"}; typed.clear(); ended.clear()
check("a half-closed one: finished without typing /exit", bw.exit_session("%3", True).startswith("ended") and ended == ["%3"] and not typed, (typed, ended))
SS["%3"].tb_prompt["typed"] = "hm"
check("…not over text typed there", "text is typed" in raises(lambda: bw.exit_session("%3", True)))

# ── cards ──
S("%1"); S("%2"); S("%3")
n, last = [0], [0.0]


def card(pid, **k):
    n[0] += 1
    c = {"do": "exit", "to": pid, "why": "done", "cid": f"k{n[0]}.0", **k}
    t = last[0] = max(time.time(), last[0] + 0.001)      # each turn later than the one before: Windows' clock steps 16 ms
    bw.dec_raise_turn(t, [c]); bw.cop_log(ev="turn", t=t, msg="m", answer="a", actions=[c])
    return c


def tray():
    bw._cache = list(SS.values()); bw._dec_cache["key"] = None
    return {x["id"]: x for x in bw.decisions_build()["items"]}


def approve(c):
    out = []; bw.batch_run([{"i": 0, "do": "exit", "to": c["to"], "card": c}], out.append); return out[0]


for d in (A, PLAIN):
    bw.exit_git(d, wait=8)
old = card("%1", blocked="23 unpushed commits")            # as this morning's cards are stored
x = tray()[old["item"]]
check("a card blocked before this: usable, with the line", not x.get("blocked") and "blocked" not in x["card"] and x["leaves"].startswith("23 commits not on"), x)
new = card("%1")
check("a new one for the same session replaces it", bw.ds().get(old["item"])["status"] == "superseded" and new["item"] in tray())
typed.clear(); r = approve(new)
check("approved in the tray: it runs, and is the owner's", r.get("done", "").startswith("ended · 23 commits") and typed == [("%1", "/exit")] and bw.ds().get(new["item"])["decided_by"] == "owner", r)
o2 = card("%2", blocked=bw.EXIT_NOT_GIT); typed.clear(); r = approve(o2)
check("an old blocked one clicked as it is: it runs", r.get("done", "").startswith("ended") and typed == [("%2", "/exit")], r)
bw.exit_ended = lambda pid: (_ for _ in ()).throw(ValueError("it didn't end: x"))
f = card("%2"); r = approve(f)
check("it didn't end: the card failed, saying so", r.get("error") == "it didn't end: x" and bw.ds().get(f["item"])["status"] == "failed", r)
check("…and stays in the tray with the reason", tray().get(f["item"], {}).get("failed") == "it didn't end: x", tray().get(f["item"]))
bw.exit_ended = lambda pid: ended.append(pid)
r = approve(f)
check("…where it can be tried again", r.get("done", "").startswith("ended") and f["item"] not in tray(), r)
S("%2", draft="hm"); f = card("%2"); approve(f); S("%2"); g = card("%2")
check("a new card for that session stands instead of the failed one", g["item"] in tray() and tray().get(f["item"], {"retired": 1}).get("retired"), tray())

# approved while its job runs: kept, and the click still counts when the job is done; one approved without a click stays strict
bw.EXIT_SETTLE_S = 0
for click in (True, False):
    S("%1", "job"); typed.clear(); c = card("%1")
    k = bw.exit_hold("%1", c["item"], click)
    S("%1"); bw.exit_wait_tick(); bw.exit_wait_tick()
    check(f"approved during its job, click={click}: {'ends' if click else 'is held back'} afterwards", k["waits"] and typed == ([("%1", "/exit")] if click else []), (typed, k))

# automatic paths ask the strict check
S("%1")
check("auto mode asks the owner", bw.aa_hard({"do": "exit", "to": "%1"}, SS["%1"], {}, "%1")[0] == "unpushed work")
typed.clear(); check("an automatic run is refused", "unpushed commits" in raises(lambda: bw.aa_run_card({"do": "exit", "to": "%1"})) and not typed)
check("the option of a question the owner picks is their click", bw.cop_pick_run({"do": "exit", "to": "%1"}, "q1", "yes").startswith("ended"))
check("a request from a session is no click", bw.typing_refused({"owner": False, "pane": "%9", "name": "", "why": "x"}, "/api/exit") and not bw.typing_refused({"owner": True}, "/api/exit"))

shutil.rmtree(T, ignore_errors=True)
print(); print("all passed" if not fails else f"{fails} failed"); sys.exit(1 if fails else 0)
