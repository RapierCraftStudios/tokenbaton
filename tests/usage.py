#!/usr/bin/env python3
"""usage and spend scanner (bin/tokenbaton-usage): parsing, dedupe, pricing, account attribution, incremental scans,
   on the fixture transcripts in tests/fixtures/usage (no network, never the real transcripts).
   python3 tests/usage.py"""
import builtins, importlib.machinery, importlib.util, json, os, shutil, sys, tempfile, time

os.environ["TZ"] = "UTC"
time.tzset()
TMP = tempfile.mkdtemp(prefix="baton-usage-test-")
os.environ["TOKENBATON_HOME"] = TMP
HERE = os.path.dirname(os.path.realpath(__file__))
FIX = os.path.join(HERE, "fixtures", "usage")
os.environ["TOKENBATON_USAGE_ROOTS"] = f"{FIX}/a/projects:{FIX}/b/projects:{FIX}/a/projects"   # listed twice: one root
os.environ["TOKENBATON_USAGE_PROFILES"] = "uuid-one=1,uuid-two=2"
os.environ["TOKENBATON_USAGE_CODEX"] = ""                   # no Codex rollouts here (tests/usage-codex.py has them)
os.environ["TOKENBATON_USAGE_PI"] = ""                      # no pi sessions here (tests/usage-pi.py has them)
L = importlib.machinery.SourceFileLoader("usage", os.path.join(HERE, "..", "bin", "tokenbaton-usage"))
u = importlib.util.module_from_spec(importlib.util.spec_from_loader("usage", L))
L.exec_module(u)

NOW = 1796904000.0        # 2026-12-10T12:00:00Z
fails = 0


def check(name, got, want):
    global fails
    ok = abs(got - want) < 1e-9 if isinstance(want, float) and got is not None else got == want
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
    fails += not ok


# ── pricing ──
check("opus 5.5: 5m and 1h cache writes priced apart", u.price("claude-opus-5-5", 10, 100, 400, 600, 10000), 0.01084)
check("sonnet 5.5", u.price("claude-sonnet-5-5", 5, 60, 0, 0, 2000), 0.00081)
check("haiku 5.5 up to 100K prompt", u.price("claude-haiku-5-5", 1000, 10, 0, 0, 1000), (1000 * 0.10 + 10 * 0.50 + 1000 * 0.01) / 1e6)
check("haiku 5.5 over 100K prompt: the long rate card", u.price("claude-haiku-5-5", 50000, 10, 0, 0, 60000), 0.028025)
check("fable 5.2", u.price("claude-fable-5-2", 0, 1000, 0, 0, 0), 0.04)
check("unknown model: no price", u.price("claude-mystery-9", 1, 1, 0, 0, 0), None)
check("<synthetic>: free", u.price("<synthetic>", 0, 0, 0, 0, 0), 0.0)
check("model id: date suffix dropped", u.norm_model("claude-opus-5-5-20261101"), "claude-opus-5-5")
check("model id: context tag dropped", u.norm_model("claude-opus-5-5[1m]"), "claude-opus-5-5")
check("price table is dated", bool(u.PRICES_DATE) and len(u.PRICES_DATE) == 10, True)

# ── parsing ──
lines = open(f"{FIX}/a/projects/-home-u-proj1/s1.jsonl", "rb").read().splitlines(keepends=True)
check("owner record", u.parse_line(lines[0]), ("owner", "uuid-one"))
check("user line mentioning usage/assistant: ignored", u.parse_line(lines[1]), None)
r = u.parse_line(lines[2])
check("usage line", (r[0], r[1]["id"], r[1]["req"], r[1]["model"], r[1]["in"], r[1]["out"], r[1]["cw5"], r[1]["cw1"], r[1]["cr"], r[1]["session"]),
      ("use", "m1", "r1", "claude-opus-5-5", 10, 100, 400, 600, 10000, "s1"))
