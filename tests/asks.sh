#!/usr/bin/env bash
# the owner-asks ledger (bin/tokenbaton-asks + baton's hooks): capture, claims, done-needs-proof, wake conditions, stale
# lines, trackers as a view over lines, the snapshot section and the CLI. Replays the 18-19 Dec failures. No server,
# no network (GitHub, HTTP and hosts are faked).
set -euo pipefail
cd "$(dirname "$0")/.."
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
TOKENBATON_HOME="$T/home" TOKENBATON_COPILOT_HOME="$T/copilot" TOKENBATON_BOARD_TEST=1 TOKENBATON_TMUX_SOCKET=asks-unit-none python3 - <<'PY'
import importlib.machinery, importlib.util, json, os, subprocess, time
L_ = importlib.machinery.SourceFileLoader("bw", "bin/tokenbaton-board-web")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L_)); L_.exec_module(m)
A, L = m.askstore, m.ASKS
fails = []
ok = lambda c, msg: (print(("PASS " if c else "FAIL ") + msg), c or fails.append(msg))
blk = lambda *a: "\n".join("```baton-action\n" + json.dumps(x) + "\n```" for x in a)
X = lambda i: L.get(i)
facts = {}
look = lambda k, key: facts.get((k, key))
real_look = m.asks_look
m.asks_look = lambda k, key: real_look(k, key) if k in ("line", "idle") else look(k, key)   # GitHub, HTTP, hosts faked
m.asks_alive = lambda pid: pid in ALIVE
ALIVE = {"%9", "%10", "%38"}
sent = []
m.sendq_add = lambda pid, text, why, s=None: sent.append((pid, text)) or {"q": "x"}
m.meta_load = lambda: {"panes": {"%9": {"label": "ci-fix"}, "%10": {"label": "ci-fix-2"}}}
m.pcop_for_pid = lambda pid, info=None: None

# ── rule 1: capture ──
ok(m.asks_owner_words("BATON WAKE w12 ...") == [], "a wake turn is not the owner speaking")
ok(m.asks_owner_words("check #44771 after the release") == ["check #44771 after the release"], "a plain message is one ask")
w = m.asks_owner_words('ANSWER [q3] Merge it?: yes (I approved the card for it)')
ok(w == [], "an option picked for a question is a decision, not an ask")
w = m.asks_owner_words('ANSWER [q4] Which run?: use the newest one and rerun the flaky job (my own words, not one of the options: none of the option cards ran, nothing was sent to the session)')
ok(w == ["use the newest one and rerun the flaky job"], f"an answer in the owner's own words is an ask ({w})")
w = m.asks_owner_words("fix the census\n\nCORRECTION (I stopped your previous answer to add this; it wins where it conflicts):\nalso the Linux identity count")
ok(w == ["fix the census", "also the Linux identity count"], f"a steer: the original and the correction ({w})")
w = m.asks_owner_words("CORRECTIONS (sent while you were answering; where they conflict with what you just said, they win):\n- a\n- b two")
ok(w == ["a", "b two"], "queued corrections: one line each")

m.asks_capture_copilot("after the release: fast checks, census corrections, #44771 check, Linux identity count", {})
a1 = X("a1")
ok(a1 and a1["state"] == "doing" and a1["holder"] == "copilot" and a1["where"]["kind"] == "copilot" and a1["by"] == "owner",
   "copilot panel message → a line held by the main copilot, in the owner's words")
