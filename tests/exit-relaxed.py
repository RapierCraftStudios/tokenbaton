#!/usr/bin/env python3
"""The exit check guards only the session's own work (owner, 2026-12-27: finished sessions could not be ended because of
~60 old untracked files in the main checkout, 204 old unpushed commits, or a deleted worktree). On real git repos in a
temp dir, each rule in both directions: a missing folder may exit; files from before the session's start don't block,
its own do; old commits on no remote don't block, new and amended ones do (committer date). The start is the earlier of
the pane's process and the transcript's first message; not known, everything blocks as before. The reason an exit is
allowed is on the card, in ACTIONS and in the answer.
   python3 tests/exit-relaxed.py"""
import datetime, importlib.machinery, importlib.util, json, os, shutil, subprocess, sys, tempfile, time, types

T = tempfile.mkdtemp(prefix="baton-exitrelax-test-")
os.environ.update(TOKENBATON_HOME=os.path.join(T, "home"), TOKENBATON_TMUX_SOCKET="exitrelax-none-%d" % os.getpid(),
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


NOW = int(time.time())
START = NOW - 3600                    # the session began an hour ago
OLD, NEW = START - 86400, START + 600


def git(d, *a, at=None, author=None):
    env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null")
    if at:
        env.update(GIT_COMMITTER_DATE=f"{at} +0000", GIT_AUTHOR_DATE=f"{author or at} +0000")
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main", "-C", d, *a],
                          check=True, capture_output=True, text=True, env=env).stdout.strip()


def put(d, rel, at, text="x"):
    p = os.path.join(d, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)
    os.utime(p, (at, at))
    return p


def repo(name, remote=True):
    d = os.path.join(T, name); os.makedirs(d); git(d, "init", "-q")
    for f in ("f", "sub/g", "old name"):
        put(d, f, OLD)
    git(d, "add", "-A"); git(d, "commit", "-qm", "first", at=OLD)
    if remote:
        r = os.path.join(T, name + ".git"); os.makedirs(r); git(r, "init", "-q", "--bare")
        git(d, "remote", "add", "origin", r); git(d, "push", "-q", "origin", "HEAD:main")
    return d


def judge(d, start=START):
    return bw.exit_judge(bw.exit_look(d), start)


# ── 1) the folder is gone ──
gone = repo("gone"); put(gone, "new", NEW); shutil.rmtree(gone)
check("a missing folder may exit, 'folder gone'", judge(gone) == ("", "folder gone"), judge(gone))
check("…as tmux names a deleted one", judge(gone + " (deleted)") == ("", "folder gone"), judge(gone + " (deleted)"))
check("…whether or not the start is known", judge(gone, 0) == ("", "folder gone"), judge(gone, 0))
back = repo("back"); put(back, "new", NEW)
check("deleted, then made again under the same name: what is there now is checked", judge(back + " (deleted)")[0] == "untracked files", judge(back + " (deleted)"))
plain = os.path.join(T, "plain"); os.makedirs(plain)
check("a folder that is there but outside git still blocks", judge(plain) == (bw.EXIT_NOT_GIT, ""), judge(plain))
check("an unknown folder still blocks", judge("") == ("its folder is unknown", ""), judge(""))

# ── 2) uncommitted and untracked files ──
A = repo("files")
check("clean and pushed: may exit, nothing to say", judge(A) == ("", ""), judge(A))
put(A, "forge.yaml.bak-1", OLD); put(A, "ünï \"q\" file", OLD); put(A, ".venv/lib/x.py", OLD)
check("untracked files from before: may exit, with the reason", judge(A) == ("", "untracked files predate session"), judge(A))
check("…start not known: strict", judge(A, 0) == ("untracked files", ""), judge(A, 0))
p = put(A, "report.html", NEW)
check("one new untracked file among them blocks", judge(A) == ("untracked files", ""), judge(A))
os.utime(p, (START, START))
check("…written exactly at the start: blocks", judge(A)[0] == "untracked files", judge(A))
os.utime(p, (START - 1, START - 1))
check("…a second before it: may exit", judge(A)[0] == "", judge(A))
p = put(A, ".venv/lib/deep/er/new.py", NEW)
check("a new file deep in an old untracked folder blocks", judge(A)[0] == "untracked files", judge(A))
os.remove(p)
was, bw.EXIT_WALK_MAX = bw.EXIT_WALK_MAX, 50
for i in range(200):
    put(A, f".venv/many/{i}", OLD)