check("usage line: timestamp", r[1]["t"], 1796896800.0)
check("broken line: ignored", u.parse_line(lines[7]), None)
check("cache writes without a 5m/1h split count as 5m", u.parse_line(lines[4])[1]["cw5"], 0)

# ── roots and files ──
rs = u.roots()
check("roots: each projects/ folder once", rs, sorted({os.path.realpath(f"{FIX}/a/projects"), os.path.realpath(f"{FIX}/b/projects")}))
fs = u.transcripts(rs)
check("files: only .jsonl, subagents last", [os.path.relpath(p, FIX) for p in fs],
      ["a/projects/-home-u-proj1/s1.jsonl", "a/projects/-home-u-proj2/s2.jsonl", "b/projects/-home-u-proj1/s1.jsonl",
       "a/projects/-home-u-proj1/s1/subagents/agent-x.jsonl"])

# ── full scan: dedupe, attribution, totals; nothing but transcripts and the state dir is opened ──
state = os.path.join(TMP, "usage")
os.makedirs(state)
opened, real_open = [], builtins.open
builtins.open = lambda f, *a, **k: (opened.append(str(f)), real_open(f, *a, **k))[1]
try:
    s = u.scan(state, now=NOW)
finally:
    builtins.open = real_open
check("opens only transcripts and its own state", [f for f in opened if not (f.endswith(".jsonl") or f.startswith(state))], [])
run = s["scan"]["last"]
check("usage lines read", run["lines"], 16)
check("duplicate copies (same message id + request id)", run["dups"], 8)
check("distinct messages", s["messages"], 8)
H = s["headline"]
check("all time: spend", round(H["all"]["cost"], 9), 0.080623)
check("all time: output (larger copy of m2 kept)", H["all"]["out"], 100 + 60 + 10 + 1000 + 0 + 10 + 1000 + 3)
check("all time: cache read", H["all"]["cr"], 10000 + 2000 + 1000 + 60000)
check("all time: cache write", H["all"]["cw"], 1000 + 100)
check("all time: unpriced tokens", H["all"]["unpriced"], 2000)
check("today: spend", round(H["today"]["cost"], 9), 0.078865)
check("last 7 days: spend", round(H["d7"]["cost"], 9), 0.079719)
acc = {a["acct"]: round(a["cost"], 9) for a in s["accounts"]}
check("by account (owner switch mid-file; subagent takes its parent's account)", acc,
      {"account 1": 0.01165, "account 2": 0.028929, "unattributed": 0.040044})
check("account numbers", {a["acct"]: a["n"] for a in s["accounts"]}, {"account 1": [1], "account 2": [2], "unattributed": []})
check("by model: unknown flagged", s["unpriced"], ["claude-mystery-9"])
check("by project", {p["project"]: round(p["cost"], 9) for p in s["projects"]},
      {"/home/u/proj1": round(0.01084 + 0.00081 + 0.000904 + 0.028025, 9), "/home/u/proj2": 0.040044})
check("by session", sorted(x["session"] for x in s["sessions"]), ["s1", "s2"])
check("by day: 30 days, newest last", (len(s["days"]), s["days"][-1]["day"]), (30, "2026-12-10"))
check("by day: today", round(s["days"][-1]["cost"], 9), 0.078865)
check("quarter-hour buckets per account", sorted(s["hourly"]), ["account 1", "account 2", "unattributed"])
check("summary written", json.load(open(os.path.join(state, "summary.json")))["messages"], 8)