m.asks_capture_copilot("after the release: fast checks, census corrections, #44771 check, Linux identity count", {})
ok(len(L.load()["lines"]) == 1, "the same words resent from the same place are one line")
m.asks_capture_copilot("look at the deploy", {"key": "p1a2b", "name": "AlterLab", "rule": "~/x"})
a2 = X("a2")
ok(a2["holder"] == "copilot:p1a2b" and a2["cop"] == "p1a2b", "a project copilot's panel → held by that copilot")
x = m.asks_capture_session("%9", "fix the failing CI on #44815")
ok(x["id"] == "a3" and x["holder"] == "%9" and x["where"] == {"kind": "session", "pid": "%9", "name": "ci-fix"}, "a reply box send → held by that session")
ok(m.asks_capture_session("%9", "ok")["state"] == "noask", "a bare go-ahead is kept, as 'not an ask'")
m.touch_note("%10", [{"text": "rerun the e2e jo"}, {"key": "BSpace"}, {"text": "ob"}])
ok(len(L.load()["lines"]) == 4, "unsent terminal typing is not captured (speech-to-text drafts stay out)")
m.touch_note("%10", [{"key": "Enter"}])
ok(L.load()["lines"][-1]["words"] == "rerun the e2e job" and L.load()["lines"][-1]["where"]["kind"] == "terminal", "a terminal line is captured when Enter goes in")

# ── copilot blocks: split, merge, hand over ──
n = m.asks_apply(blk({"do": "ask", "split": "a1", "into": ["fast checks", "census corrections", "#44771 check", "Linux identity count"]}))
ok(n[0]["op"] == "split" and X("a1")["state"] == "split" and len(n[0]["into"]) == 4, "split: the parent says where it went")
kids = n[0]["into"]
ok(all(X(k)["words"] == a1["words"] and X(k)["part"] for k in kids), "children keep the owner's exact words plus their part")
n = m.asks_apply(blk({"do": "ask", "id": kids[2], "state": "waiting", "until": "pr:Org/app#44771"},
                     {"do": "ask", "id": kids[3], "state": "waiting", "until": f"line:{kids[2]}"}))
ok(all(r["op"] == "updated" for r in n) and X(kids[2])["until"]["kind"] == "pr", "after-release to-dos wait on real conditions")
r = m.asks_apply(blk({"do": "ask", "id": kids[0], "state": "waiting"}))
ok(r[0]["op"] == "failed" and "until" in r[0]["error"], "waiting without a condition is refused")
r = m.asks_apply(blk({"do": "ask", "id": kids[0], "state": "done"}))
ok(r[0]["op"] == "failed" and "proof" in r[0]["error"] and X(kids[0])["state"] == "doing", "done without proof is refused; the line stays open")
r = m.asks_apply(blk({"do": "ask", "id": "a5", "state": "noask"}))
ok(r[0]["op"] == "failed", "noask needs a reason")

# ── claims: two sessions, one CI failure (#44815/#44819 vs #44816) ──
try:
    A.apply(L, {"id": "a3", "take": True}, "%10", m.asks_alive); took = True
except ValueError as e:
    took = False; why = str(e)
ok(not took and "held by %9" in why, f"a second session taking a held line is told who holds it ({why if not took else ''})")
ALIVE.discard("%9")
A.apply(L, {"id": "a3", "take": True}, "%10", m.asks_alive)
ok(X("a3")["holder"] == "%10", "once the holder is gone it can be taken")
ALIVE.add("%9")

