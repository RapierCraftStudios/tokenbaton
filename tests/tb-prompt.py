#!/usr/bin/env python3
"""tokenbaton's own prompt ('tokenbaton: [Enter] continue <sid> on next account, q to quit: ') wins over every screen
   heuristic. Live 2026-12-15: 'AlterLab subscription pricing plan' sat 13 h on it as 'waiting on its own job', because
   Claude's last frame above it (tests/fixtures/panes/tb-prompt-subagent.ansi: a running sub-agent row, '1 shell, 2
   monitors') still decided the state; it never reached 'needs you', the inbox or the tray, and its key cards expired.
   Checks: 'needs you' with options Enter / q whatever the hook says; Claude closed with /exit is 'your move' (still with
   the options); a transcript quoting the line while Claude runs is not the prompt; a narrow pane's wrapped line is;
   key cards Enter and q are valid, run (q with its Enter, the line cleared first), never run by themselves, and don't
   expire while the prompt is on screen; typed replies are refused; 'needs you since' holds; the check costs nothing.
   python3 tests/tb-prompt.py"""
import datetime, importlib.machinery, importlib.util, json, os, sys, tempfile, time

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-tbprompt-test-")    # never the real state dir
os.environ.pop("TOKENBATON_BOARD_TEST", None)
HERE = os.path.dirname(os.path.realpath(__file__))
FIX = os.path.join(HERE, "fixtures", "panes")
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
board = bw.board
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


SCREENS, HOOKS, SENT, CLAUDE = {}, {}, [], {"on": False}


def fake_tmux(*a):
    if a[0] == "list-sessions":
        return "x"
    if a[0] == "list-panes":
        return "\n".join(f"{p}\t0.{i}\t/home/u/p\t{1000 + i}\t1:1" for i, p in enumerate(SCREENS))
    if a[0] == "capture-pane":
        return SCREENS[a[a.index("-t") + 1]]
    if a[0] == "send-keys":
        SENT.append(a)
    return ""


board.tmux = fake_tmux
board.runs_claude = lambda pid, depth=4: CLAUDE["on"]       # Claude has exited: only the wrapper's read is left
board.agent_of = lambda ppid: (None, None)
WRAP = {"on": True}
board.tb_waiting = lambda ppid: WRAP["on"]                    # the tokenbaton window's script still runs
board.hook_states = lambda: dict(HOOKS)
OLDW = {"w": "", "old": False}
board.tb_wrapper = lambda ppid, depth=3: OLDW["w"]            # the window's tokenbaton process (stand-in)
board.tb_old = lambda w: OLDW["old"]                          # does it run tokenbaton from before claim_session?
bw._bg_where = lambda *a, **k: ([], "")
bw.claude_proc = lambda *a, **k: ("", "")
bw.kick = lambda *a, **k: None
bw.sessions_stale = lambda: None
tbp = open(os.path.join(FIX, "tb-prompt-subagent.ansi")).read()
frame = tbp.split("\nResume this session with:")[0]            # the same pane before Claude exited
p148 = open(os.path.join(FIX, "pane148.ansi")).read()


def look(text, hook=None, pid="%1"):
    SCREENS.clear(); HOOKS.clear()
    SCREENS[pid] = text
    if hook:
        HOOKS[pid] = (hook, datetime.datetime.now() - datetime.timedelta(minutes=3))
    out = board.scan()
    s = out[0] if out else None
    if s:
        bw._with_job(s)
    return s


# (0) the control: Claude's own frame, sub-agents running, is 'waiting on its own job' (as before)
CLAUDE["on"] = True
s = look(frame, "idle")
check("control: Claude's frame with a running sub-agent is 'waiting on its own job'", s.state == "job" and "sub-agent" in s.job, (s.state, s.job))
CLAUDE["on"] = False

# (1) the reported pane: the prompt under that same frame is 'needs you', whatever the hook says
for hook in (None, "idle", "busy", "ask"):
    s = look(tbp, hook)
    check(f"prompt under a running-sub-agent footer, hook {hook}: needs you", s.state == "ask" and not s.job, (s.state, s.job))
