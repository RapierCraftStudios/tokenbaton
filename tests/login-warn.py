#!/usr/bin/env python3
"""baton warns when an account's login is about to end (under 72 h) and again once it has, and lists dead or ending
logins in the copilot snapshot. Live 2026-12-14: account 3's login had ended 4 days before account 4 ran out; keepalive
said so only in its log and a desktop notification nobody sees over SSH. Fake profiles in a temp HOME, no tokens
printed, no network.   python3 tests/login-warn.py"""
import importlib.machinery, importlib.util, json, os, sys, tempfile, time

TMP = tempfile.mkdtemp(prefix="baton-login-test-")
os.environ["TOKENBATON_HOME"] = os.path.join(TMP, "acc")
os.environ["TOKENBATON_PROFILES"] = "4"
os.makedirs(os.environ["TOKENBATON_HOME"])
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
bw.HOME = os.path.join(TMP, "home")
fails = nchecks = 0


def check(name, cond, detail=""):
    global fails, nchecks
    nchecks += 1
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def profile(n, ends_in, email, refresh=True):
    d = os.path.join(bw.HOME, f".claude-{n}")
    os.makedirs(d, exist_ok=True)
    now = time.time()
    o = {"accessToken": f"SECRET-A{n}", "expiresAt": int((now + 3600) * 1000),
         "refreshTokenExpiresAt": int((now + ends_in) * 1000)}
    if refresh:
        o["refreshToken"] = f"SECRET-R{n}"
    json.dump({"claudeAiOauth": o}, open(os.path.join(d, ".credentials.json"), "w"))
    json.dump({"oauthAccount": {"emailAddress": email}}, open(os.path.join(d, ".claude.json"), "w"))


feed = []
bw.auto_feed = lambda mut: (lambda f: (mut(f), feed.append(f["wakes"][-1])))({"seq": 0, "wakes": []})
DAY = 86400
profile(1, 21 * DAY, "a@example.com")          # fine
profile(2, 40 * 3600, "b@example.com")         # ends in 40 h
profile(3, -4 * DAY, "c@example.com")          # ended 4 days ago
# profile 4 never set up: not listed

rows = {r["n"]: r["state"] for r in bw.login_rows()}
check("states: ok, ending, dead; an unset profile is skipped", rows == {1: "ok", 2: "ending", 3: "dead"}, rows)
lines = bw.login_tick()
check("one notice for the ending and the dead login", len(feed) == 1 and len(lines) == 2, (feed, lines))
t = feed[0]["text"] if feed else ""
check("the notice says ended, names account 3 and the fix", "ended" in t and "tokenbaton login 3" in t, t)
check("the notice names account 2's end and says keepalive can't extend it",
      "account 2" in t and "ends in 1d 15h" in t and "keepalive can't" in t, t)
check("no tokens in the notice", "SECRET" not in t)
bw.login_tick()
check("next check: no second notice for the same state", len(feed) == 1, len(feed))

# a restart keeps what it already said (remembered on disk)
bw._logins.update(t=0, rows=[])
bw.login_tick()
check("after a restart: still no repeat", len(feed) == 1, len(feed))

# account 2's login runs out: a second notice, the 'ended' one
profile(2, -60, "b@example.com")
bw.login_tick()
check("ending → ended raises the second notice", len(feed) == 2 and "account 2" in feed[1]["text"]
      and "ENDED" in feed[1]["text"], feed[-1:])

# account 3 logged in again: no notice, and its slot is cleared so a later expiry warns again
profile(3, 30 * DAY, "c@example.com")
bw.login_tick()
check("a fresh login raises nothing", len(feed) == 2, len(feed))
check("and is forgotten", "3" not in json.load(open(bw.LOGIN_SEEN_F)), json.load(open(bw.LOGIN_SEEN_F)))

sec = bw.login_section(now=time.time() + 1000)   # forces a fresh read
check("snapshot lists the dead login with its fix", "ACCOUNT LOGINS" in sec and "account 2" in sec
      and "tokenbaton login 2" in sec, sec)
check("snapshot leaves healthy logins out", "account 1" not in sec and "account 3" not in sec, sec)
profile(2, 30 * DAY, "b@example.com")
check("all fine: no section", bw.login_section(now=time.time() + 2000) == "")
profile(4, 10 * DAY, "d@example.com", refresh=False)
check("a profile logged out by hand shows as not logged in",
      "not logged in" in bw.login_section(now=time.time() + 3000), bw.login_section(now=time.time() + 3000))

print(f"\n{nchecks - fails}/{nchecks} passed")
sys.exit(1 if fails else 0)