# ── rule 2: proof ──
A.apply(L, {"id": "a3", "state": "done", "proof": "https://github.com/Org/app/pull/44816"}, "%10", m.asks_alive)
facts[("pr", "Org/app#44816")] = {"state": "OPEN"}
m.asks_tick()
ok(X("a3")["state"] == "waiting" and X("a3")["until"]["key"] == "Org/app#44816", "proof: an open PR → waiting until it merges")
facts[("pr", "Org/app#44816")] = {"state": "MERGED"}
m.asks_tick(time.time() + 120)
ok(X("a3")["state"] == "done" and X("a3")["proof"][-1]["status"] == "ok", "the PR merges → done, by machine")
A.apply(L, {"id": kids[0], "state": "done", "proof": "https://github.com/Org/app/pull/9"}, "copilot", m.asks_alive)
facts[("pr", "Org/app#9")] = {"state": "CLOSED"}
sent.clear(); m._auto_q.clear()
m.asks_tick()
ok(X(kids[0])["state"] == "doing" and X(kids[0])["proof"][-1]["status"] == "failed", "a PR closed unmerged is no proof: the line stays open")
ok(any(e["kind"] == "ledger" and e["line"] == kids[0] and "cop" not in e for e in m._auto_q), "... and its copilot holder is woken")
# a stale CI run ID
A.apply(L, {"id": kids[1], "state": "done", "proof": "https://github.com/Org/app/actions/runs/100"}, "copilot", m.asks_alive)
facts[("run", "Org/app#100")] = {"status": "completed", "conclusion": "failure", "newer": 140}
facts[("run", "Org/app#140")] = {"status": "completed", "conclusion": "success", "newer": None}
m.asks_tick()
p = X(kids[1])["proof"]
ok(p[0]["status"] == "stale" and "newer run" in p[0]["why"] and p[-1]["url"].endswith("/runs/140"), "a stale run id is flagged and the newer run put in its place")
m.asks_tick(time.time() + 120)
ok(X(kids[1])["state"] == "done", "the newer run is green → done")
facts[("page", "http://100.105.62.23:7460/x/")] = {"code": 200}
A.apply(L, {"id": "a2", "state": "done", "proof": "http://100.105.62.23:7460/x/"}, "copilot:p1a2b", m.asks_alive)
m.asks_tick()
ok(X("a2")["state"] == "done", "a page answering 200 is proof")
facts[("commit", "Org/app@abc1234")] = {"exists": True, "on_default": False}
A.apply(L, {"id": "a6", "state": "done", "proof": "https://github.com/Org/app/commit/abc1234"}, "%10", m.asks_alive)
m.asks_tick()
ok(X("a6")["state"] != "done" and "not on the default branch" in X("a6")["proof"][-1]["why"], "a commit not on main is no proof")

# ── rule 3: waiting lines wake themselves ──
sent.clear(); m._auto_q.clear()
A.apply(L, {"id": "a6", "state": "waiting", "until": "time:+1m", "holder": "%10"}, "copilot", m.asks_alive)
m.asks_tick()
ok(X("a6")["state"] == "waiting", "not yet")
m.asks_tick(time.time() + 120)
ok(X("a6")["state"] == "doing" and sent and sent[-1][0] == "%10" and "a6" in sent[-1][1], "time met → doing, and its session holder gets a held send")
facts[("pr", "Org/app#44771")] = {"state": "MERGED"}
m._auto_q.clear()
m.asks_tick(time.time() + 240)
ok(X(kids[2])["state"] == "doing" and any(e.get("line") == kids[2] for e in m._auto_q), "the release PR merges → the after-release check wakes its copilot")
A.apply(L, {"id": kids[2], "state": "done", "proof": "https://github.com/Org/app/issues/5"}, "copilot", m.asks_alive)
facts[("issue", "Org/app#5")] = {"state": "open"}
m.asks_tick(time.time() + 300)
m.asks_tick(time.time() + 360)
ok(X(kids[2])["state"] == "done" and X(kids[3])["state"] == "doing", "line:aN → wakes when that line is done")
# '#44865' given as a PR is an issue: proof as an issue is, stored as one; a wait on it ends when it closes
facts[("pr", "Org/app#44865")] = {"issue": "open"}
v, why, ex = A.proof_verdict({"url": "https://github.com/Org/app/pull/44865"}, look)
ok(v == "ok" and "issue Org/app#44865 filed" in why, "an issue number given as a PR passes as an issue")
i0 = A.apply(L, {"new": "file the census issue", "holder": "copilot"}, "copilot", m.asks_alive)["id"]
A.apply(L, {"id": i0, "state": "done", "proof": "Org/app#44865"}, "copilot", m.asks_alive); m.asks_tick(time.time() + 365)
ok(X(i0)["state"] == "done" and [(p["url"], p["kind"]) for p in X(i0)["proof"]] == [("https://github.com/Org/app/issues/44865", "issue")], "stored as an issue link")
c = A.parse_until("pr:Org/app#44865")
ok(not A.cond_met(c, look, 0)[0] and A.cond_met(c, lambda k, key: {"issue": "closed"}, 0)[0], "a wait on it ends when the issue closes")
facts[("host", "main-pc")] = {"up": False}
A.apply(L, {"id": kids[3], "state": "waiting", "until": "host:main-pc"}, "copilot", m.asks_alive)
m.asks_tick(time.time() + 400)
ok(X(kids[3])["state"] == "waiting", "host down: still waiting")
facts[("host", "main-pc")] = {"up": True}
m.asks_tick(time.time() + 500)
ok(X(kids[3])["state"] == "doing", "host up → doing")
ok(A.parse_until("09:15 IST")["kind"] == "time" and A.parse_until("after the release")["kind"] == "text", "conditions parse (time with IST; free text kept)")

