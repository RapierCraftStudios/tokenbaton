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

print(f"\n{nchecks - fails}/{nchecks} passed")
sys.exit(1 if fails else 0)