real_scan, seen = os.scandir, [0]


class Scan:
    def __init__(self, p): self.it = real_scan(p)
    def __enter__(self): return self
    def __exit__(self, *a): self.it.close()
    def __iter__(self):
        for e in self.it:
            seen[0] += 1
            yield e


class Vanished:                       # listed, then removed before it is looked at
    path = os.path.join(A, "vanished")
    def is_dir(self, follow_symlinks=True): return False
    def stat(self, follow_symlinks=True): raise FileNotFoundError(self.path)


class Racy(Scan):
    def __iter__(self): return iter([Vanished(), *self.it])


put(A, "racy/new", NEW); os.scandir = Racy
r = bw._exit_newest(os.path.join(A, "racy")); os.scandir = real_scan
check("a file removed during the walk doesn't hide the new ones after it", r == NEW, r)
shutil.rmtree(os.path.join(A, "racy"))
os.scandir = Scan
r = bw._exit_newest(os.path.join(A, ".venv"))
os.scandir = real_scan
check("the walk of a big folder stops at its bound", seen[0] <= 50 and r < START, (seen[0], r))
bw.EXIT_WALK_MAX = was

put(A, "f", OLD, "changed before")
check("an old change to a tracked file: may exit, both reasons", judge(A) == ("", "uncommitted changes predate session, untracked files predate session"), judge(A))
check("…start not known: 'uncommitted changes', as before", judge(A, 0)[0] == "uncommitted changes", judge(A, 0))
p = put(A, "late", NEW)
check("…an old change and a new untracked file: 'untracked files'", judge(A)[0] == "untracked files", judge(A))
os.remove(p)
put(A, "f", NEW, "changed by the session")
check("a new change to a tracked file blocks", judge(A)[0] == "uncommitted changes", judge(A))
put(A, "f", OLD, "x"); git(A, "checkout", "-q", "--", "f")

D = repo("deleted")
os.remove(os.path.join(D, "sub/g"))
check("a tracked file the session deleted blocks (its folder was touched)", judge(D)[0] == "uncommitted changes", judge(D))
os.utime(os.path.join(D, "sub"), (OLD, OLD))
check("…deleted before it: may exit", judge(D) == ("", "uncommitted changes predate session"), judge(D))
shutil.rmtree(os.path.join(D, "sub"))
check("…the whole folder deleted by the session: blocks", judge(D)[0] == "uncommitted changes", judge(D))
M = repo("renamed")
git(M, "mv", "old name", "new name")
check("a rename by the session blocks, though it keeps the file's time", judge(M)[0] == "uncommitted changes", judge(M))
os.utime(M, (OLD, OLD))
check("…renamed before it: may exit", judge(M)[0] == "", judge(M))

# ── 3) commits on no remote ──
C = repo("local", remote=False)
git(C, "remote", "add", "origin", os.path.join(T, "never-pushed.git"))
for i in range(3):
    git(C, "commit", "-q", "--allow-empty", "-m", f"c{i}", at=OLD + i)
check("a repo never pushed to its remote, every commit older: may exit, with the reason", judge(C) == ("", "unpushed commits predate session"), judge(C))
check("…start not known: '4 unpushed commits'", judge(C, 0)[0] == "4 unpushed commits", judge(C, 0))
git(C, "commit", "-q", "--allow-empty", "-m", "mine", at=NEW)
check("one new commit blocks: '1 unpushed commit' (only its own is counted)", judge(C)[0] == "1 unpushed commit", judge(C))
B = repo("amended")
git(B, "commit", "-q", "--allow-empty", "-m", "before", at=OLD)
check("an old commit not pushed: may exit", judge(B)[0] == "", judge(B))
git(B, "commit", "-q", "--allow-empty", "--amend", "-m", "again", at=NEW, author=OLD)
check("…amended by the session (author date still old): blocks", judge(B)[0] == "1 unpushed commit", (judge(B), git(B, "log", "-1", "--format=%at %ct")))
put(B, "x", OLD)
check("…with old untracked files: only the commit is named", judge(B)[0] == "1 unpushed commit", judge(B))
put(B, "x", NEW)
check("…both the session's: both are named", judge(B)[0] == "untracked files, 1 unpushed commit", judge(B))
git(B, "push", "-q", "origin", "HEAD:main"); os.remove(os.path.join(B, "x"))
check("…pushed and cleaned: may exit", judge(B) == ("", ""), judge(B))

