#!/usr/bin/env python3
"""How a session-starting card carries its harness, account and model (bug of 2026-12-14: an approved
{"do": "new", "harness": "codex"} card started Claude Code on Claude account 3).
Checks, without tmux or a browser (stand-in logins in a temp HOME, stand-in binaries named by TOKENBATON_CODEX_BIN /
TOKENBATON_PI_BIN, tmux calls recorded):
  parsing: "new", goal "spawn" / "spawn_many" / "reassign" without a "to" keep harness, account (both forms: "harness":
  "codex" | "pi" and "account": "codex" / "codex:2" / "pi" / "pi:<provider>" / a Claude number) and model; a goal
  spawn's account is no longer cut to 2 characters; unknown harnesses, mismatched accounts, a model for Claude, a
  harness whose CLI is missing and an account that is not logged in make the card invalid with the reason, which says
  it won't start Claude Code instead;
  starting: the approve-all batch, auto mode, a goal spawn and a reassign hand all three on to start_session;
  new_session types `tokenbaton codex…` / `tokenbaton pi:…` and refuses a missing CLI or login before any window opens.
    python3 tests/new-card-harness.py"""
import importlib.machinery, importlib.util, json, os, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]   # tests/typing.py must not stand in for typing
BIN = os.path.join(HERE, "..", "bin")
T = tempfile.mkdtemp(prefix="baton-newcard-test-")
HOME, ACC, FB = os.path.join(T, "home"), os.path.join(T, "acc"), os.path.join(T, "bin")
APP = os.path.join(HOME, "Projects", "app")
for d in (os.path.join(ACC, "panes"), APP, os.path.join(HOME, ".claude", "sessions"), os.path.join(HOME, ".pi", "agent"),
          os.path.join(HOME, ".codex"), os.path.join(HOME, ".codex-2"), FB):
    os.makedirs(d, exist_ok=True)
for n, home in ((1, ".codex"), (2, ".codex-2")):
    json.dump({"tokens": {"id_token": "x.e30.y", "access_token": "TEST", "refresh_token": "TEST", "account_id": f"acct-{n}"}},
              open(os.path.join(HOME, home, "auth.json"), "w"))
json.dump({"openai-codex": {"type": "oauth", "access": "TEST", "refresh": "TEST", "accountId": "acct-pi"},
           "opencode": {"type": "api_key", "key": "TEST-KEY-1"}}, open(os.path.join(HOME, ".pi", "agent", "auth.json"), "w"))
for b in ("codex", "pi"):
    open(os.path.join(FB, b), "w").write("#!/bin/sh\nexit 0\n")
    os.chmod(os.path.join(FB, b), 0o755)
os.environ.update(TOKENBATON_HOME=ACC, HOME=HOME, TOKENBATON_BOARD_AUTOLABEL="0", TOKENBATON_TMUX_SOCKET="baton-newcard-%d" % os.getpid(),
                  TOKENBATON_CODEX_BIN=os.path.join(FB, "codex"), TOKENBATON_PI_BIN=os.path.join(FB, "pi"))
for k in ("TOKENBATON_BOARD_TEST", "TMUX", "CODEX_HOME", "TOKENBATON_CODEX_HOME1", "PI_CODING_AGENT_DIR", "TOKENBATON_PI_HOME1"):
    os.environ.pop(k, None)
L = importlib.machinery.SourceFileLoader("bw", os.path.join(BIN, "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
board = bw.board
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else "")); fails += not cond


def card(a):
    return bw.cop_card(a, {})


def pick(c, *ks):
    return {k: c.get(k) for k in ks if c.get(k) is not None}


# ── parsing: "new" ──
c = card({"do": "new", "dir": "~/Projects/tokenbaton", "harness": "codex", "name": "Codex", "group": "Copilot"})
check("the reported card: harness codex kept, valid", c.get("harness") == "codex" and not c.get("invalid"), c)
c = card({"do": "new", "dir": "~/Projects/tokenbaton", "account": "codex", "name": "Codex", "group": "Copilot"})
check("the 22:41 card (account form): harness codex, account codex, valid", pick(c, "harness", "account") ==
      {"harness": "codex", "account": "codex"} and not c.get("invalid"), c)
c = card({"do": "new", "dir": APP, "account": "codex:2", "prompt": "x", "model": "gpt-6.1-sol"})
check("account codex:2: harness codex, account and model kept", pick(c, "harness", "account", "model") ==
      {"harness": "codex", "account": "codex:2", "model": "gpt-6.1-sol"} and not c.get("invalid"), c)
c = card({"do": "new", "dir": APP, "account": "codex", "prompt": "x"})
check("account codex: harness codex", c.get("harness") == "codex" and c.get("account") == "codex" and not c.get("invalid"), c)
c = card({"do": "new", "dir": APP, "harness": "pi", "prompt": "x"})
check("harness pi: kept", c.get("harness") == "pi" and not c.get("invalid"), c)
c = card({"do": "new", "dir": APP, "account": "pi:opencode", "model": "big-pickle", "prompt": "x"})
check("account pi:opencode: harness pi, account and model kept", pick(c, "harness", "account", "model") ==
      {"harness": "pi", "account": "pi:opencode", "model": "big-pickle"} and not c.get("invalid"), c)
