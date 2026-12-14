#!/usr/bin/env python3
"""Codex usage-limit moves and restarts (harness step 5), with two stand-in Codex logins (codex:1 and codex:2, fake
tokens, different ChatGPT accounts, sessions shared the way `tokenbaton login codex` links them) and stand-in Codex TUIs
(tests/codex/fake-codex.py, as `codex` on PATH) started through the real `tokenbaton codex` in a private tmux server.
Checks: a turn that ends on "You've hit your usage limit" (as a real rollout recorded it) is seen; after the grace
period baton marks that login's pool full, quits Codex and resumes the same thread on codex:2 with 'continue'; the first
turn after the move is checked; with no login left it says so and leaves the session alone; a resume the new login
can't use falls back to a fresh session there seeded with the thread's last turns; restart resumes the thread on the
same login; Claude's dialog moves are not involved.   python3 tests/codex-limits.py"""
import base64, importlib.machinery, importlib.util, json, os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]   # tests/typing.py must not stand in for typing
BIN = os.path.join(HERE, "..", "bin")
T = tempfile.mkdtemp(prefix="baton-cxlim-test-")
HOME, ACC, FB = os.path.join(T, "home"), os.path.join(T, "acc"), os.path.join(T, "bin")
SOCK = "baton-cxlim-%d" % os.getpid()
for d in (os.path.join(ACC, "panes"), os.path.join(HOME, "Projects", "app"), os.path.join(HOME, ".claude", "sessions"),
          os.path.join(HOME, ".codex", "sessions"), os.path.join(HOME, ".codex-2"), FB):
    os.makedirs(d, exist_ok=True)
os.symlink(os.path.join(HOME, ".codex", "sessions"), os.path.join(HOME, ".codex-2", "sessions"))
b64 = lambda o: base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip("=")
for home, acct, mail in ((".codex", "acct-one", "one@example.com"), (".codex-2", "acct-two", "two@example.com")):
    json.dump({"auth_mode": "chatgpt", "tokens": {"id_token": "x." + b64({"email": mail}) + ".y", "access_token": "TEST",
               "refresh_token": "TEST", "account_id": acct}}, open(os.path.join(HOME, home, "auth.json"), "w"))
open(os.path.join(FB, "codex"), "w").write(f"#!/bin/sh\nexec python3 {HERE}/codex/fake-codex.py \"$@\"\n")
os.chmod(os.path.join(FB, "codex"), 0o755)
OUT, CTL, FAIL = os.path.join(T, "codex-out.jsonl"), os.path.join(T, "ctl"), os.path.join(T, "resume-fails")
os.environ.update(TOKENBATON_HOME=ACC, HOME=HOME, TOKENBATON_TMUX_SOCKET=SOCK, TOKENBATON_BOARD_AUTOLABEL="0",
                  PATH=FB + ":" + os.environ["PATH"], TOKENBATON_CX_LIMIT_GRACE_S="5", TOKENBATON_LIMIT_RETRY_S="2")
for k in ("TOKENBATON_BOARD_TEST", "TMUX", "CODEX_HOME", "TOKENBATON_CODEX_HOME1", "TOKENBATON_CODEX_BIN"):
    os.environ.pop(k, None)
L = importlib.machinery.SourceFileLoader("bw", os.path.join(BIN, "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
board, H = bw.board, bw.harness
bw.hung_info = lambda pid: None
bw.sessions_stale = lambda: None
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else "")); fails += not cond


def tmux(*a):
    return subprocess.run(["tmux", "-L", SOCK, *a], capture_output=True, text=True).stdout


def wait(cond, t=10.0):
    end = time.time() + t
    while time.time() < end:
        try:
            if cond():
                return True
        except Exception:                      # noqa: BLE001
            pass
        time.sleep(0.2)
    return False


def sess(p):
    return next((s for s in board.scan() if s.id == p), None)


def runs():
    return [json.loads(l) for l in open(OUT)] if os.path.exists(OUT) else []


def ctl(p, line):
    open(CTL + p.strip("%"), "a").write(line + "\n")


def start(acct):
    p = tmux("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "t:", "-c", os.path.join(HOME, "Projects", "app"),
             "bash --norc --noprofile").strip()
    tmux("set-environment", "-t", "t", "FAKE_CTL", "")  # nothing global: each pane names its own control file
    bw.codex_type_cmd(p, f"export FAKE_CTL={CTL}{p.strip('%')} FAKE_OUT={OUT} FAKE_RESUME_FAIL={FAIL}; " + bw.codex_cmd(acct))
    wait(lambda: (s := sess(p)) is not None and s.harness == "codex" and s.sid, 15)
    return p


def pool_full(aid):
    return H.meter(H.account(aid).pool)["used"] == 100


