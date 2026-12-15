#!/usr/bin/env python3
"""Every Codex session baton or tokenbaton starts runs in Codex's bypass mode (owner, 2026-12-15 11:10 IST): its argv
carries --dangerously-bypass-approvals-and-sandbox and no approval policy, sandbox or baton command rules.
Each entry path's command is built the way baton builds it and then really run (bash, this checkout's bin/tokenbaton,
a stand-in codex named by TOKENBATON_CODEX_BIN that records its argv and run home):
  new_session's launch command (copilot new / spawn / spawn_many / goal cards and the start-session page all go through
  it): "harness": "codex", "account": "codex", "account": "codex:2", with a model and a prompt;
  codex_cmd as restart (--resume ID), a limit move (--resume ID continue) and a failed resume's fresh start (prompt);
  tokenbaton codex / codex:N / --resume typed by hand; and tokenbaton-agent's codex_argv itself.
    python3 tests/codex-bypass.py"""
import importlib.machinery, importlib.util, json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]
BIN = os.path.realpath(os.path.join(HERE, "..", "bin"))
FLAG = "--dangerously-bypass-approvals-and-sandbox"
T = tempfile.mkdtemp(prefix="baton-codex-bypass-test-")
HOME, ACC = os.path.join(T, "home"), os.path.join(T, "acc")
APP = os.path.join(HOME, "Projects", "app")
for d in (os.path.join(ACC, "panes"), APP, os.path.join(HOME, ".claude", "sessions"), os.path.join(HOME, ".codex", "sessions"),
          os.path.join(HOME, ".codex-2", "sessions")):
    os.makedirs(d, exist_ok=True)
for n, home in ((1, ".codex"), (2, ".codex-2")):
    json.dump({"tokens": {"id_token": "x.e30.y", "access_token": "TEST", "refresh_token": "TEST", "account_id": f"acct-{n}"}},
              open(os.path.join(HOME, home, "auth.json"), "w"))
OUT = os.path.join(T, "runs.jsonl")
STUB = os.path.join(T, "codex")
open(STUB, "w").write(f"""#!/usr/bin/env python3
import json, os, sys
h = os.environ["CODEX_HOME"]
open({OUT!r}, "a").write(json.dumps({{"argv": sys.argv[1:], "acct": open(h + "/tokenbaton-account").read().strip(),
    "rules": sorted(os.listdir(h + "/rules")) if os.path.isdir(h + "/rules") else []}}) + "\\n")
""")
os.chmod(STUB, 0o755)
os.environ.update(TOKENBATON_HOME=ACC, HOME=HOME, TOKENBATON_BOARD_AUTOLABEL="0", TOKENBATON_CODEX_BIN=STUB,
                  TOKENBATON_TMUX_SOCKET="baton-codex-bypass-%d" % os.getpid())
for k in ("TOKENBATON_BOARD_TEST", "TMUX", "CODEX_HOME", "TOKENBATON_CODEX_HOME1"):
    os.environ.pop(k, None)
L = importlib.machinery.SourceFileLoader("bw", os.path.join(BIN, "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
L = importlib.machinery.SourceFileLoader("ag", os.path.join(BIN, "tokenbaton-agent"))
ag = importlib.util.module_from_spec(importlib.util.spec_from_loader("ag", L)); L.exec_module(ag)
fails = 0
SID = "11111111-2222-3333-4444-555555555555"


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else "")); fails += not cond


def bypass(a):
    return FLAG in a and not {"-a", "--ask-for-approval", "-s", "--sandbox", "--add-dir"} & set(a) and not any("sandbox_" in x for x in a)


def run(cmd):
    """the command as typed into a pane: what the stand-in codex was started with"""
    n = len(open(OUT).read().splitlines()) if os.path.exists(OUT) else 0
    r = subprocess.run(["bash", "-c", cmd], cwd=APP, capture_output=True, text=True, timeout=60)
    lines = open(OUT).read().splitlines() if os.path.exists(OUT) else []
    return (json.loads(lines[-1]) if len(lines) > n else {}), r


# ── codex_argv, the one place a Codex argv is built ──
for kw in ({}, {"model": "gpt-6.1-sol"}, {"prompt": "fix it"}, {"resume": SID}, {"resume": SID, "prompt": "continue"}):
    a = ag.codex_argv(**kw, d=APP)
    check(f"codex_argv({kw}) is bypass mode", bypass(a[1:]), a)
check("…resume stays a subcommand first", ag.codex_argv(resume=SID)[1:3] == ["resume", SID])
check("…without Codex's shared background server (a run home's daemon entry is a symlink Codex refuses)",
      all("--no-daemon" in ag.codex_argv(**kw) for kw in ({}, {"resume": SID})))

# ── every way baton or a person starts Codex ──
cases = [
    ("new card / start page: harness codex", bw.codex_launch_cmd({"harness": "codex", "prompt": "hello"}), "codex:", None),
    ("new card / start page: account codex", bw.codex_launch_cmd({"account": "codex"}), "codex:", None),
    ("new card / start page: account codex:2 with a model", bw.codex_launch_cmd({"account": "codex:2", "model": "gpt-6.1-sol",
                                                                                "prompt": "go"}), "codex:2", None),
    ("restart: codex_cmd --resume", bw.codex_cmd("codex:2", sid=SID), "codex:2", SID),
    ("limit move: codex_cmd --resume continue", bw.codex_cmd("codex:2", sid=SID, prompt="continue"), "codex:2", SID),
    ("failed resume's fresh start: codex_cmd prompt", bw.codex_cmd("codex:1", prompt="pick up where it stopped"), "codex:1", None),
    ("by hand: tokenbaton codex", f"{BIN}/tokenbaton codex", "codex:", None),
    ("by hand: tokenbaton codex:2 --resume", f"{BIN}/tokenbaton codex:2 --resume {SID}", "codex:2", SID),
]
for name, cmd, acct, sid in cases:
    check(f"{name}: types tokenbaton codex…", " codex" in cmd and os.path.basename(cmd.split()[1 if cmd.startswith("TOKENBATON_HOME=") else 0]) == "tokenbaton", cmd)
    rec, r = run(cmd)
    a = rec.get("argv", [])
    check(f"{name}: Codex started in bypass mode", rec and bypass(a), (cmd, a, r.stderr[-300:]))
    check(f"{name}: on {acct}", rec.get("acct", "").startswith(acct), rec.get("acct"))
    if sid:
        check(f"{name}: resumes {sid[:8]}", a[:2] == ["resume", sid], a)
    check(f"{name}: no baton command rules in its home", "tokenbaton.rules" not in rec.get("rules", []), rec.get("rules"))
    check(f"{name}: says it's in bypass mode", "bypass mode" in r.stderr, r.stderr[-300:])

# ── the copilot's own instructions say so ──
src = open(os.path.join(BIN, "tokenbaton-board-web")).read()
check("copilot prompt: Codex runs in bypass mode and never asks", "Codex sessions run in bypass mode and never ask before commands" in src)
check("copilot prompt: pi still asks before risky commands", "pi sessions still ask\n     before risky commands" in src)
check("copilot prompt: no longer says Codex asks", "Codex and pi sessions ask before risky commands" not in src)

print("all passed" if not fails else f"{fails} failed")
sys.exit(1 if fails else 0)
