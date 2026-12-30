#!/usr/bin/env python3
"""Folders outside home where sessions may start (TOKENBATON_FOLDERS; on Windows `tokenbaton board --folders`): what is let in
and what isn't, new worktrees, the project list, and walks up to the top of a drive that end. Throwaway folders and a recorded
tmux: no window, no Claude.
    python3 tests/folders.py"""
import importlib.machinery, importlib.util, json, os, shutil, subprocess, sys, tempfile, threading

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]   # tests/typing.py must not stand in for typing
BIN = os.path.join(HERE, "..", "bin")
T = os.path.realpath(tempfile.mkdtemp(prefix="baton-folders-test-"))
HOME, DISK, REPO = os.path.join(T, "home"), os.path.join(T, "disk"), os.path.join(T, "repo")
for d in (os.path.join(HOME, "Projects", "app"), os.path.join(DISK, "game", "worktrees", "a"), os.path.join(T, "disk2", "x"), os.path.join(T, "acc", "panes")):
    os.makedirs(d)
GONE = os.path.join(T, "not there")
os.environ.update(TOKENBATON_HOME=os.path.join(T, "acc"), HOME=HOME, USERPROFILE=HOME, TOKENBATON_BOARD_AUTOLABEL="0",
                  TOKENBATON_FOLDERS=os.pathsep.join([DISK, REPO, GONE, ""]), GIT_CONFIG_GLOBAL=os.devnull)
for k in ("TOKENBATON_BOARD_TEST", "TOKENBATON_TEST_LAUNCH", "TOKENBATON_PROJECTS", "TMUX", "CLAUDE_CONFIG_DIR"):
    os.environ.pop(k, None)


def git(*a):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a], check=True, capture_output=True)


def link(at, to):
    """a link to a folder; on Windows a junction, which needs no rights"""
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(to, at)
    else:
        os.symlink(to, at)


git("init", "-q", "-b", "main", os.path.join(T, "seed"))
git("-C", os.path.join(T, "seed"), "commit", "-q", "--allow-empty", "-m", "one")
git("clone", "-q", os.path.join(T, "seed"), REPO)
git("clone", "-q", os.path.join(T, "seed"), os.path.join(DISK, "tool"))
link(os.path.join(HOME, "to-disk"), DISK); link(os.path.join(HOME, "to-disk2"), os.path.join(T, "disk2"))
link(os.path.join(DISK, "out"), os.path.join(T, "disk2"))

L = importlib.machinery.SourceFileLoader("bw", os.path.join(BIN, "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
fails = 0
ran = []


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""), flush=True); fails += not cond


def tmux(*a):
    ran.append(a)
    return "0\n" if a[0] == "list-sessions" else f"%{len(ran)}\n" if a[0] == "new-window" else ""


bw.board.tmux = tmux
bw.panes_info = lambda rows=None: {}
bw.meta_server_check = lambda: None
bw.harness_ready = lambda *a: ""
fwd = lambda p: p.replace("\\", "/")


def start(d, **more):
    """the folder a window opened in, or why none did"""
    ran.clear()
    try:
        bw.start_session({"dir": d, **more})
    except ValueError as ex:
        return f"a window opened: {ex}" if any(a[0] == "new-window" for a in ran) else str(ex)
    return fwd(next(a for a in ran if a[0] == "new-window")[8])


NO = "no such folder in your home or the allowed folders"
deep = os.path.join(DISK, "game", "worktrees", "a")
check("home, as before", start("~/Projects/app") == fwd(os.path.join(HOME, "Projects", "app")))
check("a folder deep in an allowed one", start(deep) == fwd(deep), start(deep))
check("the allowed folder itself", start(DISK) == fwd(DISK))
check("a link in home that leads into it", start("~/to-disk/game") == fwd(os.path.join(DISK, "game")))
if sys.platform == "win32":
    check("written in other capitals", start(deep.upper()).lower() == fwd(deep).lower() and NO not in start(deep.upper()), start(deep.upper()))
