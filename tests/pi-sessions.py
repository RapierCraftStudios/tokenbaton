#!/usr/bin/env python3
"""pi sessions in baton (harness step 7), with a stand-in pi (tests/pi/fake-pi.mjs: a node process named "pi", as the
real one is) that loads the real bin/tokenbaton-pi.mjs, started through the real `tokenbaton pi` in a private tmux
server, with fake pi logins (fake keys) in a temp HOME.
Checks: `tokenbaton pi` picks the account (pi's default provider), loads baton's extension with the ask list, never an
Anthropic provider or model; the scanner reads pi panes (state from the extension's file, model, account, draft in
both box styles); sends are submitted; a git push stops as 'needs you' with its options, answered by number (free text
refused), and a 'No' blocks it; thread id, transcript and search read pi's session file; restart resumes the same
session; /quit ends it and its state file goes; your own pi windows (no extension) are read from the screen; launch
from baton (pi:<provider>, a model, refusals); start-session's choices list pi's accounts; the extension's rules
(node unit check).   python3 tests/pi-sessions.py"""
import importlib.machinery, importlib.util, json, os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]   # tests/typing.py must not stand in for typing
BIN = os.path.join(HERE, "..", "bin")
T = tempfile.mkdtemp(prefix="baton-pi-test-")
HOME, ACC, FB = os.path.join(T, "home"), os.path.join(T, "acc"), os.path.join(T, "bin")
APP = os.path.join(HOME, "Projects", "app")
SOCK = "baton-pi-%d" % os.getpid()
for d in (os.path.join(ACC, "panes"), APP, os.path.join(HOME, ".claude", "sessions"), os.path.join(HOME, ".pi", "agent"), FB):
    os.makedirs(d, exist_ok=True)
json.dump({"openai-codex": {"type": "oauth", "access": "TEST", "refresh": "TEST", "accountId": "acct-pi"},
           "opencode": {"type": "api_key", "key": "TEST-KEY-1"}, "anthropic": {"type": "oauth", "access": "TEST", "refresh": "TEST"}},
          open(os.path.join(HOME, ".pi", "agent", "auth.json"), "w"))
json.dump({"defaultProvider": "openai-codex", "defaultModel": "gpt-6-luna"}, open(os.path.join(HOME, ".pi", "agent", "settings.json"), "w"))
open(os.path.join(FB, "pi"), "w").write(f"#!/bin/sh\nexec node {HERE}/pi/fake-pi.mjs \"$@\"\n")
os.chmod(os.path.join(FB, "pi"), 0o755)
OUT = os.path.join(T, "pi-out.jsonl")
os.environ.update(TOKENBATON_HOME=ACC, HOME=HOME, TOKENBATON_TMUX_SOCKET=SOCK, TOKENBATON_BOARD_AUTOLABEL="0",
                  PATH=FB + ":" + os.environ["PATH"], FAKE_OUT=OUT)
for k in ("TOKENBATON_BOARD_TEST", "TMUX", "PI_CODING_AGENT_DIR", "TOKENBATON_PI_HOME1", "TOKENBATON_PI_STATE", "TOKENBATON_PI_BIN"):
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


