#!/usr/bin/env python3
"""The session brief (bin/tokenbaton-brief) reaches every session tokenbaton starts or resumes, once, beside the user's own
instructions. The real Codex and the real pi run through the real `tokenbaton codex|pi`, in their one-shot modes, in a temp HOME
with fake logins, against a stand-in model on 127.0.0.1 that keeps what it is sent: no model is called. For each:
  a new session; the same resumed; one that began outside tokenbaton, without the brief, then resumed; a changed brief on resume.
Claude Code: the wrapper passes the SessionStart hook, and the hook says it once per context.
A harness that isn't installed here is skipped, and said so.   python3 tests/brief.py"""
import glob, http.server, json, os, shutil, subprocess, sys, tempfile, threading

HERE = os.path.dirname(os.path.realpath(__file__))
BIN = os.path.realpath(os.path.join(HERE, "..", "bin"))
T = tempfile.mkdtemp(prefix="baton-brief-test-")
HOME, ACC, APP = T + "/home", T + "/acc", T + "/home/app"
for d in (ACC, APP, HOME + "/.codex/sessions", HOME + "/.pi/agent"):
    os.makedirs(d)
fails, REQ = 0, []
PEER, BOTH, SOME, OWN, PROJ = "tokenbaton-msg", "NOTE-FOR-ALL", "NOTE-FOR-CODEX-PI", "USERS-OWN-RULE", "PROJECT-RULE"


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else "")); fails += not cond


def notes(more=""):
    with open(ACC + "/brief.md", "w") as f:
        f.write(f"[codex pi] {SOME} C:\\x{more}\n\n{BOTH} \"quoted\"\n")


class Model(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        REQ.append(self.rfile.read(int(self.headers.get("content-length") or 0)).decode("utf-8", "replace"))
        item = {"type": "message", "id": "m1", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": "ok", "annotations": []}]}
        done = {"id": "r1", "status": "completed", "output": [item], "usage": {
            "input_tokens": 1, "input_tokens_details": {"cached_tokens": 0}, "output_tokens": 1, "output_tokens_details": {"reasoning_tokens": 0}, "total_tokens": 2}}
        evs = [{"type": "response.created", "response": {"id": "r1"}}, {"type": "response.output_item.added", "output_index": 0, "item": {**item, "content": []}},
               {"type": "response.output_item.done", "output_index": 0, "item": item}, {"type": "response.completed", "response": done}]
        out = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in evs).encode()
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("content-length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_port}/v1"
env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "CODEX_HOME", "PI_CODING_AGENT_DIR", "OPENAI_API_KEY") and not k.startswith("TOKENBATON_")}
env.update(HOME=HOME, TOKENBATON_HOME=ACC, TMUX_PANE="%9", PI_OFFLINE="1")


