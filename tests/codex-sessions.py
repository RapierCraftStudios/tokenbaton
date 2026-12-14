#!/usr/bin/env python3
"""Codex sessions in baton (step 3 of the harness layer): stand-in Codex TUIs (tests/codex/fake-codex.py) in a private
tmux server, and the real Codex screens captured on 0.177.4 (tests/fixtures/panes/codex-*.ansi).
Checks: state from the rollout and the screen (working, your move, needs you with its options), account and meters,
thread id, transcript and search, sending (Codex's paste-burst Enter), answering a prompt by number, /quit, the
launch command, `tokenbaton codex` (approval mode, sandbox, command rules, run home), the guards that keep Claude-only
actions away from Codex panes, and that Codex panes cost the scan about what Claude panes do.
   python3 tests/codex-sessions.py"""
import importlib.machinery, importlib.util, json, os, shlex, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]   # tests/typing.py must not stand in for typing
BIN = os.path.join(HERE, "..", "bin")
FIX = os.path.join(HERE, "fixtures", "panes")
T = tempfile.mkdtemp(prefix="baton-codex-test-")
HOME, ACC = os.path.join(T, "home"), os.path.join(T, "acc")
SOCK = "baton-codex-%d" % os.getpid()
os.makedirs(os.path.join(ACC, "panes")); os.makedirs(os.path.join(HOME, "Projects", "app"))
os.makedirs(os.path.join(HOME, ".claude", "sessions"))
os.environ.update(TOKENBATON_HOME=ACC, HOME=HOME, TOKENBATON_TMUX_SOCKET=SOCK, TOKENBATON_BOARD_AUTOLABEL="0")
for k in ("TOKENBATON_BOARD_TEST", "TMUX", "CODEX_HOME", "TOKENBATON_CODEX_HOME1"):
    os.environ.pop(k, None)
CODEX1 = os.path.join(HOME, ".codex")
os.makedirs(os.path.join(CODEX1, "sessions"))
json.dump({"tokens": {"id_token": "x.e30.y", "access_token": "SECRET-a", "refresh_token": "SECRET-r", "account_id": "acct-1"}},
          open(os.path.join(CODEX1, "auth.json"), "w"))
FAKE = os.path.join(HERE, "codex", "fake-codex.py")
APP = os.path.join(HOME, "Projects", "app")
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def tmux(*a):
    return subprocess.run(["tmux", "-L", SOCK, *a], capture_output=True, text=True).stdout


def wait(cond, t=8.0):
    end = time.time() + t
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.15)
    return False


