#!/usr/bin/env python3
"""sessions stopped on Claude Code's usage-limit dialog move to an account with room, and a send is 'sent' only once
it is submitted. Live 2026-12-14: (1) at 14:36 three sessions sat on "You've hit your weekly limit · resets …" /
"What do you want to do?" with nothing saying why (no account had room: account 3's login had ended); (2) a send card
said 'ran: sent' while its text sat unsubmitted in the input box (the Enter was lost).
Stand-in tmux, tokenbaton and processes; never touches real panes.   python3 tests/limit-move.py"""
import importlib.machinery, importlib.util, json, os, stat, subprocess, sys, tempfile, time

TMP = tempfile.mkdtemp(prefix="baton-limit-test-")
os.environ["TOKENBATON_HOME"] = TMP                 # never the real state dir
os.environ.pop("TOKENBATON_BOARD_TEST", None)
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
board = bw.board
fails = nchecks = 0


def check(name, cond, detail=""):
    global fails, nchecks
    nchecks += 1
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


# ── the dialog as Claude Code draws it (weekly, from the 2026-12-14 sessions; the 5-hour one says 'session limit') ──
RULE = "─" * 60
WEEKLY = """● Waiting on the v3.2 render.

❯ <task-notification> a9e52796a03a712dc completed
  ⎿  You've hit your weekly limit · resets Dec 16, 12:30am (Asia/Kolkata)

 What do you want to do?

 ❯ 1. Stop and wait for limit to reset
   2. Wait here, then continue automatically at Dec 16, 12:30am
   3. Ask your admin for more usage

 Enter to confirm · Esc to cancel""".split("\n")
FIVE_H = [l.replace("weekly limit · resets Dec 16, 12:30am (Asia/Kolkata)", "session limit · resets 7:40pm (Asia/Kolkata)")
          .replace("Dec 16, 12:30am", "7:40pm") for l in WEEKLY]
# the same words only quoted in a reply, with the input box back below: not the dialog
QUOTED = ["● The owner saw: You've hit your weekly limit · resets Dec 16, 12:30am",
          "  and chose 1. Stop and wait for limit to reset. What do you want to do? next", "", RULE, "❯ ", RULE,
          "  account 3 · Opus"]

lp = bw.limit_prompt(WEEKLY)
check("weekly dialog detected", lp == {"kind": "weekly", "resets": "Dec 16, 12:30am (Asia/Kolkata)"}, lp)
lp = bw.limit_prompt(FIVE_H)
check("5-hour dialog detected", lp and lp["kind"] == "5-hour" and lp["resets"].startswith("7:40pm"), lp)
check("quoted text with the input box below is not the dialog", bw.limit_prompt(QUOTED) is None, bw.limit_prompt(QUOTED))
check("the limit line alone (copilot error, no options) is not the dialog",
      bw.limit_prompt(["  ⎿  You've hit your weekly limit · resets Dec 16", "", RULE, "❯ ", RULE]) is None)
check("baton reads the dialog as a prompt on screen (state ask)", board.prompt_at(WEEKLY) is not None)


# ── account choice and the move ──────────────────────────────────────────────
def script(name, body):
    p = os.path.join(TMP, name)
    open(p, "w").write("#!/usr/bin/env python3\nimport json, os, sys\n" + body)
    os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
    return p


# stand-in tokenbaton --pick [--not a,b]: the first account of $ROOM (best first) that isn't excluded
PICKS = os.path.join(TMP, "picks.jsonl")
bw.TOKENBATON = script("tokenbaton", f"""
a = sys.argv[1:]
if a[:1] == ["status"]:
    print("   3  support@example.com  -> DEAD: login ended"); sys.exit(0)
nots = a[a.index("--not") + 1].split(",") if "--not" in a else []
open({PICKS!r}, "a").write(json.dumps({{"not": nots, "home": os.environ.get("TOKENBATON_HOME")}}) + "\\n")
room = [x for x in os.environ.get("ROOM", "").split(",") if x and x not in nots]
if not room:
    print("tokenbaton: no logged-in account has room", file=sys.stderr); sys.exit(1)
print(room[0])
""")

USR1 = os.path.join(TMP, "usr1")
# a stand-in tokenbaton window process: notes the USR1 the real window traps
win = subprocess.Popen([sys.executable, "-c", f"import signal, time\n"
                        f"signal.signal(signal.SIGUSR1, lambda *a: open({USR1!r}, 'w').write('usr1'))\n"
                        "time.sleep(60)"])
