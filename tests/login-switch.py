#!/usr/bin/env python3
"""An account whose login ended is handled like a full one: baton's backstop knows Claude Code's "Login expired · Select
login method" dialog (live 2026-12-20 20:42: two sessions sat on it for hours on account 4, whose
login had ended at 14:43), marks the account logged out, moves the session (never choosing a method,
never starting a login), and sends 'continue' once to a window on older code that resumed it without one.
Stand-ins only (no real pane, process, account or transcript).   python3 tests/login-switch.py"""
import importlib.machinery, importlib.util, json, os, stat, subprocess, sys, tempfile, time

TMP = tempfile.mkdtemp(prefix="baton-login-test-")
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


RULE = "─" * 80
# one of them, 2026-12-21 03:00 (capture-pane), its last lines (the prompt text made up)
LIVE = """❯ BATON LEDGER: your line a1 “check the release”: no update for 12 h: move it on,
  wait it on a condition, or say it needs the owner. Update it with tokenbaton-asks
  (wait / needs / done a1 PROOF-URL).
  ⎿  1 skill available

∷ Login expired · Sign in again to continue

❯ /login

{RULE}
  Login

  Your login expired. Sign in again to continue.

  Select login method:

  ❯ 1. Claude account with subscription · Individual, Team, or Enterprise
    2. Anthropic Console account · API usage billing
    3. 3rd-party platform · Bedrock, Microsoft Foundry, Google Vertex AI

  esc to cancel
Background update waiting while this panel is open""".replace("{RULE}", RULE).split("\n")
# the owner typed /login with nothing expired: theirs, never moved
BY_HAND = [l for l in LIVE if "xpired" not in l]
# a reply quoting the words, with the input box back below
QUOTED = ["● The session showed: Login expired · Sign in again to continue, then Select login method:",
          "  1. Claude account with subscription", "", RULE, "❯ ", RULE, "  account 3 · Opus"]
# the dialog closed (esc) and the input box is back
CLOSED = LIVE[:9] + ["", RULE, "❯ ", RULE, "  account 4 · Opus"]
WEEKLY = """  ⎿  You've hit your weekly limit · resets Dec 16, 12:30am (Asia/Kolkata)

 What do you want to do?

 ❯ 1. Stop and wait for limit to reset
   2. Wait here, then continue automatically at Dec 16, 12:30am
   3. Ask your admin for more usage

 Enter to confirm · Esc to cancel""".split("\n")

check("the live login-expired dialog is detected", bw.limit_prompt(LIVE) == {"kind": "login", "resets": ""}, bw.limit_prompt(LIVE))
check("a /login typed by hand (no expiry on screen) is not", bw.limit_prompt(BY_HAND) is None, bw.limit_prompt(BY_HAND))
check("quoted words with the input box below are not", bw.limit_prompt(QUOTED) is None, bw.limit_prompt(QUOTED))
check("the dialog closed, input box back: not", bw.limit_prompt(CLOSED) is None, bw.limit_prompt(CLOSED))
check("the usage-limit dialog is still the usage-limit dialog", (bw.limit_prompt(WEEKLY) or {}).get("kind") == "weekly")
t0 = time.perf_counter()
for _ in range(2000):
    bw.limit_prompt(LIVE + ["x"] * 3)
per = (time.perf_counter() - t0) / 2000 * 1e6
check(f"the check is cheap ({per:.0f} µs a screen)", per < 500, per)


def script(name, body):
    p = os.path.join(TMP, name)
    open(p, "w").write("#!/usr/bin/env python3\nimport json, os, sys\n" + body)
    os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
    return p


PICKS = os.path.join(TMP, "picks.jsonl")
bw.TOKENBATON = script("tokenbaton", f"""
a = sys.argv[1:]
nots = a[a.index("--not") + 1].split(",") if "--not" in a else []
dead = [n for n in "12345" if os.path.exists(os.path.join(os.environ["TOKENBATON_HOME"], "login-dead." + n))]
open({PICKS!r}, "a").write(json.dumps({{"not": nots, "dead": dead}}) + "\\n")
room = [x for x in os.environ.get("ROOM", "").split(",") if x and x not in nots and x not in dead]
if not room:
    sys.exit(1)
print(room[0])
""")

