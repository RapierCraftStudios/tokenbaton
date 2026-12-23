#!/usr/bin/env python3
"""tests/learned-live/e2e.py <base url> <test home> <unit>   (driven by e2e.sh): a learned card runs by itself on an
instance started like live, with live-shaped settings and the real cards live held from 2026-12-11 19:28"""
import base64, datetime, http.client, json, os, subprocess, sys, time, urllib.parse

base, home, unit = sys.argv[1:4]

if any(f":{p}" in base for p in (7461, 7462, 7464, 7465, 7467, 7468, 7471, 7497, 7537)):
    sys.exit("never the real baton")
u = urllib.parse.urlparse(base)
tok = open(os.path.join(home, "board-web.token")).read().strip()
H = {"Cookie": f"bt={tok}", "X-Board": "1", "Content-Type": "application/json", "Origin": base}
COP = os.path.join(home, "copilot")
fails = []
CLS = "send instruction · Homepage"


def ok(c, msg):
    print(("PASS " if c else "FAIL ") + msg, flush=True)
    if not c:
        fails.append(msg)


def conn():
    return http.client.HTTPConnection(u.hostname, u.port, timeout=60)


def req(method, path, body=None, c=None):
    for attempt in range(5):
        try:
            c = conn() if attempt or c is None else c
            c.request(method, path, body=json.dumps(body) if body is not None else None, headers=H)
            r = c.getresponse(); b = r.read(); break
        except (OSError, http.client.HTTPException):
            if attempt == 4:
                raise
            time.sleep(0.5)
    return r.status, b


def get(path, c=None):
    st, b = req("GET", path, c=c)
    return json.loads(b) if st == 200 and b else None


def post(path, body):
    st, b = req("POST", path, body)
    try:
        return st, json.loads(b)
    except ValueError:
        return st, {"raw": b.decode(errors="replace")}


def wait(fn, s=25):
    end = time.time() + s
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.25)
    return None


typed = lambda pid: open(os.path.join(home, "launched", pid.lstrip("%") + ".typed")).read() if os.path.exists(os.path.join(home, "launched", pid.lstrip("%") + ".typed")) else ""
def aa():
    return get("/api/copilot/aa") or {}


def cls_row(name=CLS):
    return next((r for r in (aa().get("learned") or {}).get("classes", []) if r["cls"] == name), None)


def stamp():
    return ((get("/api/sessions") or {}).get("copauto") or {}).get("learn") or {}


def turn(cards, text="go"):
    m = f"[sflow:{base64.b64encode(json.dumps(cards).encode()).decode()}] {text}"
    c = conn(); c.request("POST", "/api/copilot", body=json.dumps({"msg": m}), headers=H)
    r = c.getresponse(); b = r.read().decode(); c.close()
    evs = []
    for line in b.splitlines():
        line = line[5:].strip() if line.startswith("data:") else line.strip()
        try:
            evs.append(json.loads(line))
        except ValueError:
            pass
    return r.status, evs


def tray():
    return (get("/api/decisions") or {}).get("items", [])


def tray_item(text):
    return next((i for i in tray() if i["kind"] == "approval" and i["card"].get("text") == text), None)


def feed_card(text):
    for w in (get("/api/copilot/auto") or {}).get("wakes", [])[::-1]:
        for i, c in enumerate(w.get("actions", [])):
            if c.get("text") == text:
                return w, i, c
    return None




def journal():
    return subprocess.run(["journalctl", "--user", "-u", unit, "--no-pager", "-o", "cat", "--since", T0], capture_output=True, text=True).stdout


T0 = time.strftime("%Y-%m-%d %H:%M:%S")              # this run only (the unit keeps its journal across runs)
for _ in range(60):
    if get("/api/sessions"):
        break
    time.sleep(0.5)

print("== live-shaped settings: real undo window, quiet hours configured (not now), live's standing classes")
nowd = datetime.datetime.now()
qf, qt = ((nowd + datetime.timedelta(hours=h)).strftime("%H:%M") for h in (2, 3))
st, r = post("/api/copilot/auto/settings", {"wake": True, "paused": False, "quiet_from": qf, "quiet_to": qt,
                                            "classes": {"status": True, "continue": True, "label": True, "archive": True}})
S = (get("/api/copilot/auto") or {}).get("settings", {})
ok(S.get("quiet_from") == qf and not S.get("scale", 1) != 1, f"quiet hours {qf}-{qt}, no scale ({S.get('quiet_from')}, scale {S.get('scale', 1)})")

print("== a session in group Homepage (stand-in Claude), and a learned class from history on disk")
os.makedirs(os.path.join(home, "work"), exist_ok=True)
st, r = post("/api/new", {"dir": os.path.join(home, "work"), "name": "Homepage header redesign", "group": "Homepage", "prompt": "hi",
                          "tmux": "test", "cop": {"why": "e2e", "user": "e2e"}})
