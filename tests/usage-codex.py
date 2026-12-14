#!/usr/bin/env python3
"""Codex in the usage scanner (bin/tokenbaton-usage, harness step 6), on synthetic rollouts written here (never the
real ones): each growth of a thread's cumulative token count is one record; cached input counts as cache read; a total
that restarts (a resumed process) counts from zero again; a forked thread's copied lines count once; a sessions folder
shared by symlink (~/.codex-2/sessions -> ~/.codex/sessions) is read once; incremental scans read only what's new;
Codex is the account "Codex (ChatGPT)", tokens only (no $, not 'no known price'), kept out of Claude's spend headline
and days, with its own today / 7 days / all time, the plan, credits and meters; finished days go to the ledger.
   python3 tests/usage-codex.py [--summary FILE]   (--summary: also write the summary there, for tests/usage-codex/page.sh)"""
import importlib.machinery, importlib.util, json, os, shutil, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]   # tests/typing.py must not stand in for typing
os.environ["TZ"] = "UTC"
time.tzset()
T = tempfile.mkdtemp(prefix="baton-usage-codex-")
STATE, CX1, CX2 = os.path.join(T, "state"), os.path.join(T, "home", ".codex"), os.path.join(T, "home", ".codex-2")
os.makedirs(STATE); os.makedirs(os.path.join(CX1, "sessions", "2026", "12", "09")); os.makedirs(os.path.join(CX1, "sessions", "2026", "12", "10"))
os.makedirs(CX2)
os.symlink(os.path.join(CX1, "sessions"), os.path.join(CX2, "sessions"))
FIXC = os.path.join(HERE, "fixtures", "usage")
os.environ.update(TOKENBATON_HOME=T, TOKENBATON_USAGE_ROOTS=f"{FIXC}/a/projects", TOKENBATON_USAGE_PROFILES="uuid-one=1,uuid-two=2",
                  TOKENBATON_USAGE_CODEX=f"{CX1}:{CX2}", TOKENBATON_USAGE_PI="")
L = importlib.machinery.SourceFileLoader("usage", os.path.join(HERE, "..", "bin", "tokenbaton-usage"))
u = importlib.util.module_from_spec(importlib.util.spec_from_loader("usage", L)); L.exec_module(u)
NOW = 1796904000.0        # 2026-12-10T12:00:00Z
fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}")); fails += not ok


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + ".%03dZ" % int((t % 1) * 1000)


def rollout(path, sid, model, counts, cwd="/home/u/proj", rl=None, meta=True):
    """counts: [(t, input, cached, output)] cumulative"""
    with open(path, "a") as f:
        if meta:
            f.write(json.dumps({"timestamp": iso(counts[0][0] - 5), "type": "session_meta", "payload": {"id": sid, "cwd": cwd}}) + "\n")
            f.write(json.dumps({"timestamp": iso(counts[0][0] - 4), "type": "turn_context", "payload": {"model": model, "cwd": cwd}}) + "\n")
        for t, i, c, o in counts:
            f.write(json.dumps({"timestamp": iso(t), "type": "event_msg", "payload": {"type": "token_count", "info": {
                "total_token_usage": {"input_tokens": i, "cached_input_tokens": c, "output_tokens": o, "total_tokens": i + o},
                "last_token_usage": {}}, "rate_limits": rl}}) + "\n")
            f.write(json.dumps({"timestamp": iso(t), "type": "response_item", "payload": {"type": "message", "role": "assistant",
                                "content": [{"type": "output_text", "text": "usage is not in here"}]}}) + "\n")


SID1, SID2, SID3 = "aaaaaaaa-0000-4000-8000-000000000001", "aaaaaaaa-0000-4000-8000-000000000002", "aaaaaaaa-0000-4000-8000-000000000003"
P1 = os.path.join(CX1, "sessions", "2026", "12", "10", f"rollout-2026-12-10T10-00-00-{SID1}.jsonl")
P2 = os.path.join(CX1, "sessions", "2026", "12", "09", f"rollout-2026-12-09T10-00-00-{SID2}.jsonl")
P3 = os.path.join(CX1, "sessions", "2026", "12", "10", f"rollout-2026-12-10T10-30-00-{SID3}.jsonl")
RL = {"limit_id": "codex", "primary": {"used_percent": 37.0, "window_minutes": 300, "resets_at": NOW + 3600},
      "secondary": {"used_percent": 12.0, "window_minutes": 10080, "resets_at": NOW + 86400 * 3},
      "credits": {"has_credits": True, "unlimited": False, "balance": "1234.5"}, "plan_type": "plus"}
