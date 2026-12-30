#!/usr/bin/env python3
"""e2e.sh's driver: e2e.py <base url> <test home> <tmux socket> <transcript dir> <work dir> [shotdir]"""
import json, os, re, subprocess, sys, time, urllib.request

base, home, sock, tr, out, shots = (sys.argv[1:] + [""])[:6]
if sock in ("", "default") or any(f":{p}" in base for p in (7461, 7465, 7471)):
    sys.exit("never the real baton")
HERE = os.path.dirname(os.path.realpath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
CHOICE = """I stopped the parser 9 upgrade: part of the regression can't be fixed with a wrapper. Nothing was committed.

The owner can choose one of these:
- **(a)** Allow that one override; I'll open the PR into develop and set it to merge on green.
- **(b)** Keep the advisory accepted for now and wait for a version that fixes this.
- **(c)** Approve patching parser 9's internals (much bigger, and riskier).

I recommend (a).

The worktree is clean, with nothing pushed."""
PLAIN = "Merged as 9c1f2ab. The strip remembers its state per browser. All suites pass."
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("PASS  " if cond else "FAIL  ") + name + (f"  · {str(detail)[:3000]}" if detail != "" and not cond else ""), flush=True)
    fails += not cond
    return cond


def wait(fn, secs, every=0.5):
    end = time.time() + secs
    while time.time() < end:
        try:
            v = fn()
        except (OSError, ValueError):
            v = None
        if v:
            return v
        time.sleep(every)
    return None


def keep(log):
    """the pictures in a page's log go to the shot directory"""
    import base64
    d = {}
    for m in filter(None, (re.match(r"SHOTB64:([\w-]+):(\S+)", l) for l in log if shots)):
        d[m[1]] = d.get(m[1], "") + m[2]
    for k, v in d.items():
        os.makedirs(shots, exist_ok=True)
        open(f"{shots}/{k}.png", "wb").write(base64.b64decode(v))


tmux = lambda *a: subprocess.run(["tmux", "-L", sock, *a], capture_output=True, text=True).stdout.strip()
wait(lambda: os.path.getsize(f"{home}/board-web.token"), 40)
TOK = open(f"{home}/board-web.token").read().strip()


def api(path, body=None):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "X-Board": "1", "Cookie": f"bt={TOK}", "Origin": base})
    return json.loads(urllib.request.urlopen(req, timeout=15).read() or b"{}")


def calls():
    """what the stand-in copilot was asked: [(time, the message itself)]"""
    try:
        return [(d["t"], d["prompt"]) for d in map(json.loads, open(f"{home}/cop-calls.jsonl"))]
    except OSError:
        return []


tray = lambda: [x for x in api("/api/decisions")["items"] if x["kind"] == "choice"]
wait(lambda: api("/api/sessions"), 40)
proj = os.path.join(out, "shop")
os.makedirs(proj)
P = {}
for k, label in (("a", "launch plan"), ("b", "tile strip")):
    sid = f"11111111-2222-4333-8444-0000000c00{ord(k):x}"
    open(f"{out}/reply-{k}", "w").write(CHOICE if k == "a" else PLAIN)
    P[k] = tmux("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "test", "-c", proj, "-e", f"FAKE_SID={sid}", "-e", f"FAKE_TR={tr}/{sid}.jsonl",
                "-e", f"FAKE_REPLY={out}/reply-{k}", "-e", "FAKE_BUSY=5", f"python3 {HERE}/fake-session.py")
json.dump(list(P.values()), open(f"{home}/test-own-panes.json", "w"))
wait(lambda: {s["id"] for s in api("/api/sessions")["sessions"] if s["state"] == "idle"} >= set(P.values()), 30)
for k, label in (("a", "launch plan"), ("b", "tile strip")):
    api("/api/meta", {"id": P[k], "label": label, "group": "shop"})
key = api("/api/copilot/project", {"op": "open", "rule": proj, "name": "Shop"})
hm = lambda d: time.strftime("%H:%M", time.localtime(time.time() + d))
st = api("/api/copilot/auto/settings", {"quiet_from": hm(-7200), "quiet_to": hm(7200)})["settings"]
check("it is quiet hours now, and automatic updates are on", st["wake"] and not st["paused"] and api("/api/copilot/auto")["settings"]["quiet_from"] == hm(-7200), st)
time.sleep(4)                                      # the monitor has seen both at rest
n0 = len(calls())


