#!/usr/bin/env python3
"""A stand-in Claude session stopped on "This shell -c script runs rm and could not be checked", for the test instance
   only: it draws the prompt the way Claude Code does (the command wrapped in a │ box), records the pending Bash call in
   a transcript under $TOKENBATON_HOME/test-transcripts, sets its pane state to ask like tokenbaton-hook, and writes
   which key it got to $FAKE_OUT. Usage: FAKE_CMD='<command>' FAKE_SID=<uuid> FAKE_OUT=<file> fake-prompt.py"""
import json, os, shutil, sys, termios, time, tty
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
screen = ["● Bash(" + cmd[:w - 10] + "…)", "", " Bash command"] + [" │ " + l for l in lines] + \
         [" " + "╌" * w, "", " This shell -c script runs rm and could not be checked", "", " Do you want to proceed?",
          "   1. Yes", " ❯ 2. No", "", " tab to amend · esc to cancel"]
sys.stdout.write("\x1b[H\x1b[2J" + "\r\n".join(screen)); sys.stdout.flush()
state("ask")
fd = sys.stdin.fileno(); old = termios.tcgetattr(fd); tty.setcbreak(fd)
try:
    k = os.read(fd, 1).decode(errors="replace")
finally:
    termios.tcsetattr(fd, termios.TCSADRAIN, old)
open(out, "w").write(json.dumps({"key": k, "t": time.time()}))
if k == "1":
    open(tr, "a").write(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_e2e", "content": "ok"}]}}) + "\n")
state("idle")
sys.stdout.write("\x1b[H\x1b[2J● Bash(...)\r\n  ⎿  got key " + repr(k) + "\r\n\r\n✻ Baked for 1s · done 11:00 PM\r\n\r\n" + "─" * w + "\r\n❯ \r\n" + "─" * w + "\r\n  ? for shortcuts · account 1 · fake")
sys.stdout.flush()
time.sleep(3600)
