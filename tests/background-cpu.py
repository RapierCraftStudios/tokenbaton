#!/usr/bin/env python3
"""what baton does over and over in the background gives the same answers for less: the snapshot is rebuilt only from what
changed, a transcript's folder walk is kept, the ledger's PRs go in one call, the usage scanner sums only new records.
   python3 tests/background-cpu.py"""
import gzip, hashlib, importlib.machinery, importlib.util, json, os, random, shutil, sys, tempfile, time

sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != os.path.dirname(os.path.abspath(__file__))]
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
T = tempfile.mkdtemp(prefix="background-cpu-")
os.environ.update(HOME=T, TOKENBATON_HOME=T + "/home", TOKENBATON_COPILOT_HOME=T + "/copilot", TOKENBATON_BOARD_TEST="1",
                  TOKENBATON_TMUX_SOCKET=f"background-cpu-{os.getpid()}", TOKENBATON_GH_CACHE=T + "/gh")
os.environ.pop("TMUX", None)
os.makedirs(T + "/home/copilot")
fails = 0


def ok(c, msg, got=""):
    global fails
    print(("ok   " if c else "FAIL ") + msg + ("" if c else f"  · {str(got)[:300]}"))
    fails += not c


def load(name, f):
    L = importlib.machinery.SourceFileLoader(name, os.path.join(BIN, f))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, L))
    L.exec_module(m)
    return m