USR1 = os.path.join(TMP, "usr1")
win = subprocess.Popen([sys.executable, "-c", f"import signal, time\n"
                        f"signal.signal(signal.SIGUSR1, lambda *a: open({USR1!r}, 'w').write('usr1'))\n"
                        "time.sleep(60)"])
time.sleep(0.3)
HOMEX = os.path.join(TMP, "home")
os.makedirs(os.path.join(HOMEX, ".claude", "sessions"))
os.makedirs(os.path.join(HOMEX, ".claude", "projects", "p"))
SID = "6b0c2c4e-9a51-4d7e-8f43-2d1e5a7c9b10"
PANES = {}
stopped, keys, sent = [], [], []
bw.claude_proc = lambda ppid: (PANES[ppid]["cpid"], PANES[ppid].get("t0", 0)) if ppid in PANES and PANES[ppid]["cpid"] else (None, 0)
bw._proc_env = lambda pid: {"CLAUDE_CONFIG_DIR": f"/x/.claude-{next(p['acct'] for p in PANES.values() if p['cpid'] == pid)}",
                            "HOME": HOMEX}
bw.limit_wrapper = lambda cpid: (str(win.pid), TMP)
bw.limit_stop = lambda cpid: stopped.append(cpid)
bw.sessions_stale = lambda: None
bw.meta_load = lambda: {"panes": {}}
bw.auto_feed = lambda mut: None
bw.board.tmux = lambda *a: keys.append(a) or ""
bw.sendq_add = lambda pid, text, why, s=None: sent.append((pid, text))


def record(cpid, status):
    json.dump({"pid": int(cpid), "sessionId": SID, "status": status},
              open(os.path.join(HOMEX, ".claude", "sessions", f"{cpid}.json"), "w"))


def transcript(last_error):
    with open(os.path.join(HOMEX, ".claude", "projects", "p", SID + ".jsonl"), "w") as f:
        f.write(json.dumps({"type": "user", "message": {"content": "BATON LEDGER ..."}}) + "\n")
        f.write(json.dumps({"type": "assistant", "error": last_error, "message": {"content": []}} if last_error else
                           {"type": "assistant", "message": {"content": [{"type": "text", "text": "done"}]}}) + "\n")


def sess(pid, state="ask"):
    p = PANES[pid]
    return board.Sess(id=pid, ppid=pid, title="release check", acct=f"account {p['acct']}", state=state,
                      body=p["screen"], foot="", draft="", suggest="")


bw.find = lambda pid: sess(pid) if pid in PANES and PANES[pid]["cpid"] else None


def tick(t, state="ask"):
    return bw.limit_tick([sess(p, state) for p in PANES if PANES[p]["cpid"]], now=t)


# 1. the stuck session: on account 4's login dialog, Claude Code says 'waiting'; accounts 1 and 3 have room
PANES["%3"] = {"acct": "4", "cpid": "3100001", "screen": LIVE}
record("3100001", "waiting")
transcript("authentication_failed")
os.environ["ROOM"] = "4,1,3"
T = 1_000_000.0
check("nothing within the grace period (the window's own watcher goes first)", tick(T) == [])
r = tick(T + bw.LIMIT_GRACE_S + 1)
check("moved once grace has passed", len(r) == 1 and r[0].get("ok") and r[0]["kind"] == "login", r)
check("never back onto account 4", r and r[0].get("to") == "1", r)
check("account 4 is marked logged out for every window and pick (login-dead.4)",
      os.path.exists(os.path.join(TMP, "login-dead.4")))
for _ in range(40):
    if os.path.exists(USR1):
        break
    time.sleep(0.05)
check("the window is told why ('login' in its auto file) and signalled",
      open(os.path.join(TMP, f"go.{win.pid}.auto")).read() == "4 login waiting\n" and os.path.exists(USR1))
check("its Claude was stopped, nothing pressed on the dialog", stopped == ["3100001"] and not keys, (stopped, keys))
check("baton will look for the resumed conversation", "%3" in bw._login_nudge)
sec = bw.limit_section(now=T + 60)
check("the snapshot says it moved off an ended login", "off its ended login: account 4 → 1" in sec, sec)

