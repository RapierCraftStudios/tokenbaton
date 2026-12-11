#!/usr/bin/env python3
"""copilot snapshot deltas: a delta prompt is small, yet shows every changed item in full.   python3 tests/snapshot-delta.py"""
import copy, importlib.machinery, importlib.util, os, re, sys, tempfile, time, types

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-snapdelta-test-")
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = nchecks = 0


def check(name, cond, detail=""):
    global fails, nchecks
    nchecks += 1
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


# ── fakes ──
NOW = time.time()
D = {}                    # id -> the dict ser() returns
HUNG = {}                 # id -> minutes
MEM = []                  # memory dicts
ACTS = {"text": ""}
PAT = {"text": ""}
TRK = {"trackers": []}


def mk(i, name, state="busy", **kw):
    d = {"id": i, "label": name, "title": name, "dir": "x", "archived": False, "group": "g1", "state": state,
         "since": NOW - 180, "cwd": f"/home/dev/Projects/{name}", "acct": "2", "options": [], "draft": "", "job": "",
         "paras": [("text", f"I finished the {name} refactor and ran the suite, all green, waiting for review. " * 2)]}
    d.update(kw)
    return d


def world():
    D.clear()
    HUNG.clear()
    for d in (mk("%1", "alpha"), mk("%2", "bravo", "idle"), mk("%3", "charlie", "ask"), mk("%4", "delta", "job",
              job="sub-agent running tests · 7m 31s · ↓ 140.9k tokens"),
              mk("%5", "echo", "busy", paras=[("text", "✶ Shimmying… (2m 41s · ↓ 2.9k tokens)")]),
              mk("%6", "foxtrot", "idle", draft="half a reply"),
              mk("%7", "golf", "idle"), mk("%8", "hotel", "idle"),
              mk("%20", "old-one", "idle", archived=True), mk("%21", "old-two", "idle", archived=True),
              mk("%22", "old-ask", "ask", archived=True),
              mk("%23", "old-req", "idle", archived=True, unarchive_req={"t": NOW - 60, "reason": "need to fix a typo"})):
        D[d["id"]] = d
    MEM[:] = [{"name": "alpha-note", "description": "how alpha deploys", "type": "project", "text": "zzz", "updated": NOW},
              {"name": "beta-note", "description": "beta prefers small PRs", "type": "feedback", "text": "zzz", "updated": NOW}]
    ACTS["text"] = "ACTIONS (what you can do):\n- send: text to a session\n- key: press a key\n- spawn: start a session\n" + \
                   "\n".join(f"- act{i}: does thing number {i} " + "x" * 60 for i in range(15))
    PAT["text"] = "YOUR PATTERNS (what the user approved):\n" + "\n".join(f"- pattern{i}: approved {i} times " + "y" * 60 for i in range(12))
    TRK["trackers"] = []


bw.sessions = lambda fresh=False: [types.SimpleNamespace(id=i, state=d["state"]) for i, d in D.items()]
bw.panes_info = lambda *a, **k: {}
bw.meta_load = lambda *a, **k: {"panes": {}}
bw.ser = lambda s, info, meta: D[s.id]
bw._branch = lambda cwd: "main"
bw.hung_info = lambda pid, now=None: ({"min": HUNG[pid], "running": ""} if pid in HUNG else None)
bw.mem_list = lambda: list(MEM)
bw.cop_actions_section = lambda: ACTS["text"]
bw.cop_patterns = lambda: PAT["text"]
bw.cop_tasks = lambda *a, **k: []
bw.trackers = lambda mut=None: TRK
bw.watches_section = lambda: ""
bw.touch_lines = lambda take=True: []
bw.pm_context = lambda ids, msg="", focus="": ("", [])
bw.goals_section = lambda: ""
bw.cop_questions_section = lambda: ""
bw.perf_copilot_line = lambda: ""
bw.art_public = lambda: []
bw.cop_read = lambda pid, more=False: "USER: hi"
bw.cop_last_turn = lambda new=None: NOW - 600

world()


def prompt(msg="hello", focus="", tiles=(), seen=None, since=""):
    p, _, nxt = bw.cop_prompt(msg, focus, list(tiles), None, "", since, seen)
    return p, nxt