try:
    m, u = load("bw", "tokenbaton-board-web"), load("us", "tokenbaton-usage")
    m._ensure_builder = lambda: None

    # ── the body: the plain serialization of its parts, the same tag while nothing changes, bytes made only when asked for
    live = {"trackers": [{"id": f"t{i}", "title": "é", "hist": [i]} for i in range(5)], "asks": {"seen": 1, "n": 1, "lines": [{"id": "a1", "state": "doing", "words": "w"}]},
            "coptasks": [{"id": "c1", "q": "x"}], "goals": []}
    m.trackers_public, m.asks_public = lambda: json.loads(json.dumps(live["trackers"])), lambda: live["asks"]
    m.cop_tasks_public, m.goals_public = lambda: live["coptasks"], lambda: live["goals"]
    m._cache, sess = [], [{"id": "%1", "state": "idle", "paras": [["text", "a"]]}, {"id": "%2", "state": "busy", "paras": [["text", "b"]]}]
    m._snap_part = lambda ss, look=None: {"sessions": json.loads(json.dumps(sess)), "clients": [], "tmux": ["0"]}
    gz_runs, gz0 = [], m._gz
    m._gz = lambda raw: (gz_runs.append(1), gz0(raw))[1]
    scan = lambda: m._snap_json.__setitem__(0, m._snap_build([]))
    scan()
    ok(m._body_build() and not gz_runs, "a build compresses nothing by itself")
    b1 = m._body
    want = lambda b: 'W/"%s"' % hashlib.sha1(b["raw"].decode().split(",", 1)[1].encode()).hexdigest()[:24]
    d = json.loads(b1["raw"])
    ok(list(d)[0] == "now" and d["trackers"] == live["trackers"] and d["asks"] == live["asks"] and d["sessions"] == sess, "it holds every part", list(d))
    ok(b1["raw"].decode() == json.dumps(d, ensure_ascii=False), "as the plain serialization")
    ok(b1["etag"] == want(b1), "its tag is the hash of all but the time")
    ok(gzip.decompress(b1["gz"]) == b1["raw"] and b1["gz"] is b1["gz"] and len(gz_runs) == 1, "compressed once, when asked for")
    scan()
    ok(not m._body_build() and m._body is b1, "nothing changed: no new body")
    m._body["t"] -= 6
    ok(m._body_build() and m._body is not b1 and m._body["etag"] == b1["etag"], "after 5 s a new time under the same tag")
    for name, do in {"a tracker": lambda: live["trackers"][2].update(title="new"), "an ask": lambda: live.update(asks={**live["asks"], "seen": 2}),
                     "a task": lambda: live.update(coptasks=[]), "a goal": lambda: live.update(goals=[{"id": "g"}]),
                     "a session's text": lambda: sess[0].update(paras=[["text", "c"]]), "a closed session": lambda: sess.pop()}.items():
        do()
        scan()
        old = m._body["etag"]
        built, d = m._body_build(), json.loads(m._body["raw"])
        full = json.loads(m.DELTA.message("", 0, {"trackers": 0, "asks": 0, "coptasks": 0, "p:%1": 0, "p:%2": 0})[0])
        ok(built and m._body["etag"] == want(m._body) != old and all(d[k] == live[k] for k in live) and d["sessions"] == sess, f"{name} changed: in the body")
        ok([{**x, **full["h"]["sessions"][x["id"]]} for x in full["sessions"]] == sess and full["goals"] == live["goals"]
           and [x["title"] for x in full["trackers"]] == [x["title"] for x in live["trackers"]], "... and in the deltas", full)

    # the store fed item by item answers as the store fed whole sections
    r, A, B = random.Random(5), m.bdelta.Store(), m.bdelta.Store()
    B.epoch, xs, same = A.epoch, [], True
    for i in range(300):
        do = r.random()
        if do < .3 or not xs:
            xs.insert(r.randint(0, len(xs)), {"id": f"%{i}", "state": "idle", "paras": [["text", "ü"]]})
        elif do < .4:
            xs.pop(r.randrange(len(xs)))
        elif do < .5:
            r.shuffle(xs)
        elif do < .55:
            xs.append(dict(r.choice(xs)))              # an id twice: both send the section whole
        else:
            r.choice(xs).update({r.choice(["state", "paras"]): i})
        t = [json.dumps(x, ensure_ascii=False) for x in xs]
        s = {"sessions": "[" + ", ".join(t) + "]"}
        same &= A.update(s, i) == B.update(s, i, {"sessions": t}) and all(
            A.message(A.epoch, v, w) == B.message(A.epoch, v, w) for v in (0, max(1, A.v - 3), A.v) for w in ({}, {"p:%1": 0, "p:%5": A.v}))
        xs = list({x["id"]: x for x in xs}.values())
    ok(same, "deltas made item by item are the deltas made from the whole section")

    # ── a transcript's place
    sid, P = "11111111-2222-3333-4444-555555555555", T + "/.claude/projects"
    for p in ("a", "b", "c"):
        os.makedirs(f"{P}/{p}")
    ok(m.transcript_path(sid) is None, "no transcript yet: none")
    put = lambda p, t: (open(f"{P}/{p}/{sid}.jsonl", "w").close(), os.utime(f"{P}/{p}/{sid}.jsonl", (t, t)))
    put("a", 100)
    ok(m.transcript_path(sid) == f"{P}/a/{sid}.jsonl", "... and seen the moment it is there")
    walks, ld = [], os.listdir
    os.listdir = lambda *a: (walks.append(a), ld(*a))[1]
    ok(all(m.transcript_path(sid) == f"{P}/a/{sid}.jsonl" for _ in range(20)) and not walks, "asked again: no walk")
    put("b", 200)
    m._tp_was[sid] = (time.time() - m.TP_WALK_S - 1, m._tp_was[sid][1])
    ok(m.transcript_path(sid) == f"{P}/b/{sid}.jsonl" and walks, "a newer one in another folder: at the next walk")
    os.utime(f"{P}/a/{sid}.jsonl", (300, 300))
    ok(m.transcript_path(sid) == f"{P}/a/{sid}.jsonl", "of two, the one written last, at once")
    os.remove(f"{P}/a/{sid}.jsonl")
    ok(m.transcript_path(sid) == f"{P}/b/{sid}.jsonl", "one is deleted: the other, at once")
    os.remove(f"{P}/b/{sid}.jsonl")
    ok(m.transcript_path(sid) is None, "both: none")
    os.listdir = ld

    # ── the ledger's PRs
    asked, isissue, snap = [], [], lambda k: {"state": "OPEN", "title": k, "checks": "green"}
    gone = {"o/r#9"}
    m.track_gh_fetch_prs = lambda keys, _one=False: (asked.append(sorted(keys)), {k: m.TGH_MISSING if k in gone else snap(k) for k in keys if k != "o/r#8"})[1]
    m._asks_gh = lambda a: (isissue.append(a), {"state": "open"})[1]
    keys = [f"o/r#{i}" for i in (1, 2, 3, 8, 9)]
    look = lambda: {k: m.asks_look("pr", k) for k in keys}
    first = look()
    alone = len(asked)
    ok(alone == 5 and first["o/r#1"] == snap("o/r#1") and first["o/r#8"] is None and first["o/r#9"] == {"issue": "open"}, "a PR new to the ledger is asked for alone", first)
    asked.clear()
    m.asks_prefetch()
    look()
    ok(not asked, "nothing is due within the minute")
    age = lambda s: m._asks_look_cache.update({k: (t - s, v) for k, (t, v) in m._asks_look_cache.items()})
    age(m.ASK_LOOK_TTL["pr"] + 1)
    m.asks_prefetch()
    second = look()
    ok(asked[0] == sorted(keys) and len(asked) == 2 and asked[1] == ["o/r#9"] and second == first, "due again: one call for them all, the same facts (an issue's by its own way)", asked)
    asked.clear()
    keys = keys[:1]
    m.asks_prefetch(), look()
    age(m.ASK_LOOK_TTL["pr"] + 1)
    m.asks_prefetch(), look()             # the others ride along once: a pending proof is looked at every other tick
    asked.clear()
    age(m.ASK_LOOK_TTL["pr"] + 1)
    m.asks_prefetch(), look()
    ok(asked == [["o/r#1"]], "a PR no line waits on any more is soon not asked for", asked)

    # ── the usage scanner: rows summed from what is new are the rows summed from everything, order and last digit too
    c, r = u.Cache(T + "/none.json"), random.Random(7)
    names = ["claude-opus-5-5", "claude-haiku-5-5", "claude-mystery-9", "<synthetic>", "u1", "u2", "harness:codex", "harness:pi", "/p", "/q", "s1", "s2"]
    [c.s(x) for x in names]
    good = True
    for step in range(120):
        for _ in range(r.randint(0, 6)):
            if c.recs and r.random() < .3:
                x = r.choice(list(c.recs.values()))
                x[5:10] = [r.randint(0, 9000) for _ in range(5)]
                c.touch(x)
            else:
                k, a = f"k{len(c.recs)}", r.choice([4, 5, 6, 7])
                c.recs[k] = [900 * r.randint(1, 6), r.randint(0, 3), a, r.choice([8, 9]), r.choice([10, 11]), *[r.randint(0, 90000) for _ in range(5)], 0] + ([r.random()] if a == 7 else [])
                c.touch(c.recs[k], True)
        if step % 40 == 39:                            # a day goes to the ledger
            for x in c.recs.values():
                x[10] = 1
            c.fresh = None
        got = list(u.group(c).items())
        whole = u.Cache(T + "/none.json")
        whole.recs, whole.strs = c.recs, c.strs
        good &= got == list(u.group(whole).items())
    ok(good and len(c.recs) > 200, "usage: the rows kept up to date are the rows summed from scratch")
    c.path = T + "/cache.json"
    c.save()
    ok(u.Cache(c.path).recs == c.recs and u.Cache(c.path).strs == c.strs, "usage: the cache reads back as it was")
finally:
    shutil.rmtree(T, ignore_errors=True)
print("all passed" if not fails else f"{fails} FAILED")
sys.exit(bool(fails))
