#!/usr/bin/env python3
"""A prompt in Decisions starts at the start of its question and names its command or file; the check that tells a repeated
prompt from a new one still reads what it read before.        python3 tests/prompttitles/unit.py"""
import datetime, hashlib, importlib.machinery, importlib.util, os, sys, tempfile, time, types

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-prompttitles-")
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
from screens import R, SCREENS
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({str(detail)[:700]})" if detail != "" and not cond else ""))
    fails += not cond


now = time.time()


def S(screen, harness="claude", pid="%7"):
    """the session as the scanner gives it: its body ends at the last option (the footer is not part of it)"""
    body = screen.split("\n")
    s = types.SimpleNamespace(id=pid, state="ask", since=datetime.datetime.fromtimestamp(now - 30), draft="", suggest="", title="t", harness=harness)
    if harness == "claude":
        pr = bw.board.prompt_at(body)
        s.body = [l for l in (body[:pr["end"] + 1] if pr else body[:-4]) if not l.strip() or not bw.board.chrome(l)]
    else:
        s.body = body
        s.codex_options = bw.board.pi_prompt(body)["options"] if harness == "pi" else [("1", "Yes, proceed", "y"), ("2", "No", "esc")]
    return s


for name, (h, screen, ask, about) in SCREENS.items():
    got = bw.dec_prompt_shown(S(screen, h))
    check(f"{name}: the whole question", got[0] == ask, got)
    check(f"{name}: " + ("its command or file" if about else "no command"), got[1] == about, got)

# what can't be read is left out, never guessed; the title is then what it was
yn = [" ❯ 1. Yes", "   2. No"]
bare = lambda *l: types.SimpleNamespace(id="%7", state="ask", body=[*l, *yn], since=None, title="t")
check("no dialog on screen: the question alone", bw.dec_prompt_shown(bare("Do you want to make this edit to app.py?")) == ("Do you want to make this edit to app.py?", ""))
check("the top of a long command scrolled off: no half command", bw.dec_prompt_shown(bare("   && git push", "", " Do you want to proceed?")) == ("Do you want to proceed?", ""))
long_ = bw.dec_prompt_shown(S(SCREENS["bash"][1].replace("--squash", "--squash " + "x" * 3000)))[1]
check("a very long command is cut, and says so", len(long_) == bw.ABOUT_MAX and long_.endswith("…"))
check("an empty screen", bw.dec_prompt_shown(types.SimpleNamespace(id="%7", state="ask", body=[], since=None)) == ("", ""))
tb = types.SimpleNamespace(id="%7", state="ask", body=[], since=None, tb_prompt={"question": "tokenbaton: continue 1a2b on the next account?"})
check("tokenbaton's own prompt as it was", bw.dec_prompt_shown(tb) == ("tokenbaton: continue 1a2b on the next account?", ""))

# the check for a repeated prompt: its input is the last line before the options, the options and the dialog's hash, as before
s = S(SCREENS["question"][1])
check("the repeat check still reads the question's last line", bw.dec_question_text(s) == "release CI run?", bw.dec_question_text(s))
sig = hashlib.sha1(repr(("release CI run?", [list(o) for o in bw.options(s)], ())).encode()).hexdigest()[:12]
check("…and its signature is the same", bw.dec_prompt_sig_of(s) == sig)

# in the tray
bw._cache = [S(SCREENS["bash"][1])]
bw.sessions = lambda fresh=False: bw._cache
bw.dec_panes_gone = lambda pids: set()
os.makedirs(bw.COP_DIR, exist_ok=True)
tray = lambda t: [x for x in bw.decisions_build(now=t)["items"] if x["kind"] == "session"]
a = tray(now)
check("the tray's item has both", len(a) == 1 and (a[0]["title"], a[0].get("about")) == SCREENS["bash"][2:], a)
it = bw.ds().get(a[0]["id"])
check("the store keeps the repeat check's text in its body", it["body"]["question"] == "Do you want to proceed?" and it["body"]["sig"] == bw.dec_prompt_sig_of(bw._cache[0]), it)
bw._cache = [S(SCREENS["bash"][1].replace(R, R[:60]))]
check("the same prompt in a narrower pane is the same item", [x["id"] for x in tray(now + 2)] == [a[0]["id"]])
bw._cache = [S(SCREENS["bash"][1].replace("1207", "1208"))]
b = tray(now + 4)
check("another command under the same question is a new item, with its own command", len(b) == 1 and b[0]["id"] != a[0]["id"] and b[0]["about"].startswith("gh pr merge 1208 "), b)

# an item raised before this change (only the last line as its title) shows both too
bw._cache = [S(SCREENS["question"][1], pid="%8")]
q = tray(now + 6)
db = bw.ds().db()
db.execute("UPDATE items SET title = 'release CI run?' WHERE id = ?", (q[0]["id"],))
bw._dec_cache["key"] = None
q2 = tray(now + 8)
check("an item from before: the same one, with its whole question", [x["id"] for x in q2] == [q[0]["id"]] and q2[0]["title"] == SCREENS["question"][2] and "about" not in q2[0], q2)
t0 = time.perf_counter()
for _ in range(200):
    bw.dec_prompt_shown(bw._cache[0])
ms = (time.perf_counter() - t0) * 5
check(f"reading a prompt is cheap ({ms:.2f} ms)", ms < 5)
print("\n" + (f"{fails} failed" if fails else "all passed"))
sys.exit(fails > 0)