def line(p, pid):
    """the session's block: its '- %N' line and the indented lines after it"""
    out, on = [], False
    for ln in p.split("\n"):
        if re.match(rf'- {re.escape(pid)} "', ln):
            on = True
            out = [ln]
        elif on and ln.startswith("    "):
            out.append(ln)
        elif on:
            break
    return "\n".join(out)


def full(p, pid):
    b = line(p, pid)
    return bool(b) and "/home/dev/Projects/" in b and "acct" in b


def short(p, pid):
    b = line(p, pid)
    return bool(re.fullmatch(rf'- {re.escape(pid)} "[^"]*" [\w ]+ for \d+(s|m|\.\dh)', b))


# ── 1. full mode ──
full_p, seen = prompt()
for pid in ("%1", "%2", "%3", "%4", "%5", "%6", "%7", "%8"):
    b = line(full_p, pid)
    check(f"full: {pid} has cwd, branch, acct and last said", "/home/dev/Projects/" in b and "⎇main" in b and "acct 2" in b and "last said:" in b, b)
check("full: archived ones on one 'ARCHIVED, not listed in full' line by id and name (never 'unchanged': nothing seen yet)",
      bool(re.search(r'- ARCHIVED, not listed in full \(2; .*\): %20 "old-one", %21 "old-two"$', full_p, re.M))
      and "unchanged since you last saw" not in full_p, full_p[-600:])
check("full: archived idle ones have no line of their own", not line(full_p, "%20") and not line(full_p, "%21"))
check("full: archived with unarchive_req is in full, with its ASKS line",
      full(full_p, "%23") and "ASKS TO BE UNARCHIVED" in line(full_p, "%23") and "need to fix a typo" in line(full_p, "%23"), line(full_p, "%23"))
check("full: archived in state ask is in full", full(full_p, "%22") and "ARCHIVED" in line(full_p, "%22"), line(full_p, "%22"))
check("full: %23 and %22 not in the archived summary", "%23" not in full_p.split("- ARCHIVED, not listed")[1] and "%22" not in full_p.split("- ARCHIVED, not listed")[1])
check("full: memory index and ACTIONS and PATTERNS in full",
      "- alpha-note [project]: how alpha deploys" in full_p and "- act14:" in full_p and "- pattern11:" in full_p)

# ── 2. delta, nothing changed ──
dp, seen2 = prompt(seen=seen)
for pid in ("%1", "%2", "%3", "%4", "%5", "%6", "%7", "%8"):
    check(f"delta same: {pid} short form", short(dp, pid), line(dp, pid))
check("delta same: no cwd in any session line except the unarchive request one", dp.count("/home/dev/Projects/") == 1 and "/home/dev/Projects/old-req" in dp)
check("delta same: archived (incl. the unchanged ask one) on the ARCHIVED line", "- ARCHIVED, unchanged since you last saw them (3): %20 \"old-one\", %21 \"old-two\", %22 \"old-ask\"" in dp)
check("delta same: unarchive_req session stays in full (always)", full(dp, "%23") and "ASKS TO BE UNARCHIVED" in dp)
check("delta same: memory index unchanged", "COPILOT MEMORY (2 entries; the index is as you last saw it in this conversation, unchanged;" in dp and "- alpha-note" not in dp, dp[dp.find("COPILOT MEMORY"):][:300])
check("delta same: ACTIONS one unchanged line", re.search(r"^ACTIONS: unchanged since your last turn \(\d+ lines", dp, re.M) is not None and "- act14:" not in dp)
check("delta same: YOUR PATTERNS one unchanged line", re.search(r"^YOUR PATTERNS: unchanged since your last turn \(12 lines", dp, re.M) is not None and "- pattern11:" not in dp)
check("delta same: prompt >= 40% smaller", len(dp) <= 0.6 * len(full_p), f"{len(dp)} vs {len(full_p)}")
check("delta same: nxt signatures equal", seen2["sess"] == seen["sess"])

