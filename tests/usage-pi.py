#!/usr/bin/env python3
"""pi in the usage scanner (bin/tokenbaton-usage), on synthetic pi sessions written here (never the real ones): each
assistant message with a usage block is one record, with pi's own recorded cost (the "pi estimate"); the model is named
provider/model; a message copied into a fork counts once (its response id; one without an id by time, tokens and
model); subagent runs in subfolders count; a sessions folder shared by symlink (~/.pi-2/sessions) is read once; errors
with no usage add nothing; pi is the account "pi", kept out of Claude's spend headline and days, with its own today /
7 days / all time in tokens and $, split by provider; its models are 'pi estimate', not 'no known price'; finished
days go to the ledger with pi's cost; a rescan reads nothing; appended messages are read alone.
   python3 tests/usage-pi.py [--summary FILE]   (--summary: also write the summary there, for tests/usage-codex/page.sh)"""
import importlib.machinery, importlib.util, json, os, shutil, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]   # tests/typing.py must not stand in for typing
os.environ["TZ"] = "UTC"
time.tzset()
T = tempfile.mkdtemp(prefix="baton-usage-pi-")
STATE, PI1, PI2 = os.path.join(T, "state"), os.path.join(T, "home", ".pi", "agent"), os.path.join(T, "home", ".pi-2")
DIR = os.path.join(PI1, "sessions", "--home-u-proj--")
os.makedirs(STATE); os.makedirs(os.path.join(DIR, "subagent-artifacts", "run-0")); os.makedirs(PI2)
os.symlink(os.path.join(PI1, "sessions"), os.path.join(PI2, "sessions"))
FIXC = os.path.join(HERE, "fixtures", "usage")
os.environ.update(TOKENBATON_HOME=T, TOKENBATON_USAGE_ROOTS=f"{FIXC}/a/projects", TOKENBATON_USAGE_PROFILES="uuid-one=1,uuid-two=2",
                  TOKENBATON_USAGE_CODEX="", TOKENBATON_USAGE_PI=f"{PI1}:{PI2}")
L = importlib.machinery.SourceFileLoader("usage", os.path.join(HERE, "..", "bin", "tokenbaton-usage"))
u = importlib.util.module_from_spec(importlib.util.spec_from_loader("usage", L)); L.exec_module(u)
NOW = 1796904000.0        # 2026-12-10T12:00:00Z
fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}")); fails += not ok


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + ".000Z"


