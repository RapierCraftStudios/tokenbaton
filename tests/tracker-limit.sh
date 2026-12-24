#!/usr/bin/env bash
# tracker limit (2026-12-19: new trackers silently refused with "at most 30 open trackers" while each copilot showed
# one or two): TRACK_MAX counts only this copilot's really open trackers (not done, failed or stale), stale ones are
# marked in the snapshot, a refused block is a FAILED line in the next snapshot and a red line under the reply, and a
# new session's "track" naming a tracker not made yet is linked once it is. No server, no network.
set -euo pipefail
cd "$(dirname "$0")/.."
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
TOKENBATON_HOME="$T/home" TOKENBATON_COPILOT_HOME="$T/copilot" TOKENBATON_BOARD_TEST=1 TOKENBATON_TMUX_SOCKET=track-limit-none python3 - <<'PY'
import importlib.machinery, importlib.util, json, time
L = importlib.machinery.SourceFileLoader("bw", "bin/tokenbaton-board-web")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
fails = []
ok = lambda c, msg: (print(("PASS " if c else "FAIL ") + msg), c or fails.append(msg))
blk = lambda *a: "\n".join("```baton-action\n" + json.dumps(x) + "\n```" for x in a)
K = lambda i: next((k for k in m.trackers()["trackers"] if k["id"] == i), None)
A = {"key": "alterlab-f9b2e", "rule": "~/Projects/alterlab", "name": "AlterLab"}
B = {"key": "tokenbaton-3a233", "rule": "~/Projects/tokenbaton", "name": "tokenbaton"}
now = time.time()

# ── the count: only this copilot's, only really open ──
def seed(d):                                       # A: 25 open + 40 done/failed; main: 20 open; B: none
    for i in range(25):
        d["trackers"].append({"id": f"p9b2e-a{i}", "title": "a", "stages": [], "stage": "", "status": "on track", "links": {},
                              "since": now, "upd": now, "cop": A["key"], "hist": []})
    for i in range(40):
        d["trackers"].append({"id": f"p9b2e-d{i}", "title": "d", "stages": [], "stage": "", "status": "done" if i % 2 else "failed",
                              "links": {}, "since": now, "upd": now, "ended": now, "cop": A["key"], "hist": []})
    for i in range(20):
        d["trackers"].append({"id": f"m{i}", "title": "m", "stages": [], "stage": "", "status": "waiting", "links": {},
                              "since": now, "upd": now, "hist": []})
m.trackers(seed)
ks = m.trackers()["trackers"]
ok(m.track_open_count(ks, A["key"]) == 25, "count: A's 25 open, its 40 done/failed left out")
ok(m.track_open_count(ks, "") == 20 and m.track_open_count(ks, B["key"]) == 0, "count: per copilot (main 20, B 0)")
with m.cop_in(B):
    r = m.track_apply(blk({"do": "track", "id": "k67", "title": "Right cmd STT"}))
ok(r[0]["op"] == "tracking" and K("pa233-k67"), "B creates a tracker while 45 others are open across copilots (the bug: refused at 30)")
with m.cop_in(A):
    r = [m.track_apply(blk({"do": "track", "id": f"k{70 + i}", "title": f"new {i}"}))[0] for i in range(6)]
ok([x["op"] for x in r] == ["tracking"] * 5 + ["failed"], "per-copilot limit: A's 31st open tracker refused")
ok("at most 30 open trackers per copilot and you have 30" in r[-1]["error"] and r[-1]["what"] == "created", f"error says why ({r[-1]['error']})")
ok(not K("p9b2e-k75") and r[-1]["id"] == "p9b2e-k75", "refused one not made; its note carries the stored id")
m.track_apply(blk({"do": "track", "id": "m0", "title": "main still free"}))      # main copilot: its own 20 < 30
ok(K("m0")["title"] == "main still free", "main copilot unaffected by A's limit")

# ── stale: no update for 7 days → marked, not counted, never deleted ──
def age(d):
    for k in d["trackers"]:
        if k["id"] in ("p9b2e-a0", "p9b2e-a1"):
            k["upd"] = now - 8 * 86400
