#!/usr/bin/env python3
"""a prompt's identity, and when a key card for it may expire as 'answered' (live 2026-12-19 11:15-11:30): two
tokenbaton-remote tiles on the same Windows PC, one parked on Claude Code's folder-trust prompt. No hook reports a
remote pane and the scanner's prompt reader doesn't parse that prompt, so its 'needs you since' was 'now' at each scan:
a new prompt item every scan, and every key card for it expired at once as 'typed in the terminal' while the prompt sat
unchanged. A prompt is answered only when its text changes or leaves the screen, and keys typed in one pane are that
pane's alone.        python3 tests/remote-prompt-identity.py"""
import datetime, importlib.machinery, importlib.util, os, sys, tempfile, time, types

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-remote-prompt-test-")
os.environ.pop("TOKENBATON_BOARD_TEST", None)
os.environ["TOKENBATON_TMUX_SOCKET"] = "baton-remote-prompt-test-none"   # never the owner's tmux server
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
board = bw.board
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({str(detail)[:600]})" if detail and not cond else ""))
    fails += not cond


TRUST = """────────────────────────────────────────────────────────────────────────────────
 Accessing workspace:

 C:\\Users\\someone\\Desktop

 Quick safety check: Is this a project you created or one you trust? (Like your
 own code, a well-known open source project, or work from your team). If not,
 take a moment to review what's in this folder first.

 Claude Code'll be able to read, edit, and execute files here.

 Security guide

 ❯ No, exit
   Yes, I trust this folder

 Enter to confirm · Esc to cancel"""

# ══ 1. the scanner: a prompt only the screen shows keeps the time it first showed ══
SCREENS = {}
real_tmux = board.tmux
board.tmux = lambda *a: ("x" if a[0] == "list-sessions" else
                         "\n".join(f"{p}\t0.{i}\t/home/u/p\t{1000 + i}\t1:1" for i, p in enumerate(SCREENS)) if a[0] == "list-panes" else
                         SCREENS[a[a.index("-t") + 1]] if a[0] == "capture-pane" else "")
board.runs_claude = lambda pid, depth=4: True          # Claude on the other machine, through tokenbaton-remote's ssh
board.hook_states = lambda: {}                          # no hook reports a remote pane
SCREENS["%344"] = TRUST
SCREENS["%345"] = TRUST
check("the folder-trust prompt isn't one prompt_at reads (the path that had no since)", board.prompt_at(TRUST.split("\n")) is None)
a = {s.id: s for s in board.scan()}
time.sleep(1.2)
b = {s.id: s for s in board.scan()}
check("no hook, prompt on screen: needs you", a["%344"].state == "ask" and b["%344"].state == "ask", (a["%344"].state, b["%344"].state))
check("…since the time it first showed, the same at every scan", a["%344"].since is not None and a["%344"].since == b["%344"].since,
      (a["%344"].since, b["%344"].since))
SCREENS["%345"] = TRUST.replace(" ❯ No, exit\n   Yes, I trust this folder\n\n Enter to confirm · Esc to cancel", "") + \
    "\n\n❯ \n────\n  ? for shortcuts"                    # %345 answered: its input box is back
c = {s.id: s for s in board.scan()}
check("typing in %345 (its prompt answered): %344's since doesn't move", c["%344"].since == a["%344"].since and c["%344"].state == "ask",
      (c["%344"].since, a["%344"].since))
check("…and %345 is off its prompt", c["%345"].state != "ask", c["%345"].state)
SCREENS["%345"] = TRUST
time.sleep(1.2)
d = {s.id: s for s in board.scan()}
check("a new prompt on %345 later is a new one (its own time)", d["%345"].since > a["%345"].since, (d["%345"].since, a["%345"].since))
board.tmux = real_tmux

# ══ 2. the decision store: a key card lives while its prompt is on screen, word for word ══
lines = TRUST.split("\n")


def SS(pid, since, body=lines, state="ask"):
    return types.SimpleNamespace(id=pid, state=state, since=datetime.datetime.fromtimestamp(since) if since else None, draft="",
                                 title="Resume remote desktop session", body=list(body), suggest="")


now = time.time()
s344, s345 = SS("%344", now - 60), SS("%345", now - 50)
bw._cache = [s344, s345]
bw.sessions = lambda fresh=False: bw._cache
bw.find = lambda pid: next((s for s in bw._cache if s.id == pid), None)
bw.session_peek = lambda pid, max_age=10.0: bw.find(pid)
keys = []
bw.board.tmux = lambda *a: keys.append(a) or ""
bw.kick = lambda pid: None
os.makedirs(bw.COP_DIR, exist_ok=True)
bw.dec_panes_gone = lambda pids: set()


