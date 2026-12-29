#!/usr/bin/env python3
"""A conversation refused at its account's limit while helper agents run (2026-12-29: Claude Code says "busy" then, and "example
session" waited 3 min 44 s for a switch). The rule in bin/limitstop.py on made-up transcripts, what the board says of such a
session, the account the list shows, and on Linux the launcher itself (bin/tokenbaton) with a stand-in Claude and accounts:
the move, and --resume-from. Windows' launcher: tests/windows.py; the board's part there: tests/winboard.py limit.
    python3 tests/limit-stop.py"""
import importlib.machinery, importlib.util, json, os, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]
BIN = os.path.join(HERE, "..", "bin")
T = os.path.realpath(tempfile.mkdtemp(prefix="baton-limitstop-test-"))
os.environ.update(TOKENBATON_HOME=os.path.join(T, "acc"), HOME=os.path.join(T, "home"), USERPROFILE=os.path.join(T, "home"))
for d in ("acc", "home/.claude/projects/p", "home/.claude/sessions", "t"):
    os.makedirs(os.path.join(T, d))
sys.path.insert(0, BIN)
import limitstop as L
fails, NOW = 0, time.time()


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""), flush=True); fails += not cond


def row(kind, ago, content=None, **k):
    ts = time.strftime("%Y-%m-%dT%H:%M:%S.", time.gmtime(NOW - ago)) + "000Z"
    return {"type": kind, "timestamp": ts, **({"message": {"content": content}} if content is not None else {}), **k}


say = lambda t: [{"type": "text", "text": t}]
tool = lambda n="Bash": [{"type": "tool_use", "name": n}]
hit = lambda ago, reset=3600, **k: row("assistant", ago, say("You've hit your 5-hour limit"), error="rate_limit",
                                      quotaLimits={"rateLimitType": "five_hour", "resetsAt": int(NOW + reset)}, **k)
req, ended = lambda ago: row("api-request", ago), lambda ago: row("system", ago) | {"content": "Usage limit reached · set to continue automatically at 12:30pm"}
n = 0


def look(rows, helpers=(), started=0):
    global n
    n += 1
    p = os.path.join(T, "t", f"{n}.jsonl")
    for f, rs in [(p, rows), *((os.path.join(p[:-6], "subagents", f"agent-{i}.jsonl"), h) for i, h in enumerate(helpers))]:
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "w", encoding="utf-8") as h:
            h.writelines(json.dumps(r) + "\n" for r in rs)
        os.utime(f, (NOW, NOW))
    return L.look(p, started, NOW)


works, done = [row("user", 30, "do"), row("assistant", 5, tool())], [row("assistant", 9, tool()), row("assistant", 5, say("done"))]
back = [row("assistant", 9, tool("SubagentHandback")), row("user", 8, [{"type": "tool_result"}])]
r = look([row("user", 21, "go"), req(20), hit(20)])
check("refused, no helper agent: moves", r and r["go"] and (r["kind"], r["agents"]) == ("5-hour", 0), r)
r = look([req(20), hit(20), row("user", 20, "<task-notification>")], [works, done])
check("a helper agent works: it waits for it, for the rest of its minute", r and not r["go"] and r["agents"] == 1 and 39 < r["left"] < 41, r)
r = look([req(61), hit(61)], [works] * 3)
check("…at most that long", r and r["go"] and r["agents"] == 3, r)
r = look([req(70), hit(70), row("user", 30, "again"), req(30), hit(30)], [works])
check("refused again meanwhile: the time runs from the first", r and r["go"], r)
r = look([req(20), hit(20)], [done, back, [row("assistant", 5, say("x"), error="rate_limit")], [row("assistant", 9, tool()), row("user", 5, "[Request interrupted by user]")]])
check("helper agents that are done, handed back, refused or stopped don't count", r and r["go"] and r["agents"] == 0, r)
check("one that has written nothing for ten minutes doesn't either", look([req(20), hit(20)], [[row("assistant", 700, tool())]])["go"])
check("a turn runs after the refusal: left alone", look([req(90), hit(90), row("user", 80, "go on"), req(80)], [works]) is None)
check("…also where requests aren't written down", look([hit(90), row("user", 80, "go on")]) is None)
check("it went on after the refusal (the grace allowance): not stopped", look([req(90), hit(90), req(80), row("assistant", 70, say("ok"))]) is None)
r = look([req(90), row("assistant", 20, say("that's all for now")), ended(20)], [works])
check("its turn ended at the limit without an error: stopped too", r and not r["go"] and r["agents"] == 1, r)
check("just asked something: a moment first", not look([req(20), hit(20), row("user", 1, "x")])["go"])
check("the limit has reset since", look([req(20), hit(20, reset=-5)]) is None)
check("refused before this Claude started (another account's): not stopped", look([req(20), hit(20)], started=NOW - 10) is None)
check("a helper agent's own refusal in the conversation isn't its", look([row("assistant", 30, say("ok")), hit(20, isSidechain=True)]) is None)
check("no transcript", L.look(None) is None and L.look(os.path.join(T, "none.jsonl")) is None)

