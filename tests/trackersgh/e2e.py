#!/usr/bin/env python3
"""tests/trackersgh/e2e.py  scenario|perf <base url> <test home> <fake gh dir> [rounds]   (driven by e2e.sh)"""
import http.client, json, os, subprocess, sys, time, urllib.parse

mode, base, home, G = sys.argv[1:5]
u = urllib.parse.urlparse(base)
tok = open(os.path.join(home, "board-web.token")).read().strip()
H = {"Cookie": f"bt={tok}"}
fails = []
def ok(c, msg):
    print(("PASS " if c else "FAIL ") + msg, flush=True)
    if not c:
        fails.append(msg)
def conn():
    return http.client.HTTPConnection(u.hostname, u.port, timeout=10)
def sessions(c=None, extra=None):
    for attempt in range(5):
        try:
            c = conn() if attempt else (c or conn())
            c.request("GET", "/api/sessions", headers={**H, **(extra or {})})
            r = c.getresponse(); b = r.read()
            break
        except (OSError, http.client.HTTPException):
            if attempt == 4:
                raise
            time.sleep(0.5)
    return r.status, r.getheader("ETag"), (json.loads(b) if r.status == 200 and b else None)
def trackers():
    return {k["id"]: k for k in sessions()[2]["trackers"]}
def state(fn):
    p = os.path.join(G, "state.json")
    try:
        s = json.load(open(p))
    except OSError:
        s = {"prs": {}, "runs": {}}
    fn(s)
    json.dump(s, open(p + ".tmp", "w")); os.replace(p + ".tmp", p)
def calls(kind=None):
    try:
        L = [l.split(" ", 2) for l in open(os.path.join(G, "calls.log")).read().splitlines()]
    except OSError:
        L = []
    return [(float(t), k, w) for t, k, w in L if kind in (None, k)]
def until(pred, what, secs=40):
    t = time.time()
    while time.time() - t < secs:
        v = pred()
        if v:
            return v
        time.sleep(0.1)
    ok(False, "timed out: " + what); return None

PR, RUN = "Acme/app#7", "Acme/app#99"
def pr_state(state="OPEN", rollup="PENDING", contexts=()):
    return lambda s: s["prs"].__setitem__(PR, {"state": state, "title": "Add the thing", "rollup": rollup, "contexts": list(contexts)})
def run_state(status, conclusion=None):
    return lambda s: s["runs"].__setitem__(RUN, {"status": status, "conclusion": conclusion, "name": "CI", "run_attempt": 1})
def init_state():
    state(lambda s: (s.update(prs={}, runs={}), pr_state()(s), run_state("in_progress")(s)))

