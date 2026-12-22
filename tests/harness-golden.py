#!/usr/bin/env python3
"""Claude sessions look exactly as they did before the harness layer: the /api/sessions sessions part, built from real
pane captures (tests/fixtures/panes) shown by stand-in `claude` processes in a private tmux server, compared byte for
byte with tests/fixtures/golden/sessions.json (recorded from the code before the harness layer, 40a2035; re-recorded 2026-12-22 for one intended change, the "sendq" field of 2186138).
Panes of other harnesses (a stand-in `codex`, a stand-in pi) may be listed too, but never change a Claude pane's entry.
   python3 tests/harness-golden.py            check
   python3 tests/harness-golden.py --record   rewrite the golden file (only when a Claude change is intended)"""
import importlib.machinery, importlib.util, json, os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
FIX = os.path.join(HERE, "fixtures", "panes")
GOLD = os.path.join(HERE, "fixtures", "golden", "sessions.json")
TMP = tempfile.mkdtemp(prefix="baton-golden-")
SOCK = "baton-golden-%d" % os.getpid()
os.environ.update(TOKENBATON_HOME=os.path.join(TMP, "acc"), HOME=os.path.join(TMP, "home"),
                  TOKENBATON_TMUX_SOCKET=SOCK, TOKENBATON_BOARD_AUTOLABEL="0")
os.environ.pop("TOKENBATON_BOARD_TEST", None)
os.environ.pop("TMUX", None)
os.makedirs(os.path.join(TMP, "acc", "panes")); os.makedirs(os.path.join(TMP, "home", "Projects", "app"))
os.makedirs(os.path.join(TMP, "home", ".claude", "sessions"))
BIN = os.path.join(TMP, "bin"); os.makedirs(BIN)


def stand_in(name, body=""):
    """a script whose process is named `name` (comm), showing a capture and staying alive"""
    p = os.path.join(BIN, name)
    with open(p, "w") as f:
        f.write('#!/bin/sh\nprintf "\\033[H\\033[2J"; cat "$1"\n%s\nwhile :; do sleep 60; done\n' % body)
    os.chmod(p, 0o755)
    return p


CLAUDE = stand_in("claude")
OTHERS = {"codex": stand_in("codex")}

# (capture, hook state or None) per Claude pane; one shell pane and one codex pane besides
PANES = [("pane38.ansi", None), ("pane148.ansi", "busy"), ("prompt-main.ansi", None), ("prompt-none.ansi", "idle"),
         ("prompt-question.ansi", "ask"), ("prompt-subagent.ansi", None), ("prompt-typed.ansi", None),
         ("prompt-typed-multiline.ansi", "idle"), ("bg-wait-stale-ask.ansi", "ask"), ("pane148.txt", "idle")]
HOOK_T = int(time.time()) - 600


def tmux(*a):
    return subprocess.run(["tmux", "-L", SOCK, *a], capture_output=True, text=True).stdout


def setup():
    """one window per pane, each started straight on its stand-in (no login shell: no MOTD in the scrollback)"""
    cwd = os.path.join(TMP, "home", "Projects", "app")
    cmds = [f"{CLAUDE} {os.path.join(FIX, fx)}" for fx, _ in PANES] + \
           ["exec sh -c 'while :; do sleep 60; done'", f"{OTHERS['codex']} {os.path.join(FIX, 'codex-idle.txt')}"]
    tmux("-f", "/dev/null", "new-session", "-d", "-s", "golden", "-x", "200", "-y", "60", "-c", cwd, cmds[0])
    ids = [tmux("display", "-p", "-t", "golden:0.0", "#{pane_id}").strip()]
    for c in cmds[1:]:
        ids.append(tmux("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "golden:", "-c", cwd, c).strip())
    sock = tmux("display", "-p", "#{socket_path}").strip()
    for pid, (fx, hook) in zip(ids, PANES):
        if hook:
            with open(os.path.join(TMP, "acc", "panes", pid.lstrip("%")), "w") as f:
                f.write(f"{hook} {HOOK_T} 00000000-0000-0000-0000-00000000000{pid[-1]} {sock}\n")
    time.sleep(1.5)
    return ids[:len(PANES)], ids[len(PANES)], ids[len(PANES) + 1]


def build():
    L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
    bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
    L.exec_module(bw)
    bw.hung_info = lambda pid: None              # reads live transcripts: none here
    ss = bw.board.scan()
    for s in ss:
        bw._with_job(s)
    return json.loads("{" + bw._snap_build(ss) + "}")


def main():
    record = "--record" in sys.argv
    try:
        claude_ids, shell, cx = setup()
        snap = build()
    finally:
        tmux("kill-server")
    for s in snap["sessions"]:                   # times read off the screen ("done 3:14 PM") or taken at scan time
        if s["since"]:
            s["since"] = "hook-time" if s["since"] == HOOK_T else \
                "scan-time" if abs(s["since"] - time.time()) < 120 else "screen-time"
    claude = [s for s in snap["sessions"] if s["id"] in claude_ids]
    out = json.dumps({"sessions": claude, "groups": snap["groups"], "tags": snap["tags"], "tmux": snap["tmux"],
                      "dirs": snap["dirs"]}, indent=1, ensure_ascii=False, sort_keys=True).replace(TMP, "<tmp>")
    if record:
        os.makedirs(os.path.dirname(GOLD), exist_ok=True)
        open(GOLD, "w").write(out + "\n")
        print(f"recorded {len(claude)} Claude panes to {GOLD}")
        return 0
    fails = 0

    def check(name, cond, detail=""):
        nonlocal fails
        print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
        fails += not cond

    want = open(GOLD).read().rstrip("\n")
    check(f"{len(claude)} Claude panes: /api/sessions entries identical to the golden file", out == want,
          next((f"first difference at line {i + 1}: {a!r} != {b!r}" for i, (a, b) in
                enumerate(zip(out.splitlines(), want.splitlines())) if a != b), "lengths differ"))
    check("every Claude pane is listed", len(claude) == len(PANES), [s["id"] for s in claude])
    check("a plain shell pane is not a session", not any(s["id"] == shell for s in snap["sessions"]))
    ids = [s["id"] for s in snap["sessions"]]
    other = [s for s in snap["sessions"] if s["id"] == cx]
    check("a codex pane, if listed, says it is codex (never passed off as Claude)",
          not other or other[0].get("harness") == "codex", other and other[0].get("harness"))
    check("Claude entries carry no harness field (unchanged shape)", all("harness" not in s for s in claude))
    print(f"\n{'all passed' if not fails else str(fails) + ' FAILED'}")
    return 1 if fails else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
