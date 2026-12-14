#!/usr/bin/env python3
"""accounts of the harnesses other than Claude (bin/tokenbaton-harness, bin/tokenbaton-agent): Codex logins in
~/.codex and ~/.codex-N, pi providers in ~/.pi/agent, usage pools (pi's openai-codex login is Codex's ChatGPT account),
meters, ranking, `tokenbaton --pick --harness`, `tokenbaton login codex` with a stand-in codex (a second login works,
the same login twice is refused and put back), and `tokenbaton status`. Fake homes; never a real login.
   python3 tests/accounts-harness.py"""
import base64, json, os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
BIN = os.path.join(HERE, "..", "bin")
T = tempfile.mkdtemp(prefix="baton-accts-test-")
HOME, ACC = os.path.join(T, "home"), os.path.join(T, "acc")
os.makedirs(HOME); os.makedirs(ACC)
ENV = dict(os.environ, HOME=HOME, TOKENBATON_HOME=ACC, TOKENBATON_PROFILES="0")
for k in ("CODEX_HOME", "PI_CODING_AGENT_DIR", "TOKENBATON_CODEX_HOME1", "TOKENBATON_PI_HOME1", "CLAUDE_CONFIG_DIR"):
    ENV.pop(k, None)
SECRETS = []
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def tok(tag):
    t = f"SECRET-{tag}-{os.urandom(4).hex()}"
    SECRETS.append(t)
    return t


def idtok(email):
    pay = base64.urlsafe_b64encode(json.dumps({"email": email}).encode()).decode().rstrip("=")
    return f"eyJhbGciOiJub25lIn0.{pay}.sig"


def codex_auth(home, acct, email):
    os.makedirs(home, exist_ok=True)
    json.dump({"auth_mode": "chatgpt", "OPENAI_API_KEY": None,
               "tokens": {"id_token": idtok(email), "access_token": tok("acc"), "refresh_token": tok("ref"),
                          "account_id": acct}}, open(os.path.join(home, "auth.json"), "w"))


def run(*a, **k):
    return subprocess.run(list(a), capture_output=True, text=True, env={**ENV, **k.pop("env", {})}, timeout=60, **k)


def agent(*a, **k):
    return run(sys.executable, os.path.join(BIN, "tokenbaton-agent"), *a, **k)


def accounts():
    return {a["id"]: a for a in json.loads(agent("status", "--json").stdout)}


def meter(pool, p5, p7, r7_in=5 * 86400):
    os.makedirs(os.path.join(ACC, "meters"), exist_ok=True)
    now = int(time.time())
    open(os.path.join(ACC, "meters", pool + ".live"), "w").write(f"{p5} {now + 3600} {p7} {now + r7_in} {now}\n")