s = look(tbp, "idle")
check("…its options are Enter (continue on the next account) and q (quit)", [k for k, _ in bw.options(s)] == ["Enter", "q"], bw.options(s))
check("…why: no account had room, on account 3", s.tb_prompt["why"] == "limit" and s.acct == "account 3", (s.tb_prompt, s.acct))
check("…the question says so", "account 3 is at 100% usage" in bw.dec_question_text(s) and bw.dec_question_text(s).endswith("(Enter), or quit (q)?"),
      bw.dec_question_text(s))
d = bw.ser(s, {}, {})
check("…the page gets 'ask', the options and the prompt", d["state"] == "ask" and d["options"] == [("Enter", bw.board.TB_OPTIONS[0][1]),
      ("q", bw.board.TB_OPTIONS[1][1])] and d["tbwhy"] == "limit" and not d["job"], d)
check("…no reply box text", s.draft == "" and s.suggest == "", (s.draft, s.suggest))
t0 = s.since
time.sleep(0.01)
check("…'needs you since' holds from the first look", look(tbp, "idle").since == t0)
board._tb_seen = None                                          # a baton restart
check("…and survives a restart", look(tbp, "idle").since == t0)

# (2) not the prompt: Claude still running with a transcript that quotes the line; the line somewhere above
CLAUDE["on"] = True
s = look(tbp, "idle")
check("Claude running, the line on its screen: not tokenbaton's prompt", not getattr(s, "tb_prompt", None), getattr(s, "tb_prompt", None))
CLAUDE["on"] = False
s = look(tbp + "\n~/p ➜ ls\nREADME.md", None)
check("the prompt answered long ago, a shell below it: not the prompt", s is None or not getattr(s, "tb_prompt", None))

WRAP["on"] = False
s = look(tbp.rstrip() + " q", "idle")
check("the window answered (q) and ended, its line still the last on screen: not the prompt", s is None or not getattr(s, "tb_prompt", None))
WRAP["on"] = True

# (3) a narrow pane wraps the line
wrapped = tbp.replace("on next account, q to qu", "on next account, q to qu\n", 1)
s = look(wrapped, "idle")
check("wrapped over two lines: still needs you", s.state == "ask" and s.tb_prompt["sid"] == "5f0c2a7e", (s.state, getattr(s, "tb_prompt", None)))

# (4) Claude closed on purpose (/exit): your move, with the same options; ended otherwise: needs you
ex = frame.split("\n")
bi = max(i for i, l in enumerate(board.unlink(ex)) if l.startswith("❯"))
ex[bi] = "❯\xa0/exit"                                          # Claude puts a no-break space after ❯
ex = "\n".join(ex) + "\nResume this session with:\nclaude --resume 5f0c2a7e-91d4-4b6a-8e3f-2c7d1a9b4e60\n" \
     "tokenbaton: [Enter] continue 5f0c2a7e on next account, q to quit: "
s = look(ex, "idle")
check("closed with /exit: your move, not 'waiting on its own job'", s.state == "idle" and not s.job and s.tb_prompt["why"] == "exit",
      (s.state, s.job, getattr(s, "tb_prompt", None)))
check("…its options are still Enter / q", [k for k, _ in bw.options(s)] == ["Enter", "q"])
ended = tbp.replace("tokenbaton: account 3 is at 100% usage; switching 5f0c2a7e automatically\n", "") \
           .replace("tokenbaton: no other logged-in profile with usage below 99%\n", "")
s = look(ended, "busy")
check("Claude ended some other way: needs you", s.state == "ask" and s.tb_prompt["why"] == "ended", (s.state, s.tb_prompt))

# (5) key cards: Enter and q valid; others refused; answer cards refused; never run by themselves
s = look(tbp, "idle")
live = {"%1": s}
for k in ("Enter", "q"):
    c = bw.cop_card({"do": "key", "to": "%1", "key": k}, live)
    check(f"key card {k} on the prompt is valid", not c.get("invalid"), c.get("invalid"))
for k in ("1", "Escape"):
    c = bw.cop_card({"do": "key", "to": "%1", "key": k}, live)
    check(f"key card {k} on the prompt is refused", bool(c.get("invalid")), c)
