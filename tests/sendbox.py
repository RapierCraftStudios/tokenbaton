#!/usr/bin/env python3
"""A send replaces whatever is in the input box, and is 'sent' only once its turn started (live 2026-12-22 15:45 and 15:47,
c:fb66e00af6 and c:056a8d3422 to %22: an old long prompt was only partly cleared, the new text was typed onto its end,
Enter went in as a new line, and the card said 'sent' because the box 'held something else'). A stand-in Claude
(tests/sendbox/fake-box.py) with the box of Claude Code 2.1.355, one per case, in a private tmux server; the cases run
side by side.   nice -n19 python3 tests/sendbox.py"""
import concurrent.futures, importlib.machinery, importlib.util, json, os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]
T = tempfile.mkdtemp(prefix="baton-sendbox-test-")
SOCK = "baton-sendbox-%d" % os.getpid()
os.makedirs(os.path.join(T, "panes"))
os.environ.update(TOKENBATON_HOME=T, TOKENBATON_TMUX_SOCKET=SOCK, TOKENBATON_BOARD_AUTOLABEL="0",
                  TOKENBATON_SEND_CONFIRM_S="1.5", TOKENBATON_SEND_RECHECK_S="1.5", TOKENBATON_SEND_UNKNOWN_S="3",
                  TOKENBATON_CLEAR_WAIT_S="4")
os.environ.pop("TMUX", None)
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
bw.sessions_stale = lambda: None
bw.kick = lambda pid: None
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({str(detail)[:500]})" if detail and not cond else ""), flush=True)
    fails += not cond


def tmux(*a):
    return subprocess.run(["tmux", "-L", SOCK, *a], capture_output=True, text=True).stdout


OLD = "Top priority now, ahead of the after-timings: " + " ".join(f"old{i}" for i in range(95))      # drawn on ~8 lines
MULTI = "\n".join(f"line {i} of the old pasted prompt, long enough to matter" for i in range(12))
NEW = "Owner said: check the 522s ourselves. " + " ".join(f"new{i}" for i in range(60))
NEW2 = "Second card.\nIt has two lines."

# ── what the box holds against a send ──
H = bw.box_holds
check("box_holds: empty, whole, wrapped, folded",
      [H("", NEW), H(NEW, NEW), H(NEW[:70] + "\n  " + NEW[70:], NEW), H("[Pasted text #2 +1 line]", NEW)] == ["", "sent", "sent", "sent"])
check("box_holds: the live box (old text, then ours) is mixed, an old fold before ours too",
      H("Top priority now ... over the last 2\n  h" + NEW, NEW) == "mixed" and H("[Pasted text #2 +1 line]" + NEW, NEW) == "mixed")
check("box_holds: someone else's text", H("a note", NEW) == "other")

CASES = {  # name: (draft, pasted, mode, text, extra)
    "fold": (MULTI, True, "", NEW, {}),
    "fold +1 line": ("Top " + "x y z " * 170 + "\nsecond", True, "", NEW2, {}),
    "wrapped": (OLD, False, "", NEW, {}),
    "cursor in the middle": (OLD, False, "", NEW, {"cur": 200}),
    "text and folds": (OLD[:300], False, "", NEW2, {}),
    "first Enter lost": ("", False, "lost1", NEW, {}),
    "Enter a new line, once": (MULTI, True, "nl1", NEW, {}),
    "every Enter lost": (MULTI, True, "lost", NEW, {}),
    "every Enter a new line": (OLD, False, "nl", NEW, {}),
    "box empties, no turn": ("", False, "noturn", NEW, {}),
    "box can't be cleared": (OLD, False, "stuck", NEW, {}),
}


def run(name):
    draft, pasted, mode, text, extra = CASES[name]
    n = list(CASES).index(name)
    ctl, out = os.path.join(T, f"ctl{n}"), os.path.join(T, f"out{n}")
    json.dump({"draft": draft, "paste": pasted, "mode": mode, "v": 1, **extra}, open(ctl, "w"))
    p = tmux("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "t:",
             f"env FAKE_CTL={ctl} FAKE_OUT={out} python3 {HERE}/sendbox/fake-box.py").strip()
    end = time.time() + 10
    while time.time() < end and not (bw.claude_box(p) if draft else bw.claude_box(p) == ""):
        time.sleep(0.05)
    before = bw.claude_box(p)
    first = bw.send_look(p)[0]
    t0 = time.time()
    try:
        bw.type_text(bw.board.Sess(id=p, state="idle", draft=first or "", ppid=""), text, True)
        err = ""
    except ValueError as e:
        err = str(e)
    took = time.time() - t0
    subs = [json.loads(l[7:]) for l in open(out).read().splitlines()] if os.path.exists(out) else []
    return before, err, subs, took, text, bw.claude_box(p)


try:
    tmux("-f", "/dev/null", "new-session", "-d", "-s", "t", "-x", "80", "-y", "40", "sleep 600")
    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        R = dict(zip(CASES, ex.map(run, CASES)))
    check("the stand-in folds a long paste", R["fold"][0] == "[Pasted text #1 +11 lines]"
          and R["fold +1 line"][0] == "[Pasted text #1 +1 line]", (R["fold"][0], R["fold +1 line"][0]))
    check("…and shows a wrapped draft on many lines", R["wrapped"][0].count("\n") >= 6, R["wrapped"][0])
    for name in ("fold", "fold +1 line", "wrapped", "cursor in the middle", "text and folds"):
        _, err, subs, took, text, _ = R[name]
        check(f"{name}: the send replaces it and goes in once, alone", not err and subs == [text], (err, subs))
    for name in ("first Enter lost", "Enter a new line, once"):
        _, err, subs, _, text, _ = R[name]
        check(f"{name}: retried once, submitted exactly once", not err and [s.strip() for s in subs] == [text], (err, subs))
    for name in ("every Enter lost", "every Enter a new line"):
        _, err, subs, took, text, _ = R[name]
        check(f"{name}: failed with the reason, nothing submitted", err.startswith("text stayed in the input box") and not subs, (err, subs))
        check("…within seconds", took < 12, took)
    _, err, subs, _, _, _ = R["box empties, no turn"]
    check("the box empties but no turn starts: not 'sent'", "no turn started" in err and not subs, (err, subs))
    before, err, subs, _, _, after = R["box can't be cleared"]
    check("a box that can't be cleared: nothing typed onto it, no Enter, the reason said",
          "text stayed in the input box" in err and bw.NOT_SUBMITTED in err and not subs and after == before, (err, subs, after))
finally:
    tmux("kill-server")
    shutil.rmtree(T, ignore_errors=True)
print("FAILED: %d" % fails if fails else "all ok")
sys.exit(1 if fails else 0)
