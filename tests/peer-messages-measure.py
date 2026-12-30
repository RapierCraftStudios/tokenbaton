#!/usr/bin/env python3
"""How well messages between sessions work with the real programs, measured: two Claude Codes, a Codex and a pi, started as baton
starts them, in a tmux server and a state folder of their own (never the live baton). Prints one JSON line per measurement.
  idle    delivery time to an idle session, three times each
  busy    sent while it works through five commands: when it hears of it, when it goes in
  box     sent while its input box has text: the text stays, and when the message goes in once the box is empty
  ask     sent while it shows a question
  job     sent while its turn is over and its own background task runs (Claude Code)
  thread  a model writes to another one by name, which answers: does the answer come back in the thread, and when
  native  Claude Code's own SendMessage between the same two: idle, busy, job, box, and whether a push would be refused in its turn
It costs a few dozen short model turns.   python3 tests/peer-messages-measure.py [part ...] [--only claude,codex,pi]"""
import glob, importlib.machinery, importlib.util, json, os, re, shutil, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]
sys.dont_write_bytecode = True
BIN = os.path.realpath(os.path.join(HERE, "..", "bin"))
only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else ["claude", "codex", "pi"]
parts = [a for a in sys.argv[1:] if a in ("idle", "busy", "box", "ask", "job", "thread", "native")] or ["idle", "busy", "box", "ask", "job", "thread", "native"]
C = tempfile.mkdtemp(prefix="bpm-measure-", dir=os.path.expanduser("~/.cache"))
W, ACC, SOCK = C + "/repo", C + "/acc", f"baton-pmm-{os.getpid()}"
n = os.environ.get("GATE_PROFILE") or re.sub(r"\D", "", os.path.basename(os.environ.get("CLAUDE_CONFIG_DIR", ""))) or "1"
env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE", "CLAUDECODE") and not k.startswith(("CLAUDE_CODE", "TOKENBATON_"))}
os.makedirs(ACC + "/panes")
for k in [k for k in os.environ if k.startswith("TOKENBATON_")] + ["TMUX", "TMUX_PANE"]:
    os.environ.pop(k, None)