# ── a gone holder, stale lines (trackers left open 80-105 h) ──
x = m.asks_capture_session("%38", "migrate the queue workers")
ALIVE.discard("%38"); m._auto_q.clear()
m.asks_tick()
ok(X(x["id"])["holder"] == "copilot" and any(e.get("line") == x["id"] for e in m._auto_q), "holder closed → back to its copilot, which is woken")
m._auto_q.clear(); sent.clear()
m.asks_tick(time.time() + 13 * 3600)
led = [e for e in m._auto_q if e["kind"] == "ledger"]
ok([(e.get("cop", ""), e.get("digest")) for e in led if x["id"] in e["text"]] == [("", 1)] and "12 h" in led[0]["text"],
   f"no update for 12 h → its holder is woken, once for all its quiet lines ({[e['text'][:80] for e in led]})")
ok(len(led) == len({e.get("cop", "") for e in led}) and len(sent) == len({p for p, _ in sent}), "... one digest per holder")
m._auto_q.clear(); sent.clear()
m.asks_tick(time.time() + 14 * 3600)
ok(not any(e["kind"] == "ledger" for e in m._auto_q) and not sent, "... only once")
m.asks_tick(time.time() + 49 * 3600)
ok(X(x["id"])["stale"] and X(x["id"])["upd"] < time.time() + 1, "48 h → stale (shown to the owner), its update time kept")

# ── trackers are a view over lines (k70/k71 never saved) ──
m.track_apply(blk({"do": "track", "id": "k70", "title": "nightly census", "status": "on track", "links": {"prs": ["Org/app#70"]}}))
m.asks_tick()
k = next(k for k in m.trackers_public() if k["id"] == "k70")
ok(k.get("ask") and X(k["ask"])["tracker"] == "k70" and k["hn"] == "main copilot", "a tracker with no line gets one; the strip shows its holder")
m.track_apply(blk({"do": "track", "id": "k70", "status": "done"}))
k = next(k for k in m.trackers_public() if k["id"] == "k70")
ok(k["status"] == "waiting" and "proof" in k.get("proofwhy", ""), "a tracker called done whose line has no checked proof is not shown done")
facts[("pr", "Org/app#70")] = {"state": "OPEN"}
m.asks_tick()
facts[("pr", "Org/app#70")] = {"state": "MERGED"}
m.asks_tick(time.time() + 120)
m.asks_tick(time.time() + 240)
k = next(k for k in m.trackers_public() if k["id"] == "k70")
ok(X(k["ask"])["state"] == "done" and k["status"] == "done", "its linked PR merges → the line closes with proof and the strip shows done")
n = m.asks_apply(blk({"do": "ask", "new": "watch the 22:00 deploy", "holder": "copilot"}))
lid = n[0]["id"]
m.track_apply(blk({"do": "track", "id": "k71", "title": "22:00 deploy", "ask": lid}))
m.asks_bind_tracks(blk({"do": "track", "id": "k71", "title": "22:00 deploy", "ask": lid}))
ok(X(lid)["tracker"] == "k71" and next(k for k in m.trackers_public() if k["id"] == "k71")["ask"] == lid, "a track block naming its line binds to it")
A.apply(L, {"id": lid, "state": "needs", "note": "deploy key expired"}, "copilot", m.asks_alive)
ok(next(k for k in m.trackers_public() if k["id"] == "k71")["status"] == "blocked", "a line that needs the owner shows the tracker blocked")
m.track_one({"do": "untrack", "id": "k71"})
ok(X(lid) and X(lid)["state"] == "needs", "untracking never drops the ask")