# ── 4) no remote configured at all: nowhere to push, so commits don't block; files still do ──
N = repo("noremote", remote=False)
git(N, "commit", "-q", "--allow-empty", "-m", "mine", at=NEW)
check("no remote, clean, a commit by the session: may exit, with the reason", judge(N) == ("", "no remote to push to"), judge(N))
check("…start not known: may exit too", judge(N, 0) == ("", "no remote to push to"), judge(N, 0))
p = put(N, "x", NEW)
check("no remote, an untracked file by the session: blocks, only the file is named", judge(N) == ("untracked files", ""), judge(N))
os.remove(p); put(N, "f", NEW, "changed by the session")
check("no remote, a tracked change by the session: blocks", judge(N) == ("uncommitted changes", ""), judge(N))
P = repo("hasremote")
git(P, "commit", "-q", "--allow-empty", "-m", "mine", at=NEW)
check("a remote, an unpushed commit by the session: blocks", judge(P) == ("1 unpushed commit", ""), judge(P))

# ── the session's start ──
TR = os.path.join(T, "tr.jsonl")
iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def transcript(path, t):
    with open(path, "w") as f:
        f.write(json.dumps({"type": "summary", "summary": "s"}) + "\nnot json\n")
        f.write(json.dumps({"type": "file-history-snapshot", "snapshot": {"timestamp": iso(t - 999)}}) + "\n")
        if t:
            f.write(json.dumps({"type": "user", "timestamp": iso(t), "message": {"content": "go"}}) + "\n")
            f.write(json.dumps({"type": "assistant", "timestamp": iso(t + 60)}) + "\n")
    bw._exit_t0.clear()


PANE, PATHS = {"1": START + 500}, {"%1": TR}
bw.proc_start = lambda p: PANE.get(str(p), 0)
bw.session_id_for = lambda pid: pid
bw.transcript_path = lambda sid: PATHS.get(sid)
s1 = types.SimpleNamespace(id="%1", ppid="1")
near = lambda got, want: want - 2 <= got <= want
transcript(TR, START)
check("start: a conversation older than its pane (moved on an account switch): its first message", near(bw.exit_start("%1", s1), START), bw.exit_start("%1", s1) - START)
transcript(TR, START + 900)
check("start: a pane older than its conversation: the pane", near(bw.exit_start("%1", s1), START + 500), bw.exit_start("%1", s1) - START)
transcript(TR, 0)
check("start: no message with a time: not known", bw.exit_start("%1", s1) == 0)
PATHS.clear()
check("start: no transcript: not known (the pane alone may be younger)", bw.exit_start("%1", s1) == 0)
PATHS["%1"] = TR; transcript(TR, START); PANE.clear()
check("start: the pane's process isn't there: not known", bw.exit_start("%1", s1) == 0)
check("start: a pane tmux doesn't know: not known", bw.exit_start("%1", types.SimpleNamespace(id="%1")) == 0)
PANE["1"] = START + 500

# ── the whole way: sessions in one shared checkout, one begun before its files and one after ──
E = repo("shared"); put(E, "w.json", START + 60)
OTHER = os.path.join(T, "tr2.jsonl"); transcript(OTHER, START + 1800)
PANE.update({"2": START + 1800, "3": START}); PATHS.update({"%2": OTHER, "%3": None, "%4": TR})
CWD = {"%1": E, "%2": E, "%3": E, "%4": gone + " (deleted)"}


