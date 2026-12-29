#!/usr/bin/env python3
"""Reopening a saved conversation by its ID, on the server: the copilot's "new" card with "resume", /api/new's start, the
line typed into the window, and the snapshot. Throwaway home and conversations, a recorded tmux: no window, no Claude.
The whole way with a window, the launcher and a stand-in Claude: tests/winboard.py (test_resume).
    python3 tests/resume-id.py"""
import datetime, importlib.machinery, importlib.util, json, os, re, subprocess, sys, tempfile, threading, time, types

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]   # tests/typing.py must not stand in for typing
BIN = os.path.join(HERE, "..", "bin")
T = os.path.realpath(tempfile.mkdtemp(prefix="baton-resume-test-"))
HOME, OUT = os.path.join(T, "home"), os.path.join(T, "other disk")
for d in (os.path.join(HOME, "Projects", "app"), os.path.join(HOME, ".claude", "sessions"), os.path.join(HOME, ".claude", "projects"),
          os.path.join(OUT, "game"), os.path.join(T, "acc", "panes")):
    os.makedirs(d)
os.environ.update(TOKENBATON_HOME=os.path.join(T, "acc"), HOME=HOME, USERPROFILE=HOME, TOKENBATON_BOARD_AUTOLABEL="0")
for k in ("TOKENBATON_BOARD_TEST", "TOKENBATON_TEST_LAUNCH", "TMUX", "CLAUDE_CONFIG_DIR"):
    os.environ.pop(k, None)