# ── 3. delta with changes ──
world()
_, seen = prompt()
D["%1"]["state"] = "idle"                                          # state change
D["%2"]["paras"] = [("text", "Brand new thing said by bravo.")]    # last said
D["%6"]["draft"] = "a different draft"                             # draft
D["%4"]["job"] = "sub-agent running the deploy script · 9m 02s · ↓ 150.1k tokens"   # job text
D["%7"]["paras"] = [("text", "golf says hi")]                      # (golf changed too; hotel stays)
D["%5"]["paras"] = [("text", "✻ Pondering… (9m 59s · ↓ 40.2k tokens)")]               # spinner words/counters only
D["%20"]["state"] = "busy"                                          # archived, changed
D["%21"]["unarchive_req"] = {"t": NOW - 5, "reason": "please bring me back"}           # archived now requests
D["%30"] = mk("%30", "newbie", "idle")                              # new session
p, _ = prompt(seen=seen)
check("delta: state change shows in full", full(p, "%1") and "your move" in line(p, "%1"), line(p, "%1"))
check("delta: last said change shows in full", full(p, "%2") and "Brand new thing said by bravo." in line(p, "%2"), line(p, "%2"))
check("delta: draft change shows in full", full(p, "%6") and "a different draft" in line(p, "%6"), line(p, "%6"))
check("delta: job text change shows in full", full(p, "%4") and "the deploy script" in line(p, "%4"), line(p, "%4"))
check("delta: new session shows in full", full(p, "%30"), line(p, "%30"))
check("delta: changed archived session shows in full", full(p, "%20") and "ARCHIVED" in line(p, "%20"), line(p, "%20"))
check("delta: archived session now with unarchive_req in full with ASKS line",
      full(p, "%21") and "please bring me back" in line(p, "%21"), line(p, "%21"))
check("delta: spinner words/counters only stays short", short(p, "%5"), line(p, "%5"))
check("delta: unchanged sessions stay short", short(p, "%3") and short(p, "%8"), line(p, "%3") + line(p, "%8"))
check("delta: archived summary shrank (only unchanged ones)", "- ARCHIVED, unchanged since you last saw them (0)" not in p)

world()
_, seen = prompt()
D["%4"]["job"] = "sub-agent running tests · 8m 49s · ↓ 161.2k tokens"
p, _ = prompt(seen=seen)
check("delta: job counters only (time, tokens) stay short", short(p, "%4"), line(p, "%4"))

# memory / actions / patterns
world()
_, seen = prompt()
MEM.append({"name": "gamma-note", "description": "gamma is new", "type": "user", "text": "zzz", "updated": NOW})
MEM[0] = {**MEM[0], "description": "how alpha deploys, edited"}
del MEM[1]
ACTS["text"] += "\n- newact: a brand new action"
PAT["text"] = PAT["text"].replace("- pattern3: approved 3 times", "- pattern3: approved 4 times")
p, _ = prompt(seen=seen)
check("delta: new memory line appears", "- gamma-note [user]: gamma is new" in p)
check("delta: edited memory line appears", "- alpha-note [project]: how alpha deploys, edited" in p)
check("delta: removed memory named under removed:", re.search(r"^removed: beta-note$", p, re.M) is not None, p[p.find("COPILOT MEMORY"):][:400])
check("delta: memory header says 'except these'", "as you last saw it in this conversation, except these" in p)
check("delta: new ACTIONS line appears, old ones not repeated", "- newact: a brand new action" in p and "- act14:" not in p)
check("delta: ACTIONS header says only what changed", re.search(r"^ACTIONS \(.*only what changed since your last turn", p, re.M) is not None or "ACTIONS (what you can do" in p and "only what changed" in p, p[p.find("ACTIONS"):][:300])
check("delta: changed PATTERNS line appears with an out-of-date count",
      "- pattern3: approved 4 times" in p and "- pattern4:" not in p and re.search(r"YOUR PATTERNS.*1 of those are now out of date or gone", p) is not None,
      p[p.find("YOUR PATTERNS"):][:300])

# ── 4. time alone is no change ──
world()
HUNG["%1"] = 12
_, seen = prompt()
real_time = time.time
try:
    time.time = lambda: real_time() + 3000        # 50 min later: every "for T" / "oldest" differs
    for d in D.values():
        pass
    HUNG["%1"] = 62
    p, seen_b = prompt(seen=seen)
finally:
    time.time = real_time