try:
    tmux("-f", "/dev/null", "new-session", "-d", "-s", "t", "-x", "200", "-y", "50", "sleep 3600")
    check("both stand-in logins are usable Codex accounts", [a.id for a in H.ranked("codex")] == ["codex:1", "codex:2"],
          H.ranked("codex"))

    # ── 1. a limit, then a move to codex:2 resuming the same thread ──
    p = start("codex:1")
    s = sess(p)
    check("the session runs on codex:1", s and s.acct == "codex:1" and s.state == "idle", s and (s.acct, s.state))
    sid = s.sid
    bw.type_text(s, "write the upload test", enter=True)
    wait(lambda: sess(p).turn_ok_at > 0)
    ctl(p, "limit-error")
    check("a turn ending on 'You've hit your usage limit' is seen: limit_hit, idle",
          wait(lambda: "usage limit" in sess(p).limit_hit and sess(p).state == "idle"), sess(p).__dict__.get("limit_hit"))
    t0 = time.time()
    check("within the grace period nothing moves", bw.limit_tick(board.scan(), now=t0) == [])
    r = bw.limit_tick(board.scan(), now=t0 + 6)
    rec = r[0] if r else {}
    check("after it: moved from codex:1 to codex:2", rec.get("ok") and rec.get("from") == "codex:1" and rec.get("to") == "codex:2", r)
    check("…the reset time is kept from Codex's message", rec.get("resets") == "6:40 PM", rec.get("resets"))
    check("codex:1's pool is marked full (the picker and status skip it)", pool_full("codex:1") and
          [a.id for a in H.ranked("codex")] == ["codex:2"])
    check("the same pane now runs Codex on codex:2", wait(lambda: (x := sess(p)) is not None and x.acct == "codex:2", 15),
          sess(p) and sess(p).acct)
    last = runs()[-1] if runs() else {}
    check("…resuming the same thread with 'continue'", last.get("resumed") and last.get("sid") == sid
          and last.get("argv", [""])[-1] == "continue" and last.get("acct") == "codex:2", last)
    check("…with baton's approval mode and sandbox again", "on-request" in last.get("argv", []) and "workspace-write" in last.get("argv", []))
    check("the resumed turn finishes: the move is checked", wait(lambda: (bw.limit_tick(board.scan(), now=time.time()) or True)
                                                                  and bw.CX_MOVES.get(p, {}).get("state") == "checked", 10), bw.CX_MOVES.get(p))
    log = [json.loads(l) for l in open(bw.LIMIT_LOG_F)]
    check("the move is in baton's limit log, marked Codex", log and log[-1].get("harness") == "codex" and log[-1].get("to") == "codex:2", log[-1:])
    check("the snapshot's limit section shows it", "codex:1 → codex:2" in str(bw.limit_section(now=time.time())), bw.limit_section(now=time.time()))

    # ── 2. no login left: said once, the session left alone ──
    ctl(p, "limit-error")
    wait(lambda: "usage limit" in sess(p).limit_hit)
    cpid = sess(p).cpid
    t1 = time.time()
    bw.limit_tick(board.scan(), now=t1)
    r = bw.limit_tick(board.scan(), now=t1 + 6)
    check("codex:2 limited too: 'no account has room'", r and r[0].get("why") == "no account has room", r)
    check("…and Codex is left running as it was", os.path.exists(f"/proc/{cpid}") and sess(p).acct == "codex:2")
    feed = []
    bw.auto_feed = lambda mut: (lambda f: (mut(f), feed.append(f["wakes"][-1])))({"seq": 0, "wakes": []})
    bw._limit_notice.clear()
    bw.limit_tick(board.scan(), now=t1 + 20)
    bw.limit_tick(board.scan(), now=t1 + 40)
    check("…the owner gets one notice naming it (not one per try)", len(feed) == 1 and p in feed[0]["text"] and "Codex usage" in feed[0]["text"],
          [f.get("text", "")[:200] for f in feed])
    tmux("kill-pane", "-t", p)

    # ── 3. a login that can't resume the thread: a fresh session there, seeded with its last turns ──
    for f in os.listdir(H.METERS):
        os.remove(os.path.join(H.METERS, f))
    q = start("codex:1")
    sq = sess(q)
    bw.type_text(sq, "rename the config loader", enter=True)
    wait(lambda: sess(q).turn_ok_at > 0)
    open(FAIL, "w").write("")
    ctl(q, "limit-error")
    wait(lambda: "usage limit" in sess(q).limit_hit)
    t2 = time.time()
    bw.limit_tick(board.scan(), now=t2)
    r = bw.limit_tick(board.scan(), now=t2 + 6)
    check("moved to codex:2 by resuming", r and r[0].get("ok") and r[0].get("to") == "codex:2", r)
    check("the resumed turn ends in an error on codex:2", wait(lambda: "not valid for this account" in sess(q).turn_err, 10))
    seeded = []
    wait(lambda: seeded.extend(bw.limit_tick(board.scan(), now=time.time())) or any(x.get("kind") == "resume-failed" for x in seeded), 10)
    sd = next((x for x in seeded if x.get("kind") == "resume-failed"), {})
    check("baton starts a fresh session on codex:2 instead", sd.get("ok") and sd.get("to") == "codex:2", seeded)
    check("…a new thread, on codex:2", wait(lambda: (x := sess(q)) is not None and x.sid and x.sid != sq.sid and x.acct == "codex:2", 15))
    first = runs()[-1].get("argv", [""])[-1] if runs() else ""
    check("…seeded with the thread's last turns", not runs()[-1].get("resumed") and "moved here from another Codex login" in first
          and "rename the config loader" in first and "Reply 1" in first, first[:300])
    os.remove(FAIL)

    # ── 4. restart: the same thread on the same login ──
    sr = sess(q)
    bw.restart_session(q)
    check("restart leaves no error", q not in bw.RESTARTS, bw.RESTARTS.get(q))
    check("…and resumes the same thread on the same account", wait(lambda: (x := sess(q)) is not None and x.sid == sr.sid and x.acct == "codex:2", 15)
          and runs()[-1].get("resumed") and runs()[-1].get("sid") == sr.sid, runs()[-1:])
    check("Codex now has restart and limit moves", H.CODEX.can("restart") and H.CODEX.can("limit_move"))
finally:
    tmux("kill-server")
    shutil.rmtree(T, ignore_errors=True)

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