time.sleep(0.3)

PANES = {}        # pane -> {"acct", "cpid", "wrapped", "screen"}
stopped, feed, keys = [], [], []
bw.claude_proc = lambda ppid: (PANES[ppid]["cpid"], 0) if ppid in PANES and PANES[ppid]["cpid"] else (None, 0)
bw._proc_env = lambda pid: {"CLAUDE_CONFIG_DIR": f"/home/x/.claude-{next(p['acct'] for p in PANES.values() if p['cpid'] == pid)}"}
bw.limit_wrapper = lambda cpid: (str(win.pid), TMP) if next(p for p in PANES.values() if p["cpid"] == cpid)["wrapped"] else ("", "")
bw.limit_stop = lambda cpid: stopped.append(cpid)
bw.sessions_stale = lambda: None
bw.meta_load = lambda: {"panes": {}}
bw.auto_feed = lambda mut: (lambda f: (mut(f), feed.append(f["wakes"][-1])))({"seq": 0, "wakes": []})


def sess(pid):
    p = PANES[pid]
    return board.Sess(id=pid, ppid=pid, title="t " + pid, acct=f"account {p['acct']}", state="ask",
                      body=p["screen"], foot="", draft="", suggest="")


bw.find = lambda pid: sess(pid) if pid in PANES and PANES[pid]["cpid"] else None


def tick(t):
    return bw.limit_tick([sess(p) for p in PANES if PANES[p]["cpid"]], now=t)


def picks():
    try:
        return [json.loads(x) for x in open(PICKS)]
    except OSError:
        return []


# 1. a tokenbaton window on account 4 stops on the weekly dialog; 4's meter is stale and still claims room
PANES["%1"] = {"acct": "4", "cpid": "111", "wrapped": True, "screen": WEEKLY}
os.environ["ROOM"] = "4,3"
T = 1_000_000.0
check("nothing within the grace period (the window's own watcher goes first)", tick(T) == [])
r = tick(T + bw.LIMIT_GRACE_S + 1)
check("moved once grace has passed", len(r) == 1 and r[0].get("ok"), r)
check("the account it is stopped on is never picked, even with a stale meter", r and r[0].get("to") == "3", r)
check("pick ran with --not 4 and the window's TOKENBATON_HOME", picks()[-1] == {"not": ["4"], "home": TMP}, picks())
for _ in range(40):                       # the window's SIGUSR1 handler writes its marker when the signal lands
    if os.path.exists(USR1):
        break
    time.sleep(0.05)
check("the window is told why (auto file) and signalled",
      open(os.path.join(TMP, f"go.{win.pid}.auto")).read() == "4 100 waiting\n" and os.path.exists(USR1))
check("its claude was stopped (the window then resumes it with 'continue')", stopped == ["111"], stopped)
log = [json.loads(x) for x in open(bw.LIMIT_LOG_F)]
check("the switch is logged", log[-1].get("ok") and log[-1]["from"] == "4" and log[-1]["to"] == "3", log[-1:])
sec = bw.limit_section(now=T + 60)
check("the snapshot shows the switch", "account 4 → 3" in sec, sec)
check("no option was pressed", not any("send-keys" in k for k in keys), keys)

# 2. not again until the retry interval, and the same pane is forgotten once off the dialog
check("no second move within the retry interval", tick(T + bw.LIMIT_GRACE_S + 5) == [])
PANES["%1"]["cpid"] = None
tick(T + 200)
check("off the dialog: forgotten", "%1" not in bw._limit_seen)

# 3. no account has room: left alone, one notice for the episode
PANES.clear(); stopped.clear(); feed.clear()
PANES["%2"] = {"acct": "4", "cpid": "222", "wrapped": True, "screen": WEEKLY}
PANES["%3"] = {"acct": "2", "cpid": "333", "wrapped": True, "screen": FIVE_H}
os.environ["ROOM"] = ""
T = 2_000_000.0
tick(T)
r = tick(T + bw.LIMIT_GRACE_S + 1)
check("no room: nothing stopped", stopped == [] and all(not x.get("ok") for x in r), (stopped, r))
check("one notice naming both sessions", len(feed) == 1 and "%2" in feed[0]["text"] and "%3" in feed[0]["text"]
      and "no account has room" in feed[0]["text"], feed)