for what, d in (("next to it, its name only begins the same", os.path.join(T, "disk2", "x")), ("above it", T),
                ("out of it with ..", os.path.join(DISK, "..", "disk2")), ("a link in it that leads out", os.path.join(DISK, "out", "x")),
                ("a link in home that leads elsewhere", "~/to-disk2/x"), ("a folder that isn't there", os.path.join(DISK, "nope")),
                ("an allowed folder that isn't there", GONE)):
    check(f"refused: {what}", start(d).startswith(NO), start(d))
    check(f"…also with a new worktree", start(d, worktree=True).startswith(NO), start(d, worktree=True))

# ── worktrees ──
got = start(os.path.join(DISK, "tool"), worktree=True, name="fix one")
check("a new worktree next to its checkout, in the allowed folder", got == fwd(os.path.join(DISK, "tool-wt", "fix-one")), got)
got = start(REPO, worktree=True, name="fix two")
check("…also when the allowed folder is the checkout itself", got == fwd(REPO + "-wt/fix-two"), got)

# ── the list, the project of a folder ──
bw._proj_cache[0] = 0
ps = {p["name"]: p for p in bw.projects()}
check("＋ New lists the projects of the allowed folders, and one that is a project itself", set(ps) == {"tool", "repo"}, list(ps))
check("…with a path that starts there", start(ps["tool"]["dir"]) == fwd(os.path.join(DISK, "tool")))
check("a project's details", bw.project_detail(ps["repo"]["dir"])["head"].startswith("main"))
check("the project a folder belongs to", [bw.proj_root(d) and fwd(bw.proj_root(d)) for d in (os.path.join(DISK, "tool"), REPO, HOME, os.path.join(T, "disk2"))]
      == [fwd(os.path.join(DISK, "tool")), fwd(REPO), None, None])

# ── none set: only home, as it always was ──
bw.FOLDERS = []
check("nothing allowed: only home", start(DISK) == "no such folder in your home: " + fwd(DISK), start(DISK))
check("…a link doesn't change that", start("~/to-disk").startswith("no such folder in your home: "))

# ── walks up end at the top ──
done = []
th = threading.Thread(target=lambda: done.extend([bw.pm_dirs(DISK), bw._exit_newest("Q:/gone/x" if not os.path.exists("Q:/") else GONE)]), daemon=True)
th.start(); th.join(10)
check("looking for project memory, and for a deleted file's folder, ends at the top of a drive", len(done) == 2 and done[0] == ("", []), done)

# ── tokenbaton board --folders ──
if sys.platform == "win32":
    sys.path.insert(0, BIN)
    import board_win as w
    seen = []
    w.start = lambda c: seen.append(c) or ""
    conf = lambda: json.load(open(w.CONF, encoding="utf-8"))
    check("--folders is kept", w.main(["--folders", f"{DISK}; {REPO}"]) == 0 and [os.path.normcase(x) for x in conf()["folders"]] == [os.path.normcase(x) for x in (DISK, REPO)], conf())
    check("…also when another setting changes", w.main(["--name", "PC"]) == 0 and len(conf()["folders"]) == 2)
    check("one that isn't there is refused, and nothing changes", w.main(["--folders", f"{DISK};{GONE}"]) == 2 and len(conf()["folders"]) == 2)
    check('"" takes them away', w.main(["--folders", ""]) == 0 and conf()["folders"] == [])

for at in (os.path.join(HOME, "to-disk"), os.path.join(HOME, "to-disk2"), os.path.join(DISK, "out")):
    (os.rmdir if sys.platform == "win32" else os.unlink)(at)      # the link only
shutil.rmtree(T, ignore_errors=True)
print("all passed" if not fails else f"{fails} FAILED")
sys.stdout.flush(); os._exit(bool(fails))