def S(pid, ppid, state="idle", draft=""):
    return types.SimpleNamespace(id=pid, state=state, draft=draft, since=datetime.datetime.now(), title=pid, body=[],
                                 suggest="", harness="claude", ppid=ppid)


SS = {"%1": S("%1", "1"), "%2": S("%2", "2"), "%3": S("%3", "3"), "%4": S("%4", "1")}
bw.panes_info = lambda: {p: {"cwd": d} for p, d in CWD.items()}
bw._cache = list(SS.values())
bw.sessions = lambda fresh=False: bw._cache
bw.find = lambda pid: SS.get(pid)
bw.dec_panes_gone = lambda pids: {p for p in pids if p not in SS}
typed = []
bw.type_text = lambda s, text, enter, hold=False: typed.append((s.id, text))
bw.sessions_stale = lambda: None
os.makedirs(bw.COP_DIR, exist_ok=True)
bw.dec_migrate(); bw.dec_log_follow()

acts = [bw.cop_card({"do": "exit", "to": p, "why": "done " + p}, SS) for p in SS]
check("proposed: blocked for the session the file is newer than", acts[0].get("blocked") == "untracked files" and not acts[0].get("mayexit"), acts[0])
check("proposed: runnable for the one begun after it, with the reason", not acts[1].get("blocked") and acts[1].get("mayexit") == "untracked files predate session", acts[1])
check("proposed: start not known: blocked", acts[2].get("blocked") == "untracked files", acts[2])
check("proposed: folder gone: runnable, with the reason", not acts[3].get("blocked") and acts[3].get("mayexit") == "folder gone", acts[3])
t = time.time()
for i, c in enumerate(acts):
    c["cid"] = f"r1.{i}"
bw.dec_raise_turn(t, acts)
bw.cop_log(ev="turn", t=t, msg="m", answer="a", actions=acts)
d = bw.decisions_build()
ex = {x["to"]: x for x in d["items"] if x["kind"] == "approval"}
check("tray: the same folder, each session by its own start", [ex[p].get("blocked", "") for p in SS] == ["untracked files", "", "untracked files", ""], ex)
check("tray: the reason is on the cards that may exit, and only there", [ex[p].get("mayexit", "") for p in SS] == ["", "untracked files predate session", "", "folder gone"], ex)
check("tray: the two that may exit are counted", d["n"] == 2, d["n"])
sec = {l.split("exit → ")[1][:2]: l for l in bw.cop_actions_section().splitlines() if "exit → " in l}
check("ACTIONS: 'may exit: <reason>'", "· may exit: untracked files predate session" in sec["%2"] and "· may exit: folder gone" in sec["%4"], sec)
check("ACTIONS: the others say BLOCKED", all("BLOCKED: untracked files" in sec[p] and "may exit" not in sec[p] for p in ("%1", "%3")), sec)
r = bw.exit_session("%2")
check("run: /exit goes in, the answer says what it left", r == "sent /exit (untracked files predate session)" and typed == [("%2", "/exit")], (r, typed))
r = bw.exit_session("%4")
check("run: folder gone: /exit goes in", r == "sent /exit (folder gone)" and typed[-1] == ("%4", "/exit"), (r, typed))
typed.clear()
for p in ("%1", "%3"):
    try:
        bw.exit_session(p); check(f"run: {p} is refused", False)
    except ValueError as x:
        check(f"run: {p} is refused, nothing typed", str(x) == "not ending it: untracked files" and not typed, (x, typed))
SS["%2"].state = "busy"
check("a working session still waits", bw.exit_block("%2", SS["%2"]) == "it is working")
SS["%2"].state = "ask"
check("a prompt on screen still blocks", bw.exit_block("%2", SS["%2"]) == "it is showing a prompt")
SS["%2"].state, SS["%2"].draft = "idle", "half typed"
check("text in its box still blocks", bw.exit_block("%2", SS["%2"]) == "its input box has text")
put(E, "w.json", NOW); SS["%2"].draft = ""
check("the run check looks again: the file written since blocks it", bw.exit_block("%2", SS["%2"]) == "untracked files")

shutil.rmtree(T, ignore_errors=True)
print(); print("all passed" if not fails else f"{fails} failed"); sys.exit(1 if fails else 0)
