#!/usr/bin/env python3
"""Claude Code's own dim suggestion in an empty input box is never passed on as text the user typed (live 2026-12-22
19:41 and 20:32: the copilot's plain tmux capture read '❯ sent the report, check it', and two cards sent such guesses
as "Owner says"). The guard's marking of a capture, on lines and on a real pane in a private tmux server (the stand-in
Claude of tests/sendbox).   nice -n19 python3 tests/ghost-text.py"""
import importlib.machinery, importlib.util, json, os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
G = os.path.join(HERE, "..", "bin", "tokenbaton-copilot-guard")
L = importlib.machinery.SourceFileLoader("guard", G)
g = importlib.util.module_from_spec(importlib.util.spec_from_loader("guard", L)); L.exec_module(g)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({str(detail)[:500]})" if detail and not cond else ""), flush=True)
    fails += not cond


D, Z = "\x1b[2m", "\x1b[0m"
for name, line, want in [
    ("the live line", f"\x1b[39m❯\xa0{D}sent the report, check it{Z}", True),
    ("with the cursor on its first character", f"❯\xa0\x1b[7ms\x1b[0;2ment the report{Z}", True),
    ("Codex's box", f"\x1b[1m›\x1b[0m {D}Explain this codebase{Z}", True),
    ("typed text", "\x1b[39m❯\xa0sent the report, check it", False),
    ("typed text with a dim completion after it", f"❯\xa0/comp{D}act{Z}", False),
    ("an empty box", "\x1b[39m❯\xa0", False),
    ("a dim line that is no box", f"{D}  ⎿ ❯ done{Z}", False),
    ("a colour numbered 2 is not dim", "❯\xa0\x1b[38;5;2mgreen typed text\x1b[39m", False),
    ("dim ended before the text", f"{D}\x1b[22m❯\xa0typed text", False),
]:
    check(f"ghost_line: {name}: {want}", g.ghost_line(line) == want)


def denied(cmd):
    try:
        g.check_bash(cmd)
        return ""
    except g.Deny as e:
        return str(e)


check("a capture goes through the marking, in a pipeline too",
      "tokenbaton-copilot-guard screen capture-pane -p -t %3 | tail -5" in g.check_bash("tmux capture-pane -p -t %3 | tail -5"))
check("other tmux reads run as they were", g.check_bash("tmux list-panes -a") == "tmux list-panes -a")
check("no second tmux command can follow a read", all("one tmux command" in denied(c) for c in (
    "tmux capture-pane -p -t %3 ';' send-keys -t %3 hi Enter", "tmux list-panes -a ';' kill-server", "tmux display -p 'x;' kill-server")))

T, SOCK = tempfile.mkdtemp(prefix="baton-ghost-test-"), f"baton-ghost-{os.getpid()}"
env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE", "TOKENBATON_HOME")}


def tmux(*a):
    return subprocess.run(["tmux", "-L", SOCK, *a], capture_output=True, text=True, env=env).stdout


def wait(f):
    end = time.time() + 10
    while time.time() < end and not f():
        time.sleep(0.05)


try:
    HINT, ctl = "sent the report, check it", os.path.join(T, "ctl")

    def put(**k):
        json.dump(k, open(ctl + ".tmp", "w")); os.replace(ctl + ".tmp", ctl)
    put(hint=HINT, v=1)
    tmux("-f", "/dev/null", "new-session", "-d", "-s", "t", "-x", "80", "-y", "24", f"env FAKE_CTL={ctl} FAKE_OUT={T}/out python3 {HERE}/sendbox/fake-box.py")
    p = tmux("list-panes", "-a", "-F", "#{pane_id}").strip()

    def read(*a):
        return subprocess.run([G, "screen", "-L", SOCK, "capture-pane", "-p", "-t", p, *a], capture_output=True, text=True, env=env)
    wait(lambda: HINT in tmux("capture-pane", "-p", "-t", p))
    raw, r = tmux("capture-pane", "-p", "-t", p), read()
    check("the pane's suggestion is marked as not typed", f"❯ {HINT}{g.GHOST}\n" in r.stdout, r)
    check("…and nothing else in the capture changes", r.stdout.replace(g.GHOST, "") == raw, r.stdout)
    check("…nor with -S", read("-S", "-20").stdout.replace(g.GHOST, "") == tmux("capture-pane", "-p", "-t", p, "-S", "-20"))
    put(hint=HINT, v=2, draft=HINT)
    wait(lambda: f"{D}{HINT}" not in tmux("capture-pane", "-p", "-e", "-t", p))
    r = read()
    check("the same words really typed are not marked", f"❯ {HINT}" in r.stdout and g.GHOST not in r.stdout, r)
    bad = subprocess.run([G, "screen", "-L", SOCK, "capture-pane", "-p", "-t", "%999"], capture_output=True, text=True, env=env)
    check("a pane that is gone: tmux's own error", bad.returncode and "can't find" in bad.stderr, bad)
finally:
    tmux("kill-server")
    shutil.rmtree(T, ignore_errors=True)
print("ghost text: " + (f"{fails} failed" if fails else "all passed"))
sys.exit(bool(fails))