check("the notice carries the accounts' status (why: a dead login)", feed and "DEAD" in feed[0]["text"], feed)
tick(T + bw.LIMIT_GRACE_S + 1 + bw.LIMIT_RETRY_S + 1)
check("still no room a minute later: no second notice", len(feed) == 1, len(feed))
check("snapshot says they're stopped and why", "STOPPED" in bw.limit_section(now=T + 100)
      and "no account has room" in bw.limit_section(now=T + 100))

# 4. an account frees up (a login is renewed): they move, never onto an account another session is stopped on
os.environ["ROOM"] = "2,1"          # 2's meter is stale: %3 is stopped on 2 right now
r = tick(T + bw.LIMIT_GRACE_S + 1 + 2 * bw.LIMIT_RETRY_S + 2)
check("both move once an account has room", len(r) == 2 and all(x.get("ok") for x in r), r)
check("never onto an account another session is stopped on", {x["pane"]: x["to"] for x in r} == {"%2": "1", "%3": "1"}, r)

# 5. the episode ends; a later one gets its own notice
PANES.clear()
tick(T + 1000)
PANES["%4"] = {"acct": "1", "cpid": "444", "wrapped": True, "screen": WEEKLY}
os.environ["ROOM"] = ""
tick(T + 2000)
tick(T + 2000 + bw.LIMIT_GRACE_S + 1)
check("a new episode raises a new notice", len(feed) == 2, len(feed))

# 6. a plain claude pane (no tokenbaton window): stopped, then resumed on the picked account with 'continue'
PANES.clear(); stopped.clear()
PANES["%5"] = {"acct": "4", "cpid": "555", "wrapped": False, "screen": WEEKLY}
os.makedirs(os.path.join(bw.HOME, ".claude", "sessions"), exist_ok=True)
real_open = open
SID = "da5e6e58-1e9c-427b-b9fd-e5f3cccafda7"


def fake_open(path, *a, **k):
    if str(path).endswith("/.claude/sessions/555.json"):
        import io
        return io.StringIO(json.dumps({"sessionId": SID}))
    return real_open(path, *a, **k)


bw.open = fake_open
bw.board.tmux = lambda *a: (keys.append(a), "bash\n" if a[0] == "display-message" else "")[1]
os.environ["ROOM"] = "5"
T = 3_000_000.0
tick(T)
r = tick(T + bw.LIMIT_GRACE_S + 1)
sent = [a for a in keys if a[0] == "send-keys"]
check("plain pane: claude stopped", stopped == ["555"], stopped)
check("plain pane: resumed on 5 with continue", r and r[0].get("ok") and sent and
      sent[0][-1].endswith(f"tokenbaton 5 --resume {SID} continue") and sent[1][-1] == "Enter", sent)
del bw.open
win.kill()


# ── a send is 'sent' only once submitted ─────────────────────────────────────
HOOKS_LINE = "✶ Burrowing… (running UserPromptSubmit hooks… 0/3 · 0s)"     # live 2026-12-19 11:48, %271


def screen_with(box, busy=False):
    """busy: False, True (a working line) or 'hooks' (Claude's UserPromptSubmit hooks running: the text stays in the
    box until they finish)"""
    work = [HOOKS_LINE, ""] if busy == "hooks" else ["✢ Thinking… (3s)"] if busy else []
    return "\n".join(["● done."] + work + [RULE, "❯ " + box, RULE, "  account 3 · Opus"])


class Pane:
    """a stand-in pane: what the box shows after each Enter (a lost Enter leaves the text)"""
    def __init__(self, after_enters):
        self.after, self.enters, self.box, self.busy = after_enters, 0, "", False

    def tmux(self, *a):
        if a[0] == "send-keys" and a[-1] == "Enter":
            self.enters += 1
            self.box, self.busy = self.after[min(self.enters, len(self.after)) - 1]
        elif a[0] == "send-keys" and "-l" in a:
            self.box = a[-1]
        elif a[0] == "capture-pane":
            if self.box is None:           # no input box: Claude restarting, or exited
                return "tokenbaton: account 4 is at 100% usage; switching f4721f4a automatically\n"
            return screen_with(self.box, self.busy)
        elif a[0] == "display-message":
            return "4242\n"
        return ""


