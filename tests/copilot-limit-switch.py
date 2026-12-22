#!/usr/bin/env python3
"""the copilot leaves an account that hit its usage limit. Live 2026-12-14: the copilot kept its stored account (2,
weekly meter at 100%) for every turn and answered each one with "You've hit your weekly limit", while other
accounts had room. A turn refused for a usage limit now asks tokenbaton --pick for the best other account, saves it
and resumes the same conversation there; if every account is out it says so. Stand-in claude and tokenbaton
scripts, no tmux, no network.   python3 tests/copilot-limit-switch.py"""
import importlib.machinery, importlib.util, json, os, stat, sys, tempfile

TMP = tempfile.mkdtemp(prefix="baton-coplimit-test-")
os.environ["TOKENBATON_HOME"] = TMP                 # never the real state dir
os.environ.pop("TOKENBATON_BOARD_TEST", None)
os.environ.pop("TOKENBATON_COPILOT_FAKE", None)
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = nchecks = 0


def check(name, cond, detail=""):
    global fails, nchecks
    nchecks += 1
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def script(name, body):
    p = os.path.join(TMP, name)
    open(p, "w").write("#!/usr/bin/env python3\nimport json, os, sys\n" + body)
    os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
    return p


CALLS = os.path.join(TMP, "calls.jsonl")
# stand-in tokenbaton-profile: <acct> claude-args; accounts listed in $LIMITED answer with the weekly-limit error
bw.PROFILE = script("profile", f"""
acct, args = sys.argv[1], sys.argv[2:]
sys.stdin.read()
sid = args[args.index("--resume") + 1] if "--resume" in args else args[args.index("--session-id") + 1]
open({CALLS!r}, "a").write(json.dumps({{"acct": acct, "resume": "--resume" in args, "sid": sid}}) + "\\n")
if acct in os.environ.get("LIMITED", "").split(","):
    kind = os.environ.get("KIND", "")
    if kind == "login":          # live 2026-12-20: the account's login had ended
        print(json.dumps({{"type": "result", "is_error": True, "session_id": sid,
                          "result": "Failed to authenticate: this login reached its time limit and cannot be renewed."}}))
        sys.exit(1)
    if kind:                     # the shape Claude Code 2026-12-15 printed: exit 0, the refusal as an assistant message
        msg = {{"5h": "You've hit your 5-hour limit \\u00b7 resets 3:40pm (Asia/Kolkata)",
               "odd": "Out of credit for now"}}[kind]
        print(json.dumps({{"type": "assistant", "session_id": sid, "error": "rate_limit",
                          "message": {{"model": "<synthetic>", "content": [{{"type": "text", "text": msg}}]}}}}))
        print(json.dumps({{"type": "result", "subtype": "success", "is_error": True, "session_id": sid,
                          "api_error_status": 429, "api_error_type": "rate_limit_error",
                          "api_error": "usage_limit_reached", "result": msg}}))
        sys.exit(0)
    print(json.dumps({{"type": "result", "is_error": True, "session_id": sid,
                      "result": "You've hit your weekly limit \\u00b7 resets Dec 15, 8:30pm (Asia/Kolkata)"}}))
    sys.exit(1)
print(json.dumps({{"type": "system", "subtype": "init", "session_id": sid}}))
print(json.dumps({{"type": "assistant", "session_id": sid,
                  "message": {{"content": [{{"type": "text", "text": "answered on " + acct}}]}}}}))
print(json.dumps({{"type": "result", "is_error": False, "session_id": sid, "result": "answered on " + acct}}))
""")
# stand-in tokenbaton --pick: $PICK (empty: no account has room)
bw.TOKENBATON = script("tokenbaton", """
pick = os.environ.get("PICK", "")
if not pick:
    sys.exit(1)
print(pick)
""")
bw.cop_tool_flags = lambda: ["--tools", ""]
bw.cop_prompt = lambda *a, **k: ("PROMPT", [], None)
bw.snap_seen = lambda sid: None
bw.snap_seen_save = lambda *a, **k: None
bw.touch_lines = lambda: []
bw._cop_partial["ok"] = False


def calls():
    try:
        return [json.loads(x) for x in open(CALLS)]
    except OSError:
        return []


def turn():
    os.environ.pop("_", None)
    try:
        open(CALLS, "w").close()
        bw.cop_turn("hello", "", [], lambda ev: None)
        return ""
    except ValueError as e:
        return str(e)


