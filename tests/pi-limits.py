#!/usr/bin/env python3
"""pi limit moves (owner 2026-12-14: account switching for every harness): when a pi account is full, baton quits pi
and reopens the same session file in the same pane on the pi account with the most room in another usage pool, within
pi only. Stand-in pi (tests/pi/fake-pi.mjs, loading the real extension) through the real `tokenbaton pi`, with fake
logins (fake keys) in a temp HOME:
  codex:1             ChatGPT account A
  pi:openai-codex     ChatGPT account A  (~/.pi/agent: the same pool as codex:1)
  pi:opencode         API key 1          (~/.pi/agent)
  pi:2:openai-codex   ChatGPT account A  (~/.pi-2: the same pool again: never a target)
  pi:3:openai-codex   ChatGPT account B  (~/.pi-3: another pool)
Checks: the limit seen from the extension, nothing within the grace or while pi retries; moved to pi:3:openai-codex
(the same provider in another agent dir, so the model stays), never pi:2 (same pool), with the same session file and
'continue'; account A's pool full, so codex:1 counts as full too; a second limit goes to another provider (pi:opencode,
its first model); a third: no account has room, one notice, pi left running; a transient error and a limit that a retry
got past don't move; a Codex limit on account A keeps pi:openai-codex out of the targets.   python3 tests/pi-limits.py"""
import base64, importlib.machinery, importlib.util, json, os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]   # tests/typing.py must not stand in for typing
BIN = os.path.join(HERE, "..", "bin")
T = tempfile.mkdtemp(prefix="baton-pilim-test-")
HOME, ACC, FB = os.path.join(T, "home"), os.path.join(T, "acc"), os.path.join(T, "bin")
APP = os.path.join(HOME, "Projects", "app")
SOCK = "baton-pilim-%d" % os.getpid()
for d in (os.path.join(ACC, "panes"), APP, os.path.join(HOME, ".claude", "sessions"), os.path.join(HOME, ".codex"), FB):
    os.makedirs(d, exist_ok=True)
b64 = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
json.dump({"auth_mode": "chatgpt", "tokens": {"id_token": "x." + b64({"email": "a@example.com"}) + ".y", "access_token": "TEST",
           "refresh_token": "TEST", "account_id": "acct-A"}}, open(os.path.join(HOME, ".codex", "auth.json"), "w"))


def pi_home(rel, auth):
    d = os.path.join(HOME, rel)
    os.makedirs(d, exist_ok=True)
    json.dump(auth, open(os.path.join(d, "auth.json"), "w"))
    json.dump({"defaultProvider": "openai-codex", "defaultModel": "gpt-6-luna"}, open(os.path.join(d, "settings.json"), "w"))


oauth = lambda acct: {"type": "oauth", "access": "TEST", "refresh": "TEST", "accountId": acct}
pi_home(".pi/agent", {"openai-codex": oauth("acct-A"), "opencode": {"type": "api_key", "key": "TEST-KEY-1"}})
pi_home(".pi-2", {"openai-codex": oauth("acct-A")})
pi_home(".pi-3", {"openai-codex": oauth("acct-B")})
OUT, LIMITED = os.path.join(T, "pi-out.jsonl"), os.path.join(T, "limited")
open(os.path.join(FB, "pi"), "w").write(f"#!/bin/sh\nexec node {HERE}/pi/fake-pi.mjs \"$@\"\n")
os.chmod(os.path.join(FB, "pi"), 0o755)
os.environ.update(TOKENBATON_HOME=ACC, HOME=HOME, TOKENBATON_TMUX_SOCKET=SOCK, TOKENBATON_BOARD_AUTOLABEL="0",
                  PATH=FB + ":" + os.environ["PATH"], FAKE_OUT=OUT, FAKE_LIMITED_FILE=LIMITED, TOKENBATON_CX_LIMIT_GRACE_S="5", TOKENBATON_LIMIT_RETRY_S="2")
for k in ("TOKENBATON_BOARD_TEST", "TMUX", "PI_CODING_AGENT_DIR", "TOKENBATON_PI_HOME1", "TOKENBATON_PI_STATE", "TOKENBATON_PI_BIN",
          "TOKENBATON_CODEX_HOME1", "FAKE_LIMITED"):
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


def limited(*accts):
    open(LIMITED, "w").write(",".join(accts))