def turn(k, line="go on"):
    tmux("send-keys", "-t", P[k], "-l", line)
    tmux("send-keys", "-t", P[k], "Enter")


t0 = time.time()
turn("a")
it = wait(lambda: tray(), 30)
check("the choice reaches the tray by itself", it and it[0]["to"] == P["a"] and it[0]["rec"] == "a" and len(it[0]["options"]) == 3, it)
w = wait(lambda: [c for c in calls()[n0:] if "CHOICE FOR THE USER" in c[1]], 30)
check("its project copilot is woken at once, in quiet hours", w and w[0][0] - t0 < 25 and "project copilot Shop" in w[0][1], w and (w[0][0] - t0, w[0][1][:300]))
check("…its snapshot says the decision is pending, with the options", w and re.search(r"launch plan\" \[shop\] your move, PENDING OWNER DECISION", w[0][1])
      and "(a) Allow that one override" in w[0][1], w and w[0][1][-1500:])
check("…with the turn end itself in the same update", w and "finished its turn" in w[0][1].rpartition("BATON WAKE")[2], w and w[0][1][-900:])
t1 = time.time()
turn("b")
# the owner presses a key in that session's tile: the item stays, and says the copilot leaves it to them (page.mjs)
api("/api/input", {"id": P["a"], "keys": [{"key": "BSpace"}]})
check("the item stays and is marked while the owner is in the session", wait(lambda: tray() and tray()[0].get("here"), 10), tray())

# the page, at both widths at once, while the plain turn end waits out its minute
nice = ["nice", "-n19", "ionice", "-c3"]
run = nice if os.environ.get("LOCAL") == "1" else ["timeout", "300", "tests/on-runner", *nice]
if run is not nice:
    subprocess.run(["tests/on-runner", "--sync-only"], cwd=REPO, capture_output=True, timeout=200)
    run = ["timeout", "200", "tests/on-runner", "--no-sync", *nice]
pages = {W: subprocess.Popen([*run, "env", f"BATON_TEST_TOKEN={TOK}", "node", "tests/ownerchoice/page.mjs", base, str(W), P["a"]], cwd=REPO,
                             stdout=open(f"{out}/page-{W}", "w"), stderr=subprocess.STDOUT) for W in ((390, 1440) if os.environ.get("PAGE") != "0" else ())}       # PAGE=0: the server's part only
w = wait(lambda: [c for c in calls() if "Merged as 9c1f2ab" in c[1].rpartition("BATON WAKE")[2]], 100)
check("a plain turn end wakes it within about a minute, in quiet hours", w and w[0][0] - t1 < 90,
      w and w[0][0] - t1 or {"calls": [c[1].rpartition("BATON WAKE")[2][:300] for c in calls()], "auto": {k: v for k, v in api("/api/copilot/auto").items() if k in ("waiting", "seq")},
                             "events": [l.strip() for l in open(f"{home}/board-events.jsonl")][-6:], "queue": open(f"{home}/copilot/wakeq.json").read()[-600:]})
check("…and puts nothing in the tray", [x["to"] for x in tray()] == [P["a"]], tray())
for W, p in pages.items():
    rc = p.wait()
    log = open(f"{out}/page-{W}").read().splitlines()
    print("\n".join(l for l in log if not l.startswith("SHOTB64:")))
    check(f"the page at {W} px", rc == 0, rc)
    if shots:
        import base64
        d = {}
        for l in log:
            m = re.match(r"SHOTB64:([\w-]+):(\S+)", l)
            if m:
                d[m[1]] = d.get(m[1], "") + m[2]
        os.makedirs(shots, exist_ok=True)
        for k, v in d.items():
            open(f"{shots}/{k}.png", "wb").write(base64.b64decode(v))
open(f"{out}/reply-a", "w").write("Done: the PR is open.")
turn("a", "Option (a), go.")
check("the owner's reply in the session takes it out of the tray", wait(lambda: not tray(), 30), tray())