bw.SEND_CONFIRM_S = 0.4
bw.SEND_RECHECK_S = 0.6
bw.SEND_RECHECK_MAX_S = 0.8
bw.SEND_UNKNOWN_S = 2.0
bw.transcript_mark = lambda pid: None         # no transcript unless a test gives one (never the real ones)
board.runs_claude = lambda ppid, depth=4: ppid == "4242"     # the stand-in pane runs Claude unless a test says not
bw.kick = lambda pid: None
bw.clear_input = lambda pid, draft="": None
idle = lambda: board.Sess(id="%9", state="idle", draft="", ppid="")
busy = lambda: board.Sess(id="%9", state="busy", draft="", ppid="")

p = Pane([("", True)]); bw.board.tmux = p.tmux
bw.type_text(idle(), "run the tests", True)
check("submitted at once: one Enter", p.enters == 1, p.enters)

p = Pane([("run the tests", False), ("", True)]); bw.board.tmux = p.tmux
bw.type_text(idle(), "run the tests", True)
check("lost Enter: pressed once more, then submitted", p.enters == 2, p.enters)

p = Pane([("run the tests", False)]); bw.board.tmux = p.tmux
try:
    bw.type_text(idle(), "run the tests", True)
    err = ""
except ValueError as e:
    err = str(e)
check("never submitted: fails after the second Enter", "not submitted" in err and p.enters == 2, (err, p.enters))

p = Pane([("run the tests", True)]); bw.board.tmux = p.tmux
try:
    bw.type_text(busy(), "run the tests", True)
    err = ""
except ValueError as e:
    err = str(e)
check("a busy session with the text still in its box is not 'sent' (unconfirmed), and gets no second Enter",
      "unconfirmed" in err and p.enters == 1, (err, p.enters))

p = Pane([("", True)]); bw.board.tmux = p.tmux
bw.type_text(busy(), "queue this", True)
check("a busy session whose box emptied (message queued) is submitted", p.enters == 1)

# Claude restarting under the send (an account switch, as at 14:40): no box, claude running: not confirmed
board.runs_claude = lambda ppid, depth=4: ppid == "4242"
p = Pane([(None, False)]); bw.board.tmux = p.tmux
try:
    bw.type_text(idle(), "Plan approved. Proceed", True)
    err = ""
except ValueError as e:
    err = str(e)
check("Claude restarting under the send: not 'sent' (unconfirmed), and no second Enter into a screen with no box",
      "unconfirmed" in err and "not submitted" not in err and p.enters == 1, (err, p.enters))
board.runs_claude = lambda ppid, depth=4: False
p = Pane([(None, False)]); bw.board.tmux = p.tmux
bw.type_text(idle(), "/exit", True)
check("a send that ends Claude (/exit) counts as submitted", p.enters == 1, p.enters)

# ── an /exit card (live 2026-12-14 15:17, c:3847abb7b8 to 'Auto account cycling'): Claude exited, but its last frame
# (the box with '❯ /exit' and the slash menu) stayed on screen above tokenbaton's resume prompt; baton read that as
# 'not submitted', pressed Enter into tokenbaton's "[Enter] continue on next account" prompt and failed the card ──
EXITED = "\n".join(["✻ Sautéed for 5m 45s · done 3:17 PM", "", RULE, "❯ /exit", RULE,
                    "  ❯ /exit                                               Exit the CLI",
                    "    /context                                            Show what fills the context",
                    "", "Resume this session with:", "claude --resume 785c5ccf-d43c-4e61-b38c-42b98226200e",
                    "tokenbaton: [Enter] continue 785c5ccf on next account, q to quit:"])
LIVE_EXIT = "\n".join(["● done.", "", RULE, "❯ /exit", RULE, "  account 3 · Opus"])


class ExitPane:
    """a pane sent /exit: Claude stays up for `exit_after` seconds after the first Enter (its shutdown), showing the box
    with /exit, then exits leaving that frame and tokenbaton's prompt; gone=True: the pane/window closes instead"""
    def __init__(self, exit_after=0.0, gone=False):
        self.enters, self.t, self.exit_after, self.gone, self.box = 0, None, exit_after, gone, ""

    def exited(self):
        return self.t is not None and time.time() - self.t >= self.exit_after

    def tmux(self, *a):
        if a[0] == "send-keys" and a[-1] == "Enter":
            self.enters += 1
            self.t = self.t or time.time()
        elif a[0] == "send-keys" and "-l" in a:
            self.box = a[-1]
        elif a[0] == "capture-pane":
            return "" if (self.gone and self.exited()) else EXITED if self.exited() else LIVE_EXIT.replace("/exit", self.box)
        elif a[0] == "display-message":
            return "" if (self.gone and self.exited()) else "999\n" if self.exited() else "4242\n"
        return ""