def start(acct):
    p = tmux("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "t:", "-c", APP, "bash --norc --noprofile").strip()
    bw.codex_type_cmd(p, f"TOKENBATON_HOME={ACC} {BIN}/tokenbaton {acct}")
    wait(lambda: (s := sess(p)) is not None and s.harness == "pi" and s.state == "idle", 15)
    return p


def turn(p, text):
    bw.type_text(sess(p), text, enter=True)


try:
    tmux("-f", "/dev/null", "new-session", "-d", "-s", "t", "-x", "180", "-y", "50", "sleep 3600")
    ids = {a.id: a.pool for a in H.accounts()}
    check("accounts: pi:openai-codex, pi:2:openai-codex and codex:1 share one pool; pi:3 is another",
          ids["pi:openai-codex"] == ids["pi:2:openai-codex"] == ids["codex:1"] != ids["pi:3:openai-codex"], ids)

    # ── 1. a limit on pi:openai-codex: moved to pi:3:openai-codex, the same session ──
    limited("pi:openai-codex")
    p = start("pi:openai-codex")
    s0 = sess(p)
    check("pi starts on pi:openai-codex", s0 and s0.acct == "pi:openai-codex", s0 and s0.acct)
    turn(p, "fix the parser")
    check("the extension records the limit; pi waits at your move", wait(lambda: "usage limit" in sess(p).limit_hit and sess(p).state == "idle"),
          sess(p).limit_hit)
    sf, model = sess(p).rollout, sess(p).model
    t0 = time.time()
    check("within the grace period nothing moves", [r for r in bw.limit_tick(board.scan(), now=t0) if r.get("harness") == "pi"] == [])
    limited()
    r = [x for x in bw.limit_tick(board.scan(), now=t0 + 6) if x.get("harness") == "pi"]
    check("after it: moved to pi:3:openai-codex (the same provider, another agent dir and pool)", r and r[0].get("ok") and r[0].get("to") == "pi:3:openai-codex", r)
    check("…never pi:2:openai-codex (the same ChatGPT account: the same pool)", r and r[0].get("to") != "pi:2:openai-codex")
    check("pi:openai-codex's pool is full now…", H.meter(ids["pi:openai-codex"])["limited_until"] > time.time())
    check("…and codex:1 shares that meter: Codex has no account with room", [a.id for a in H.ranked("codex")] == [], [a.id for a in H.ranked("codex")])
    check("the session reopens in the same pane on pi:3:openai-codex", wait(lambda: (x := sess(p)) is not None and x.acct == "pi:3:openai-codex", 20),
          sess(p) and sess(p).acct)
    last = runs()[-1]
    check("…the same session file, the same model, and 'continue'", last["argv"][last["argv"].index("--session") + 1] == sf
          and last["model"] == model and last["argv"][-1] == "continue" and last["agentDir"].endswith("/.pi-3"), last)
    check("…and the turn runs there", wait(lambda: sess(p).state == "idle" and "Reply" in tmux("capture-pane", "-p", "-t", p) and not sess(p).limit_hit, 15))
    check("one session file: the move appended to it", sess(p).rollout == sf and sum(1 for l in open(sf) if '"continue"' in l) == 1)
    check("logged, and in the snapshot's limit section", "pi:openai-codex → pi:3:openai-codex" in str(bw.limit_section(now=time.time())),
          bw.limit_section(now=time.time()))

    # ── 2. pi:3 full too: another provider (pi:opencode, its first model) ──
    limited("pi:3:openai-codex")
    turn(p, "and the tests")
    wait(lambda: "usage limit" in sess(p).limit_hit and sess(p).state == "idle")
    t1 = time.time()
    bw.limit_tick(board.scan(), now=t1)
    limited()
    r = [x for x in bw.limit_tick(board.scan(), now=t1 + 6) if x.get("harness") == "pi"]
    check("pi:3 full: moved to pi:opencode (pi:2 shares account A's full pool)", r and r[0].get("to") == "pi:opencode", r)
    check("…on opencode's first model, the same session file", wait(lambda: (x := sess(p)) is not None and x.acct == "pi:opencode", 20)
          and runs()[-1]["model"] == "big-pickle" and runs()[-1]["argv"][runs()[-1]["argv"].index("--session") + 1] == sf, runs()[-1])

    # ── 3. nothing left: said once, pi left as it is ──
    limited("pi:opencode")
    wait(lambda: sess(p).state == "idle")
    turn(p, "once more")
    wait(lambda: "usage limit" in sess(p).limit_hit and sess(p).state == "idle")
    cpid = sess(p).cpid
    t2 = time.time()
    feed = []
    bw.auto_feed = lambda mut: (lambda f: (mut(f), feed.append(f["wakes"][-1])))({"seq": 0, "wakes": []})
    bw._limit_notice.clear()
    bw.limit_tick(board.scan(), now=t2)
    r = [x for x in bw.limit_tick(board.scan(), now=t2 + 6) if x.get("harness") == "pi"]
    check("every pool full: 'no account has room'", r and r[0].get("why") == "no account has room", r)
    bw.limit_tick(board.scan(), now=t2 + 20)
    bw.limit_tick(board.scan(), now=t2 + 40)
    check("…one notice naming it as a pi limit", len(feed) == 1 and p in feed[0]["text"] and "pi usage" in feed[0]["text"], [f.get("text", "")[:200] for f in feed])
    check("…and pi left running on pi:opencode", os.path.exists(f"/proc/{cpid}") and sess(p).acct == "pi:opencode")
    tmux("kill-pane", "-t", p)

    # ── 4. not a limit, or a limit a retry got past: no move ──
    for f in os.listdir(H.METERS):
        os.remove(os.path.join(H.METERS, f))
    limited()
    q = start("pi:openai-codex")
    turn(q, "OVERLOAD please")
    wait(lambda: "overloaded" in tmux("capture-pane", "-p", "-t", q) and sess(q).state == "idle")
    check("a transient error (overloaded) is not a limit", sess(q).limit_hit == "")
    turn(q, "FLAKY please")
    wait(lambda: "after a retry" in tmux("capture-pane", "-p", "-t", q) and sess(q).state == "idle")
    check("a limit that pi's retry got past is cleared", sess(q).limit_hit == "")
    t3 = time.time()
    bw.limit_tick(board.scan(), now=t3)
    check("…nothing moves", [x for x in bw.limit_tick(board.scan(), now=t3 + 6) if x.get("harness") == "pi"] == [] and sess(q).acct == "pi:openai-codex")

    # ── 5. a Codex limit on account A keeps pi off that pool ──
    H.mark_limited(ids["codex:1"], time.time() + 3600)
    tg = [a.id for a in bw.pi_limit_targets("pi:opencode", time.time())]
    check("codex:1 limited: pi:openai-codex and pi:2:openai-codex are no targets", tg == ["pi:3:openai-codex"], tg)
    for bad in ("claude-x", "pi:anthropic"):
        try:
            bw.pi_cmd(bad, "0123abcd-0000-0000-0000-000000000000"); check(f"pi_cmd refuses {bad}", False)
        except ValueError:
            check(f"pi_cmd refuses {bad}", True)
    check("pi declares limit moves", H.PI.can("limit_move"))
    # the extension's limit test, on the error texts pi records for each provider (as seen in pi sessions)
    js = f"""import {{ LIMIT_RE, resetsIn }} from "{BIN}/tokenbaton-pi.mjs";
const t = [
  '429: {{"type":"GoUsageLimitError","message":"5-hour usage limit reached. Resets in 1hr 5min. To continue using this model, wait."}}',
  "You have hit your ChatGPT usage limit (pro plan). Try again in ~12 min.",
  'OpenAI API error (402): {{"type":"CreditsError","message":"Insufficient balance. Manage your billing here: https://example.com"}}',
  "Codex error: Our servers are currently overloaded. Please try again later.", "fetch failed", "WebSocket error",
  "Codex error: Your input exceeds the context window of this model. Please adjust your input and try again."];
console.log(JSON.stringify(t.map(x => [LIMIT_RE.test(x), resetsIn(x)])));"""
    out = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    R = json.loads(out.stdout or "[]")
    check("limit texts: opencode-go's, ChatGPT's and a key's empty balance are limits, with their resets",
          R[:3] == [[True, 3900], [True, 720], [True, 0]], (R, out.stderr[-300:]))
    check("…overloaded, network errors and a full context are not", [x[0] for x in R[3:]] == [False] * 4, R)
finally:
    tmux("kill-server")
    shutil.rmtree(T, ignore_errors=True)

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