# the owner is in the session (the reply box) when it puts a decision: nothing until they have been away for the 15 minutes
# (here 27 s: every wait is scaled), then one item and one wake, however often the session ends its turn
time.sleep(6)
SCALE = 0.03
api("/api/copilot/auto/settings", {"scale": SCALE})
AGAIN = "Which page do you want?\n- **(a)** The blue one.\n- **(b)** The green one.\n\nI recommend (b)."
open(f"{out}/reply-a", "w").write(AGAIN)
last = lambda c: c[1].rpartition("BATON WAKE")[2]
asks = lambda: [c for c in calls()[n1:] if "The blue one" in last(c)]
n1, t2 = len(calls()), time.time()
api("/api/send", {"id": P["a"], "text": "show me the pages", "queue": 1})
wait(lambda: AGAIN[-20:] in open(f"{tr}/11111111-2222-4333-8444-0000000c00{ord('a'):x}.jsonl").read().replace("\\n", "\n"), 25)
time.sleep(5)
turn("b")                                          # another session's plain turn end wakes the copilot: what does it read?
w = wait(lambda: [c for c in calls()[n1:] if "Merged as 9c1f2ab" in last(c)], 15)
check("the copilot's snapshot says 'owner is in this session'", w and re.search(r"launch plan\" (\[shop\] )?your move, owner is in this session", w[0][1]), w and w[0][1][-2500:])
check("…and nothing of a pending decision", w and not re.search(r"launch plan\".*PENDING OWNER DECISION|PENDING OWNER DECISION since", w[0][1]))
if time.time() - t2 < 900 * SCALE:
    check("no tray item and no wake while they are there", not tray() and not asks(), (tray(), asks()))
it = wait(tray, 40)
check("they left: the item comes, after the wait", it and time.time() - t2 >= 900 * SCALE - 1 and it[0]["rec"] == "b" and not it[0].get("here"), (time.time() - t2, it))
check("…with a wake", wait(asks, 15), calls()[n1:])
for _ in range(2):
    turn("a", "<task-notification>the job reported</task-notification>")
    time.sleep(10)
check("two more turn ends with the same decision: still one wake, one item", len(asks()) == 1 and len(tray()) == 1, ([last(c)[:400] for c in asks()], tray()))

# the owner taps an option in the tray (tap.mjs): typed into the session once, as their reply, and the item is closed with it.
# Numbered options go as their number, lettered ones as their text
LONG = "Ship the smaller change today behind the switch, keep the old path for one release, and compare both on the nightly run before anything is removed from src/billing/reconciliation/adapters/legacy_statement_importer_v2.py"
TAPS = {390: (f"Which way do you want?\n1. {LONG}.\n2. Wait for Monday.\n3. Drop it.\n\nI recommend 1.", 1, "2"),
        1440: (f"Which way do you want it?\n- **(a)** {LONG}.\n- **(b)** Wait for Monday.\n- **(c)** Drop it.\n\nI recommend (a).", 0, f"(a) {LONG}.")}
trf = f"{tr}/11111111-2222-4333-8444-0000000c00{ord('a'):x}.jsonl"
yours = lambda: [d["message"]["content"][0]["text"] for d in map(json.loads, open(trf)) if d["type"] == "user"]
for W, (text, opt, want) in TAPS.items() if os.environ.get("PAGE") != "0" else ():
    time.sleep(3)
    open(f"{out}/reply-a", "w").write(text)
    turn("a")
    it = wait(lambda: [x for x in tray() if len(x["options"]) == 3], 60)
    check(f"{W} px: a new choice is in the tray", it, tray())
    open(f"{out}/reply-a", "w").write("Done: on it.")
    n = len(yours())
    p = subprocess.run([*run, "env", f"BATON_TEST_TOKEN={TOK}", "node", "tests/ownerchoice/tap.mjs", base, str(W), P["a"], str(opt)], cwd=REPO, capture_output=True, text=True)
    log = p.stdout.splitlines()
    print("\n".join(l for l in log if not l.startswith("SHOTB64:")))
    check(f"tapping at {W} px", p.returncode == 0, p.stderr[-600:])
    check(f"{W} px: the session got exactly that option, once", yours()[n:] == [want], yours()[n:])
    check(f"{W} px: nothing waits in the tray", not tray(), tray())
    if shots:
        import base64
        d = {}
        for l in log:
            m = re.match(r"SHOTB64:([\w-]+):(\S+)", l)
            if m:
                d[m[1]] = d.get(m[1], "") + m[2]
        for k, v in d.items():
            open(f"{shots}/{k}.png", "wb").write(base64.b64decode(v))
