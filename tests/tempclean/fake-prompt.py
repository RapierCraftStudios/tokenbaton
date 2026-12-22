#!/usr/bin/env python3
"""A stand-in Claude session stopped on Claude Code's rm doubt, for the test instance
   only: it draws the prompt the way Claude Code does (the command wrapped in a │ box), records the pending Bash call in
   a transcript under $TOKENBATON_HOME/test-transcripts, sets its pane state to ask like tokenbaton-hook, and writes
   which key it got to $FAKE_OUT. Usage: FAKE_CMD='<command>' FAKE_SID=<uuid> FAKE_OUT=<file> [FAKE_STYLE=old|new]
   [FAKE_LEFT=<seconds>] fake-prompt.py. new (default): 2.1.354's wording and layout, its countdown running from
   FAKE_LEFT (112); at zero it blocks the call by itself (key "blocked"). old: the earlier one-line title, no countdown."""
import json, os, select, shutil, sys, termios, time, tty
open("/proc/self/comm", "w").write("claude")          # baton tells a session by a claude process in the pane
cmd, sid, out = os.environ["FAKE_CMD"], os.environ["FAKE_SID"], os.environ["FAKE_OUT"]
home = os.environ["TOKENBATON_HOME"]
pane = os.environ["TMUX_PANE"].lstrip("%")
sock = os.environ["TMUX"].split(",")[0]
os.makedirs(home + "/test-transcripts", exist_ok=True)
tr = f"{home}/test-transcripts/{sid}.jsonl"
rows = [{"type": "attachment", "attachment": {"type": "environment", "scratchpadDirectory": os.environ.get("FAKE_SCRATCH", "/tmp/claude-1000/s/000000000000/scratchpad")}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "toolu_e2e", "name": "Bash", "input": {"command": cmd}}]}}]
open(tr, "w").write("".join(json.dumps(r) + "\n" for r in rows))


def state(st):
    f = f"{home}/panes/{pane}"
    open(f + ".tmp", "w").write(f"{st} {int(time.time())} {sid} {sock}\n")
    os.replace(f + ".tmp", f)


w = shutil.get_terminal_size().columns - 4
lines, line = [], ""
for wd in cmd.split(" "):
    if line and len(line) + 1 + len(wd) > w - 4:
        lines.append(line); line = wd
    else:
        line = (line + " " + wd) if line else wd
lines.append(line)
old, end = os.environ.get("FAKE_STYLE") == "old", time.time() + float(os.environ.get("FAKE_LEFT") or 112)


def draw():
    left = max(0, int(end - time.time()))
    box, sep = [" │ " + l for l in lines], " " + "╌" * w
    if old:
        screen = ["● Bash(" + cmd[:w - 10] + "…)", "", " Bash command"] + box + [sep, "", " This shell -c script runs rm and could not be checked",
                  "", " Do you want to proceed?", "   1. Yes", " ❯ 2. No", "", " tab to amend · esc to cancel"]
    else:
        screen = ["● Bash(" + cmd[:w - 10] + "…)", "  ⎿  Waiting…", "", "─" * w, " Bash command", " Run shell command", sep] + box + [sep,
                  " │ Claude Code can't be sure it read this command the way the shell", " │ will, so it can't rule out a dangerous removal. Read the command, and",
                  " │ don't go ahead if you can't tell what it does.",
                  f" ⚠ Claude Code will automatically block this request in {left // 60}:{left % 60:02d}, to avoid", " holding up an unattended session",
                  "", "", " Do you want to proceed?", " ❯ 1. Yes", "   2. No", " ↑ 9 more lines", " tab to amend · ctrl+x r to report unwanted prompt · esc to cancel"]
    sys.stdout.write("\x1b[H" + "\x1b[K\r\n".join(screen) + "\x1b[K"); sys.stdout.flush()


sys.stdout.write("\x1b[2J"); draw()
state("ask")
fd = sys.stdin.fileno(); tio = termios.tcgetattr(fd); tty.setcbreak(fd)
try:
    while not select.select([fd], [], [], 1)[0] and (old or time.time() < end):
        draw()
    k = os.read(fd, 1).decode(errors="replace") if select.select([fd], [], [], 0)[0] else "blocked"
finally:
    termios.tcsetattr(fd, termios.TCSADRAIN, tio)
open(out, "w").write(json.dumps({"key": k, "t": time.time()}))
if k == "1":
    open(tr, "a").write(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_e2e", "content": "ok"}]}}) + "\n")
state("idle")
sys.stdout.write("\x1b[H\x1b[2J● Bash(...)\r\n  ⎿  got key " + repr(k) + "\r\n\r\n✻ Baked for 1s · done 11:00 PM\r\n\r\n" + "─" * w + "\r\n❯ \r\n" + "─" * w + "\r\n  ? for shortcuts · account 1 · fake")
sys.stdout.flush()
time.sleep(3600)