def shell(env=""):
    return tmux("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "t:", "-c", APP, f"env {env} bash --norc --noprofile" if env else "bash --norc --noprofile").strip()


def start(cmd, env=""):
    p = shell(env)
    bw.codex_type_cmd(p, cmd)
    wait(lambda: (s := sess(p)) is not None and s.harness == "pi", 15)
    return p


try:
    tmux("-f", "/dev/null", "new-session", "-d", "-s", "t", "-x", "180", "-y", "50", "sleep 3600")
    # ── accounts ──
    accs = H.accounts("pi")
    check("pi accounts: its providers, never Anthropic", sorted(a.id for a in accs) == ["pi:openai-codex", "pi:opencode"], [a.id for a in accs])

    # ── tokenbaton pi: the account, the extension, the ask list ──
    p = start(f"TOKENBATON_HOME={ACC} {BIN}/tokenbaton pi")
    s = sess(p)
    r = runs()[-1] if runs() else {}
    check("tokenbaton pi starts on pi's default provider's account", r.get("account") == "pi:openai-codex", r)
    check("…loading baton's extension", "-e" in r.get("argv", []) and r["argv"][r["argv"].index("-e") + 1].endswith("bin/tokenbaton-pi.mjs"), r.get("argv"))
    check("…with the ask list (git push, gh, deploys)", r.get("rules", 0) >= 20, r.get("rules"))
    check("the pane is a pi session: your move, on pi:openai-codex, its model", s and s.state == "idle" and s.acct == "pi:openai-codex"
          and s.model == "gpt-6-luna" and s.sid, s and (s.state, s.acct, s.model, s.sid))
    st_file = os.path.join(ACC, "pi", f"{s.cpid}.json") if s else ""
    check("its state comes from the extension's file", os.path.exists(st_file))
    d = bw.ser(s, bw.panes_info(), {})
    check("ser marks it pi with its model", d.get("harness") == "pi" and d.get("model") == "gpt-6-luna", (d.get("harness"), d.get("model")))

    # ── a send, a turn, the transcript ──
    bw.type_text(s, "run the tests", enter=True)
    check("a send is submitted and pi works, then it's your move again",
          wait(lambda: "Reply 1" in tmux("capture-pane", "-p", "-t", p)) and wait(lambda: sess(p).state == "idle"))
    sid = bw.session_id_for(p)
    check("session_id_for: pi's session id", sid == s.sid, (sid, s.sid))
    path = bw.transcript_path(sid)
    check("transcript_path: its session file", path and path.endswith(f"_{sid}.jsonl") and "/sessions/--" in path, path)
    kinds = [(i["k"], i["t"]) for i in bw.transcript_items(path)]
    check("transcript: you, the tool call, the reply", ("you", "run the tests") in kinds and ("tool", "bash: npm test") in kinds
          and any(k == "ai" and t.startswith("Reply 1") for k, t in kinds), kinds)
    bw.sessions = lambda fresh=False: board.scan()
    check("copilot search finds pi sessions' turns", p in bw.cop_search("run the tests"))

    # ── a git push asks: 'needs you' with options, answered by number ──
    bw.type_text(sess(p), "push it", enter=True)
    check("a git push stops as 'needs you'", wait(lambda: sess(p).state == "ask"), sess(p).state)
    a = sess(p)
    check("…its options, by number", [(n, t) for n, t, _k in a.codex_options] == [("1", "Yes, run it"), ("2", "No, and tell pi what to do instead")],
          a.codex_options)
    check("…and the command in its text", any("git push origin main" in l for l in a.body), a.body[-8:])
    check("ser gives the options", bw.ser(a, bw.panes_info(), {}).get("options") == [("1", "Yes, run it"), ("2", "No, and tell pi what to do instead")])
    try:
        bw.type_text(a, "sure", enter=True)
        check("free text into its question is refused", False)
    except ValueError as e:
        check("free text into its question is refused, naming the options", "1. Yes, run it" in str(e), str(e))
    bw.type_text(a, "2", enter=True)
    check("'2' answers No: the push is blocked, your move again", wait(lambda: sess(p).state == "idle" and "I did not push" in tmux("capture-pane", "-p", "-t", p)))
    check("nothing approved it on its own: the push never ran (a send's retry Enter once picked 'Yes')",
          "✓ bash git push" not in tmux("capture-pane", "-p", "-S", "-200", "-t", p))

    # ── draft ──
    tmux("send-keys", "-t", p, "-l", "half typed")
    check("a draft in the box", wait(lambda: sess(p).draft == "half typed"), sess(p).draft)
    bw.clear_input(p, "half typed")
    check("clear_input empties it", wait(lambda: sess(p).draft == ""), sess(p).draft)

    # ── restart: the same session ──
    sr = sess(p)
    bw.restart_session(p)
    check("restart leaves no error", p not in bw.RESTARTS, bw.RESTARTS.get(p))
    check("…and resumes the same pi session on the same account",
          wait(lambda: (x := sess(p)) is not None and x.sid == sr.sid and x.acct == "pi:openai-codex", 15)
          and runs()[-1].get("resumed") and "--session" in runs()[-1]["argv"], runs()[-1:])

    # ── /quit ──
    sq = sess(p)
    bw.type_text(sq, "/quit", enter=True)
    check("/quit ends it", wait(lambda: sess(p) is None, 10))
    check("…and its state file is removed", not os.path.exists(os.path.join(ACC, "pi", f"{sq.cpid}.json")))

    # ── a provider account and the frame-style box ──
    q = start(f"TOKENBATON_HOME={ACC} {BIN}/tokenbaton pi:opencode", "FAKE_STYLE=frame")
    r = runs()[-1]
    check("pi:opencode: --provider opencode and that provider's first model", r.get("account") == "pi:opencode"
          and r["argv"][r["argv"].index("--provider") + 1] == "opencode" and r["argv"][r["argv"].index("--model") + 1] == "big-pickle", r.get("argv"))
    tmux("send-keys", "-t", q, "-l", "framed draft")
    check("the rounded frame (pi-glance): account, model and draft read", wait(lambda: sess(q).draft == "framed draft")
          and sess(q).acct == "pi:opencode" and sess(q).model == "big-pickle", sess(q) and (sess(q).draft, sess(q).acct, sess(q).model))
    r = subprocess.run([os.path.join(BIN, "tokenbaton"), "pi:anthropic"], capture_output=True, text=True, cwd=APP, timeout=30)
    check("tokenbaton pi:anthropic is refused", r.returncode == 1 and "Anthropic" in r.stderr, r.stderr)
    r = subprocess.run([os.path.join(BIN, "tokenbaton"), "pi", "--model", "anthropic/claude-opus-5-5"], capture_output=True, text=True, cwd=APP, timeout=30)
    check("…and so is an Anthropic model", r.returncode == 1 and "Anthropic" in r.stderr, r.stderr)

    # ── your own pi window: no extension, read from the screen ──
    o = tmux("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "t:", "-c", APP, f"node {HERE}/pi/fake-pi.mjs").strip()
    wait(lambda: sess(o) is not None)
    so = sess(o)
    check("your own pi window (no extension) is a pi session, your move, account from its footer", so and so.harness == "pi"
          and so.state == "idle" and so.acct == "pi:openai-codex", so and (so.state, so.acct))

    # ── launch from baton ──
    check("launch: tokenbaton pi:opencode --model M 'prompt'", H.PI.call("launch_cmd", {"account": "pi:opencode", "model": "big-pickle", "prompt": "hi"})
          .endswith(" pi:opencode --model big-pickle hi"))
    for bad in ({"account": "pi:anthropic"}, {"model": "anthropic/claude-x"}, {"model": "claude-opus-5-5"}, {"account": "pi;rm"}):
        try:
            H.PI.call("launch_cmd", bad); check(f"launch refuses {bad}", False)
        except ValueError:
            check(f"launch refuses {bad}", True)
    bw._hx["t"] = 0
    ch = {h["name"]: [a["id"] for a in h["accounts"]] for h in bw.harness_choices()}
    check("start session offers pi with its accounts (no Anthropic)", ch.get("pi") == ["pi:openai-codex", "pi:opencode"], ch)
    check("pi's own slash commands for its sessions", [c["name"] for c in bw.slash_commands("", "pi")][:3] == ["model", "thinking", "new"])

    # ── the extension's rules (node) ──
    js = f"""
import {{ needsApproval, rulesFrom }} from "{BIN}/tokenbaton-pi.mjs";
const rules = rulesFrom({{TOKENBATON_PI_RULES: JSON.stringify([[["git","push"],"pushes"],[["gh","pr","merge"],"merges"],[["npm","run","deploy"],"deploys"]])}});
const c = (t, i) => needsApproval(t, i, "/home/u/proj", rules);
const R = {{
  push: c("bash", {{command: "git push origin main"}}), inner: c("bash", {{command: "bash -lc 'git status && git push'"}}),
  merge: c("bash", {{command: "gh pr merge 12 --squash"}}), deploy: c("bash", {{command: "cd web; npm run deploy"}}),
  status: c("bash", {{command: "git status"}}), pushy: c("bash", {{command: "echo git pushing"}}),
  rmIn: c("bash", {{command: "rm -rf build"}}), rmOut: c("bash", {{command: "rm -rf ~/.cache/x"}}), rmUp: c("bash", {{command: "rm ../other/f"}}),
  writeIn: c("write", {{path: "src/a.ts"}}), writeOut: c("edit", {{path: "/etc/hosts"}}),
}};
console.log(JSON.stringify(R));"""
    out = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    R = json.loads(out.stdout or "{}")
    check("rules: git push asks, also inside bash -lc and after &&", R.get("push") == "pushes" and R.get("inner") == "pushes", (R, out.stderr[-300:]))
    check("rules: gh pr merge and a deploy script ask", R.get("merge") == "merges" and R.get("deploy") == "deploys", R)
    check("rules: git status and 'echo git pushing' don't", R.get("status") == "" and R.get("pushy") == "", R)
    check("rules: rm inside the folder doesn't; outside it (~, ..) asks", R.get("rmIn") == "" and "outside" in R.get("rmOut", "") and "outside" in R.get("rmUp", ""), R)
    check("rules: write inside doesn't; edit outside asks", R.get("writeIn") == "" and "outside" in R.get("writeOut", ""), R)
    os.makedirs(f"{T}/peer-note")
    json.dump({"hookSpecificOutput": {"additionalContext": "a message waits"}}, open(f"{T}/peer-note/4.77", "w"))
    js = f"""
import {{ peerNote }} from "{BIN}/tokenbaton-pi.mjs";
const n = p => peerNote({{TOKENBATON_HOME: "{T}", TMUX_PANE: p, TMUX: "/tmp/s,77,0"}});
console.log(JSON.stringify([n("%5"), n("%4"), n("%4"), peerNote({{}})]));"""
    out = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    check("baton's note that a message waits: for its own pane, once", json.loads(out.stdout or "0") == ["", "a message waits", "", ""] and not os.listdir(f"{T}/peer-note"), (out.stdout, out.stderr[-300:]))
    # ── speed: a pi pane costs the scan about what a Claude pane does ──
    claude = os.path.join(T, "claude")
    open(claude, "w").write(f'#!/bin/sh\ncat {os.path.join(HERE, "fixtures", "panes", "pane148.txt")}\nwhile :; do sleep 60; done\n')
    os.chmod(claude, 0o755)
    for i in range(6):
        tmux("new-window", "-d", "-t", "t:", "-c", APP, claude)
        tmux("new-window", "-d", "-t", "t:", "-c", APP,
             f"env TOKENBATON_PI_STATE={ACC}/pi TOKENBATON_PI_ACCOUNT=pi:openai-codex node {HERE}/pi/fake-pi.mjs -e {BIN}/tokenbaton-pi.mjs")
    wait(lambda: len([x for x in board.scan() if getattr(x, "harness", "claude") == "pi"]) >= 7, 15)

    def per_pane(kind):
        ids = [x.id for x in board.scan() if getattr(x, "harness", "claude") == kind]
        t0 = time.perf_counter()
        for _ in range(3):
            for i in ids:
                board.scan(only=i)
        return (time.perf_counter() - t0) / (3 * max(1, len(ids))) * 1000, len(ids)
    board.scan()
    pc, nc = per_pane("claude")
    pp, npi = per_pane("pi")
    check(f"scan cost per pane: pi {pp:.1f} ms vs Claude {pc:.1f} ms ({npi} and {nc} panes)", pp < max(2.5 * pc, pc + 15), (pp, pc))
finally:
    tmux("kill-server")
    shutil.rmtree(T, ignore_errors=True)

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