def send_err(pane, text, sess=None):
    bw.board.tmux = pane.tmux
    try:
        bw.type_text(sess or idle(), text, True)
        return ""
    except ValueError as e:
        return str(e)


bw.EXIT_CONFIRM_S = 2.0
board.runs_claude = lambda ppid, depth=4: ppid == "4242"
p = ExitPane()
err = send_err(p, "/exit")
check("/exit: Claude exited, its last frame still shows '❯ /exit': submitted, no second Enter",
      not err and p.enters == 1, (err, p.enters))
p = ExitPane(exit_after=1.0)
err = send_err(p, "/exit")
check("/exit: Claude takes a second to shut down (box still shows /exit): submitted, one Enter",
      not err and p.enters == 1, (err, p.enters))
p = ExitPane(gone=True)
err = send_err(p, "/exit")
check("/exit: the pane closes / window disappears: submitted", not err and p.enters == 1, (err, p.enters))
p = ExitPane(gone=True)
err = send_err(p, "wrap up and quit")
check("any send where the pane goes away counts as submitted", not err and p.enters == 1, (err, p.enters))
p = ExitPane(exit_after=0.0)
err = send_err(p, "finish")
check("any send after which Claude exits counts as submitted (no Enter into tokenbaton's prompt)",
      not err and p.enters == 1, (err, p.enters))
p = ExitPane(exit_after=999)
err = send_err(p, "/exit")
check("/exit still in a live Claude's box past the wait: not submitted (real failure kept)",
      "not submitted" in err and p.enters == 2, (err, p.enters))
bw.find = lambda pid: idle()
bw.sessions_stale = lambda: None
bw.exit_block = lambda pid, s=None: ""
p = ExitPane(); bw.board.tmux = p.tmux
board.tb_waiting = lambda ppid: False
bw.EXIT_QUIET_S = 0.5
r = bw.exit_session("%9")
check("exit card: exit_session says 'ended'", r.startswith("ended") and p.enters == 1, (r, p.enters))

# the card path: type_wait says 'sent' only when confirmed, and raises otherwise (the card then shows failed)
bw.find = lambda pid: idle()
bw.sessions_stale = lambda: None
p = Pane([("deploy it", False)]); bw.board.tmux = p.tmux
try:
    res = bw.type_wait("%9", "deploy it", True)
except ValueError as e:
    res = "error: " + str(e)
check("card: an unsubmitted send fails instead of saying 'sent'", res.startswith("error:") and "not submitted" in res, res)
p = Pane([("", True)]); bw.board.tmux = p.tmux
check("card: a submitted send says 'sent'", bw.type_wait("%9", "deploy it", True) == "sent")
p = Pane([("deploy it", False)]); bw.board.tmux = p.tmux
try:
    r = bw.card_act("/api/send", "%9", idle(), {"text": "deploy it", "cop": {"why": "t"}})
except ValueError as e:
    r = "error: " + str(e)
check("/api/send card path fails too", r.startswith("error:"), r)

# ── live 2026-12-19 11:48 (c:38aeb7e0d2, q199 'Rescope' to %271): the prompt was submitted, but Claude Code keeps the text
# in the box while its UserPromptSubmit hooks run ('hooks… 0/3'), and the session already counted as busy (its
# sub-agents), so the check read 'not submitted', pressed Enter again and failed the card. A second Enter only ever goes
# into an idle box that still shows the text sent ──
RESCOPE = "Owner decision on #44609: rescope it. Split it into smaller steps, each one a builder can finish"
for who, sess_ in (("idle", idle), ("busy", busy)):
    p = Pane([(RESCOPE, "hooks"), ("", True)])
    err = send_err(p, RESCOPE, sess_())
    check(f"hooks running, the text still in the box ({who} before): submitted, one Enter",
          not err and p.enters == 1, (err, p.enters))
check("the live hooks screen reads as hooks running",
      bw.submit_hooks_running(screen_with(RESCOPE[:60], "hooks").split("\n")))
check("an old hooks line in the transcript, far above the box, does not",
      not bw.submit_hooks_running(["● " + HOOKS_LINE] + ["● line"] * 12 + [RULE, "❯ x", RULE]))