# ── incremental: only appended bytes; a partial line waits; a replaced file doesn't double count ──
work = os.path.join(TMP, "work")
shutil.copytree(f"{FIX}/a/projects", work)
os.environ["TOKENBATON_USAGE_ROOTS"] = work
st2 = os.path.join(TMP, "usage2")
os.makedirs(st2)
s = u.scan(st2, now=NOW)
base = s["headline"]["all"]["cost"]
check("work copy: same messages", s["messages"], 8)
p = os.path.join(work, "-home-u-proj2", "s2.jsonl")
new = json.dumps({"type": "assistant", "sessionId": "s2", "cwd": "/home/u/proj2", "timestamp": "2026-12-10T11:30:00Z", "requestId": "r8",
                  "message": {"id": "m8", "model": "claude-opus-5-5", "usage": {"input_tokens": 0, "output_tokens": 1000}}})
part = json.dumps({"type": "assistant", "sessionId": "s2", "cwd": "/home/u/proj2", "timestamp": "2026-12-10T11:31:00Z", "requestId": "r9",
                   "message": {"id": "m9", "model": "claude-opus-5-5", "usage": {"input_tokens": 0, "output_tokens": 2000}}})
with open(p, "a") as f:
    f.write(new + "\n" + part[:40])
s = u.scan(st2, now=NOW)
check("appended line counted, partial line not yet", (s["scan"]["last"]["new"], s["messages"]), (1, 9))
check("only the new bytes were read", s["scan"]["last"]["bytes"], len(new) + 1)
with open(p, "a") as f:
    f.write(part[40:] + "\n")
s = u.scan(st2, now=NOW)
check("completed line counted", (s["scan"]["last"]["new"], s["messages"]), (1, 10))
check("spend grows by m8 + m9", round(s["headline"]["all"]["cost"] - base, 9), 0.06)
data = open(p).read()
os.remove(p)
with open(p, "w") as f:
    f.write(data)
s = u.scan(st2, now=NOW)
check("replaced file re-read without double counting", (s["scan"]["last"]["new"], s["messages"]), (0, 10))
s = u.scan(st2, now=NOW)
check("nothing new: nothing read", s["scan"]["last"]["bytes"], 0)
check("first-scan stats kept", s["scan"]["first"]["new"], 8)

# ── the daily ledger: history kept after transcripts (and even the cache) are gone, never counted twice ──
def ledger(st):
    return [json.loads(l) for l in open(os.path.join(st, "ledger.jsonl"))]


def life(s):
    return round(s["headline"]["all"]["cost"], 9), s["headline"]["all"]["tok"], s["headline"]["all"]["msgs"]


os.environ["TOKENBATON_USAGE_ROOTS"] = f"{FIX}/a/projects:{FIX}/b/projects"
st3 = os.path.join(TMP, "usage3")
os.makedirs(st3)
s = u.scan(st3, now=NOW)
L3 = ledger(st3)
check("backfill: one line per finished day, today not yet", [(l["day"], l["kind"]) for l in L3],
      [("2026-11-01", "day"), ("2026-12-08", "day"), ("2026-12-09", "day")])
check("backfill: day totals", [(l["day"], round(l["cost"], 9), l["msgs"], l["tok"]) for l in L3],
      [("2026-11-01", 0.000904, 3, 1111 + 2000), ("2026-12-08", 0.000044, 1, 10), ("2026-12-09", 0.00081, 1, 2065)])
check("backfill: by model and by account kept per day", (sorted(L3[0]["models"]), sorted(L3[0]["accounts"])),
      (["<synthetic>", "claude-mystery-9", "claude-opus-5-5"], ["account 2"]))
check("backfill: dated prices and time zone recorded", (L3[0]["prices_date"], L3[0]["tz"]), (u.PRICES_DATE, "+0000"))
check("lifetime = ledger + today's scan (same as before the ledger)", life(s)[0], 0.080623)
check("summary names the ledger", s["ledger"], {"days": 3, "lines": 3, "first": "2026-11-01", "last": "2026-12-09"})
s = u.scan(st3, now=NOW)
check("rescan: nothing appended, nothing counted twice", (len(ledger(st3)), life(s)[0]), (3, 0.080623))

