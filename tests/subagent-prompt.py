#!/usr/bin/env python3
"""prompts on screen, wherever they come from (tests/fixtures/panes/prompt-*.ansi):
   a permission prompt raised by a background sub-agent ('Bash command · from the general-purpose agent') is
   'needs you' with its options, even when the hook says idle (its turn is long over) or busy; key cards reach it;
   a selection prompt's highlighted option is never read as text in the reply box; and the check costs no time.
   python3 tests/subagent-prompt.py"""
import datetime, importlib.machinery, importlib.util, os, sys, tempfile, time

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-subprompt-test-")    # never the real state dir
os.environ.pop("TOKENBATON_BOARD_TEST", None)
HERE = os.path.dirname(os.path.realpath(__file__))
FIX = os.path.join(HERE, "fixtures", "panes")
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
board = bw.board
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


SCREENS, HOOKS, SENT = {}, {}, []


def fake_tmux(*a):
    if a[0] == "list-sessions":
        return "x"
    if a[0] == "list-panes":
        return "\n".join(f"{p}\t0.{i}\t/home/u/p\t{1000 + i}\t1:1" for i, p in enumerate(SCREENS))
    if a[0] == "capture-pane":
        return SCREENS[a[a.index("-t") + 1]]
    if a[0] == "send-keys":
        SENT.append(a)
    return ""


board.tmux = fake_tmux
board.runs_claude = lambda pid, depth=4: True
board.hook_states = lambda: dict(HOOKS)
bw._bg_where = lambda *a, **k: ([], "")          # no transcripts here
bw.claude_proc = lambda *a, **k: ("", "")
fx = {n: open(os.path.join(FIX, f"prompt-{n}.ansi")).read() for n in ("main", "subagent", "question", "none")}
p148 = open(os.path.join(FIX, "pane148.ansi")).read()


def look(text, hook=None):
    SCREENS.clear(); HOOKS.clear()
    SCREENS["%1"] = text
    if hook:
        HOOKS["%1"] = (hook, datetime.datetime.now() - datetime.timedelta(minutes=3))
    s = board.scan()[0]
    bw._with_job(s)
    return s


# (1) the sub-agent's prompt: needs you, whatever the hook says
for hook in (None, "idle", "busy", "ask"):
    s = look(fx["subagent"], hook)
    check(f"sub-agent prompt, hook {hook}: needs you", s.state == "ask", (s.state, getattr(s, "job", "")))
s = look(fx["subagent"], "idle")
check("…not 'waiting on its own job'", not s.job, s.job)
check("…the agent that raised it is known", s.ask_from == "general-purpose", s.ask_from)
check("…its options are parsed", bw.options(s) == [("1", "Yes"), ("2", "Yes, and don't ask again for npm test commands in /home/u/p"), ("3", "No")],
      bw.options(s))
check("…the reply box is empty, not '1. Yes'", s.draft == "" and s.suggest == "", (s.draft, s.suggest))
check("…the header is in what baton shows", any("from the general-purpose agent" in l for l in s.body), s.body[-12:])
check("…the footer isn't", not any("esc to cancel" in l for l in s.body))
t0 = s.since
time.sleep(0.01)
check("…'needs you since' holds from the first look", look(fx["subagent"], "idle").since == t0)
d = bw.ser(s, {}, {})
check("…the page gets ask_from", d["ask_from"] == "general-purpose" and d["state"] == "ask", d)

# (2) the main conversation's prompt and a question with several options
s = look(fx["main"], "ask")
check("main-agent prompt: needs you", s.state == "ask" and s.ask_from == "", (s.state, s.ask_from))
check("…options parsed", [k for k, _ in bw.options(s)] == ["1", "2", "3"], bw.options(s))
check("…reply box empty", s.draft == "", s.draft)
s = look(fx["main"], "idle")
check("main-agent prompt with a stale 'idle' hook: needs you", s.state == "ask", s.state)
s = look(fx["question"], "ask")
check("multiple-option question: needs you", s.state == "ask")
check("…all four options, descriptions not taken for options", [k for k, _ in bw.options(s)] == ["1", "2", "3", "4"]
      and bw.options(s)[0][1] == "Staging", bw.options(s))
check("…reply box empty", s.draft == "", s.draft)
s = look(fx["question"])
check("multiple-option question without a hook: needs you", s.state == "ask", s.state)

# (3) no prompt: an old answered option and a quoted question above the input box don't count
s = look(fx["none"], "idle")
check("no prompt: your move", s.state == "idle", s.state)
check("…the typed draft is still the reply box", s.draft == "ship it to staging", s.draft)
check("…prompt_at sees none", board.prompt_at([l.rstrip() for l in board.unlink(fx["none"].split("\n"))]) is None)
s = look(p148, "busy")
check("a working session stays working", s.state == "busy", s.state)
s = look(fx["subagent"].replace("esc to cancel", "").replace("Do you want to proceed?", ""), "idle")
check("a numbered list with no question or prompt footer isn't a prompt", s.state != "ask", s.state)