A = r.get("id", "")
ok(st == 200 and A.startswith("%"), f"session started ({A})")
ok(wait(lambda: any(s["id"] == A and s["state"] == "idle" for s in get("/api/sessions")["sessions"]), 60), "it is idle at its prompt")
now = time.time()
with open(os.path.join(COP, "log.jsonl"), "a") as f:
    for i in range(12):
        f.write(json.dumps({"t": now - 7200 + i * 60, "ev": "approve", "card": {"do": "send", "to": A, "text": f"tighten the hero spacing, pass {i}", "why": f"h{i}"}, "grp": "Homepage"}) + "\n")
r1 = wait(lambda: (lambda r: r if r and r["on"] else None)(cls_row()), 30)
ok(r1 and r1["n"] == 12, f"'{CLS}' is learned from the log on disk ({r1 and (r1['as-is'], r1['n'])})")

# the real cards live held (copilot log, 2026-12-11 19:53 and 12-11 20:37), and a real merge to main that must stay
REAL = ["Copilot call (owner delegated AlterLab UI approvals): fix the three layout bugs from your report as one PR to staging "
        "(don't merge it yet), in its own worktree off origin/staging.",
        "Copilot call (owner delegated AlterLab UI approvals). One PR off the latest origin/staging, in your own worktree, fixing: "
        "1. /batch-scraping layout shift 0.097 at 390px: reserve the space so CLS < 0.01. Merge to staging once the web tests are green.",
        # the ruled-out list of live's 2026-12-12 12:54 card (c:8e8009e5bc), which held it on 'merge to main'; that card
        # also watches a production deploy, so the production/deploy rules still hold it by design (not this one)
        "Start a background monitor, for up to 6 h, that polls the next staging CI run every 2 min. When that run finishes, report in 3 lines: (1) its conclusion and duration; (2) whether any job that your "
        "audit fixed (#44118, #44121, #44156) failed or flaked; (3) if it failed, the root cause and a fix-PR plan, without "
        "merging anything. Don't push, merge or trigger runs yourself."]
MAIN = "merge the header PR into origin/main"
print("== the copilot proposes them; nobody answers (no page open)")
t_turn = time.time()
st, evs = turn([{"do": "send", "to": A, "text": REAL[0], "why": "the layout fixes are approved"},
                {"do": "send", "to": A, "text": REAL[1], "why": "#44149 merged to staging; the layout fixes are next"},
                {"do": "send", "to": A, "text": REAL[2], "why": "Last tracker stage needs someone to check the CI run"},
                {"do": "send", "to": A, "text": MAIN, "why": "ship it"}])
aas = [e for e in evs if e.get("t") == "aa"]
byi = {e["i"]: e["aa"] for e in aas}
ok(st == 200 and len(byi) == len(REAL) + 1, f"{len(REAL) + 1} cards, each decided ({len(byi)})")
for i in range(len(REAL)):
    a = byi.get(i) or {}
    ok(a.get("decision") == "approve" and a.get("rule") == "learned" and a.get("wait") == 60, f"real card {i}: learned approve, 60 s window ({a.get('decision')}, {a.get('rule')}, {a.get('wait')}, {a.get('reason')})")
a = byi.get(len(REAL)) or {}
ok(a.get("decision") == "ask" and a.get("rule") == "merge to main", f"the merge to main asks ({a.get('reason')})")

print("== the sweep takes them after the page window (90 s), baton runs them 60 s later")
ok(wait(lambda: all(tray_item(t) and tray_item(t).get("retired") for t in REAL), 130), "all leave the tray with a learned note")
print(f"   taken {time.time() - t_turn:.0f} s after the turn")
# the first one makes the session busy: those held for that wait until it is free, each with a new 60 s undo window
ok(wait(lambda: all(t in typed(A) for t in REAL), 300), "and the session got every text (run by baton, nobody clicked)")
ok(all(typed(A).count(t) == 1 for t in REAL), "each of them once")
print(f"   run {time.time() - t_turn:.0f} s after the turn")
ok(time.time() - t_turn >= 140, "not before the undo window (>= 90 + 60 s)")
ok(MAIN not in typed(A) and tray_item(MAIN) and not tray_item(MAIN).get("retired"), "the merge to main is still in the tray, not run")
J = journal()
ticks = [l for l in J.splitlines() if l.startswith("learner sweep:")]
ok(any(" run " in l and "send instruction · Homepage" in l for l in ticks), "journal: a sweep tick line with the run")
ok(any("held" in l and "merge to main" in l for l in ticks), "journal: the tick line names the held card and why")
runl = lambda: [l for l in journal().splitlines() if l.startswith("auto-approve: learned send " + A) and ": done: sent" in l]
runs = wait(lambda: (lambda r: r if len(r) >= len(REAL) else None)(runl()), 15) or runl()
ok(len(runs) == len(REAL), f"journal: one run line per card ({len(runs)})")
for l in (ticks[-3:] + runs):
    print("   |", l[:220])
print("\nall passed" if not fails else f"\n{len(fails)} FAILED: " + "; ".join(fails))
sys.exit(1 if fails else 0)