work3 = os.path.join(TMP, "work3")
shutil.copytree(f"{FIX}/a/projects", work3)
os.environ["TOKENBATON_USAGE_ROOTS"] = work3
st4 = os.path.join(TMP, "usage4")
os.makedirs(st4)
before = life(u.scan(st4, now=NOW))
raw = open(os.path.join(st4, "ledger.jsonl"), "rb").read()

# a late message for a day already recorded: its own line, counted once
late = json.dumps({"type": "assistant", "sessionId": "s2", "cwd": "/home/u/proj2", "timestamp": "2026-12-09T20:00:00Z", "requestId": "rL",
                   "message": {"id": "mL", "model": "claude-opus-5-5", "usage": {"input_tokens": 0, "output_tokens": 500}}})
with open(os.path.join(work3, "-home-u-proj2", "s2.jsonl"), "a") as f:
    f.write(late + "\n")
s = u.scan(st4, now=NOW)
L4 = ledger(st4)
check("late message for a recorded day: a 'late' line", (L4[-1]["day"], L4[-1]["kind"], L4[-1]["msgs"], round(L4[-1]["cost"], 9)),
      ("2026-12-09", "late", 1, 0.01))
check("…counted once", life(s)[0], round(before[0] + 0.01, 9))
u.scan(st4, now=NOW)
check("…and not again", len(ledger(st4)), len(L4))
check("append-only: earlier lines untouched", open(os.path.join(st4, "ledger.jsonl"), "rb").read().startswith(raw), True)

# day rollover: yesterday's (12-10) messages get recorded at the next scan
NEXT = NOW + 86400
s = u.scan(st4, now=NEXT)
check("the day that just ended is recorded", (ledger(st4)[-1]["day"], ledger(st4)[-1]["kind"]), ("2026-12-10", "day"))
lifetime = life(s)
check("rollover changes nothing in the lifetime", lifetime[0], round(before[0] + 0.01, 9))

# transcripts deleted (Claude Code's cleanup): every recorded day stays
shutil.rmtree(work3)
os.makedirs(work3)
s = u.scan(st4, now=NEXT)
check("transcripts deleted: lifetime unchanged", life(s), lifetime)
# and the cache too: the ledger alone still holds every recorded day
os.remove(os.path.join(st4, "cache.json"))
s = u.scan(st4, now=NEXT)
check("transcripts and cache deleted: lifetime from the ledger alone", life(s), lifetime)
check("…by model and by account too", round(sum(m["cost"] for m in s["models"]), 9), lifetime[0])
check("…and the per-day rows", round(sum(d["cost"] for d in s["days"]), 9), round(lifetime[0] - 0.000904, 9))   # 11-01 is past 30 days

# the cache lost while the transcripts are still there: rebuilt, nothing counted twice
os.environ["TOKENBATON_USAGE_ROOTS"] = f"{FIX}/a/projects:{FIX}/b/projects"
os.remove(os.path.join(st3, "cache.json"))
s = u.scan(st3, now=NOW)
check("cache rebuilt: no new ledger lines, same lifetime", (len(ledger(st3)), life(s)[0]), (3, 0.080623))

# a crash after the cache was saved but before the ledger append: the batch is redone, once
st5 = os.path.join(TMP, "usage5")
os.makedirs(st5)
u.scan(st5, now=NOW)
lf = os.path.join(st5, "ledger.jsonl")
lines5 = open(lf).read().splitlines(keepends=True)
with open(lf, "w") as f:
    f.writelines(lines5[:-1])                          # the last line never reached the disk
    f.write(lines5[-1][:25])                           # …or only half of it did
s = u.scan(st5, now=NOW)
good = u.ledger_read(st5)
check("lost line redone once", ([l["day"] for l in good], life(s)[0]), (["2026-11-01", "2026-12-08", "2026-12-09"], 0.080623))
check("a torn line is skipped and never swallows the next", (len(good), len(open(lf).read().splitlines())), (3, 4))

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