# a reply typed into the input box that starts "1. …", under a transcript that quotes a prompt: the box, not a prompt
for hook in (None, "idle"):
    s = look(open(os.path.join(FIX, "prompt-typed.ansi")).read(), hook)
    check(f"a typed '1. …' reply in the input box (hook {hook}) isn't a prompt", s.state == "idle" and bw.options(s) == [], (s.state, bw.options(s)))
    check(f"…and it is the reply box text (hook {hook})", s.draft == "1. ship it after the rebase", repr(s.draft))

# a reply of several numbered lines typed into the box ("❯ 1. merge it" / "  2. then deploy": the box's rule is above
# its ❯ line, not under it), with an old answered "❯ 1. Yes" and a question in the transcript above
multi = open(os.path.join(FIX, "prompt-typed-multiline.ansi")).read()
for hook in (None, "idle"):
    s = look(multi, hook)
    check(f"a typed multi-line '1. … 2. …' reply (hook {hook}) isn't a prompt", s.state in ("idle", "job") and bw.options(s) == [],
          (s.state, bw.options(s)))
    check(f"…and its first line is the reply box text (hook {hook})", s.draft == "1. merge it", repr(s.draft))
c = bw.cop_card({"do": "key", "to": "%1", "key": "1"}, {"%1": look(multi, "idle")})
check("…so a key card on it is refused", c.get("invalid") == "that session isn't waiting on a prompt", c)

# (3b) a stale 'ask' hook: a background sub-agent's permission prompt wrote 'ask' after the main turn ended; once it
# is answered nothing writes again. Live 2026-12-13, pane %197 'needs you' for 20+ min: its turn over ('✻ Waiting
# for 1 background agent to finish'), an empty input box, sub-agents listed under it. That is its own job.
bgw = open(os.path.join(FIX, "bg-wait-stale-ask.ansi")).read()
s = look(bgw, "ask")
check("bg agents running, empty box, stale 'ask' hook: waiting on its own job", s.state == "job" and "sub-agent" in s.job, (s.state, s.job))
check("…no prompt on it", bw.options(s) == [] and s.ask_from == "", bw.options(s))
for hook in (None, "idle"):
    s = look(bgw, hook)
    check(f"…the same pane with hook {hook}: waiting on its own job", s.state == "job", (s.state, s.job))
SCREENS.clear(); HOOKS.clear(); SCREENS["%1"] = bgw; HOOKS["%1"] = ("ask", datetime.datetime.now())
check("…a just-written 'ask' (its dialog not drawn yet) still needs you", board.scan()[0].state == "ask")
for f in ("subagent", "main", "question"):
    s = look(fx[f], "ask")
    check(f"a real {f} prompt under an old 'ask' hook still needs you", s.state == "ask", (s.state, getattr(s, "job", "")))
s = look(bgw.replace("❯ ", "") + "\n" + fx["subagent"], "ask")
check("a sub-agent's prompt over that same footer still needs you", s.state == "ask" and s.ask_from == "general-purpose", (s.state, s.ask_from))

# (4) key cards: accepted for a sub-agent's prompt, and the key goes to that pane
s = look(fx["subagent"], "idle")
live = {"%1": s}
for k in ("Enter", "1", "2", "Escape"):
    c = bw.cop_card({"do": "key", "to": "%1", "key": k}, live)
    check(f"key card {k} for a sub-agent's prompt is valid", not c.get("invalid"), c.get("invalid"))
bw.find = lambda pid: look(fx["subagent"], "idle") if pid == "%1" else None
bw.kick = lambda *a, **k: None
SENT.clear()
try:
    r = bw.aa_run_card({"do": "key", "to": "%1", "key": "1"})
except Exception as e:
    r = f"raised {e}"
check("an approved key card presses it in that pane", ("send-keys", "-t", "%1", "1") in SENT, (r, SENT))
s = look(fx["none"], "idle")
c = bw.cop_card({"do": "key", "to": "%1", "key": "1"}, {"%1": s})
check("…and is still refused when no prompt is on screen", c.get("invalid") == "that session isn't waiting on a prompt", c)

# (5) cost, relative to what a poll already does for that pane (board.scan of it), so a busy machine can't flake it
def first_look():                          # a pane whose text is new: an unchanged one costs next to nothing
    board._caps.clear(), board.chrome.cache_clear(), board._unsgr.cache_clear()
    board.scan()


for name, text in (("prompt", p148 + "\n" + fx["subagent"]), ("no prompt", p148)):
    SCREENS.clear(); HOOKS.clear(); SCREENS["%1"] = text; HOOKS["%1"] = ("idle", datetime.datetime.now())
    scr = [l.rstrip() for l in board.unlink(text.split("\n"))]
    n, best = 200, {}
    for _ in range(5):
        for k, f in (("prompt_at", lambda: board.prompt_at(scr)), ("scan", first_look)):
            t = time.perf_counter()
            for _ in range(n):
                f()
            best[k] = min(best.get(k, 1e9), (time.perf_counter() - t) / n * 1e6)
    print(f"     {name}: prompt_at {best['prompt_at']:.1f} µs of a {best['scan']:.0f} µs scan per pane")
    check(f"prompt_at ({name}) is under 5% of a pane's scan", best["prompt_at"] < 0.05 * best["scan"], best)

print("all ok" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