try:
    # ~/.codex: the login Codex already has, with its sessions, config and databases
    codex1 = os.path.join(HOME, ".codex")
    codex_auth(codex1, "acct-A", "a@example.com")
    for d in ("sessions", "rules"):
        os.makedirs(os.path.join(codex1, d))
    for f in ("config.toml", "state_5.sqlite", "history.jsonl"):
        open(os.path.join(codex1, f), "w").write("x")
    pi1 = os.path.join(HOME, ".pi", "agent")
    os.makedirs(pi1)
    json.dump({"openai-codex": {"type": "oauth", "access": tok("pa"), "refresh": tok("pr"), "accountId": "acct-A", "expires": 1},
               "opencode": {"type": "api_key", "key": tok("ok")},
               "anthropic": {"type": "oauth", "access": tok("an"), "refresh": tok("anr")}},
              open(os.path.join(pi1, "auth.json"), "w"))

    A = accounts()
    check("accounts: codex:1, pi:openai-codex, pi:opencode", sorted(A) == ["codex:1", "pi:openai-codex", "pi:opencode"], sorted(A))
    check("pi's Anthropic login is never an account", not any("anthropic" in k for k in A))
    check("pi's openai-codex login and codex:1 are one pool (same ChatGPT account)",
          A["codex:1"]["pool"] == A["pi:openai-codex"]["pool"] and A["codex:1"]["pool"].startswith("chatgpt-"))
    check("the API key is a pool of its own", A["pi:opencode"]["pool"].startswith("opencode-") and A["pi:opencode"]["pool"] != A["codex:1"]["pool"])
    check("codex:1 says who it is (the id token's email)", A["codex:1"]["who"] == "a@example.com")
    out = agent("status").stdout + json.dumps(A)
    check("status never prints a token", not any(s in out for s in SECRETS) and "SECRET" not in out)
    check("status marks the shared pool", "shared with pi:openai-codex" in out, out)

    r = run(os.path.join(BIN, "tokenbaton"), "--pick", "--harness", "codex")
    check("tokenbaton --pick --harness codex: codex:1", r.stdout.strip() == "codex:1", r.stdout + r.stderr)

    # a second ChatGPT login, through `tokenbaton login codex` and a stand-in codex
    fake = os.path.join(T, "codex")
    open(fake, "w").write(f"""#!/usr/bin/env python3
import json, os, sys
assert sys.argv[1:] == ["login", "--device-auth"], sys.argv
h = os.environ["CODEX_HOME"]
json.dump({{"tokens": {{"id_token": {idtok('b@example.com')!r}, "access_token": "SECRET-x", "refresh_token": "SECRET-y",
           "account_id": os.environ["FAKE_ACCOUNT"]}}}}, open(os.path.join(h, "auth.json"), "w"))
""")
    os.chmod(fake, 0o755)
    SECRETS += ["SECRET-x", "SECRET-y"]
    r = run(os.path.join(BIN, "tokenbaton"), "login", "codex", env={"TOKENBATON_CODEX_BIN": fake, "FAKE_ACCOUNT": "acct-A"})
    codex2 = os.path.join(HOME, ".codex-2")
    check("login codex: the next free account is ~/.codex-2", os.path.isdir(codex2), r.stdout + r.stderr)
    check("the same ChatGPT account twice is refused", r.returncode == 1 and "rejected" in r.stderr and "codex:1" in r.stderr, r.stderr)
    check("…and the refused login is not kept", not os.path.exists(os.path.join(codex2, "auth.json")))
    r = run(os.path.join(BIN, "tokenbaton"), "login", "codex", env={"TOKENBATON_CODEX_BIN": fake, "FAKE_ACCOUNT": "acct-B"})
    check("a different ChatGPT account signs in as codex:2", r.returncode == 0 and "codex:2 logged in as b@example.com" in r.stdout,
          r.stdout + r.stderr)
    links = {e: os.readlink(os.path.join(codex2, e)) for e in os.listdir(codex2) if os.path.islink(os.path.join(codex2, e))}
    check("~/.codex-2 shares sessions, rules, config and databases with ~/.codex",
          all(links.get(e) == os.path.join(codex1, e) for e in ("sessions", "rules", "config.toml", "state_5.sqlite", "history.jsonl")), links)
    check("…but has its own login", not os.path.islink(os.path.join(codex2, "auth.json")))
    check("the login prints no token", not any(s in r.stdout + r.stderr for s in SECRETS))

    # ranking: weekly quota at risk first, a full pool is skipped, --not leaves out the whole pool
    A = accounts()
    pa, pb = A["codex:1"]["pool"], A["codex:2"]["pool"]
    meter(pa, 20, 40, 12 * 3600)          # 60% left over 12 h: most at risk
    meter(pb, 0, 10, 6 * 86400)
    pick = lambda *a: agent("pick", "--harness", *a).stdout.strip()
    check("pick: the account whose unused weekly quota resets soonest", pick("codex") == "codex:1")
    meter(pa, 99, 40, 12 * 3600)
    check("pick: an account at 99% is skipped", pick("codex") == "codex:2")
    meter(pa, 20, 40, 12 * 3600)
    check("pick --not codex:1: codex:2", pick("codex", "--not", "codex:1") == "codex:2")
    check("pick pi --not pi:openai-codex leaves out its whole ChatGPT pool", pick("pi", "--not", "pi:openai-codex") == "pi:opencode")
    meter(pa, 100, 40, 12 * 3600)
    check("pi skips the openai-codex login when codex:1 (same pool) is full", pick("pi") == "pi:opencode")
    meter(pb, 100, 100)
    r = agent("pick", "--harness", "codex")
    check("every codex account full: no pick, exit 1", r.returncode == 1 and not r.stdout.strip(), r.stdout)
    # an API-key pool that answered with a quota error is full until then
    import importlib.machinery, importlib.util
    os.environ.update(HOME=HOME, TOKENBATON_HOME=ACC)
    L = importlib.machinery.SourceFileLoader("h", os.path.join(BIN, "tokenbaton-harness"))
    H = importlib.util.module_from_spec(importlib.util.spec_from_loader("h", L)); L.exec_module(H)
    H.mark_limited(A["pi:opencode"]["pool"], time.time() + 600)
    r = agent("pick", "--harness", "pi")
    check("a key marked at its limit is not picked", r.returncode == 1, r.stdout)
    st = agent("status").stdout
    check("status says why each is unusable", "at its limit until" in st and st.count("no (at its limit)") >= 2, st)

    # the same account added twice by hand (copied auth.json): DUPLICATE, never picked
    os.makedirs(os.path.join(HOME, ".codex-3"))
    shutil.copy(os.path.join(codex2, "auth.json"), os.path.join(HOME, ".codex-3", "auth.json"))
    st = agent("status").stdout
    check("a copied login is marked DUPLICATE", "DUPLICATE of codex:2" in st, st)
    # tokenbaton status: Claude's table, then the other harnesses
    st = run(os.path.join(BIN, "tokenbaton"), "status").stdout
    check("tokenbaton status lists the other harnesses after Claude's table", "Other harnesses" in st and "codex:2" in st, st)
    check("…and no token", not any(s in st for s in SECRETS))
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