c = bw.cop_card({"do": "answer", "goal": "g1", "to": "%1", "key": "Enter"}, live)
check("a goal's answer card on it is refused", bool(c.get("invalid")), c)
check("auto mode / learned approvals: always yours", (bw.aa_hard({"do": "key", "to": "%1", "key": "Enter", "why": "continue"}, s) or ("",))[0] == "account switch",
      bw.aa_hard({"do": "key", "to": "%1", "key": "Enter"}, s))
bw.find = lambda pid: look(tbp, "idle") if pid == "%1" else None
SENT.clear()
try:
    bw.aa_run_card({"do": "key", "to": "%1", "key": "Enter"})
    r = "ran"
except Exception as e:
    r = str(e)
check("…an automatic run is refused and presses nothing", "always yours" in r and not SENT, (r, SENT))


def flat():
    out = []
    for a in SENT:
        a = list(a)
        while "send-keys" in a:
            i = a.index("send-keys")
            out.append(a[i + 3])
            a = a[i + 4:]
    return out


SENT.clear()
r = bw.batch_card({"do": "key", "to": "%1", "key": "q"})
check("an approved q card: clears the line, presses q and Enter", flat() == ["C-u", "q", "Enter"], (r, SENT))
SENT.clear()
r = bw.batch_card({"do": "key", "to": "%1", "key": "Enter"})
check("an approved Enter card: clears the line, presses Enter", flat() == ["C-u", "Enter"] and "next account" in r["done"], (r, SENT))
s1 = look(tbp, "idle")
check("…the prompt back (no account had room) is a new prompt", s1.since != t0, (s1.since, t0))
SENT.clear()
try:
    bw.batch_card({"do": "key", "to": "%1", "key": "Escape"})
    r = "ran"
except ValueError as e:
    r = str(e)
check("Escape is refused (the line would read as Enter)", "Enter continues" in r and not SENT, (r, SENT))
SENT.clear()
for text, want in (("hello, continue please", None), ("/exit", None), ("q", ["C-u", "q", "Enter"])):
    SENT.clear()
    try:
        bw.type_text(look(tbp, "idle"), text, enter=True)
        r = "typed"
    except ValueError as e:
        r = str(e)
    if want:
        check(f"a reply {text!r} quits", flat() == want, (r, SENT))
    else:
        check(f"a reply {text!r} is refused, nothing typed", "isn't running" in r and not SENT, (r, SENT))

# (6) key cards don't expire while the prompt is on screen (they did: the pane read as 'job', so 'off its prompt')
S = bw.ds()
now = time.time()
s = look(tbp, "idle")
s.since = datetime.datetime.fromtimestamp(now - 3600)
bw.dec_panes_gone = lambda pids: set()
for k in ("Enter", "q"):
    S.raise_item(f"c:tbkey{k}", "card", session="%1", title=f"press {k}", body={"do": "key", "to": "%1", "key": k, "why": "x"},
                 t=now - 600)
bw._decisions_build([s], now + 120)
for k in ("Enter", "q"):
    it = S.get(f"c:tbkey{k}")
    check(f"key card {k}: still pending with the prompt on screen for an hour", it["status"] == "pending", (it["status"], it.get("reason")))
check("…and the prompt is in the tray as an item", any(x["kind"] == "prompt" and x["session"] == "%1" for x in S.pending(kind="prompt")),
      S.pending(kind="prompt"))
s.state = "job"                                                 # the old reading: the cards expired at once
bw._dec_cache["key"] = None
bw._decisions_build([s], now + 180)
check("(the old reading would have expired them)", S.get("c:tbkeyEnter")["status"] == "expired", S.get("c:tbkeyEnter")["status"])

# (7) the usage-limit backstop leaves it alone (Claude is gone; its last frame may still show the limit dialog)
lim = frame + "\n  You've hit your weekly limit · resets 7pm\n  What do you want to do?\n  1. Stop and wait for limit to reset\n" \
      + tbp.split(frame, 1)[1]
s = look(lim, "idle")
moved = []
bw.limit_move = lambda *a, **k: moved.append(a) or {}
bw.codex_limit_tick = bw.pi_limit_tick = lambda *a, **k: []
bw.limit_pick = lambda *a, **k: ""                              # no account has room (never the real accounts)
bw.limit_tick([s], time.time() + 999)
check("the limit backstop doesn't act on tokenbaton's prompt", s.state == "ask" and not moved, moved)

