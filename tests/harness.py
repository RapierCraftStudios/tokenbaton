#!/usr/bin/env python3
"""the harness layer (bin/tokenbaton-harness): adapters, process detection in a pane's tree, and Claude Code as the
default adapter with today's launch command.   python3 tests/harness.py"""
import importlib.machinery, importlib.util, os, subprocess, sys, tempfile, time

TMP = tempfile.mkdtemp(prefix="baton-harness-test-")
os.environ["TOKENBATON_HOME"] = TMP
os.environ.pop("TOKENBATON_BOARD_TEST", None)
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
H = bw.harness
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def stand_in(name, argv=()):
    """a process named `name` (comm) under a parent shell, like an agent in a tmux pane"""
    d = tempfile.mkdtemp(dir=TMP)
    p = os.path.join(d, name)
    open(p, "w").write("#!/bin/sh\nwhile :; do sleep 60; done\n")
    os.chmod(p, 0o755)
    parent = subprocess.Popen(["sh", "-c", f"{p} {' '.join(argv)}; true"], start_new_session=True,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.3)
    return parent


procs = []
try:
    check("Claude is the default harness", H.get(None) is H.CLAUDE and H.get("") is H.CLAUDE and H.get("nope") is H.CLAUDE)
    check("Claude can do everything baton does today", all(H.CLAUDE.can(c) for c in H.CAPS))
    sh = subprocess.Popen(["sh", "-c", "sleep 60; true"], start_new_session=True, stdout=subprocess.DEVNULL); procs.append(sh)
    check("a plain shell pane has no agent", H.find_proc(sh.pid) == (None, None))
    cl = stand_in("claude"); procs.append(cl)
    h, p = H.find_proc(cl.pid)
    check("a claude process in the tree is Claude", h is H.CLAUDE and p and p != str(cl.pid), (h, p))
    check("board.runs_claude agrees", bw.board.runs_claude(cl.pid) and not bw.board.runs_claude(sh.pid))
    rs = stand_in("ssh", ["-o", "SetEnv=TOKENBATON_REMOTE=autodj", "host"]); procs.append(rs)
    ps = stand_in("ssh", ["host", "uptime"]); procs.append(ps)
    check("tokenbaton-remote's ssh counts as Claude for runs_claude",
          bw.board.runs_claude(rs.pid) and not bw.board.runs_claude(ps.pid))
    check("... but is no harness baton acts on", H.find_proc(rs.pid) == (None, None) and bw.claude_proc(rs.pid) == (None, 0))
    cp, start = bw.claude_proc(cl.pid)
    check("claude_proc gives its pid and a start time", cp == p and abs(start - time.time()) < 30, (cp, start))
    check("claude_proc of a shell is (None, 0)", bw.claude_proc(sh.pid) == (None, 0))
    check("only=: another harness's process is not Claude",
          H.find_proc(cl.pid, only="claude")[0] is H.CLAUDE and bw.claude_proc(99999999) == (None, 0))

    # Claude's launch command is exactly what new_session typed before the harness layer
    TB = bw.shlex.quote(bw.TOKENBATON)
    if not bw.TEST_MODE:
        check("launch: no account, no prompt", H.CLAUDE.call("launch_cmd", {}) == TB)
        check("launch: account and prompt", H.CLAUDE.call("launch_cmd", {"account": "3", "prompt": "fix it's bug"}) ==
              f"{TB} 3 'fix it'\"'\"'s bug'")
        try:
            H.CLAUDE.call("launch_cmd", {"account": "x;rm"})
            check("launch: a bad account is refused", False)
        except ValueError:
            check("launch: a bad account is refused", True)
    src = open(os.path.join(HERE, "..", "bin", "tokenbaton-board-web")).read()
    check("new_session asks the adapter (no harness = Claude)", "harness.get(hn).call(\"launch_cmd\"" in src
          and bw.new_harness({}) == ({"harness": "claude"}, ""))
    check("the adapter is bound to today's transcript code",
          H.CLAUDE.fn["transcript_path"] is bw.transcript_path and H.CLAUDE.fn["session_id"] is bw.session_id_for)
    out = subprocess.run([os.path.join(HERE, "..", "bin", "tokenbaton-harness"), "list"], capture_output=True, text=True).stdout
    check("tokenbaton-harness list names Claude", out.startswith("claude"), out)
finally:
    for p in procs:
        try:
            os.killpg(p.pid, 9)                   # the stand-in and its sleep: nothing may outlive the test
        except OSError:
            pass

print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