# ── the snapshot: compact, only what changed ──
seen, nxt = None, {}
sec = m.asks_section(None, [], set(), seen, nxt)
ok(sec.startswith("OWNER ASKS") and "census corrections" in sec, "OWNER ASKS lists the lines")
ok(m.SECTION_RE.match(sec) is not None, "the section is counted in turn stats")
sec2 = m.asks_section(None, [], set(), {"asks": nxt["asks"]}, {})
ok(len(sec2) < len(sec), f"an unchanged line is short the next time ({len(sec)} → {len(sec2)} chars)")
psec = m.asks_section({"key": "p1a2b", "name": "AlterLab"}, [{"key": "p1a2b"}], set(), None, {})
ok("census" not in psec, "a project copilot sees only its project's lines")
ok("\"do\": \"ask\"" in m.COP_SYSTEM and "tokenbaton-asks" in m.COP_SYSTEM, "documented in the system prompt")

# ── the page payload ──
pub = m.asks_public()
ok(len(pub["lines"]) >= 10 and all("words" in x and "hn" in x for x in pub["lines"]), "the page gets every line with its holder's name")
t0 = time.perf_counter()
for _ in range(200):
    m.asks_public(); m.trackers_public()
dt = (time.perf_counter() - t0) / 200 * 1000
ok(dt < 15, f"public payload is cheap ({dt:.2f} ms per build)")

# ── durability: a new process reads the same file ──
L2 = A.Ledger(L.path)
ok(len(L2.load()["lines"]) == len(L.load()["lines"]) and os.path.exists(L.log), "survives a restart (file + append-only log)")
ok(sum(1 for _ in open(L.log)) >= 20, "every change is in asks.jsonl")

# ── the CLI ──
env = {**os.environ, "TMUX_PANE": "%10"}
r = subprocess.run(["bin/tokenbaton-asks", "list"], capture_output=True, text=True, env=env)
ok(r.returncode == 0 and "a" in r.stdout, "CLI list")
r = subprocess.run(["bin/tokenbaton-asks", "done", kids[0]], capture_output=True, text=True, env=env)
ok(r.returncode == 1 and "proof" in r.stderr, "CLI done without proof refused")
A.apply(L, {"id": kids[0], "holder": "%9"}, "copilot", m.asks_alive)
r = subprocess.run(["bin/tokenbaton-asks", "--as", "%10", "take", kids[0]], capture_output=True, text=True,
                   env={**env, "PATH": f"{os.getcwd()}/tests/fixtures/asks-bin:" + env["PATH"]})
ok(r.returncode == 1 and "held by %9" in r.stderr, f"CLI take of a held line names its holder ({r.stderr.strip()})")
r = subprocess.run(["bin/tokenbaton-asks", "new", "fix", "the", "failing", "CI", "on", "#44815"], capture_output=True, text=True, env=env)
print("  ", r.stdout.strip(), r.stderr.strip()[:200])
ok(r.returncode in (0, 3), "CLI new files a work line (or points at the same work held elsewhere)")

print("\n%d failure(s)" % len(fails))
raise SystemExit(1 if fails else 0)
PY
