#!/usr/bin/env python3
"""A stand-in Claude whose login was refused, for tests only: it writes the refusal into its transcript the way Claude
Code 2.1.353 does (an assistant entry with "error":"authentication_failed", apiErrorParams.login_expired), marks its
session record 'waiting' (dialog open), draws the 'Login expired' line and the /login dialog as on 2026-12-20, and logs
every key it is sent to $FAKE_KEYS (nothing may ever be chosen on that screen). SIGTERM ends it, as it ends Claude.
Usage: FAKE_SID=<uuid> FAKE_KEYS=<file> FAKE_TX=<transcript> fake-login.py"""
import json, os, signal, sys, termios, time, tty
open("/proc/self/comm", "w").write("claude")          # baton tells a session by a claude process in the pane
sid, keys, tx = os.environ["FAKE_SID"], os.environ["FAKE_KEYS"], os.environ["FAKE_TX"]
ts = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
C = {"separators": (",", ":"), "ensure_ascii": False}       # compact, as Claude Code writes its transcripts
with open(tx, "a") as f:
    f.write(json.dumps({"type": "user", "message": {"role": "user", "content": "BATON LEDGER: your line a1 ..."},
                        "timestamp": ts, "sessionId": sid}, **C) + "\n")
    f.write(json.dumps({"type": "assistant", "timestamp": ts, "apiErrorParams": {"login_expired": True},
                        "error": "authentication_failed", "isApiErrorMessage": True, "sessionId": sid,
                        "message": {"role": "assistant", "content": [{"type": "text",
                                    "text": "Login expired · Sign in again to continue"}]}}, **C) + "\n")
rec = os.path.join(os.environ["HOME"], ".claude", "sessions", f"{os.getpid()}.json")
d = json.load(open(rec)) if os.path.exists(rec) else {"pid": os.getpid(), "sessionId": sid}
d.update(status="waiting", waitingFor="dialog open", startedAt=int((time.time() - 60) * 1000))
json.dump(d, open(rec, "w"), separators=(",", ":"))        # compact, as Claude Code writes it
RULE = "─" * 72
sys.stdout.write("\n".join([
    "● Step 1 done; waiting on the release.", "",
    "❯ BATON LEDGER: your line a1 “check the release”: no update for 12 h", "  ⎿  1 skill available", "",
    "∷ Login expired · Sign in again to continue", "", "❯ /login", "", RULE, "  Login", "",
    "  Your login expired. Sign in again to continue.", "", "  Select login method:", "",
    "  ❯ 1. Claude account with subscription · Individual, Team, or Enterprise",
    "    2. Anthropic Console account · API usage billing",
    "    3. 3rd-party platform · Bedrock, Microsoft Foundry, Google Vertex AI", "", "  esc to cancel", ""]))
sys.stdout.flush()
fd = sys.stdin.fileno()
old = termios.tcgetattr(fd)
tty.setcbreak(fd)


def bye(*_):                                           # as Claude does on SIGTERM: the terminal back as it was
    termios.tcsetattr(fd, termios.TCSADRAIN, old)
    sys.exit(0)


signal.signal(signal.SIGTERM, bye)
try:
    while True:
        c = os.read(fd, 64)
        if not c:
            time.sleep(1)
            continue
        with open(keys, "ab") as f:
            f.write(c)
finally:
    termios.tcsetattr(fd, termios.TCSADRAIN, old)