m.trackers(age)
ok(m.track_stale(K("p9b2e-a0")) and not m.track_stale(K("p9b2e-a2")), "8 days without an update is stale, today's is not")
ok(not m.track_stale({**K("p9b2e-d1"), "upd": now - 30 * 86400}), "a done tracker is never stale")
ok(m.track_open_count(m.trackers()["trackers"], A["key"]) == 28, "stale ones not counted")
with m.cop_in(A):
    r = m.track_apply(blk({"do": "track", "id": "k75", "title": "now it fits"}))
ok(r[0]["op"] == "tracking", "two stale trackers free two places")
ok(K("p9b2e-a0") and K("p9b2e-a0")["status"] == "on track", "a stale tracker is kept, its status unchanged")
with m.cop_in(A):
    sec = m.trackers_section(only=lambda k: k.get("cop") == A["key"])
line = next(l for l in sec.splitlines() if l.startswith("- p9b2e-a0 "))
ok("STALE (no update for 8 days" in line, f"snapshot marks it stale ({line[:110]})")
ok(not any("STALE" in l for l in sec.splitlines() if l.startswith("- p9b2e-a2 ")), "a fresh one is not marked")
with m.cop_in(A):
    m.track_apply(blk({"do": "track", "id": "a0", "note": "still going"}))
ok(not m.track_stale(K("p9b2e-a0")), "an update makes it fresh again")

# ── never swallowed: FAILED in the next snapshot (the one above), once ──
fl = [l for l in sec.splitlines() if "FAILED" in l]
ok(len(fl) == 1 and fl[0].startswith("- FAILED: tracker p9b2e-k75 not created: at most 30 open trackers per copilot"),
   f"next snapshot: FAILED: tracker … not created: <reason> ({fl[:1]})")
with m.cop_in(A):
    sec2 = m.trackers_section(only=lambda k: k.get("cop") == A["key"])
ok("FAILED" not in sec2, "told once")
with m.cop_in(B):
    ok("FAILED" not in m.trackers_section(), "another copilot never sees A's failures")
with m.cop_in(B):
    r = m.track_apply(blk({"do": "track", "id": "k99"}))
ok(r[0]["op"] == "failed" and r[0]["what"] == "created" and "needs a title" in r[0]["error"], "a create without a title fails visibly too")
def only_b(d):
    d["trackers"] = [k for k in d["trackers"] if k.get("cop") == B["key"]]
m.trackers(only_b)
with m.cop_in(B):
    sec = m.trackers_section(only=lambda k: k.get("cop") == B["key"])
ok("FAILED: tracker pa233-k99 not created: a new tracker needs a title" in sec, "FAILED line in B's snapshot")
with m.cop_in(B):
    m.track_apply(blk({"do": "untrack", "id": "k67"}))
    m.track_apply(blk({"do": "track", "id": "k98"}))
    sec = m.trackers_section()
ok(sec.startswith("ACTIVE TRACKERS: none") and "FAILED: tracker pa233-k98" in sec, "reported even when no tracker is left")
ok(m.cop_act_public({"t": now, "track": [{"op": "failed", "id": "x", "error": "e"}]}, log_tail=[])["track"][0]["op"] == "failed",
   "the activity record carries track notes (a reloaded reply still shows the red line)")

# ── the 100 records kept in all: closed ones make room, the longest ended first; an open one is never dropped ──
was = m.trackers()["trackers"]
rec = lambda i, st, ended=None: {"id": i, "title": i, "stages": [], "stage": "", "status": st, "links": {}, "since": now, "upd": now, "hist": [],
                                 **({"ended": ended} if ended else {})}
def fill(d, xs):
    d["trackers"] = xs
m.trackers(lambda d: fill(d, [rec("old-open", "on track"), rec("old-stale", "waiting") | {"upd": now - 9 * 86400}]
                          + [rec(f"c{i}", "done", now - 5000 + (i * 37) % 110) for i in range(110)] + [rec("new-open", "blocked")]))