c = card({"do": "new", "dir": APP, "harness": "Codex", "account": "codex:2", "prompt": "x"})
check("harness name is case-insensitive, both forms together", c.get("harness") == "codex" and c.get("account") == "codex:2" and not c.get("invalid"), c)
c = card({"do": "new", "dir": APP, "account": "3", "prompt": "x"})
check("a Claude account: no harness field, account 3 kept", "harness" not in c and c.get("account") == "3" and not c.get("invalid"), c)
c = card({"do": "new", "dir": APP, "prompt": "x"})
check("no harness, no account: Claude Code as before", "harness" not in c and "account" not in c and not c.get("invalid"), c)
for bad, why in (({"harness": "gemini"}, "no harness 'gemini'"), ({"harness": "codex", "account": "3"}, "is a Claude Code account"),
                 ({"harness": "pi", "account": "codex:2"}, "is a Codex account"), ({"account": "gpt"}, "no account 'gpt'"),
                 ({"model": "opus"}, "only for Codex or pi"), ({"harness": "codex", "model": "bad model!"}, "bad model"),
                 ({"account": "codex:5"}, "codex:5 is not logged in"), ({"account": "pi:zai"}, "pi:zai is not logged in"),
                 ({"account": "pi:anthropic"}, "Anthropic")):
    c = card({"do": "new", "dir": APP, "prompt": "x", **bad})
    check(f"invalid: {bad} ({why})", why in (c.get("invalid") or ""), c.get("invalid"))
check("a missing login says it won't start Claude Code instead", "not starting Claude Code" in card({"do": "new", "account": "codex:5"}).get("invalid", ""))
os.environ["TOKENBATON_CODEX_BIN"] = os.path.join(FB, "nothing-here")
c = card({"do": "new", "dir": APP, "harness": "codex", "prompt": "x"})
check("Codex not installed: invalid, says so and that Claude Code won't start instead",
      "Codex isn't installed here" in (c.get("invalid") or "") and "not starting Claude Code" in c.get("invalid", ""), c.get("invalid"))
os.environ["TOKENBATON_CODEX_BIN"] = os.path.join(FB, "codex")
os.rename(os.path.join(HOME, ".pi", "agent", "auth.json"), os.path.join(T, "pi-auth.json"))
c = card({"do": "new", "dir": APP, "harness": "pi", "prompt": "x"})
check("pi with no login at all: invalid", "no pi login" in (c.get("invalid") or ""), c.get("invalid"))
os.rename(os.path.join(T, "pi-auth.json"), os.path.join(HOME, ".pi", "agent", "auth.json"))

# ── parsing: goal cards ──
gid = "g1"
bw.goals(lambda d: d["goals"].append({"id": gid, "title": "t", "text": "x", "status": "active", "tasks": [{"id": "s1", "text": "do"}],
                                      "sessions": [], "limits": dict(bw.GOAL_DEFAULT), "log": [], "t": time.time()}))
check("a goal exists for the goal cards", bool(bw.goal_get(gid)))
c = card({"do": "spawn", "goal": gid, "task": "s1", "dir": APP, "account": "pi:opencode", "prompt": "x"})
check("spawn: account pi:opencode kept whole (was cut to 'pi')", c.get("account") == "pi:opencode" and c.get("harness") == "pi" and not c.get("invalid"), c)
c = card({"do": "spawn", "goal": gid, "task": "s1", "dir": APP, "harness": "codex", "model": "gpt-6.1-sol", "prompt": "x"})
check("spawn: harness and model kept", pick(c, "harness", "model") == {"harness": "codex", "model": "gpt-6.1-sol"} and not c.get("invalid"), c)
c = card({"do": "spawn_many", "goal": gid, "items": [{"task": "s1", "dir": APP, "account": "codex:2", "prompt": "a"},
                                                   {"task": "s2", "dir": APP, "harness": "pi", "prompt": "b"}, {"task": "s3", "dir": APP, "prompt": "c"}]})
its = c.get("items") or []
check("spawn_many: each item keeps its harness and account", [pick(i, "harness", "account") for i in its] ==
      [{"harness": "codex", "account": "codex:2"}, {"harness": "pi"}, {}] and not c.get("invalid"), its)
c = card({"do": "spawn_many", "goal": gid, "items": [{"task": "s1", "dir": APP, "prompt": "a"}, {"task": "s2", "dir": APP, "account": "codex:9", "prompt": "b"}]})
check("spawn_many: one item on a missing login makes the card invalid", "codex:9 is not logged in" in (c.get("invalid") or ""), c.get("invalid"))
c = card({"do": "reassign", "goal": gid, "task": "s1", "dir": APP, "harness": "codex", "account": "codex:2"})
check("reassign without a 'to': harness and account kept", pick(c, "harness", "account") == {"harness": "codex", "account": "codex:2"} and not c.get("invalid"), c)