def run(cmd, **more):
    """what the model was sent by this command's session, and how the command ended"""
    n = len(REQ)
    r = subprocess.run(cmd, cwd=APP, env={**env, **more}, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    return "\n".join(REQ[n:]), r


def shim(name, body):
    p = os.path.join(T, name)
    with open(p, "w") as f:
        f.write("#!/usr/bin/env python3\nimport os, sys\na = sys.argv[1:]\n" + body)
    os.chmod(p, 0o755)
    return p


def rounds(name, real, start, resume, alone, newest, **more):
    """start(prompt), resume(id, prompt): tokenbaton's commands; alone(prompt): the harness itself; newest(): the last session's id"""
    def has(what, got, r, again=False):
        n = {w: got.count(w) for w in (PEER, BOTH, SOME, OWN, PROJ)}
        if again:         # Codex sends a changed AGENTS.md whole, once: the rules it already had are in the history twice
            n.update({w: min(n[w], 1) for w in (OWN, PROJ)})
        # PEER is twice in one brief (list, send)
        check(f"{name}, {what}: the brief once, beside the user's and the project's rules", n == {w: 2 if w == PEER else 1 for w in n},
              (n, r.returncode, r.stderr[-400:]))
    notes()
    got, r = run(start("hello"), **more)
    has("new", got, r)
    got, r = run(resume(newest(), "more"), **more)
    has("resumed", got, r)
    got, r = run(alone("hello"))
    check(f"{name}, started outside tokenbaton: no brief", got and PEER not in got and BOTH not in got, (len(got), r.stderr[-400:]))
    sid = newest()
    got, r = run(resume(sid, "more"), **more)
    has("begun without it, then resumed", got, r, again=True)
    got, r = run(resume(sid, "again"), **more)
    has("…and resumed again", got, r, again=True)
    notes(" CHANGED-NOTE")
    got, r = run(resume(sid, "third"), **more)
    check(f"{name}, resumed after brief.md changed: has the new one", "CHANGED-NOTE" in got, (len(got), r.stderr[-400:]))
    notes()


try:
    # ── the text ──
    notes()
    out = {h: run([BIN + "/tokenbaton-brief", h])[1].stdout for h in ("claude", "codex", "pi")}
    check("Codex and pi get the peers, and all the notes", all(PEER in out[h] and BOTH in out[h] and SOME in out[h] for h in ("codex", "pi")), out)
    check("Claude Code gets no [codex pi] note", PEER in out["claude"] and BOTH in out["claude"] and SOME not in out["claude"], out["claude"])
    check("the tag itself isn't shown", "[codex" not in "".join(out.values()))
    os.remove(ACC + "/brief.md")
    bare = run([BIN + "/tokenbaton-brief", "codex"])[1].stdout.strip()
    check("without brief.md: the peers only, under 500 characters", PEER in bare and len(bare) < 500, len(bare))
    check("outside tmux nothing is said of peers (a sender is known by its pane)", not run([BIN + "/tokenbaton-brief", "codex"], TMUX_PANE="")[1].stdout.strip())
    usage = subprocess.run([sys.executable, BIN + "/tokenbaton-msg", "--help"], capture_output=True, text=True).stdout
    check("the commands it names are tokenbaton-msg's", "tokenbaton-msg list" in usage and "tokenbaton-msg send <name|%id|copilot|main> \"text\"" in usage)
    with open(APP + "/AGENTS.md", "w") as f:
        f.write(PROJ + "\n")

    # ── Codex ──
    real = shutil.which("codex")
    if real:
        with open(HOME + "/.codex/auth.json", "w") as f:
            json.dump({"OPENAI_API_KEY": "TEST"}, f)
        with open(HOME + "/.codex/AGENTS.md", "w") as f:
            f.write(OWN + "\n")
        with open(HOME + "/.codex/config.toml", "w") as f:
            f.write(f'model = "gpt-6.3-astra"\nmodel_provider = "mock"\n[model_providers.mock]\nname = "mock"\nbase_url = "{URL}"\nwire_api = "responses"\n'
                    f'requires_openai_auth = false\nsupports_websockets = false\n[projects."{APP}"]\ntrust_level = "trusted"\n')
        # tokenbaton's own argv and run home, as `codex exec`: the terminal options go, everything else stays
        cx = shim("codex", f"""if a[:1] != ["app-server"]:
    a = [x for x in a if x not in ("--no-alt-screen", "--no-daemon")]
    r = a[:2] if a[0] == "resume" else []
    a = ["exec", "--skip-git-repo-check", *a[len(r):-1], *r, a[-1]]
os.execv({real!r}, ["codex", *a])
""")
        ids = lambda: max(glob.glob(HOME + "/.codex/sessions/**/rollout-*.jsonl", recursive=True), key=os.path.getmtime)[:-6][-36:]
        rounds("Codex", real, lambda p: [BIN + "/tokenbaton", "codex:1", p], lambda s, p: [BIN + "/tokenbaton", "codex:1", "--resume", s, p],
               lambda p: [real, "exec", "--skip-git-repo-check", p], ids, TOKENBATON_CODEX_BIN=cx)
        check("the user's own AGENTS.md is as it was", open(HOME + "/.codex/AGENTS.md").read() == OWN + "\n")
        check("no run home stays behind", not os.listdir(ACC + "/codex-run"), os.listdir(ACC + "/codex-run"))
        with open(HOME + "/.codex/AGENTS.override.md", "w") as f:
            f.write("OVERRIDE-RULE\n")
        got, r = run([BIN + "/tokenbaton", "codex:1", "hello"], TOKENBATON_CODEX_BIN=cx)
        check("with an AGENTS.override.md: that one and the brief, not AGENTS.md", "OVERRIDE-RULE" in got and PEER in got and OWN not in got, r.stderr[-400:])
    else:
        print("skip Codex: not installed here")

    # ── pi ──
    real_pi = shutil.which("pi")
    if real_pi:
        pd = HOME + "/.pi/agent"
        for f, d in (("auth.json", {"mock": {"type": "api_key", "key": "TEST"}}), ("settings.json", {"defaultProvider": "mock", "defaultModel": "m1"}),
                     ("models.json", {"providers": {"mock": {"baseUrl": URL, "api": "openai-responses", "apiKey": "TEST", "models": [{"id": "m1"}]}}})):
            with open(os.path.join(pd, f), "w") as o:
                json.dump(d, o)
        with open(pd + "/APPEND_SYSTEM.md", "w") as f:
            f.write(OWN + "\n")
        px = shim("pi", f'os.execv({real_pi!r}, ["pi", "-p", *a])\n')
        rounds("pi", real_pi, lambda p: [BIN + "/tokenbaton", "pi:mock", p], lambda s, p: [BIN + "/tokenbaton", "pi:mock", "--resume", s, p],
               lambda p: [real_pi, "-p", "--", p], lambda: max(glob.glob(pd + "/sessions/**/*.jsonl", recursive=True), key=os.path.getmtime),
               TOKENBATON_PI_BIN=px)
    else:
        print("skip pi: not installed here")

    # ── Claude Code: the hook, and the wrapper that passes it ──
    def hook(source, path=""):
        r = subprocess.run([BIN + "/tokenbaton-brief", "hook"], env=env, capture_output=True, text=True, timeout=20,
                           input=json.dumps({"hook_event_name": "SessionStart", "source": source, "transcript_path": path}))
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""
    notes()
    tr = T + "/tr.jsonl"
    with open(tr, "w") as f:
        f.write('{"type":"user"}\n')
    first = hook("startup", tr)
    check("Claude Code, new: the brief", PEER in first and BOTH in first, first)
    check("…resumed without it: the brief", hook("resume", tr) == first)
    with open(tr, "a") as f:
        f.write(json.dumps({"type": "attachment", "attachment": {"type": "hook_additional_context", "content": [first]}}) + "\n")
    check("…resumed with it: not again", hook("resume", tr) == "")
    check("…after /clear and a compaction: again", hook("clear", tr) == hook("compact", tr) == first)
    fn = subprocess.run(["sed", "-n", "/^launch() {/,/^}/p", BIN + "/tokenbaton"], capture_output=True, text=True).stdout
    sh = (f"{fn}\nclear_stale_lock() {{ :; }}; put() {{ :; }}; claim_session() {{ :; }}\nshow() {{ printf '%s' \"$3\"; }}\n"
          f"PROFILE_CMD=show ACC='{ACC}' CUR=x HOOK=h STATUSLINE=s BRIEF='{BIN}/tokenbaton-brief'\nexec {{WAKE}}>/dev/null\nlaunch 1 --resume x\n")
    r = subprocess.run(["bash", "-c", sh], env=env, capture_output=True, text=True, timeout=20)
    try:
        cmd = json.loads(r.stdout)["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    except (ValueError, KeyError) as e:
        cmd = f"{e!r} {r.stdout[-300:]} {r.stderr[-300:]}"
    check("the wrapper starts Claude Code with the hook", cmd == f"TOKENBATON_HOME='{ACC}' '{BIN}/tokenbaton-brief' hook", cmd)
finally:
    srv.shutdown()
    shutil.rmtree(T, ignore_errors=True)
print("all passed" if not fails else f"{fails} failed")
sys.exit(1 if fails else 0)