def pane(cmd, env=""):
    return tmux("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "t:", "-c", APP, f"{env} {cmd}").strip()


L = importlib.machinery.SourceFileLoader("bw", os.path.join(BIN, "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
board, H = bw.board, bw.harness
bw.hung_info = lambda pid: None


def scan():
    return {s.id: s for s in board.scan()}


try:
    tmux("-f", "/dev/null", "new-session", "-d", "-s", "t", "-x", "200", "-y", "50", "-c", APP, "sleep 3600")
    tmux("set", "-g", "history-limit", "2000")
    ctl1 = os.path.join(T, "ctl1")
    open(ctl1, "w").write("")
    p_idle = pane(f"python3 {FAKE}", f"FAKE_CTL={ctl1} CODEX_HOME={CODEX1}")
    p_appr = pane(f"python3 {FAKE}", f"FAKE_SCREEN=approve CODEX_HOME={CODEX1}")
    p_trust = pane(f"python3 {FAKE}", f"FAKE_SCREEN=trust CODEX_HOME={os.path.join(HOME, '.codex-2')}")
    os.makedirs(os.path.join(HOME, ".codex-2", "sessions"), exist_ok=True)
    wait(lambda: len([s for s in board.scan() if getattr(s, "harness", "") == "codex"]) == 3)
    S = scan()

    # ── state, options, account ──
    s = S.get(p_idle)
    check("a codex process makes the pane a Codex session", s is not None and s.harness == "codex", S.keys())
    check("idle Codex with nothing typed: your move, empty box", s and s.state == "idle" and s.draft == "" and s.suggest == "",
          s and (s.state, s.draft, s.suggest))
    check("its account comes from CODEX_HOME (~/.codex: codex:1)", s and s.acct == "codex:1", s and s.acct)
    check("title and model from Codex's status line", s and s.title == "Fix the upload test" and s.model.startswith("gpt-6.1-sol"),
          s and (s.title, s.model))
    a = S.get(p_appr)
    check("an approval prompt is 'needs you'", a and a.state == "ask", a and a.state)
    d = bw.ser(a, bw.panes_info(), {}) if a else {}
    check("…with its options readable, by number", d.get("options") == [("1", "Yes, proceed"), ("2", "No, and tell Codex what to do differently")],
          d.get("options"))
    check("…and the command and reason in its text", any("git push origin main" in t for _k, t in d.get("paras", [])), d.get("paras"))
    check("ser marks it Codex (Claude entries never get this field)", d.get("harness") == "codex")
    t = S.get(p_trust)
    check("the folder-trust prompt is 'needs you' too", t and t.state == "ask" and [o[0] for o in t.codex_options] == ["1", "2"],
          t and (t.state, t.codex_options))
    check("~/.codex-2 is codex:2", t and t.acct == "codex:2", t and t.acct)

    # ── the real Codex 0.177.4 screens ──
    def real(name):
        cap = open(os.path.join(FIX, name)).read().rstrip("\n").split("\n")
        plain = [l.rstrip() for l in board.unlink(cap)]
        while plain and not plain[-1]:
            plain.pop()
        return cap, plain
    for name, want in (("codex-approve.ansi", ["1", "2"]), ("codex-approve3.ansi", ["1", "2", "3"]), ("codex-trust.ansi", ["1", "2"])):
        cap, plain = real(name)
        pr = board.codex_prompt(plain)
        check(f"real screen {name}: a prompt with options {want}", pr and [o[0] for o in pr["options"]] == want and not board.codex_box(plain),
              pr)
    cap, plain = real("codex-working.ansi")
    box = board.codex_box(plain)
    check("real working screen: the box, and the working line above it", box and any(board.CX_WORKING_RE.match(l.strip()) for l in plain[box[0] - 8:box[0]]))
    cap, plain = real("codex-idle.ansi")
    check("real idle screen: the box with Codex's dim placeholder, no prompt", board.codex_box(plain) and not board.codex_prompt(plain))

    # ── the rollout: working / your move from task events, meters from token_count ──
    open(ctl1, "a").write("busy\nlimits 37 61\n")
    check("task_started in the rollout: working", wait(lambda: scan()[p_idle].state == "busy"))
    open(ctl1, "a").write("idle\n")
    check("task_complete: your move again, since that event", wait(lambda: scan()[p_idle].state == "idle")
          and abs(scan()[p_idle].since.timestamp() - time.time()) < 30)
    ss = board.scan()
    bw.harness_meters(ss)
    pool = H.account("codex:1").pool
    m = H.meter(pool)
    check("the rollout's rate limits become codex:1's pool meter (5 h 37%, weekly 61%)", (m["p5"], m["p7"]) == (37, 61), m)
    st = subprocess.run([sys.executable, os.path.join(BIN, "tokenbaton-agent"), "status"], capture_output=True, text=True,
                        env=dict(os.environ)).stdout
    check("tokenbaton status shows the meter", "37%" in st and "61%" in st, st)

    # ── thread id, transcript, search ──
    sid = bw.session_id_for(p_idle)
    check("session_id_for: the Codex thread id", sid and len(sid) == 36, sid)
    path = bw.transcript_path(sid)
    check("transcript_path: its rollout", path and os.path.basename(path).startswith("rollout-") and path.endswith(sid + ".jsonl"), path)

    # ── sending: Codex's paste-burst Enter needs a pause; the send is confirmed submitted ──
    bw.type_text(scan()[p_idle], "fix the flaky upload test", enter=True)
    check("a send is submitted (not left as a new line in the box)", wait(lambda: "› fix the flaky upload test" in tmux("capture-pane", "-p", "-t", p_idle)),
          tmux("capture-pane", "-p", "-t", p_idle)[-600:])
    check("…and Codex replies; your move again", wait(lambda: scan()[p_idle].state == "idle" and "Reply" in tmux("capture-pane", "-p", "-t", p_idle)))
    items = bw.transcript_items(path)
    kinds = [(i["k"], i["t"]) for i in items]
    check("transcript: you, tool, ai (Codex's own context is left out)",
          ("you", "fix the flaky upload test") in kinds and any(k == "tool" and "npm test -- upload" in t for k, t in kinds)
          and any(k == "ai" and t.startswith("Reply") for k, t in kinds) and not any("environment_context" in t for _k, t in kinds), kinds)
    tt = bw.task_turns(path)
    check("task_turns: epoch times, tool closed", tt and isinstance(tt[0]["ts"], float) and all(not i.get("open") for i in tt if i["k"] == "tool"), tt[:3])
    bw.sessions = lambda fresh=False: board.scan()
    hit = bw.cop_search("flaky upload")
    check("copilot search finds Codex sessions' turns", p_idle in hit and "USER" in hit, hit)
    # ── a prompt is answered by its option number; free text is refused ──
    try:
        bw.type_text(scan()[p_appr], "yes go ahead", enter=True)
        check("free text into a Codex prompt is refused", False)
    except ValueError as e:
        check("free text into a Codex prompt is refused, naming the options", "1. Yes, proceed" in str(e), str(e))
    bw.type_text(scan()[p_appr], "2", enter=True)
    check("option 2 answers it (no stray Enter), back to the box", wait(lambda: scan()[p_appr].state == "idle"
                                                                         and "You canceled" in tmux("capture-pane", "-p", "-t", p_appr)))

    # ── guards: Claude-only actions never reach a Codex pane ──
    sc = scan()[p_idle]
    check("_with_job leaves a Codex session as it is", bw._with_job(sc).state in ("idle", "busy") and getattr(sc, "job", "") == "")
    open(ctl1, "a").write("limit-hit\n")
    time.sleep(0.6)
    moves = bw.limit_tick(board.scan())
    check("limit_tick: Claude's limit dialog never acts on a Codex pane (its own move waits out its grace)", moves == [], moves)

    # ── launching from baton ──
    os.environ["TOKENBATON_TEST_LAUNCH"] = ""
    cmd = H.CODEX.call("launch_cmd", {"prompt": "fix it", "model": "gpt-6.1-sol"})
    check("launch: tokenbaton codex --model M 'prompt'", cmd == f"{shlex.quote(bw.TOKENBATON)} codex --model gpt-6.1-sol 'fix it'", cmd)
    cmd = H.CODEX.call("launch_cmd", {"account": "codex:2"})
    check("launch on a chosen account", cmd.endswith(" codex:2"), cmd)
    for bad in ({"account": "codex;rm -rf"}, {"model": "x; rm"}):
        try:
            H.CODEX.call("launch_cmd", bad); check(f"launch refuses {bad}", False)
        except ValueError:
            check(f"launch refuses {bad}", True)
    os.environ["TOKENBATON_CODEX_BIN"] = FAKE         # baton checks Codex is installed before it opens a window
    n0 = len(tmux("list-windows", "-a").splitlines())
    try:
        bw.new_session({"dir": APP, "tmux": "t", "harness": "codex", "model": "bad model!"})
    except ValueError:
        pass
    check("a refused launch opens no window", len(tmux("list-windows", "-a").splitlines()) == n0)
    pid = bw.new_session({"dir": APP, "tmux": "t", "account": "codex", "prompt": "hello"})
    time.sleep(0.8)
    check("new_session with account 'codex' types the Codex command", "tokenbaton codex hello" in tmux("capture-pane", "-p", "-t", pid),
          tmux("capture-pane", "-p", "-t", pid))

    # ── tokenbaton codex: approval mode, sandbox, rules, run home ──
    out = os.path.join(T, "fake-out.jsonl")
    stub = os.path.join(T, "codex-stub")
    open(stub, "w").write(f"""#!/usr/bin/env python3
import json, os, sys
h = os.environ["CODEX_HOME"]
open({out!r}, "a").write(json.dumps({{"argv": sys.argv[1:], "home": h, "rules": open(h + "/rules/tokenbaton.rules").read(),
                                    "acct": open(h + "/tokenbaton-account").read().strip(),
                                    "auth": os.path.islink(h + "/auth.json")}}) + "\\n")
""")
    os.chmod(stub, 0o755)
    repo = os.path.join(HOME, "Projects", "shop")
    os.makedirs(os.path.join(repo, "scripts"))
    subprocess.run(["git", "init", "-q", repo]); open(os.path.join(repo, "scripts", "deploy-prod.sh"), "w").write("echo")
    json.dump({"scripts": {"deploy:staging": "x", "test": "y"}}, open(os.path.join(repo, "package.json"), "w"))
    subprocess.run(["git", "-C", repo, "add", "-A"])
    r = subprocess.run([os.path.join(BIN, "tokenbaton"), "codex", "--model", "gpt-6.1-sol", "fix", "it"], cwd=repo,
                       capture_output=True, text=True, env=dict(os.environ, TOKENBATON_CODEX_BIN=stub), timeout=60)
    rec = json.loads(open(out).read().splitlines()[-1]) if os.path.exists(out) else {}
    a = rec.get("argv", [])
    check("tokenbaton codex runs Codex on the best account", rec.get("acct") == "codex:1", (r.stderr, rec.get("acct")))
    check("…approvals on request, workspace-write sandbox, network on, /tmp not writable",
          a[:5] == ["--no-alt-screen", "-a", "on-request", "-s", "workspace-write"] and "sandbox_workspace_write.network_access=true" in a
          and "sandbox_workspace_write.exclude_slash_tmp=true" in a and "sandbox_workspace_write.exclude_tmpdir_env_var=true" in a, a)
    check("…the model and the prompt", a[-3:] == ["-m", "gpt-6.1-sol", "fix it"], a)
    rules = rec.get("rules", "")
    for want in ('["git", "push"]', '["gh", "pr", "merge"]', '["gh", "release"]', '["gh", "workflow", "run"]', '["kubectl", "apply"]',
                 '["scripts/deploy-prod.sh"]', '["npm", "run", "deploy:staging"]'):
        check(f"rules ask before {want}", want in rules and 'decision="prompt"' in rules)
    check("…not before an ordinary npm script", '"test"]' not in rules)
    check("the run home links the account's login (never a copy)", rec.get("auth") is True)
    check("the run home is gone after Codex exits", not os.path.exists(rec.get("home", "/nonexistent")))
    check("your own ~/.codex has no baton rules", not os.path.exists(os.path.join(CODEX1, "rules", "tokenbaton.rules")))
    r = subprocess.run([os.path.join(BIN, "tokenbaton"), "codex:2"], cwd=repo, capture_output=True, text=True,
                       env=dict(os.environ, TOKENBATON_CODEX_BIN=stub), timeout=60)
    check("a named account that isn't logged in is refused", r.returncode == 1 and "not logged in" in r.stderr, r.stderr)
    subprocess.run([os.path.join(BIN, "tokenbaton"), "codex", "--resume", "11111111-2222-3333-4444-555555555555"], cwd=repo,
                   capture_output=True, text=True, env=dict(os.environ, TOKENBATON_CODEX_BIN=stub), timeout=60)
    a = json.loads(open(out).read().splitlines()[-1])["argv"]
    check("--resume: codex resume <id> with the same flags", a[:2] == ["resume", "11111111-2222-3333-4444-555555555555"] and "on-request" in a, a)

    # ── /quit ends it ──
    sc = scan()[p_idle]
    bw.clear_input(p_idle, "x")
    sc = scan()[p_idle]
    bw.type_text(sc, H.get("codex").exit_cmd, enter=True)
    check("/quit ends a Codex session", wait(lambda: p_idle not in scan()))
    bw._cache, bw._cache_t = board.scan(), time.time()
    bw.restart_session(p_appr)
    check("restart of a Codex pane with no shell behind it stops, saying why (Codex itself was the pane's command)",
          "no shell came back" in bw.RESTARTS.get(p_appr, ""), bw.RESTARTS.get(p_appr))
    bw.RESTARTS.pop(p_appr, None)

    # ── speed: a Codex pane costs the scan about what a Claude pane does ──
    claude = os.path.join(T, "claude")
    open(claude, "w").write(f'#!/bin/sh\ncat {os.path.join(FIX, "pane148.txt")}\nwhile :; do sleep 60; done\n')
    os.chmod(claude, 0o755)
    for i in range(8):
        pane(claude)
        pane(f"python3 {FAKE}", f"CODEX_HOME={CODEX1}")
    wait(lambda: len(board.scan()) >= 18, 10)
    board.scan()

    def per_pane(kind):
        ss = board.scan()
        ids = [s.id for s in ss if (getattr(s, "harness", "claude") == kind)]
        t0 = time.perf_counter()
        for _ in range(3):
            for p in ids:
                board.scan(only=p)
        return (time.perf_counter() - t0) / (3 * max(1, len(ids))) * 1000, len(ids)
    pc, nc = per_pane("claude")
    px, nx = per_pane("codex")
    check(f"scan cost per pane: Codex {px:.1f} ms vs Claude {pc:.1f} ms ({nx} and {nc} panes)", px < max(2.5 * pc, pc + 15), (px, pc))
finally:
    tmux("kill-server")
    shutil.rmtree(T, ignore_errors=True)

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