# ── starting: every path hands harness, account and model on ──
got = []
real_start = bw.start_session
bw.start_session = lambda req, cop=None, t0=None: got.append(dict(req)) or {"id": "%99"}
bw.sessions = lambda **k: []
bw.goal_log = lambda *a, **k: None
board_tmux = board.tmux
board.tmux = lambda *a: "t\n" if a[:1] == ("list-sessions",) else ""
nc = card({"do": "new", "dir": APP, "account": "codex:2", "model": "gpt-6.1-sol", "prompt": "x"})
bw.batch_card({**nc, "tmux": "t"})
check("approve-all (batch): harness, account and model reach start_session", pick(got[-1], "harness", "account", "model") ==
      {"harness": "codex", "account": "codex:2", "model": "gpt-6.1-sol"}, got[-1])
bw.aa_run_card(card({"do": "new", "dir": APP, "harness": "pi", "account": "pi:opencode", "prompt": "x"}))
check("auto mode: harness and account reach start_session", pick(got[-1], "harness", "account") == {"harness": "pi", "account": "pi:opencode"}, got[-1])
g = bw.goal_get(gid)
bw.goal_spawn(g, card({"do": "spawn", "goal": gid, "task": "s1", "dir": APP, "harness": "codex", "model": "gpt-6.1-sol", "prompt": "x"}))
check("goal spawn: harness and model reach start_session", pick(got[-1], "harness", "model") == {"harness": "codex", "model": "gpt-6.1-sol"}, got[-1])
bw.goal_spawn(g, card({"do": "spawn", "goal": gid, "task": "s1", "dir": APP, "account": "pi:opencode", "prompt": "x"}))
check("goal spawn: a pi account (was refused as 'bad account')", got[-1].get("account") == "pi:opencode" and got[-1].get("harness") == "pi", got[-1])
check("goal spawn: the goal records the session's harness", (bw.goal_get(gid)["sessions"][-1] or {}).get("harness") == "pi")
bw.goal_run(card({"do": "reassign", "goal": gid, "task": "s1", "dir": APP, "harness": "codex", "account": "codex:2"}))
check("reassign without a 'to': harness and account reach start_session", pick(got[-1], "harness", "account") == {"harness": "codex", "account": "codex:2"}, got[-1])
bw.start_session = real_start

# ── new_session: the command typed, and refusals before any window ──
calls = []


def fake_tmux(*a):
    calls.append(a)
    if a[:1] == ("list-sessions",):
        return "t\n"
    if a[:1] == ("new-window",):
        return "%7\n"
    return ""


board.tmux = fake_tmux
bw.time.sleep = lambda s: None
bw.meta_update = lambda *a, **k: None
typed = lambda: " ".join(x for a in calls if a[:1] == ("send-keys",) for x in a[3:] if x != "Enter")
bw.new_session({"dir": APP, "tmux": "t", "harness": "codex", "prompt": "hello"})
check("new_session harness codex: types `tokenbaton codex 'hello'`", " codex hello" in typed() or " codex 'hello'" in typed(), typed())
calls.clear()
bw.new_session({"dir": APP, "tmux": "t", "account": "pi:opencode", "model": "big-pickle"})
check("new_session account pi:opencode: types `tokenbaton pi:opencode --model big-pickle`", " pi:opencode --model big-pickle" in typed(), typed())
calls.clear()
bw.new_session({"dir": APP, "tmux": "t", "prompt": "hi"})
check("new_session with neither: Claude Code as before (no codex/pi)", " codex" not in typed() and " pi" not in typed() and typed().endswith(" hi"), typed())
os.environ["TOKENBATON_PI_BIN"] = os.path.join(FB, "nothing-here")
for req, why in (({"harness": "pi"}, "pi isn't installed"), ({"account": "codex:4"}, "codex:4 is not logged in"), ({"harness": "gemini"}, "no harness")):
    calls.clear()
    try:
        bw.new_session({"dir": APP, "tmux": "t", **req}); err = ""
    except ValueError as e:
        err = str(e)
    check(f"new_session refuses {req}: {why}, before any window", why in err and not any(a[:1] == ("new-window",) for a in calls), err)
    calls.clear()
    try:
        bw.start_session({"dir": APP, "tmux": "t", "worktree": True, **req}); err = ""
    except ValueError as e:
        err = str(e)
    check(f"start_session refuses {req} before making a worktree", why in err and not calls, (err, calls[:2]))
os.environ["TOKENBATON_PI_BIN"] = os.path.join(FB, "pi")
board.tmux = board_tmux

# ── the started card says which harness ──
check("the card's result names the harness", bw.new_done({"id": "%1", "harness": "codex", "account": "codex:2"}) == "started Codex on codex:2"
      and bw.new_done({"id": "%1"}) == "started", bw.new_done({"id": "%1", "harness": "codex", "account": "codex:2"}))

print("all passed" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