# (7b) a window on older code, left on the prompt after its auto-switch found no room: once an account has room,
# baton presses Enter for it (no human step) and logs the move in switches.jsonl; an archived one stays parked
bw.limit_log = lambda rec: None
bw.sessions_stale = lambda: None
picks = []
bw.limit_pick = lambda acc, avoid=(), wenv=None: picks.append(acc) or ""
bw._tb_tried.clear(); bw._tb_last[0] = 0; bw._tb_pick.clear()
SENT.clear()
s = look(tbp, "idle")
r = bw.tb_limit_tick([s], time.time())
check("no account has room: nothing pressed", not SENT and r and r[0]["why"] == "no account has room", (r, SENT))
bw.limit_pick = lambda acc, avoid=(), wenv=None: "5"
bw._tb_tried.clear(); bw._tb_pick.clear()
r = bw.tb_limit_tick([s], time.time())
check("an account has room: baton presses Enter for it", flat() == ["C-u", "Enter"] and r[0]["ok"] and r[0]["to"] == "5", (r, SENT))
sw = [json.loads(l) for l in open(os.path.join(os.environ["TOKENBATON_HOME"], "switches.jsonl"))]
check("…and logs the switch in switches.jsonl (auto, by baton)", sw and sw[-1]["auto"] and sw[-1]["by"] == "baton"
      and sw[-1]["to"] == "5" and sw[-1]["from"] == "3" and sw[-1]["sid"] == "5f0c2a7e", sw)
SENT.clear()
r = bw.tb_limit_tick([look(tbp, "idle")], time.time() + 5)
check("…one window at a time, not again at once", not SENT, SENT)
bw.meta_update("%1", archived=True)
bw._tb_tried.clear(); bw._tb_last[0] = 0
SENT.clear()
r = bw.tb_limit_tick([look(tbp, "idle")], time.time() + 999)
check("an archived window on the prompt stays parked: nothing pressed", not SENT and not r, (r, SENT))
bw.meta_update("%1", archived=False)
for why_txt in (ended, ex):
    bw._tb_tried.clear(); bw._tb_last[0] = 0
    SENT.clear()
    bw.tb_limit_tick([look(why_txt, "idle")], time.time() + 1999)
    check("a window whose Claude was closed or ended (not a limit): left alone", not SENT, SENT)

# (7c) the window's own waiting line (new windows: no account has room, it retries by itself) and its parked line
wait = tbp.rsplit("\n", 2)[0] + "\ntokenbaton: waiting for an account with room for 5f0c2a7e; next check 13:30 · [Enter] check now, q to quit: "
s = look(wait, "idle")
check("waiting for room: needs you, with Enter (check now) and q", s.state == "ask" and s.tb_prompt["why"] == "waiting"
      and [k for k, _ in bw.options(s)] == ["Enter", "q"] and "13:30" in bw.dec_question_text(s), (s.state, getattr(s, "tb_prompt", None)))
check("…not 'waiting on its own job'", not s.job, s.job)
SENT.clear()
bw._tb_tried.clear(); bw._tb_last[0] = 0
bw.tb_limit_tick([s], time.time() + 2999)
check("…baton doesn't press anything: the window retries by itself", not SENT, SENT)
park = tbp.rsplit("\n", 2)[0] + ("\ntokenbaton: archived in baton, so 5f0c2a7e stays parked on no account until it is unarchived "
                                   "· [Enter] resume now, q to quit: ")
s = look(park, "idle")
check("parked (archived): your move, not needs you", s.state == "idle" and s.tb_prompt["why"] == "parked" and not s.job, (s.state, getattr(s, "tb_prompt", None)))

# (9) Claude Code's 'This session belongs to another account' (live 2026-12-15: %38 sat on it a day as idle; its window
# ran tokenbaton from 12-06, before claim_session, whose old wrapper resumed account 1's conversation on account 4)
SID = "7d3e9a10-55c2-4f0e-9b1a-0c4d2e6f8a13"
board.claude_run = lambda ppid, depth=4: (SID, "4")
fl = frame.split("\n")
box = max(i for i, l in enumerate(fl) if board.unlink([l])[0].startswith("❯"))
DIALOG = ["▔" * 60, "  This session belongs to another account", "", "  Started as    another account",
          "  Logged in as  user-b@example.com (Example)", "", "  ❯ Exit Claude Code", "    Change login",
          "    Copy to user-b@example.com (Example) and continue", "", "  enter to confirm · esc to exit"]