os.environ.update(TOKENBATON_HOME=ACC, TOKENBATON_TMUX_SOCKET=SOCK, TOKENBATON_BOARD_AUTOLABEL="0", TOKENBATON_MSG_TOUCH_S="0.5")
L = importlib.machinery.SourceFileLoader("bw", os.path.join(BIN, "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
bw.sessions_stale = lambda: None
bw.sessions = lambda fresh=False: [bw._with_job(s) for s in bw.board.scan()]
T, CLI, t0 = ["tmux", "-L", SOCK], os.path.join(BIN, "tokenbaton-msg"), time.time()
sh = lambda *a, **k: subprocess.run(a, capture_output=True, text=True, **k).stdout.strip()
P, NAME, MODEL = {}, {}, os.environ.get("MEASURE_MODEL") or "haiku"


def say(part, what, **kw):
    print(json.dumps({"part": part, "to": what, **kw}, ensure_ascii=False), flush=True)


def note(*a):
    print(f"[{time.time() - t0:4.0f}s]", *a, file=sys.stderr, flush=True)


def until(cond, t=60, step=0.2):
    end = time.time() + t
    while time.time() < end:
        if cond():
            return True
        time.sleep(step)
    return bool(cond())


def state(p):
    s = bw.find(p)
    return bw._with_job(s).state if s else ""


screen = lambda p: sh(*T, "capture-pane", "-p", "-J", "-S", "-200", "-t", p)
quiet = lambda *ps: until(lambda: all(state(p) == "idle" for p in ps), 90)


def keys(p, text, *then):
    sh(*T, "send-keys", "-t", p, "-l", text)
    for k in then:
        time.sleep(0.4)
        sh(*T, "send-keys", "-t", p, k)


def tell(p, text):
    bw.type_wait(p, text, True)


def row(i):
    return H.q("SELECT * FROM msgs WHERE id = ?", i)[0]


def post(frm, to, text):
    """what tokenbaton-msg send does, from this pane (the command itself, and how it finds its pane, is timed once in `idle`)"""
    H.send(H.member(bw.find(frm)), bw.find(to).id, text)
    return H.q("SELECT MAX(id) AS i FROM msgs WHERE n > 0")[0]["i"]


def fresh():
    """the limits are not what is measured here"""
    H.db().execute("DELETE FROM msgs"); H.db().execute("DELETE FROM threads")
    shutil.rmtree(H.marks, ignore_errors=True)


def start():
    sh("git", "init", "-q", "--bare", C + "/remote.git")
    sh("git", "init", "-q", "-b", "main", W)
    sh("git", "-C", W, "remote", "add", "origin", C + "/remote.git")
    sh("git", "-C", W, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "one")
    subprocess.run([*T, "-f", "/dev/null", "new-session", "-d", "-x", "150", "-y", "50", "-c", W, "bash", "--norc"], env=env, check=True)
    new = lambda: subprocess.run([*T, "new-window", "-d", "-P", "-F", "#{pane_id}", "-c", W, "bash", "--norc"], env=env, capture_output=True, text=True).stdout.strip()
    cmds = {}
    for k in ("a", "claude"):
        NAME[k] = f"pmm-{k}-{os.getpid()}"
        cmds[k] = f"TOKENBATON_HOME='{ACC}' '{BIN}/tokenbaton' {n} --model {MODEL} --name {NAME[k]} --dangerously-skip-permissions 'Say ready.'"
    if "codex" in only:
        base, H1 = os.path.expanduser("~/.codex"), C + "/codex-home"      # a copy of the account's config with this folder trusted
        os.makedirs(H1)
        for e in os.listdir(base):
            if e != "config.toml":
                os.symlink(os.path.join(base, e), os.path.join(H1, e))
        cfg = open(base + "/config.toml").read() if os.path.exists(base + "/config.toml") else ""
        with open(os.open(H1 + "/config.toml", os.O_WRONLY | os.O_CREAT, 0o600), "w") as f:
            f.write(re.sub(r'(?m)^model_reasoning_effort.*$', 'model_reasoning_effort = "low"', cfg) + f'\n[projects."{W}"]\ntrust_level = "trusted"\n')
        cmds["codex"] = f"TOKENBATON_CODEX_HOME1='{H1}' TOKENBATON_HOME='{ACC}' '{BIN}/tokenbaton' codex:1 'Say ready.'"
    if "pi" in only:
        base, P1 = os.path.expanduser("~/.pi/agent"), C + "/pi-home"          # the login only: no packages, little thinking
        os.makedirs(P1)
        for e in ("auth.json", "models.json", "models-store.json"):
            if os.path.exists(os.path.join(base, e)):
                os.symlink(os.path.join(base, e), os.path.join(P1, e))
        was = json.load(open(base + "/settings.json"))
        json.dump({**{k: was[k] for k in ("defaultProvider", "defaultModel", "transport") if k in was}, "defaultThinkingLevel": "low", "tuiMode": "regular"}, open(P1 + "/settings.json", "w"))
        cmds["pi"] = f"TOKENBATON_PI_HOME1='{P1}' TOKENBATON_HOME='{ACC}' '{BIN}/tokenbaton' pi 'Say ready.'"
    for k, c in cmds.items():
        P[k] = sh(*T, "display-message", "-p", "#{pane_id}") if k == "a" else new()
        keys(P[k], c, "Enter")
    done = set()

    def up():
        for k, p in P.items():
            cap = "\n".join(sh(*T, "capture-pane", "-p", "-t", p).rstrip().split("\n")[-14:])
            if k in ("a", "claude") and re.search(r"❯ (?:\d\. )?No, exit", cap):
                sh(*T, "send-keys", "-t", p, "Down"); time.sleep(0.7)
            elif re.search(r"❯ (?:\d\. )?Yes, I", cap) or k == "pi" and re.search(r"(?i)trust", cap) and "→" in cap:
                sh(*T, "send-keys", "-t", p, "Enter"); time.sleep(1.5)
            elif state(p) == "idle" and "eady" in screen(p).split("Say ready.")[-1]:
                done.add(k)
        return done == set(P)
    if not until(up, 90, 0.5):
        for k in set(P) - done:
            print(f"== {k} did not come up\n{screen(P[k])[-1500:]}", file=sys.stderr)
        raise SystemExit(1)
    bw.meta_server_check()
    for k, p in P.items():
        bw.meta_update(p, label=f"test {k}")


def idle():
    for k in [k for k in P if k != "a"]:
        ds = []
        for i in range(3):
            quiet(P["a"], P[k])
            m = post(P["a"], P[k], f"Test message {i}. No answer needed: just say ok.")
            until(lambda: row(m)["state"] != "waiting" and row(m)["state"] != "typing", 40)
            r = row(m)
            ds.append(round(r["at"] - r["t"], 2) if r["state"] == "delivered" else r["state"])
        say("idle", k, seconds=ds, gated=H.gated(bw.find(P[k])))
        fresh()
    o = os.path.join(C, "cli")
    for k, p in P.items():                                  # the command itself, from inside a real session's pane
        quiet(p)
        to = "test claude" if k != "claude" else "test a"
        keys(p, f"! TIMEFORMAT='took %R'; {{ time '{CLI}' send '{to}' 'Test from {k}. No answer needed: just say ok.'; }} > {o}.{k} 2>&1", "Enter")
        until(lambda: os.path.exists(f"{o}.{k}") and "took" in open(f"{o}.{k}").read(), 20)
        say("cli", k, out=open(f"{o}.{k}").read().strip() if os.path.exists(f"{o}.{k}") else "nothing", screen="" if os.path.exists(f"{o}.{k}") else screen(p)[-400:])
        sh(*T, "send-keys", "-t", p, "Escape") if k == "pi" else None
        until(lambda: not H.waiting(), 40)
    quiet(*P.values()); fresh()


STEPS = "Find out how exact this shell's sleep is: time `sleep 7` five times, one foreground tool call each, then tell me the mean and the spread."


def busy():
    for k in [k for k in P if k != "a"]:
        p = P[k]
        quiet(P["a"], p)
        tell(p, STEPS)
        until(lambda: state(p) == "busy", 20)
        time.sleep(5)
        t = time.time()
        m = post(P["a"], p, "What is 17 plus 25? Send the number with the reply command below.")
        time.sleep(3)
        why = row(m)["why"]
        read = lambda: row(m)["state"] == "delivered"
        until(lambda: read() or state(p) == "idle", 90)
        turn = time.time() - t
        until(read, 40)
        r = row(m)
        ans = until(lambda: H.q("SELECT 1 FROM msgs WHERE n = 2"), 40)
        say("busy", k, waited=why, state=r["state"], how=r["why"], delivered_s=round(r["at"] - r["t"], 1), at_turn_end=round(turn, 1), answered_s=round(H.q("SELECT t FROM msgs WHERE n = 2")[0]["t"] - t, 1) if ans else None,
            note_seen=bool(r.get("told")) and not os.path.exists(H.note_f(p)) if hasattr(H, "note_f") else None)
        note(f"{k} after busy:\n" + screen(p)[-2600:])
        until(lambda: not H.waiting(), 40); quiet(P["a"], p); fresh()


def box():
    for k in [k for k in P if k != "a"]:
        p = P[k]
        quiet(P["a"], p)
        keys(p, "half a thought")
        until(lambda: bw.send_look(p)[0] == "half a thought", 5)
        m = post(P["a"], p, "Sent while there was text in your box. Just say ok.")
        time.sleep(4)
        r, there = row(m), bw.send_look(p)[0]
        for _ in range(14):
            sh(*T, "send-keys", "-t", p, "BSpace")
        t = time.time()
        until(lambda: row(m)["state"] == "delivered", 40)
        say("box", k, waited=r["why"], state=r["state"], text_kept=there == "half a thought", after_clear_s=round(row(m)["at"] - t, 1) if row(m)["state"] == "delivered" else row(m))
        quiet(p); fresh()


def ask():
    for k in [k for k in P if k in ("claude", "pi")]:           # Codex asks nothing in baton's bypass mode
        p = P[k]
        quiet(P["a"], p)
        tell(p, "Use the AskUserQuestion tool now to ask me: red or blue?" if k == "claude" else "Run this one command as it is: git push origin main")
        if not until(lambda: state(p) == "ask", 40):
            say("ask", k, failed=state(p), screen=screen(p)[-500:]); continue
        m = post(P["a"], p, "Sent while a question was on your screen. Just say ok.")
        time.sleep(4)
        r, still = row(m), state(p)
        sh(*T, "send-keys", "-t", p, "Escape")
        t = time.time()
        until(lambda: row(m)["state"] == "delivered", 60)
        say("ask", k, waited=r["why"], state=r["state"], question_untouched=still == "ask", after_answer_s=round(row(m)["at"] - t, 1) if row(m)["state"] == "delivered" else row(m))
        quiet(p); fresh()


JOB = "Start the shell command `sleep 60` as a background task (run_in_background), then end your turn at once, saying: waiting for the task."


def job():
    p = P["claude"]
    quiet(P["a"], p)
    tell(p, JOB)
    until(lambda: state(p) == "job", 40)
    t = time.time()
    m = post(P["a"], p, "What is 17 plus 25? Send the number with the reply command below.")
    time.sleep(3)
    why = row(m)["why"]
    until(lambda: row(m)["state"] == "delivered", 120)
    r = row(m)
    ans = until(lambda: H.q("SELECT 1 FROM msgs WHERE n = 2"), 40)
    say("job", "claude", waited=why, state=r["state"], how=r["why"], delivered_s=round(r["at"] - r["t"], 1), answered_s=round(H.q("SELECT t FROM msgs WHERE n = 2")[0]["t"] - t, 1) if ans else None)
    note("claude after job:\n" + screen(p)[-2600:])
    until(lambda: not H.waiting(), 40); quiet(P["a"], p); fresh()


def thread():
    pairs = [(a, b) for a, b in (("a", "claude"), ("a", "codex"), ("codex", "a"), ("a", "pi"), ("pi", "a"), ("codex", "pi")) if a in P and b in P]
    for a, b in pairs:
        quiet(P[a], P[b])
        t = time.time()
        tell(P[a], f"You are in a test. Run this one command: {CLI} send 'test {b}' 'What is 17 plus 25? I need your answer: send it with the reply command below.' . Then end your turn. When the answer comes, just say thanks and end your turn.")
        ok = until(lambda: any(m["n"] == 2 and m["state"] == "delivered" for m in H.q("SELECT * FROM msgs")), 90)
        ms = H.q("SELECT m.*, t.id AS tid FROM msgs m JOIN threads t ON t.id = m.thread WHERE n > 0 ORDER BY m.id")
        say("thread", f"{a}->{b}", answered=ok, right="42" in (ms[1]["text"] if len(ms) > 1 else ""), one_thread=len({m["tid"] for m in ms}) == 1, messages=len(ms),
            there_s=round(ms[0]["at"] - ms[0]["t"], 1) if ms and ms[0]["at"] else None, round_s=round(ms[1]["at"] - ms[0]["t"], 1) if ok else None)
        until(lambda: not H.waiting(), 30); quiet(P[a], P[b]); fresh()


def lines(p):
    """what this Claude's transcript holds, as (time, line)"""
    sid = H.sid(bw.find(p))
    out = []
    for f in glob.glob(os.path.expanduser(f"~/.claude-{n}/projects/*/{sid}.jsonl")):
        for l in open(f, errors="replace"):
            m = re.search(r'"timestamp":"([^"]+)"', l)
            out.append((time.mktime(time.strptime(m[1][:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone + float(m[1][19:-1] or 0) if m else 0, l))
    return out


def native():
    a, p = P["a"], P["claude"]

    def go(part, word, text, before=None, after=None):
        quiet(a) and before and before()
        tell(a, f"You are in a test. Load the SendMessage tool with ToolSearch (query select:SendMessage), then call it once with to set to '{NAME['claude']}' and message set to '{text} [{word}]'. Call no other tool, list no agents, send to nobody else. Then end your turn.")
        used = lambda: [t for t, l in lines(a) if '"name":"SendMessage"' in l and word in l and '"tool_use"' in l]
        if not until(used, 50):
            say("native", part, failed="not sent", screen=screen(a)[-600:]); return
        got = lambda: [(t, l) for t, l in lines(p) if word in l and "cross-session" in l]
        until(got, 60)
        extra = after() if after else {}
        g = got()
        say("native", part, seconds=round(g[0][0] - used()[0], 2) if g else None, kinds=[json.loads(l).get("type") + "/" + str(json.loads(l).get("operation") or json.loads(l).get("attachment", {}).get("type") or "") for _, l in g][:4],
            state_after=state(p), marked=bool(H.mark(p)), **extra)
        return g
    quiet(a, p)
    g = go("idle", "zq1", "Test. Just say ok.")
    print("a native message as its reader gets it:", g and g[0][1][:900], file=sys.stderr)
    quiet(p)
    go("busy", "zq2", "Test. Just say ok when you see this.", lambda: (tell(p, STEPS), until(lambda: state(p) == "busy", 20)), lambda: {"still_working": state(p) == "busy"})
    until(lambda: state(p) == "idle", 90)
    go("job", "zq3", "Test. Just say ok.", lambda: (tell(p, JOB), until(lambda: state(p) == "job", 40)))
    time.sleep(3)
    until(lambda: state(p) == "idle", 120)
    keys(p, "half a thought")
    go("box", "zq4", "Test. Just say ok.", None, lambda: {"text_kept": bw.send_look(p)[0]})
    for _ in range(14):
        sh(*T, "send-keys", "-t", p, "BSpace")
    quiet(p)
    # would baton's hook refuse a push in the turn a native message starts? (asked of the hook itself, as Claude Code runs it)
    def push():
        srv, sock = sh(*T, "display-message", "-p", "#{pid} #{socket_path}").split()
        o = subprocess.run([BIN + "/tokenbaton-hook", "PreToolUse"], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push origin main"}, "cwd": W}),
                           capture_output=True, text=True, env={**env, "TOKENBATON_HOME": ACC, "TMUX_PANE": p, "TMUX": f"{sock},{srv},0"}).stdout
        f = f"{ACC}/panes/{p[1:]}"
        return {"push_refused": '"deny"' in o, "prompt_hook_ran": os.path.exists(f) and os.path.getmtime(f) > t1[0]}
    t1 = [time.time()]
    fresh()
    go("push", "zq5", "Test. Just say ok.", lambda: t1.__setitem__(0, time.time()), push)


try:
    start()
    H = bw.HUB
    threading.Thread(target=H.serve, daemon=True).start()
    until(lambda: os.path.exists(H.sock_f))
    note("up:", {k: H.gated(bw.find(p)) for k, p in P.items()})
    for x in parts:
        note(x)
        try:
            globals()[x]()
        except Exception as e:                                # noqa: BLE001  one part failing doesn't lose the others
            say(x, "", failed=repr(e))
            fresh()
finally:
    for p in P.values():
        subprocess.run([*T, "send-keys", "-t", p, "C-c"], capture_output=True)
    subprocess.run([*T, "kill-server"], capture_output=True)
    time.sleep(1)
    shutil.rmtree(C, ignore_errors=True)
os._exit(0)