ids = [k["id"] for k in m.trackers()["trackers"]]
ok(len(ids) == 100 and ids[:2] == ["old-open", "old-stale"] and ids[-1] == "new-open", f"100 kept, the oldest open ones among them ({len(ids)}, {ids[:2]})")
ends = {f"c{i}": (i * 37) % 110 for i in range(110)}
ok(sorted(ends[i] for i in ids if i in ends) == list(range(13, 110)), "the closed ones dropped are the 13 that ended first, not the first made")
ok([i for i in ids if i in ends] == [i for i in ends if ends[i] >= 13], "the order stays as it was")
m.trackers(lambda d: fill(d, [rec(f"o{i}", "on track") for i in range(120)] + [rec("shut", "done", now)]))
ids = [k["id"] for k in m.trackers()["trackers"]]
ok(ids == [f"o{i}" for i in range(120)], f"120 open across copilots: every one is kept ({len(ids)})")
m.trackers(lambda d: fill(d, was))

# ── a card's "track" before the tracker exists ──
with m.cop_in(A):
    acts = m.pcop_scope([{"do": "new", "dir": "~/Projects/alterlab", "name": "x", "track": "k80", "prompt": "p"}], A, {})
ok(acts[0]["track"] == "p9b2e-k80", "a project copilot's card 'track: k80' means its p9b2e-k80")
m.track_pend("p9b2e-k80", {"sessions": ["%501"], "tasks": ["t501"]}, "started x")
with m.cop_in(A):
    r = m.track_apply(blk({"do": "track", "id": "k80", "title": "made later"}))
k = K("p9b2e-k80")
ok(r[0]["op"] == "tracking" and r[0].get("linked") == ["%501"], "creation picks up the pending session")
ok(k["links"]["sessions"] == ["%501"] and k["links"]["tasks"] == ["t501"], "session and task linked once the tracker appears")
ok("before it existed" in k["note"] and not m.trackers().get("pending"), "history says so; pending entry consumed")
m.track_pend("p9b2e-k81", {"sessions": ["%502"]}, "old", now=now - m.TRACK_PEND - 5)
m.trackers(lambda d: None)
ok(not m.trackers().get("pending"), "a pending link expires after TRACK_PEND")
src = open("bin/tokenbaton-board-web").read()
ok("does not exist yet: this session is linked to it when a track block makes it" in src, "the card's result says so clearly")

print("\n" + ("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}"))
raise SystemExit(1 if fails else 0)
PY

# ── the page: a refused track block is a red line under the reply ──
node - <<'JS'
const fs = require("fs"), src = fs.readFileSync("bin/tokenbaton-board-web.html", "utf8");
const fn = src.match(/function trkFailHTML\(it\) \{[\s\S]*?\n\}/)[0];
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const trkFailHTML = eval("(" + fn + ")");
const live = trkFailHTML({trk: [{op: "failed", id: "pa233-k67", what: "created", error: "at most 30 open trackers per copilot and you have 30"}, {op: "tracking", id: "k1"}]});
const hist = trkFailHTML({activity: {track: [{op: "failed", id: "k9", error: "<x>"}]}});
const bad = [];
if (!/class="cmsg bad"/.test(live) || !live.includes("✕ tracker pa233-k67 not created: at most 30") || (live.match(/cmsg/g) || []).length !== 1) bad.push("live red line");
if (!hist.includes("✕ tracker k9 not updated: &lt;x&gt;")) bad.push("reloaded reply red line, escaped");
if (trkFailHTML({trk: [{op: "updated", id: "k1"}]}) !== "") bad.push("no line for a success");
if (!/\.cmsg\.bad\{color:var\(--ask\)\}/.test(src)) bad.push("cmsg.bad is red");
console.log(bad.length ? "FAIL page: " + bad.join(", ") : "PASS page: refused track block is a red ✕ line (live and reloaded)");
process.exit(bad.length ? 1 : 0);
JS