owner = "\n".join(fl[:box - 1] + DIALOG)
CLAUDE["on"] = True
for hook in (None, "idle", "busy"):
    s = look(owner, hook)
    check(f"the 'belongs to another account' dialog is 'needs you' (hook {hook})", s.state == "ask" and s.tb_prompt["why"] == "owner"
          and not s.job, (s.state, getattr(s, "tb_prompt", None), s.job))
check("…its one option is Esc (exit Claude Code), never 'Copy to … and continue'", [k for k, _ in bw.options(s)] == ["Esc"], bw.options(s))
check("…on the account Claude runs on, with what happened", s.acct == "account 4" and "logged in as user-b@example.com (Example) (account 4)"
      in s.tb_prompt["question"] and s.tb_prompt["question"].endswith("Exit Claude Code (Esc)?")
      and bw.dec_question_text(s).startswith("Claude Code stopped on 'This session belongs to another account'"), (s.acct, s.tb_prompt["question"]))
short = "\n".join(fl[:box - 1] + DIALOG[:7])               # a short pane cuts its footer off
s = look(short, "idle")
check("…a short pane without its footer: still the dialog", s.state == "ask" and s.tb_prompt["why"] == "owner", (s.state, getattr(s, "tb_prompt", None)))
quoted = "\n".join(fl[:box - 1] + ["  The window said: This session belongs to another account"] + fl[box - 1:])
s = look(quoted, "idle")
check("…the words quoted in a transcript, the input box below: not the dialog", not getattr(s, "tb_prompt", None), getattr(s, "tb_prompt", None))
s = look(owner, "idle")
live = {"%1": s}
check("key card Esc on it is valid", not bw.cop_card({"do": "key", "to": "%1", "key": "Esc"}, live).get("invalid"))
for k in ("Enter", "q", "1", "Down"):
    check(f"key card {k} on it is refused", bool(bw.cop_card({"do": "key", "to": "%1", "key": k}, live).get("invalid")))
check("…never automatic (auto mode, learned approvals)", (bw.aa_hard({"do": "key", "to": "%1", "key": "Esc"}, s) or ("",))[0] == "account switch")
bw.find = lambda pid: look(owner, "idle") if pid == "%1" else None
SENT.clear()
r = bw.batch_card({"do": "key", "to": "%1", "key": "Esc"})
check("an approved Esc card presses Escape only", flat() == ["Escape"] and "Esc" in r["done"], (r, SENT))
SENT.clear()
try:
    bw.type_text(look(owner, "idle"), "continue please", enter=True); r = "typed"
except ValueError as e:
    r = str(e)
check("…a typed reply is refused, nothing typed", "belongs to another account" in r and not SENT, (r, SENT))
bw._tb_tried.clear(); bw._tb_last[0] = 0; SENT.clear()
bw.tb_limit_tick([look(owner, "idle")], time.time() + 3999)
check("…baton's limit tick leaves it alone", not SENT, SENT)
CLAUDE["on"] = False

# (10) Enter on a window that runs tokenbaton from before claim_session: its Enter would resume the conversation on
# another account unclaimed (that is how %38 and %42 got there). baton quits it (q) and resumes the conversation with
# the current tokenbaton in the pane's shell, which claims it for the account with room.
FULL = "5f0c2a7e-91d4-4b6a-8e3f-2c7d1a9b4e60"
open(os.path.join(os.environ["TOKENBATON_HOME"], "go.777.session"), "w").write(FULL + "\n")
ALIVE = {"on": True}
bw._proc_args = lambda pid: ["bash", "/home/u/.local/bin/claude-go", ""] if str(pid) == "777" else []
bw._proc_ppid = lambda pid: "1000" if str(pid) == "777" else ""
bw._proc_comm = lambda pid: "bash" if str(pid) == "1000" else ""
bw._proc_alive = lambda pid: ALIVE["on"]
bw._proc_env = lambda pid: {}
bw.TB_RELAUNCH_WAIT_S = 3
board_tmux = board.tmux
board.tmux = lambda *a: "bash" if a[0] == "display" else board_tmux(*a)
OLDW.update(w="777", old=True)
bw.find = lambda pid: look(tbp, "idle") if pid == "%1" else None
SENT.clear()
r = bw.batch_card({"do": "key", "to": "%1", "key": "Enter"})
check("Enter on a pre-12-08 window: quits it (q), no Enter on the old prompt", flat() == ["C-u", "q", "Enter"] and "claims it" in r["done"], (r, SENT))
time.sleep(0.6)
check("…nothing typed while the old wrapper still runs", flat() == ["C-u", "q", "Enter"], SENT)
ALIVE["on"] = False
time.sleep(0.6)
typed = [a for a in SENT if "-l" in a]
check("…once its shell is back: the same command with --resume <full id>, then Enter",
      typed and typed[0][typed[0].index("-l") + 1] == f"/home/u/.local/bin/claude-go --resume {FULL}" and flat()[-1] == "Enter", SENT)