# ── what the board says of it, and the account it lists ──
M = importlib.machinery.SourceFileLoader("bw", os.path.join(BIN, "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", M)); M.exec_module(bw)
lp = lambda **v: {"kind": "5-hour", "resets": "12:30", "via": {"agents": 0, "left": 0, "go": True, **v}}
check("said: waiting for helper agents", bw.limit_say(lp(agents=2, left=41.7, go=False)) ==
      "at its 5-hour limit (resets 12:30): moves to another account when its 2 helper agents have finished, in 42 s at most", bw.limit_say(lp(agents=2, left=41.7, go=False)))
check("said: no room", bw.limit_say(lp(), "no account has room") == "at its 5-hour limit (resets 12:30): no other account has room; it moves as soon as one has")
p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], env={**os.environ, "CLAUDE_CONFIG_DIR": os.path.join(T, "home", ".claude-3")})
time.sleep(0.5)
check("the account comes from the process, right from its start", bw.board.claude_acct(str(p.pid)) == "account 3", bw.board.claude_acct(str(p.pid)))
p.kill()

# ── the Linux launcher ──
if sys.platform != "win32":
    FAKE = r'''#!/usr/bin/env python3
import json, os, sys, time
a, cfg, home = sys.argv[1:], os.environ["CLAUDE_CONFIG_DIR"], os.environ["HOME"]
i = next(k for k, x in enumerate(a) if x in ("--resume", "--session-id")); sid, n = a[i + 1], cfg[-1]
with open(home + "/calls", "a") as f: f.write(json.dumps({"n": n, "args": a[i:], "t": time.time()}) + "\n")
now = lambda: time.strftime("%Y-%m-%dT%H:%M:%S.", time.gmtime()) + "999Z"
do = os.environ.get("DO", "")
rec = lambda st: open(f"{home}/.claude/sessions/{os.getpid()}.json", "w").write(json.dumps({"pid": os.getpid(), "sessionId": sid, "startedAt": T0, "status": st}, separators=(",", ":")))
T0 = int(time.time() * 1000)
if n == "1" and do:
    rec("busy"); d = home + "/.claude/projects/p/" + sid
    os.makedirs(d + "/subagents")
    with open(d + "/subagents/agent-1.jsonl", "w") as f: f.write(json.dumps({"type": "assistant", "timestamp": now(), "message": {"content": [{"type": "tool_use", "name": "Bash"}]}}) + "\n")
    with open(d + ".jsonl", "w") as f:
        f.write(json.dumps({"type": "assistant", "error": "rate_limit", "timestamp": now(), "message": {"content": []}}, separators=(",", ":")) + "\n")
        if do == "runs": f.write(json.dumps({"type": "api-request", "timestamp": now()}) + "\n")
    time.sleep(25 if do == "limit" else 14)
os.path.exists(f"{home}/.claude/sessions/{os.getpid()}.json") and os.unlink(f"{home}/.claude/sessions/{os.getpid()}.json")
'''

    def run(name, *args, **env):
        h = os.path.join(T, name); acc = h + "/acc"
        for d in ("/.claude/projects/p", "/.claude/sessions", "/bin", "/acc"):
            os.makedirs(h + d)
        with open(h + "/bin/claude", "w") as f:
            f.write(FAKE)
        os.chmod(h + "/bin/claude", 0o755)
        now = int(time.time())
        for i, used in ((1, 100), (2, 5)):
            os.makedirs(f"{h}/.claude-{i}")
            for f, x in ((f"{h}/.claude-{i}/.credentials.json", json.dumps({"claudeAiOauth": {"accessToken": "x", "refreshToken": "r", "expiresAt": (now + 9000) * 1000}})),
                         (f"{h}/.claude-{i}/.claude.json", '{"oauthAccount":{"accountUuid":"u%d"}}' % i), (f"{acc}/live.{i}", f"{used} {now + 3600} 10 {now + 180000} {now}\n"),
                         (f"{acc}/used.{i}", f"{used} {now}\n"), (f"{acc}/used.{i}.retry", f"{now + 900}\n0\n")):
                with open(f, "w") as g:
                    g.write(x)
        e = {**os.environ, "HOME": h, "USERPROFILE": h, "TOKENBATON_HOME": acc, "PATH": h + "/bin:" + os.environ["PATH"], "TOKENBATON_PROFILES": "2",
             "TOKENBATON_USAGE_URL": "http://127.0.0.1:9/", "TOKENBATON_WATCH_EVERY": "1", "TOKENBATON_CHECK_EVERY": "1", "TOKENBATON_LIMIT_AGENTS_S": "5", **env}
        for k in ("TMUX", "TMUX_PANE", "CLAUDE_CONFIG_DIR"):
            e.pop(k, None)
        r = subprocess.run([os.path.join(BIN, "tokenbaton"), *args], env=e, input="q\n", capture_output=True, text=True, timeout=50, cwd=h)
        try:
            with open(h + "/calls") as f:
                return [json.loads(x) for x in f], r
        except OSError:
            return [], r
    from concurrent.futures import ThreadPoolExecutor
    S = "00000001-aaaa-4000-8000-00000000000a"
    for f, x in (("good", S), ("bad", S + "; touch " + T + "/pwned")):
        with open(os.path.join(T, f), "w") as h:
            h.write(x + "\n")
    with ThreadPoolExecutor(4) as ex:
        a, b, c, d = [ex.submit(run, *x, **k) for x, k in ((("h1", "1"), {"DO": "limit"}), (("h2", "1"), {"DO": "runs"}),
                                                          (("h3", "2", "--resume-from", T + "/good", "hello"), {}), (("h4", "2", "--resume-from", T + "/bad"), {}))]
        (cs, r) = a.result()
        ok = len(cs) == 2 and cs[1]["n"] == "2" and cs[1]["args"][:2] == ["--resume", cs[0]["args"][1]]
        check("Linux: refused while a helper agent works: moved once its time is up", ok and 4 < cs[1]["t"] - cs[0]["t"] < 20, (cs, r.stderr[-600:]))
        check("…and told that helper agents were stopped", ok and "helper agents" in cs[1]["args"][-1], cs)
        cs, r = b.result()
        check("Linux: a turn that runs is never ended", len(cs) == 1, (cs, r.stderr[-600:]))
        cs, r = c.result()
        check("Linux: --resume-from: the ID as its own argument, the file used up", [x["args"] for x in cs] == [["--resume", S, "hello"]] and not os.path.exists(T + "/good"), (cs, r.stderr[-600:]))
        cs, r = d.result()
        check("Linux: …anything else in it is refused", not cs and r.returncode == 1 and "not a conversation ID" in r.stderr and not os.path.exists(T + "/pwned"), (cs, r.stderr[-300:]))
print("all passed" if not fails else f"{fails} FAILED")
sys.stdout.flush(); os._exit(bool(fails))