# 2. the old window resumed it on account 1 without 'continue': the old dialog still above, new Claude idle
PANES["%3"].update(cpid="4400001", t0=T + 30)
record("4400001", "idle")
r = tick(T + 31)
check("a new Claude under the old dialog's words: no second move within its own grace", r == [] and stopped == ["3100001"], r)
check("…and no 'continue' while it has just started", sent == [])
r = tick(T + 31 + bw.LOGIN_NUDGE_S + 1, state="idle")
check("idle, still ending on the refusal: 'continue' sent once, through the send queue", sent == [("%3", "continue")], sent)
tick(T + 31 + bw.LOGIN_NUDGE_S + 30, state="idle")
check("…only once", len(sent) == 1, sent)
r = tick(T + 31 + bw.LIMIT_GRACE_S + 2 * bw.LIMIT_RETRY_S)
check("Claude Code says idle: the leftover words never move it again", stopped == ["3100001"] and all(not x.get("ok") for x in r), r)

# 3. a conversation that carried on by itself (a window on the current code passed 'continue'): no nudge
PANES.clear(); stopped.clear(); sent.clear(); bw._limit_seen.clear(); bw._limit_cpid.clear()
os.unlink(os.path.join(TMP, "login-dead.4"))
PANES["%5"] = {"acct": "4", "cpid": "3200001", "screen": LIVE}
record("3200001", "waiting")
transcript("authentication_failed")
T = 2_000_000.0
tick(T)
r = tick(T + bw.LIMIT_GRACE_S + 1)
check("second session moved too", r and r[0].get("ok"), r)
PANES["%5"].update(cpid="5500001", t0=T + 30, screen=["● done", RULE, "❯ ", RULE])
record("5500001", "idle")
transcript("")
tick(T + 30 + bw.LOGIN_NUDGE_S + 1, state="idle")
check("its turn was answered already: nothing sent", sent == [], sent)

# 4. no account has room: left on the dialog (never a login), one notice naming the ended login
PANES.clear(); stopped.clear(); bw._limit_seen.clear(); bw._limit_cpid.clear(); bw._limit_notice.clear()
notes = []
bw.auto_feed = lambda mut: (lambda f: (mut(f), notes.append(f["wakes"][-1]["text"])))({"seq": 0, "wakes": []})
PANES["%20"] = {"acct": "4", "cpid": "6600001", "screen": LIVE}
record("6600001", "waiting")
os.environ["ROOM"] = "4"
T = 3_000_000.0
tick(T)
r = tick(T + bw.LIMIT_GRACE_S + 1)
check("no room: not stopped, nothing pressed", stopped == [] and not keys and r and r[0].get("why") == "no account has room", r)
check("the notice says the login ended", notes and "login ended" in notes[0], notes)
win.kill()

# 5. the accounts list: a refusal since the credentials were written counts as an ended login
os.environ["TOKENBATON_PROFILES"] = "0"
real_home = bw.HOME
bw.HOME = HOMEX
for n in (6, 7):
    d = os.path.join(HOMEX, f".claude-{n}")
    os.makedirs(d, exist_ok=True)
    json.dump({"claudeAiOauth": {"refreshToken": "r", "refreshTokenExpiresAt": (time.time() + 9 * 86400) * 1000}},
              open(os.path.join(d, ".credentials.json"), "w"))
    json.dump({"oauthAccount": {"emailAddress": f"a{n}@example.com"}}, open(os.path.join(d, ".claude.json"), "w"))
    os.utime(os.path.join(d, ".credentials.json"), (time.time() - 60, time.time() - 60))
open(os.path.join(TMP, "login-dead.6"), "w").write("1\n")
rows = {r["n"]: r for r in bw.login_rows()}
check("refused since its last login: shown as ended", rows[6]["state"] == "dead", rows.get(6))
check("…another account is fine", rows[7]["state"] == "ok", rows.get(7))
check("…and its line says why", "refused" in bw._login_line(rows[6], time.time()), bw._login_line(rows[6], time.time()))
os.utime(os.path.join(HOMEX, ".claude-6", ".credentials.json"), (time.time() + 2,) * 2)   # `tokenbaton login 6` wrote it
check("logged in again (credentials newer than the refusal): fine", {r["n"]: r for r in bw.login_rows()}[6]["state"] == "ok")
bw.HOME = real_home

print(f"\n{nchecks - fails}/{nchecks} passed")
sys.exit(1 if fails else 0)