ALIVE["on"] = True
bw._proc_ppid = lambda pid: "1"                               # started by something other than the pane's shell
SENT.clear()
try:
    bw.batch_card({"do": "key", "to": "%1", "key": "Enter"}); r = "ran"
except ValueError as e:
    r = str(e)
check("…not from the pane's shell: refused with what to type, nothing pressed", f"claude-go --resume {FULL}" in r and not SENT, (r, SENT))
bw._proc_ppid = lambda pid: "1000" if str(pid) == "777" else ""
bw.limit_pick = lambda acc, avoid=(), wenv=None: "5"
bw._tb_tried.clear(); bw._tb_last[0] = 0; bw._tb_pick.clear(); SENT.clear()
r = bw.tb_limit_tick([look(tbp, "idle")], time.time() + 4999)
sw = [json.loads(l) for l in open(os.path.join(os.environ["TOKENBATON_HOME"], "switches.jsonl"))]
check("…baton's limit tick relaunches it the same way and logs it (relaunched)", flat()[:3] == ["C-u", "q", "Enter"] and r and r[0]["ok"]
      and sw[-1].get("relaunched") and sw[-1]["by"] == "baton", (r, SENT, sw[-1]))
OLDW.update(old=False)
SENT.clear()
bw.batch_card({"do": "key", "to": "%1", "key": "Enter"})
check("a window on current tokenbaton: Enter is pressed as before", flat() == ["C-u", "Enter"], SENT)
OLDW.update(w="")
board.tmux = board_tmux

# (8) cost: the check is a substring test on the last lines for every other pane
def first_look():                          # a pane whose text is new: an unchanged one costs next to nothing
    board._caps.clear(), board.chrome.cache_clear(), board._unsgr.cache_clear()
    board.scan()


for name, text in (("no prompt", p148), ("prompt", tbp)):
    SCREENS.clear(); HOOKS.clear(); SCREENS["%1"] = text; HOOKS["%1"] = ("idle", datetime.datetime.now())
    scr = [l.rstrip() for l in board.unlink(text.split("\n"))]
    while scr and not scr[-1]:
        scr.pop()
    gate = lambda: scr and "q to quit:" in scr[-1] or len(scr) > 1 and "q to quit:" in scr[-2] + scr[-1]
    n, best = 200, {}
    for _ in range(5):
        for k, f in (("gate", gate), ("tb_prompt", lambda: board.tb_prompt(scr)), ("scan", first_look)):
            t = time.perf_counter()
            for _ in range(n):
                f()
            best[k] = min(best.get(k, 1e9), (time.perf_counter() - t) / n * 1e6)
    print(f"     {name}: gate {best['gate']:.2f} µs, tb_prompt {best['tb_prompt']:.1f} µs of a {best['scan']:.0f} µs scan per pane")
    check(f"the gate ({name}) is under 1% of a pane's scan", best["gate"] < 0.01 * best["scan"], best)

scr = [l.rstrip() for l in board.unlink(p148.split("\n"))]
t = time.perf_counter()
for _ in range(2000):
    board.owner_dialog(scr)
od_us = (time.perf_counter() - t) / 2000 * 1e6
print(f"     'belongs to another account' check on a pane without it: {od_us:.2f} µs")
check("that check is under 1% of a pane's scan", od_us < 0.01 * best["scan"], (od_us, best["scan"]))

print("all ok" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