# a message without options shows its own last lines, a yes or no its two buttons and the recommendation (owner 2026-12-28)
CARDS = {"text": ("1. PR open: #12 asks each new signup once, in a dismissible dashboard banner.\n2. Tests: the new tests passed. One unrelated metrics test failed, and full CI has not run.\n3. **Your call:** nothing is merged, deployed or emailed, and the switch (`ASK_NEW_SIGNUPS_ONCE_ENABLED`) is off; turning it on needs a migration.", 0),
         "yes": ("**Your decision: can the page add one manual publishing job to CI?** I recommend yes, because it only runs when someone starts it.", 2)}
for kind, (text, n) in CARDS.items() if os.environ.get("PAGE") != "0" else ():
    time.sleep(3)
    open(f"{out}/reply-a", "w").write(text)
    old = {x["id"] for x in tray()}
    turn("a")
    if not n:                                      # no options in it: 'Preparing choices' first, its own words only after a minute (owner 2026-12-30)
        it = wait(lambda: [x for x in tray() if x["id"] not in old], 60, 0.2)
        t3 = time.time()
        check("prep: from the first moment it says choices are being prepared, and nothing of the message", it and it[0].get("prep") and "text" not in it[0] and "merged" not in json.dumps(it), it)
        ps = {W: subprocess.Popen([*run, "env", f"BATON_TEST_TOKEN={TOK}", "node", "tests/ownerchoice/card.mjs", base, str(W), "prep"], cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for W in (390, 1440)}
        for W, p in ps.items():
            log = p.communicate()[0].splitlines()
            print("\n".join(l for l in log if not l.startswith("SHOTB64:")))
            check(f"the prep card at {W} px", p.returncode == 0, p.returncode)
            keep(log)
        it = wait(lambda: [x for x in tray() if x.get("text")], 90, 0.2)
        check("no ask came: its own words show after a minute", it and 50 < time.time() - t3 < 70, (time.time() - t3, tray()))
    it = wait(lambda: [x for x in tray() if len(x["options"]) == n and (n or x.get("text"))], 60)
    check(f"{kind}: the card is in the tray", it, tray())
    ps = {W: subprocess.Popen([*run, "env", f"BATON_TEST_TOKEN={TOK}", "node", "tests/ownerchoice/card.mjs", base, str(W), kind], cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for W in (390, 1440)}
    for W, p in ps.items():
        log = p.communicate()[0].splitlines()
        print("\n".join(l for l in log if not l.startswith("SHOTB64:")))
        check(f"the {kind} card at {W} px", p.returncode == 0, p.returncode)
        if shots:
            import base64
            d = {}
            for l in log:
                m = re.match(r"SHOTB64:([\w-]+):(\S+)", l)
                if m:
                    d[m[1]] = d.get(m[1], "") + m[2]
            for k, v in d.items():
                open(f"{shots}/{k}.png", "wb").write(base64.b64decode(v))
# two questions with no options written out: a block of buttons each, answered in one reply (many.mjs; owner 2026-12-30, ledger a1163)
MANY = "The sweep is done.\n\nQuestions for you:\n1. Can I close the 6 finished tickets, plus 2 leftovers they cover? The shop can't prove them until they're switched on or published, and those steps mostly have their own tickets.\n2. Can I start work on the 4 that don't build? Most are labelled as done, so the sweep skips them. I'd leave out #21, which waits on #22."
for W, want in ((390, "1. Yes; 2. No"), (1440, "1. No; 2. Yes")) if os.environ.get("PAGE") != "0" else ():
    time.sleep(3)
    open(f"{out}/reply-a", "w").write(MANY)
    old = {x["id"] for x in tray()}
    turn("a")
    it = wait(lambda: [x for x in tray() if x["id"] not in old], 60, 0.2)
    check(f"{W} px: from the first moment both questions have their options", it and [[o[1] for o in q["options"]] for q in it[0].get("qs", [])] == [["Yes", "No"]] * 2 and "text" not in it[0], it)
    open(f"{out}/reply-a", "w").write("Done: on it.")
    n = len(yours())
    p = subprocess.run([*run, "env", f"BATON_TEST_TOKEN={TOK}", "node", "tests/ownerchoice/many.mjs", base, str(W), want], cwd=REPO, capture_output=True, text=True)
    log = p.stdout.splitlines()
    print("\n".join(l for l in log if not l.startswith("SHOTB64:")))
    check(f"answering both at {W} px", p.returncode == 0, p.stderr[-600:])
    keep(log)
    check(f"{W} px: the session got both answers in one reply, once", yours()[n:] == [want], yours()[n:])
    check(f"{W} px: nothing waits in the tray", not tray(), tray())
sys.exit(1 if fails else 0)