check("time: signatures identical 50 min later (hung minutes, 'for T', unarchive age)", seen_b["sess"] == seen["sess"],
      {k: (seen["sess"][k], seen_b["sess"][k]) for k in seen["sess"] if seen["sess"][k] != seen_b["sess"][k]})
check("time: so every non-archived session short (hung one included)", all(short(p, x) for x in ("%1", "%2", "%3", "%4", "%5", "%6", "%7", "%8")))
check("time: signature drops hung minutes only", bw._snap_sig("a \x0112\x02 min") == bw._snap_sig("a \x0162\x02 min"))
# a session turning hung IS a change
world()
_, seen = prompt()
HUNG["%1"] = 5
p, _ = prompt(seen=seen)
check("time: becoming possibly hung is a change (full line, POSSIBLY HUNG)", full(p, "%1") and "POSSIBLY HUNG" in line(p, "%1"), line(p, "%1"))

# ── 5. keep ──
world()
_, seen = prompt()
wake = "BATON WAKE w3 — session %7 finished its job; also see %2 and %9"
p, _ = prompt(wake, focus="%1", tiles=("%3",), seen=seen)
check("keep: focus session in full though unchanged", full(p, "%1"), line(p, "%1"))
check("keep: tile in full though unchanged", full(p, "%3"), line(p, "%3"))
check("keep: sessions mentioned in the wake message in full", full(p, "%7") and full(p, "%2"), line(p, "%7") + line(p, "%2"))
check("keep: others still short", short(p, "%5") and short(p, "%6") and short(p, "%8"))
check("keep: wake message verbatim after 'USER: '", p.endswith("\n---\nUSER: " + wake), p[-120:])
since = "WAKE EVENTS: %8 asked something"
p, _ = prompt("hi", seen=seen, since=since)
check("keep: sessions mentioned in the wake events (since) in full", full(p, "%8") and since in p, line(p, "%8"))

# ── 6. trackers ──
world()


def trk(i, status, ended=None, **kw):
    return {"id": i, "title": f"track {i}", "stages": [], "stage": "", "status": status, "upd": NOW - 3000, "upd_by": "copilot",
            "note": "n", "links": {}, "ended": ended, **kw}


TRK["trackers"] = [trk("k1", "done", NOW - 29 * 60), trk("k2", "done", NOW - 31 * 60), trk("k3", "failed", NOW - 29 * 60),
                   trk("k4", "failed", NOW - 31 * 60), trk("k5", "open"), trk("k6", "blocked", NOW - 7200), trk("k7", "running")]
sec = bw.trackers_section(NOW)
ids = set(re.findall(r"^- (k\d) ", sec, re.M))
check("trackers: done/failed ended 29 min ago shown", {"k1", "k3"} <= ids, ids)
check("trackers: done/failed ended 31 min ago not shown", not ({"k2", "k4"} & ids), ids)
check("trackers: open ones always shown (even old)", {"k5", "k6", "k7"} <= ids, ids)
check("trackers: reach the prompt", "- k1 " in prompt()[0] and "- k2 " not in prompt()[0])
# no ended stamp: falls back to upd
TRK["trackers"] = [trk("k8", "done", None, upd=NOW - 31 * 60), trk("k9", "done", None, upd=NOW - 60)]
ids = set(re.findall(r"^- (k\d) ", bw.trackers_section(NOW), re.M))
check("trackers: no 'ended' falls back to last update", ids == {"k9"}, ids)
TRK["trackers"] = [trk("k2", "done", NOW - 31 * 60)]
check("trackers: only expired ones: no section", bw.trackers_section(NOW) == "")

# ── 7. snap_seen / snap_seen_save ──
try:
    os.unlink(bw.SNAP_SEEN_F)
except OSError:
    pass
check("snap_seen: no file -> None", bw.snap_seen("sidA") is None)
nx = {"sess": {"%1": "abc"}, "mem": ["- a"], "acts": [], "pat": []}
bw.snap_seen_save("sidA", None, nx)
got = bw.snap_seen("sidA")
check("snap_seen: same sid gives the saved state", got is not None and got["sess"] == {"%1": "abc"} and got["mem"] == ["- a"] and got["n"] == 1, got)
check("snap_seen: a different sid -> None (full)", bw.snap_seen("sidB") is None)
check("snap_seen: empty sid -> None", bw.snap_seen("") is None and bw.snap_seen(None) is None)
bw.snap_seen_save("", None, nx)
check("snap_seen_save: empty sid saves nothing", bw.snap_seen("sidA")["n"] == 1)
cur, ok = got, True
for n in range(2, bw.SNAP_FULL_EVERY):
    bw.snap_seen_save("sidA", cur, nx)
    cur = bw.snap_seen("sidA")
    ok &= cur is not None and cur["n"] == n