# 1. stored account 2 is out for the week, pick says 4: the turn answers on 4, which is saved
bw.cop_state({"acct": "2", "sid": "11111111-1111-1111-1111-111111111111", "since": 1})
os.environ.update(LIMITED="2", PICK="4")
err = turn()
c = calls()
check("a limited account's turn still answers", err == "", err)
check("tried 2 first, then 4", [x["acct"] for x in c] == ["2", "4"], c)
check("the same conversation resumes on 4", c[-1]["resume"] and c[-1]["sid"] == "11111111-1111-1111-1111-111111111111", c)
check("account 4 is saved for the next turn", bw.cop_state().get("acct") == "4", bw.cop_state())

# 2. the next turn goes straight to 4
err = turn()
check("next turn uses 4 directly", [x["acct"] for x in calls()] == ["4"], calls())

# 3. 4 runs out too, pick still says 4 (stale meters): no loop, a clear error
os.environ.update(LIMITED="2,4", PICK="4")
err = turn()
check("pick returning the same limited account: error, no loop", "usage limit" in err and len(calls()) == 1, (err, calls()))

# 4. every account out: pick has nothing
os.environ.update(LIMITED="2,4", PICK="")
err = turn()
check("no account with room: says every account is at its limit", "every account" in err, err)
check("account kept as it was", bw.cop_state().get("acct") == "4", bw.cop_state())

# 5. a non-limit failure still goes through the old path (fresh conversation once), no account switch
os.environ.update(LIMITED="", PICK="5")
bw.cop_state({"acct": "3", "sid": "22222222-2222-2222-2222-222222222222"})
err = turn()
check("a healthy account is not switched", {x["acct"] for x in calls()} == {"3"}, calls())

# 6. live 2026-12-15: "You've hit your 5-hour limit", exit 0 (the old pattern knew only weekly/session/opus/usage)
SID = "33333333-3333-3333-3333-333333333333"
for kind, what in (("5h", "a 5-hour limit"), ("odd", "a limit worded some new way (api_error usage_limit_reached)")):
    bw.cop_state({"acct": "3", "sid": SID, "since": 1})
    os.environ.update(LIMITED="3", PICK="1", KIND=kind)
    err = turn()
    c = calls()
    check(f"{what}: moves to the picked account", err == "" and [x["acct"] for x in c] == ["3", "1"], (err, c))
    check(f"{what}: the same conversation resumes there", c[-1:] and c[-1]["resume"] and c[-1]["sid"] == SID, c)
    check(f"{what}: conversation id and new account kept",
          bw.cop_state().get("sid") == SID and bw.cop_state().get("acct") == "1", bw.cop_state())

# 7. live 2026-12-20: the account's login has ended: moved like a full account, marked logged out, one notice
import time
bw.HOME = TMP                                       # login_rows reads profiles here, never the real ones
os.makedirs(os.path.join(TMP, ".claude-3"))
cred = os.path.join(TMP, ".claude-3", ".credentials.json")
json.dump({"claudeAiOauth": {"refreshToken": "r", "refreshTokenExpiresAt": (time.time() + 20 * 86400) * 1000}}, open(cred, "w"))
os.utime(cred, (time.time() - 60,) * 2)
bw.cop_state({"acct": "3", "sid": SID, "since": 1})
os.environ.update(LIMITED="3", PICK="1", KIND="login")
bw._login_kick.clear()
err = turn()
c = calls()
check("login ended: moves to the picked account", err == "" and [x["acct"] for x in c] == ["3", "1"], (err, c))
check("login ended: the same conversation resumes there", c[-1]["resume"] and c[-1]["sid"] == SID, c)
check("login ended: conversation id and new account kept",
      bw.cop_state().get("sid") == SID and bw.cop_state().get("acct") == "1", bw.cop_state())
check("login ended: account 3 counts as logged out", os.path.exists(os.path.join(bw.ACC, "login-dead.3")))
check("login ended: the login loop is woken", bw._login_kick.is_set())
n1, n2 = bw.login_tick(), bw.login_tick()
check("login ended: one notice naming account 3 and its sign-in", len(n1) == 1 and "tokenbaton login 3" in n1[0] and n2 == [], (n1, n2))
bw.cop_state({"acct": "3", "sid": SID, "since": 1})
os.environ["PICK"] = ""
err = turn()
check("login ended, no other account: says which needs signing in, once", "account 3 needs signing in" in err and len(calls()) == 1, err)
check("login ended, no other account: the conversation is kept", bw.cop_state().get("sid") == SID, bw.cop_state())
os.environ.pop("KIND", None)
check("pattern: a limit is not a login", not bw.COP_LOGIN_RE.search("You've hit your 5-hour limit"))
check("pattern: 5-hour wording", bool(bw.COP_LIMIT_RE.search("You've hit your 5-hour limit · resets 3:40pm")))
check("pattern: Opus wording", bool(bw.COP_LIMIT_RE.search("You've hit your Opus limit · resets Dec 16")))

print(f"\n{nchecks - fails}/{nchecks} passed")
sys.exit(1 if fails else 0)