p = Pane([(RESCOPE[:58], True)])
err = send_err(p, RESCOPE)
check("idle before, working after with the (wrapped) text still in the box: submitted, one Enter",
      not err and p.enters == 1, (err, p.enters))
p = Pane([("", True)])
err = send_err(p, RESCOPE)
check("the box empty after Enter and Claude at work: submitted, one Enter", not err and p.enters == 1, (err, p.enters))
p = Pane([("", False)])
err = send_err(p, RESCOPE)
check("the box empty after Enter but no turn started: not 'sent' (unconfirmed), one Enter",
      "unconfirmed" in err and "no turn started" in err and p.enters == 1, (err, p.enters))
p = Pane([("", False)])
err = send_err(p, "/clear")
check("a slash command starts no turn: the emptied box is enough", not err and p.enters == 1, (err, p.enters))
p = Pane([("a note the user started typing", True)])
err = send_err(p, RESCOPE)
check("the box holds other text after Enter: the sent text left it; no Enter submits the other text",
      not err and p.enters == 1, (err, p.enters))
p = Pane([("[Pasted text #1 +4 lines]", False)])
err = send_err(p, "a long text Claude shows folded")
check("a paste still showing as '[Pasted text …]' is not submitted: Enter once more, then it fails",
      "not submitted" in err and p.enters == 2, (err, p.enters))
p = Pane([(RESCOPE[:58], False)])
err = send_err(p, RESCOPE)
check("really not submitted (the text still in an idle box): Enter once more, then it fails",
      "not submitted" in err and p.enters == 2, (err, p.enters))
p = Pane([(RESCOPE[:58], False), ("", True)])
err = send_err(p, RESCOPE)
check("a lost Enter on an idle box: the second Enter submits it", not err and p.enters == 2, (err, p.enters))


class SlowHooks(Pane):
    """the 11:48 timing: the hooks line shows up only after the first look window, the text still in the box"""
    def __init__(self, after_s):
        super().__init__([(RESCOPE[:58], True)]); self.after_s, self.t = after_s, None

    def tmux(self, *a):
        if a[0] == "send-keys" and a[-1] == "Enter":
            self.t = self.t or time.time()
        r = super().tmux(*a)
        if a[0] == "capture-pane" and self.t and time.time() - self.t >= self.after_s:
            return screen_with(self.box, "hooks")
        return r


p = SlowHooks(0.7)
err = send_err(p, RESCOPE, busy())
check("busy before, hooks show only after the first wait: no second Enter, submitted on the look again",
      not err and p.enters == 1, (err, p.enters))
check("still_in_box: wrapped start, paste, other text",
      bw.still_in_box(RESCOPE[:40] + "  ", RESCOPE) and bw.still_in_box("[Pasted text #2 +9 lines]", "a\nb")
      and not bw.still_in_box("something else", RESCOPE) and not bw.still_in_box("", RESCOPE))

# ── live 2026-12-19 13:44 (c:d8a0ce4164, q201 to %271 'no-ms drain → develop'): the session was busy with 5 sub-agents and
# 18 background tasks and drew no input box; the card failed 'nothing confirmed it and its input box isn't showing'
# while the prompt had gone in. No box is unknown, not failed: look again for SEND_UNKNOWN_S, take the transcript as
# proof, never press Enter again without a box, and say 'unconfirmed' if nothing settles it ──
BUSY_NO_BOX = "\n".join(["● Running 5 agents…", "  ⎿  18 background tasks", "", "✢ Orchestrating… (2m 10s · esc to interrupt)",
                         "", "  account 3 · Opus"])
check("the busy, boxless screen reads as busy with no box", bw.look_screen(BUSY_NO_BOX.split("\n")) == (None, True),
      bw.look_screen(BUSY_NO_BOX.split("\n")))


class BusyNoBox(Pane):
    """after Enter the screen shows Claude working and no input box; write(): what lands in the transcript (and when)"""
    def __init__(self, write=None, after_s=0.0, scr=None):
        super().__init__([(None, True)]); self.write, self.after_s, self.t, self.done = write, after_s, None, False
        self.scr = scr or BUSY_NO_BOX

    def tmux(self, *a):
        if a[0] == "send-keys" and a[-1] == "Enter":
            self.t = self.t or time.time()
        r = super().tmux(*a)
        if self.t and self.write and not self.done and time.time() - self.t >= self.after_s:
            self.write(); self.done = True
        if a[0] == "capture-pane" and self.t:
            return self.scr
        return r