def seed(acts=None):
    """two trackers on the same PR, one on a run; through the server's own track_apply (needs the test home, never the real one)"""
    os.environ["TOKENBATON_HOME"] = home
    import importlib.machinery, importlib.util
    L = importlib.machinery.SourceFileLoader("bw", os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../bin/tokenbaton-board-web"))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
    assert os.path.realpath(m.COP_DIR).startswith(os.path.realpath(home)), "not the test home"
    blk = lambda a: "```baton-action\n" + json.dumps(a) + "\n```"
    for a in [{"do": "track", "id": "k1", "title": "PR 7 merge", "stage": "CI", "stages": ["CI", "merge"], "status": "on track", "links": {"prs": [f"https://github.com/Acme/app/pull/7"]}},
              {"do": "track", "id": "k2", "title": "PR 7 release", "stage": "merge", "stages": ["CI", "merge"], "status": "waiting", "links": {"prs": [PR]}},
              {"do": "track", "id": "k3", "title": "Run 99 deploy", "stage": "CI", "stages": ["CI"], "status": "on track", "links": {"runs": ["https://github.com/Acme/app/actions/runs/99"]}}] \
            if acts is None else acts:
        m.track_apply(blk(a))

def note(i, *words):
    n = trackers().get(i, {}).get("note", "")
    return all(w in n for w in words)

if mode == "scenario":
    init_state(); seed(); t0 = time.time()
    until(lambda: note("k1", "is open") and note("k2", "is open") and note("k3", "Actions run"), "first notes: PR open on both trackers, run noted")
    T = trackers()
    ok("PR Acme/app#7 is open: Add the thing" in T["k1"]["note"] and T["k1"]["note"].split(": ")[0] == T["k2"]["note"].split(": ")[0], "both trackers on the same PR get the 'is open' note")
    ok(T["k3"]["note"].endswith("is in_progress") and T["k3"]["status"] == "on track", f"run noted: {T['k3']['note']!r}")
    G1 = calls("graphql")
    ok(len(G1) >= 1 and all("p1:" not in c[2] and c[2].count("pullRequest(number: 7)") == 1 for c in G1), f"a PR two trackers link is asked for once per call ({len(G1)} graphql calls so far, none with a second PR)")
    time.sleep(2.5)
    nG, nR = len(calls("graphql")), len(calls("run"))
    ok(abs(nG - nR) <= 3, f"one graphql call serves both trackers: graphql {nG} vs run {nR} calls (two trackers would double it)")
    ok(set(trackers()) == {"k1", "k2", "k3"} and trackers()["k1"]["status"] == "on track", "no status change while only pending")

    # checks red -> blocked
    state(pr_state("OPEN", "FAILURE", [{"__typename": "CheckRun", "name": "unit", "conclusion": "FAILURE", "status": "COMPLETED"}]))
    until(lambda: note("k1", "checks red") and note("k2", "checks red"), "checks red note on both")
    T = trackers()
    ok(T["k1"]["status"] == "blocked" and T["k2"]["status"] == "blocked" and "unit" in T["k1"]["note"], f"checks red -> blocked ({T['k1']['note']!r})")
    ok(T["k1"]["blocked_by"] == "github Acme/app#7", "blocked_by names the PR")
    # run finishes red
    state(run_state("completed", "failure"))
    until(lambda: note("k3", "finished: failure"), "run finished: failure note")
    T = trackers()
    ok(T["k3"]["status"] == "blocked" and "Actions run Acme/app#99 (CI) finished: failure" == T["k3"]["note"], f"run failure -> blocked ({T['k3']['note']!r})")
    time.sleep(1.2)
    r1 = len(calls("run")); time.sleep(3.5)
    ok(len(calls("run")) == r1, f"a finished run is not polled again ({r1} run calls, unchanged after 3.5 s)")

    # green -> previous statuses back
    state(pr_state("OPEN", "SUCCESS", [{"__typename": "CheckRun", "name": "unit", "conclusion": "SUCCESS", "status": "COMPLETED"}]))
    until(lambda: note("k1", "checks green") and note("k2", "checks green"), "checks green note on both")
    T = trackers(); tg = time.time()
    ok(T["k1"]["status"] == "on track" and T["k2"]["status"] == "waiting" and T["k3"]["status"] == "blocked",
       f"checks green -> each tracker's previous status back (k1 {T['k1']['status']}, k2 {T['k2']['status']}), the run's block stays")
    # hold: backoff, stable ETag, no writes
    tj = os.path.join(home, "copilot", "trackers.json")
    mt = os.stat(tj).st_mtime_ns
    etags, bodies = set(), 0
    B0 = sessions()[2]
    ok([(a["p5"], a["p7"]) for a in B0["harnesses"][0]["accounts"]] == [(20, 40), (40, 40)] and any(d.endswith("/projects/app") for d in B0["dirs"])
       and not any(d.startswith("~/Projects/") for d in B0["dirs"]), "the instance shows the test's own accounts and projects, not this machine's")
    for i in range(10):
        st, et, j = sessions(); etags.add(et); bodies += 1
        moved = [q for q in j if q != "now" and j[q] != B0.get(q)]
        if moved:
            print("   changed since the hold began:", moved)
        time.sleep(1.2)
    ok(len(etags) == 1 and None not in etags, f"/api/sessions ETag unchanged over {bodies} polls / 12 s with no GitHub change ({len(etags)} distinct)")
    st, et2, _ = sessions(extra={"If-None-Match": next(iter(etags))})
    ok(st == 304, f"…and If-None-Match answers 304 (got {st})")
    ok(os.stat(tj).st_mtime_ns == mt, "trackers.json is not rewritten while nothing changes")
    ts = [c[0] for c in calls("graphql") if c[0] > tg]
    gaps = [round(b - a, 2) for a, b in zip(ts, ts[1:])]
    print("   graphql gaps after green:", gaps)
    hold_calls = len(ts)
    ok(hold_calls <= 8 and max(gaps) >= 2.4, f"backoff: {hold_calls} polls in the ~12 s hold (MIN-rate would be 10+), gaps reach ~MAX")
    # merged -> done polling
    state(pr_state("MERGED", "SUCCESS"))
    until(lambda: note("k1", "was merged") and note("k2", "was merged"), "merged note on both")
    ok(sessions()[1] != et2, "the control: a tracker's change does change the ETag")
    T = trackers()
    ok(T["k1"]["note"] == "PR Acme/app#7 was merged" and T["k1"]["status"] == "on track", f"merged note ({T['k1']['note']!r}, status {T['k1']['status']})")
    time.sleep(1.5)
    mine = lambda: calls("graphql") + calls("run")      # baton's PR board also calls gh (pr list, run list): not the poller
    n0 = len(mine()); time.sleep(7)
    ok(len(mine()) == n0, f"after merge and the finished run: no further gh calls (7 s, {n0} calls in all)")

    # required checks decide: a red check the base branch doesn't require is a note only; a red required one blocks
    PR8 = "Acme/app#8"
    ctx = lambda ci, gate="FAILURE": [{"__typename": "CheckRun", "name": "CI", "conclusion": ci, "status": "COMPLETED", "isRequired": True},
                                      {"__typename": "StatusContext", "context": "forge/release-gate", "state": gate, "isRequired": False}]
    state(lambda s: s["prs"].__setitem__(PR8, {"state": "OPEN", "title": "Release", "rollup": "FAILURE", "contexts": ctx("SUCCESS")}))
    seed([{"do": "track", "id": "k4", "title": "Release 8", "status": "on track", "links": {"prs": [PR8]}}])
    until(lambda: note("k4", "non-required red: forge/release-gate"), "non-required red noted")
    time.sleep(1.5); T = trackers()
    ok(T["k4"]["status"] == "on track" and not T["k4"]["blocked_by"], f"only a non-required check red: status unchanged ({T['k4']['status']})")
    ok(any("isRequired(pullRequestNumber: 8)" in c[2] for c in calls("graphql")), "isRequired asked in the same batched call")
    state(lambda s: s["prs"][PR8].update(contexts=ctx("FAILURE")))
    until(lambda: note("k4", "required checks red: CI"), "required red noted")
    T = trackers()
    ok(T["k4"]["status"] == "blocked" and T["k4"]["blocked_by"] == "github Acme/app#8", f"required check red -> blocked ({T['k4']['note']!r})")
    ok("forge/release-gate" not in T["k4"]["note"], "the red note names only the failing required checks")
    state(lambda s: s["prs"][PR8].update(contexts=ctx("SUCCESS")))
    until(lambda: note("k4", "required checks green"), "required green noted")
    ok(trackers()["k4"]["status"] == "on track", "required green again -> status back, release-gate still red")

    # an issue linked as '#N' (read as a PR): asked once, then an issue link that is not polled
    state(lambda s: s.update(issues={"Acme/app#12": {"state": "open"}}))
    seed([{"do": "track", "id": "k5", "title": "Issue 12", "status": "on track", "links": {"prs": ["Acme/app#12"]}}])
    links = lambda: trackers().get("k5", {}).get("links", {})
    until(lambda: links().get("urls") == ["https://github.com/Acme/app/issues/12"], "the link becomes an issue link")
    ok(not links().get("prs") and len(calls("issue")) == 1, f"an issue linked as a PR: put right after one look ({links()})")
    time.sleep(1); n12 = sum("number: 12)" in c[2] for c in calls("graphql")); time.sleep(3)
    ok(sum("number: 12)" in c[2] for c in calls("graphql")) == n12 and len(calls("issue")) == 1, "and it is not polled as a PR again")

elif mode == "perf":
    rounds = int(sys.argv[5]) if len(sys.argv) > 5 else 5
    init_state(); seed()
    time.sleep(3)
    c = conn(); sessions(c)
    for _ in range(30): sessions(c)
    p95s = []
    for r in range(rounds):
        L = []
        for _ in range(300):
            t = time.perf_counter(); sessions(c); L.append((time.perf_counter() - t) * 1000)
        L.sort(); p95s.append(L[int(len(L) * .95)])
        print(f"   round {r}: p50 {L[150]:.2f} ms  p95 {L[285]:.2f} ms  max {L[-1]:.2f} ms", flush=True)
    p95s.sort()
    print(f"P95 {p95s[0]:.3f}")
    ok(len(calls("graphql")) >= (2 if os.environ.get("EXPECT_POLLING") == "1" else 0), f"gh calls during the run: {len(calls())}")

print()
sys.exit(1 if fails else 0)