def turn(t, acts):
    for i, c in enumerate(acts):
        c.setdefault("cid", f"{int(t * 1000) % 10 ** 9:x}.{i}")
    bw.dec_raise_turn(t, acts)
    bw.cop_log(ev="turn", t=t, msg="m", answer="a", actions=acts)
    return acts


def sync(t):
    bw._dec_cache["key"] = None
    bw.dec_prompts_sync(bw._cache, now=t)


def status(iid):
    return bw.ds().get(iid)["status"]


def prompts(pid):
    return [it for it in bw.ds().recent(now - 3600) if it["kind"] == "prompt" and it["session"] == pid]


sync(now)
p344 = bw.ds().get("%344")
check("both prompts are items", p344 and bw.ds().get("%345") and p344["status"] == "pending")
kc = turn(now + 1, [{"do": "key", "to": "%344", "key": "Escape", "why": "cancel the duplicate's trust prompt"}])[0]
kc5 = turn(now + 1, [{"do": "key", "to": "%345", "key": "Enter", "why": "trust the folder"}])[0]
check("a key card for each pane, pending", status(kc["item"]) == "pending" and status(kc5["item"]) == "pending")

# the old failure: a since that moves at every scan (None: 'now'; or a scanner that lost its first-seen time)
for i, sv in enumerate((None, now + 5, None, now + 9)):
    s344.since = datetime.datetime.fromtimestamp(sv) if sv else None
    sync(now + 3 + 2 * i)
check("an unchanged prompt whose since moves at every scan: its key card stays pending", status(kc["item"]) == "pending",
      (bw.ds().get(kc["item"])["status"], bw.ds().get(kc["item"])["reason"]))
check("…its prompt item stays the open one", status(p344["id"]) == "pending", bw.ds().get(p344["id"]))
check("…and no new prompt item is raised for it", len(prompts("%344")) == 1, [x["id"] for x in prompts("%344")])

# the owner types in %345: its prompt is answered there, %344's isn't
real_sub = bw.subprocess
bw.subprocess = types.SimpleNamespace(run=lambda cmd, **kw: keys.append(tuple(cmd)) or types.SimpleNamespace(returncode=0, stdout="", stderr=""))
try:
    bw.term_input("%345", [{"key": "Enter"}])                 # the owner's key in %345's terminal tile
finally:
    bw.subprocess = real_sub
check("keys typed in %345's tile go to %345 only", keys and all(k[k.index("-t") + 1] == "%345" for k in keys if "-t" in k), keys)
s345.state, s345.since = "idle", datetime.datetime.fromtimestamp(now + 12 - bw.DEC_PROMPT_GONE_S - 1)
s344.since = None
sync(now + 12)
check("typing in %345 answers %345's prompt ('typed in the terminal')", status(bw.ds().get("%345")["id"]) == "resolved"
      and bw.ds().get("%345")["how"] == "typed in the terminal", bw.ds().get("%345"))
check("…and expires %345's key card", status(kc5["item"]) == "expired", bw.ds().get(kc5["item"]))
check("typing in %345 never expires %344's key card (same host, same conversation)", status(kc["item"]) == "pending",
      (bw.ds().get(kc["item"])["status"], bw.ds().get(kc["item"])["reason"]))
check("…nor answers %344's prompt", status(p344["id"]) == "pending", bw.ds().get(p344["id"]))
check("the tray keeps %344's key card", any(x["id"] == kc["item"] for x in bw.decisions_build()["items"]))

# the prompt's text changes on %344 (the trust prompt answered, another prompt in its place): answered
s344.body = ["Do you want to run this command?", " ❯ 1. Yes", "   2. No"]
s344.since = datetime.datetime.fromtimestamp(now + 20)
sync(now + 20)
check("a changed prompt text: the old prompt is answered ('typed in the terminal')", status(p344["id"]) == "resolved", bw.ds().get(p344["id"]))
check("…and its key card expires, saying how", status(kc["item"]) == "expired" and "typed in the terminal" in bw.ds().get(kc["item"])["reason"],
      bw.ds().get(kc["item"]))
check("…and the new prompt is a new item", any(x["status"] == "pending" for x in prompts("%344")), [(x["id"], x["status"]) for x in prompts("%344")])

# a prompt that leaves the screen (the input box back) is answered too
kc2 = turn(now + 21, [{"do": "key", "to": "%344", "key": "1", "why": "yes"}])[0]
s344.state, s344.since = "idle", datetime.datetime.fromtimestamp(now + 30 - bw.DEC_PROMPT_GONE_S - 1)
sync(now + 30)
check("a prompt gone from the screen: its key card expires", status(kc2["item"]) == "expired", bw.ds().get(kc2["item"]))

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