L = importlib.machinery.SourceFileLoader("bw", os.path.join(BIN, "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""), flush=True); fails += not cond


def sid(n):
    return f"{n:08d}-aaaa-4000-8000-00000000000a"


def save(n, cwd, text="fix the login page", base=".claude", later=""):
    cwd = os.path.realpath(cwd).replace("/", os.path.sep)
    d = os.path.join(HOME, base, "projects", re.sub(r"[^A-Za-z0-9]", "-", cwd))
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, sid(n) + ".jsonl")
    with open(f, "w", encoding="utf-8") as h:
        for x in ({"type": "summary"}, {"type": "user", "cwd": later or cwd, "message": {"content": "<system-reminder>x</system-reminder>" + text}},
                  {"type": "assistant", "cwd": cwd, "message": {"content": []}}):
            h.write(json.dumps(x) + "\n")
    return f


# ── a recorded tmux ──
ran, live = [], ["%1"]


def tmux(*a):
    ran.append(a)
    if a[0] == "list-sessions":
        return "0\n"
    if a[0] == "new-window":
        live.append(f"%{len(live) + 1}")
        return live[-1] + "\n"
    return ""


def S(pid, title):
    return types.SimpleNamespace(id=pid, loc="0:1", title=title, acct="account 1", state="idle", since=datetime.datetime.now(), body=[], draft="",
                                 suggest="", foot="", bg="", ppid="1", harness="claude", tb_prompt=None)


bw.board.tmux = tmux
bw.panes_info = lambda rows=None: {p: {"cwd": APP, "session": "0", "window": "1", "npanes": 1, "alt": False, "size": (100, 40)} for p in live}
APP = os.path.join(HOME, "Projects", "app").replace("\\", "/")
bw._cache, bw._cache_t = [S("%1", "engine work")], time.time()
bw.sessions = lambda fresh=False: bw._cache
where = {}                                        # pane -> the conversation in it
bw.session_id_for = lambda pid: where.get(pid)
bw.meta_server_check = lambda: None
card = lambda **a: bw.cop_card({"do": "new", **a}, {})
opened = lambda: sum(a[0] == "new-window" for a in ran)


def refused(**req):
    n = opened()
    try:
        bw.start_session(req, {"why": ""})
    except ValueError as ex:
        return ex if opened() == n else f"a window opened: {ex}"
    return "started"


# ── found ──
f1 = save(1, APP, "fix the login page sk-ant-api03-" + "a" * 60)
c = card(resume=sid(1), why="as asked")
check("the card names the conversation, its folder and what it was about", not c.get("invalid") and c["resume"] == sid(1)
      and c["dir"] == "~/Projects/app" and c["resumes"]["first"].startswith("fix the login page"), c)
check("…without a key someone pasted there", "sk-ant-api03" not in json.dumps(c), c)
check("…in the tray's line too", sid(1) in bw._card_sum(c)[1] and "reopen conversation" in bw._card_sum(c)[1], bw._card_sum(c))
check("no prompt is needed", c["prompt"] == "" and not c.get("invalid"))
check("a dir given with it doesn't matter: its own folder wins", card(resume=sid(1), dir="~/Projects")["dir"] == "~/Projects/app")
check("capitals and spaces around an ID are taken", card(resume=f" {sid(1).upper()} ")["resume"] == sid(1))
check("it is a card type of its own for automatic approval", (bw.card_key(c), bw.learn_class(c)) == ("new · reopen",) * 2)
check("two of them are two cards", bw.dec_target(c) != bw.dec_target({**c, "resume": sid(2)}))
r = bw.start_session({"resume": sid(1), "prompt": "go on; it's $HOME"}, {"why": ""})
typed = " ".join(str(x) for a in ran if a[0] == "send-keys" for x in a)
check("one window, in its folder", opened() == 1 and next(a for a in ran if a[0] == "new-window")[8] == APP, ran)
check("the ID is in no line typed into the shell", sid(1) not in typed and "--resume-from" in typed, typed)
f = os.path.join(T, "acc", "resume", r["id"][1:])
check("…its window's launcher takes it from a file", open(f).read().strip() == sid(1))
check("the prompt goes along, quoted", bw.shlex.quote("go on; it's $HOME") in typed, typed)
check("the result says what happened", bw.new_done(r) == f"reopened conversation {sid(1)} in ~/Projects/app", bw.new_done(r))
ex = refused(resume=sid(1))
check("asked again while it starts: refused, with where it is", isinstance(ex, bw.ConversationOpen) and ex.show == r["id"], ex)
live.remove(r["id"])
check("its window gone: it can be reopened", not card(resume=sid(1)).get("invalid"))
bw._resuming.clear()

# ── where it belongs ──
save(3, os.path.join(OUT, "game"))
check("outside home: its own folder all the same", bw.start_session({"resume": sid(3)})["dir"] == os.path.join(OUT, "game").replace("\\", "/"))
check("…which a plain new session still may not use", "no such folder in your home" in str(refused(dir=os.path.join(OUT, "game"))))
save(4, APP, later=os.path.join(OUT, "game"))
check("it moved between folders: the one it is filed under", card(resume=sid(4))["dir"] == "~/Projects/app", card(resume=sid(4)))
save(5, os.path.join(HOME, "gone"))
check("its folder is gone: said, nothing starts", "a folder that is gone" in str(refused(resume=sid(5))))
ctx = {"key": "p-0001", "rule": "~/Projects/other", "name": "other"}
check("a project copilot can't reopen another project's", "must start in" in bw.pcop_scope([card(resume=sid(1))], ctx, {})[0].get("invalid", ""))

# ── unknown, malformed, or with what can't go along ──
c = card(resume=sid(99))
check("unknown: the card says so", "no saved Claude Code conversation " + sid(99) in c.get("invalid", ""), c)
check("…and nothing starts", "no saved Claude Code conversation" in str(refused(resume=sid(99))))
for bad in ("abc", sid(1)[:-1], sid(1) + "0", sid(1) + "; rm -rf ~", "$(id)", "../../" + sid(1), sid(1).replace("-", ""), "*" * 36, sid(1) + "\nid", 7, [sid(1)]):
    check(f"malformed {str(bad)[:44]!r}: refused, nothing starts", "is not a conversation ID" in str(refused(resume=bad))
          and "is not a conversation ID" in card(resume=bad).get("invalid", ""), (refused(resume=bad), card(resume=bad)))
check("not with a worktree", "worktree" in str(refused(resume=sid(1), worktree=True)))
check("not with another harness", isinstance(refused(resume=sid(1), harness="codex"), ValueError))
check("no resume field: a new session as before", "invalid" not in card(prompt="x") and "resume" not in card(prompt="x"))

# ── open already ──
where["%1"] = sid(1)
c = card(resume=sid(1))
check("open in a session: the card names it and leads there", "already open in “engine work” (%1)" in c.get("invalid", "") and c.get("show") == "%1", c)
ex = refused(resume=sid(1))
check("…nothing starts, and the page can show it", isinstance(ex, bw.ConversationOpen) and ex.show == "%1", ex)
bw._cache[0].tb_prompt = {"sid": sid(1)[:8], "question": "", "why": "exit"}
check("…also when its Claude ended and the window offers to continue it", card(resume=sid(1)).get("show") == "%1")
bw._cache[0].tb_prompt, where["%1"] = None, sid(8)
p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
reg = os.path.join(HOME, ".claude", "sessions", f"{p.pid}.json")
json.dump({"pid": p.pid, "sessionId": sid(1), "name": "elsewhere", "startedAt": int(time.time() * 1000)}, open(reg, "w"))
c = card(resume=sid(1))
check("open in a terminal that isn't baton's: refused, named", "already open in “elsewhere”, which isn't one of baton's" in c.get("invalid", "") and not c.get("show"), c)
p.kill(); p.wait()
check("that one ended: free again", not card(resume=sid(1)).get("invalid"), card(resume=sid(1)))

# ── two at once ──
got, th = [], [threading.Thread(target=lambda: got.append(refused(resume=sid(1)))) for _ in range(4)]
n = opened()
[t.start() for t in th]; [t.join() for t in th]
check("asked for four times at once: one window", opened() == n + 1, got)

# ── another account ──
f6 = save(6, APP, base=".claude-2")
check("saved by an account of its own folder: found", card(resume=sid(6))["dir"] == "~/Projects/app")
bw.start_session({"resume": sid(6)})
g = os.path.join(HOME, ".claude", "projects", os.path.basename(os.path.dirname(f6)), sid(6) + ".jsonl")
check("…and every account can continue it: the same file, not a copy", os.path.samefile(f6, g))
save(7, APP)
ran.clear(); bw.start_session({"resume": sid(7), "account": "2"})
check("an account asked for is passed on", re.search(r"tokenbaton'? 2 --resume-from ", " ".join(map(str, sum(ran, ())))), ran)

# ── the snapshot ──
where["%1"] = sid(8)
snap = bw.cop_snapshot()
check("a session's line shows its conversation", f"· conversation {sid(8)}" in next(l for l in snap.splitlines() if l.startswith("- %1")), snap[:1500])
check("the copilot is told of the field", '"resume": "<conversation ID>"' in bw.COP_SYSTEM)
print("all passed" if not fails else f"{fails} FAILED")
sys.stdout.flush(); os._exit(bool(fails))