def session(path, sid, msgs, header=True, cwd="/home/u/proj"):
    """msgs: [(t, provider, model, input, output, cacheRead, cacheWrite, cost, responseId or None, stopReason)]"""
    with open(path, "a") as f:
        if header:
            f.write(json.dumps({"type": "session", "version": 3, "id": sid, "timestamp": iso(msgs[0][0] - 5), "cwd": cwd}) + "\n")
        for t, prov, model, i, o, cr, cw, cost, rid, stop in msgs:
            f.write(json.dumps({"type": "message", "id": "u" + str(int(t)), "timestamp": iso(t - 1), "message": {
                "role": "user", "content": [{"type": "text", "text": "usage is not in here"}], "timestamp": int((t - 1) * 1000)}}) + "\n")
            m = {"role": "assistant", "content": [{"type": "text", "text": "ok"}], "api": "x", "provider": prov, "model": model,
                 "usage": {"input": i, "output": o, "cacheRead": cr, "cacheWrite": cw, "totalTokens": i + o + cr + cw,
                           "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "total": cost}},
                 "stopReason": stop, "timestamp": int(t * 1000)}
            if rid:
                m["responseId"] = rid
            f.write(json.dumps({"type": "message", "id": "a" + str(int(t)), "timestamp": iso(t), "message": m}) + "\n")


S1, S2 = "01a00000-0000-7000-8000-000000000001", "01a00000-0000-7000-8000-000000000002"
F1 = os.path.join(DIR, f"2026-12-10T10-00-00-000Z_{S1}.jsonl")
F2 = os.path.join(DIR, f"2026-12-09T10-00-00-000Z_{S2}.jsonl")
FORK = os.path.join(DIR, "2026-12-10T11-00-00-000Z_01a00000-0000-7000-8000-000000000003.jsonl")
SUB = os.path.join(DIR, "subagent-artifacts", "run-0", "2026-12-10T10-30-00-000Z_01a00000-0000-7000-8000-000000000004.jsonl")
d10, d09 = NOW - 7200, NOW - 86400 - 3600
session(F1, S1, [(d10, "openai-codex", "gpt-6-luna", 100, 50, 1000, 0, 0.25, "resp_1", "stop"),
                 (d10 + 60, "openai-codex", "gpt-6-luna", 10, 20, 2000, 0, 0.5, "resp_2", "stop"),
                 (d10 + 90, "openai-codex", "gpt-6-luna", 0, 0, 0, 0, 0, None, "error"),          # a limit error: no usage
                 (d10 + 120, "opencode", "big-pickle", 300, 40, 0, 200, 0.01, None, "stop")])     # no response id
session(F2, S2, [(d09, "opencode-go", "go-model", 1000, 100, 0, 0, 0.125, "resp_9", "stop")])     # yesterday
shutil.copy(F1, FORK)                                                     # a fork: copies of today's messages
session(SUB, "01a00000-0000-7000-8000-000000000004", [(d10 + 30, "openai-codex", "gpt-6-luna", 5, 5, 90, 0, 0.0625, "resp_s", "stop")])

try:
    s = u.scan(STATE, now=NOW)
    check("four session files, the symlinked ~/.pi-2/sessions once, a subagent run included", len(u.pi_files()), 4)
    pi = s["harnesses"].get("pi", {})
    check("today: three messages and a subagent's, the fork's copies once, the error not at all", pi.get("today", {}).get("msgs"), 4)
    check("today's tokens: input, output, cache read and write", (pi["today"]["in"], pi["today"]["out"], pi["today"]["cr"], pi["today"]["cw"]),
          (415, 115, 3090, 200))
    check("today's $: pi's own recorded cost", round(pi["today"]["cost"], 6), 0.8225)
    check("all time adds yesterday's", (pi["all"]["msgs"], round(pi["all"]["cost"], 6)), (5, 0.9475))
    check("marked as pi's estimate, split by provider", (pi.get("estimate"), {k: round(v["cost"], 6) for k, v in pi.get("providers", {}).items()}),
          (True, {"openai-codex": 0.8125, "opencode-go": 0.125, "opencode": 0.01}))
    check("models named provider/model, 'pi estimate', not 'no known price'",
          sorted((m["model"], m.get("estimate")) for m in s["models"] if "/" in m["model"]),
          [("openai-codex/gpt-6-luna", "pi"), ("opencode-go/go-model", "pi"), ("opencode/big-pickle", "pi")])
    check("…none unpriced", [m for m in s["unpriced"] if "/" in m], [])
    check("its account row: pi, with its $", [(a["acct"], round(a["cost"], 4)) for a in s["accounts"] if a["acct"] == "pi"], [("pi", 0.9475)])
    claude = [m for m in s["models"] if "/" not in m["model"]]
    check("Claude's spend headline holds no pi tokens or $", (s["headline"]["all"]["tok"], round(s["headline"]["all"]["cost"], 6)),
          (sum(m["tok"] for m in claude), round(sum(m["cost"] for m in claude), 6)))
    check("Claude's days hold no pi tokens (today)", next(d for d in s["days"] if d["day"] == "2026-12-10")["tok"], s["headline"]["today"]["tok"])
    led = [json.loads(l) for l in open(os.path.join(STATE, "ledger.jsonl"))]
    y = next((l for l in led if l["day"] == "2026-12-09"), {}).get("accounts", {}).get("pi", {})
    check("yesterday is in the ledger under pi, with its cost", (y.get("tok"), y.get("cost")), (1100, 0.125))
    s2 = u.scan(STATE, now=NOW)
    check("a rescan with nothing new: the same figures", (s2["harnesses"]["pi"]["all"]["msgs"], round(s2["harnesses"]["pi"]["all"]["cost"], 6)), (5, 0.9475))
    check("…nothing read again", s2["scan"]["last"]["bytes"], 0)
    check("…and the ledger's pi day stays out of Claude's headline", s2["headline"]["all"]["tok"], s["headline"]["all"]["tok"])
    session(F1, S1, [(NOW - 60, "openai-codex", "gpt-6-luna", 1, 1, 8, 0, 0.125, "resp_3", "stop")], header=False)
    s3 = u.scan(STATE, now=NOW)
    check("an appended message is added", round(s3["harnesses"]["pi"]["today"]["cost"], 6), 0.9475)
    check("…reading only the new bytes", 0 < s3["scan"]["last"]["bytes"] < 2000, True)
    if "--summary" in sys.argv:
        json.dump(s3, open(sys.argv[sys.argv.index("--summary") + 1], "w"))
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