d10, d09 = NOW - 7200, NOW - 86400 - 3600
# today: 3 counts; then a duplicate count (same total: nothing new) and a restart (a resumed process counting from zero)
rollout(P1, SID1, "gpt-6.1-sol", [(d10, 1000, 800, 50), (d10 + 60, 2500, 2000, 120), (d10 + 61, 2500, 2000, 120), (d10 + 120, 400, 300, 10)], rl=RL)
rollout(P2, SID2, "gpt-5.6-luna", [(d09, 10000, 9000, 500)])              # yesterday: goes to the ledger
shutil.copy(P2, P3)                                                       # a fork: its copy of yesterday's lines

try:
    s = u.scan(STATE, now=NOW)
    check("three rollouts found once each (the symlinked ~/.codex-2/sessions is the same folder)", len(u.codex_files()), 3)
    cx = s["harnesses"].get("Codex (ChatGPT)", {})
    # today: 1000/800/50, then +1500/+1200/+70, then a restart counting 400/300/10: 2900 in (2300 cached), 130 out
    check("today: the growth of each total, the restart from zero (tokens)", cx.get("today", {}).get("tok"), 2900 + 130)
    check("today: cached input as cache read, the rest as input", (cx["today"]["in"], cx["today"]["cr"], cx["today"]["out"]), (600, 2300, 130))
    check("today: counts (a repeated total is not a record)", cx["today"]["msgs"], 3)
    check("all time: yesterday's thread once, though a fork copied it", cx["all"]["tok"], 2900 + 130 + 10500)
    check("no $ for Codex", cx["all"]["cost"], 0)
    check("its models, marked as on the plan, not 'no known price'",
          sorted((m["model"], m.get("plan")) for m in s["models"] if m["model"].startswith("gpt")), [("gpt-5.6-luna", "Codex (ChatGPT)"), ("gpt-6.1-sol", "Codex (ChatGPT)")])
    check("…and absent from the unpriced list", [m for m in s["unpriced"] if m.startswith("gpt")], [])
    check("its account row: Codex (ChatGPT)", [a["acct"] for a in s["accounts"] if a["acct"].startswith("Codex")], ["Codex (ChatGPT)"])
    check("Claude's spend headline holds no Codex tokens", s["headline"]["all"]["tok"] == sum(m["tok"] for m in s["models"] if not m["model"].startswith("gpt")), True)
    check("Claude's days hold no Codex tokens (today)", next(d for d in s["days"] if d["day"] == "2026-12-10")["tok"], s["headline"]["today"]["tok"])
    check("plan and credits from its last rate limits", (cx.get("plan"), cx.get("credits", {}).get("balance")), ("plus", "1234.5"))
    check("its meters: 5 h 37%, weekly 12%", (cx["limits"]["primary"]["used"], cx["limits"]["secondary"]["used"], cx["limits"]["primary"]["minutes"]), (37.0, 12.0, 300))
    led = [json.loads(l) for l in open(os.path.join(STATE, "ledger.jsonl"))]
    y = next((l for l in led if l["day"] == "2026-12-09"), {})
    check("yesterday is in the ledger, under Codex (ChatGPT), $0", (y.get("accounts", {}).get("Codex (ChatGPT)", {}).get("tok"), y.get("accounts", {}).get("Codex (ChatGPT)", {}).get("cost")), (10500, 0))
    s2 = u.scan(STATE, now=NOW)
    check("a rescan with nothing new: the same figures", s2["harnesses"]["Codex (ChatGPT)"]["all"]["tok"], cx["all"]["tok"])
    check("…and nothing read again", s2["scan"]["last"]["bytes"], 0)
    check("the ledger's Codex day stays out of Claude's headline (all time)", s2["headline"]["all"]["tok"], s["headline"]["all"]["tok"])
    check("…and its model is still on the plan from the ledger", next(m.get("plan") for m in s2["models"] if m["model"] == "gpt-5.6-luna"), "Codex (ChatGPT)")
    rollout(P1, SID1, "gpt-6.1-sol", [(NOW - 60, 1400, 1000, 60)], meta=False)
    s3 = u.scan(STATE, now=NOW)
    check("appended counts: only the growth is added", s3["harnesses"]["Codex (ChatGPT)"]["today"]["tok"], 2900 + 130 + 1000 + 50)
    check("…reading only the new bytes", 0 < s3["scan"]["last"]["bytes"] < 2000, True)
    if "--summary" in sys.argv:
        json.dump(s3, open(sys.argv[sys.argv.index("--summary") + 1], "w"))
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