check(f"snap_seen: still a delta up to {bw.SNAP_FULL_EVERY - 1} turns", ok and cur is not None, cur)
bw.snap_seen_save("sidA", cur, nx)
check(f"snap_seen: after SNAP_FULL_EVERY={bw.SNAP_FULL_EVERY} saves -> None (full again)", bw.snap_seen("sidA") is None)
bw.snap_seen_save("sidA", None, nx)           # the full turn's save restarts the count
check("snap_seen: the full turn's save restarts the count", (bw.snap_seen("sidA") or {}).get("n") == 1)



# review fixes: job ids are real changes, only elapsed time and token counters aren't; prose with "…" isn't a spinner
sig = bw._snap_sig
job = "    waiting on its own job, not on the user: "
check("job: elapsed/tokens only -> same", sig(job + "pytest 7m 31s · ↓ 140.9k tokens") == sig(job + "pytest 9m 2s · ↓ 201.3k tokens"))
check("job: shard 2/4 -> 3/4 is a change", sig(job + "pytest shard 2/4") != sig(job + "pytest shard 3/4"))
check("job: PR #41 -> #42 is a change", sig(job + "watching PR #41") != sig(job + "watching PR #42"))
check("spinner words/counters -> same", sig("    last said: ✶ Shimmying… (2m 41s · ↓ 2.9k tokens)") == sig("    last said: ✽ Frosting… (5m 2s · ↓ 9.1k tokens)"))
check("prose with … is not a spinner", sig("    last said: I wait… (see below)") != sig("    last said: I wait… (see above)"))
# snap_delta edge cases
d = bw.snap_delta
check("delta: a repeated identical line is new", "- a" in d("H:\n- a\n- a", ["- a"], "ACTIONS").split("\n", 1)[-1])
check("delta: only dropped lines -> says so, no empty body", "dropped out" in d("H:\n- a", ["- a", "- b"], "ACTIONS"))
check("delta: section gone -> 'none now'", "none now" in d("", ["- a"], "YOUR PATTERNS"))
check("delta: never had one -> nothing", d("", [], "YOUR PATTERNS") == "")
# retry keeps the user-typed lines: cop_prompt takes them once
p1, _, _ = bw.cop_prompt("hi", "", (), None, seen=None, typed=["- YOU TYPED in %1 at 10:00: ls"])
check("typed lines passed in reach the prompt", "YOU TYPED in %1" in p1)
# a tracker that ended after the copilot's last turn stays until it has been seen, even past 30 min
_lt = bw.cop_last_turn
bw.cop_last_turn = lambda new=None: time.time() - 3 * 3600
_tk = bw.trackers
bw.trackers = lambda: {"trackers": [{"id": "k9", "title": "late", "status": "done", "stages": [], "stage": "", "upd": time.time() - 2400,
                                     "ended": time.time() - 2400, "links": {}}]}
check("tracker ended 40 min ago but after the last turn: still shown", "k9" in bw.trackers_section())
bw.cop_last_turn = lambda new=None: time.time() - 60
check("tracker ended 40 min ago, before the last turn: dropped", "k9" not in bw.trackers_section())
bw.trackers, bw.cop_last_turn = _tk, _lt
# full snapshot again after SNAP_FULL_AGE
bw.snap_seen_save("sidT", None, {"sess": {}})
check("seen right after a full one", bw.snap_seen("sidT") is not None)
_tm = bw.time.time
bw.time.time = lambda: _tm() + bw.SNAP_FULL_AGE + 5
check("full again after SNAP_FULL_AGE", bw.snap_seen("sidT") is None)
bw.time.time = _tm
print(f"\n{nchecks} checks, {fails} failed" + (" · all passed" if not fails else ""))
sys.exit(1 if fails else 0)