QUIET_NO_BOX = "\n".join(["● 5 agents finished · 18 background tasks", "  ⎿  Release CI fix round 3 on Legion", "",
                          "  ↑/↓ to select · Enter to view"])
TR = os.path.join(TMP, "transcript.jsonl")
LIFT = "Lift all: remove forge:hold from the parked issues and queue them into develop"


def tr_line(**d):
    with open(TR, "a") as f:
        f.write(json.dumps(d) + "\n")


def tr_reset():
    open(TR, "w").close()
    tr_line(type="user", message={"role": "user", "content": LIFT}, timestamp="2026-12-19T08:00:00Z")   # an older send


tr_reset()
bw.transcript_mark = lambda pid: (TR, os.path.getsize(TR))
p = BusyNoBox(lambda: tr_line(type="attachment", attachment={"type": "queued_command", "prompt": LIFT}), after_s=1.0)
t0 = time.time(); err = send_err(p, LIFT, busy())
check("busy, no box, then the transcript records the queued send: submitted, one Enter",
      not err and p.enters == 1 and time.time() - t0 < bw.SEND_UNKNOWN_S, (err, p.enters))
tr_reset()
p = BusyNoBox(lambda: tr_line(type="queue-operation", operation="enqueue", content=f"<pasted_content id=\"1\">\n{LIFT}\n"
                              "</pasted_content>"), after_s=0.5)
err = send_err(p, LIFT, busy())
check("busy, no box, Claude Code's queue-operation enqueue of the (pasted) text: submitted, one Enter",
      not err and p.enters == 1, (err, p.enters))
tr_reset()
p = BusyNoBox(lambda: tr_line(type="user", message={"role": "user", "content": [{"type": "text", "text": LIFT}]}),
              after_s=0.5, scr=QUIET_NO_BOX)
err = send_err(p, LIFT, idle())
check("idle before, no box (the live %271 case: its turn recorded at 13:44:31): submitted, one Enter",
      not err and p.enters == 1, (err, p.enters))
tr_reset()
p = BusyNoBox()
t0 = time.time(); err = send_err(p, LIFT, busy())
check("busy, no box, no evidence: 'unconfirmed' after the window, never 'not submitted', no second Enter",
      err.startswith("unconfirmed") and "not submitted" not in err and p.enters == 1
      and time.time() - t0 >= bw.SEND_UNKNOWN_S, (err, p.enters))
p = BusyNoBox(lambda: tr_line(type="user", isSidechain=True, message={"role": "user", "content": LIFT}))
err = send_err(p, LIFT, busy())
check("a sub-agent's turn with the same text does not confirm it", err.startswith("unconfirmed") and p.enters == 1,
      (err, p.enters))
tr_reset()
p = BusyNoBox(scr=QUIET_NO_BOX)
err = send_err(p, LIFT, idle())
check("idle before, no box, not working, no evidence: 'unconfirmed', no second Enter",
      err.startswith("unconfirmed") and p.enters == 1, (err, p.enters))
tr_reset()
check("an older turn before the mark does not confirm a new send",
      not bw.sent_in_transcript((TR, os.path.getsize(TR)), LIFT) and bw.sent_in_transcript((TR, 0), LIFT))
bw.transcript_mark = lambda pid: None


class LateBox(Pane):
    """busy with no box for a while, then an idle box still holding the text: the Enter was lost; one more is safe"""
    def __init__(self):
        super().__init__([(None, True), ("", True)]); self.t = None

    def tmux(self, *a):
        if a[0] == "send-keys" and a[-1] == "Enter":
            self.t = self.t or time.time()
            if self.enters >= 1:
                self.enters += 1; self.box, self.busy = "", True; return ""
        r = super().tmux(*a)
        if a[0] == "capture-pane" and self.t and self.enters == 1:
            return BUSY_NO_BOX if time.time() - self.t < 1.2 else screen_with(LIFT[:58], False)
        return r


p = LateBox()
err = send_err(p, LIFT, busy())
check("no box while busy, then an idle box with the text: Enter once more only then, submitted",
      not err and p.enters == 2, (err, p.enters))

print(f"\n{nchecks - fails}/{nchecks} passed")
sys.exit(1 if fails else 0)
