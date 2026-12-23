#!/usr/bin/env python3
"""A stand-in Claude session for the Waiting view tests: draws one screen the way Claude Code does and waits.
   fake-pane.py <spec.json>   spec: {"state": "ask"|"idle"|"busy", "said": [paragraphs], "question": str,
   "options": [str], "title": str, "acct": n}. What is typed shows in its input box (idle, busy) until Enter, as in
   Claude Code (baton presses Enter only on text it sees there); then it shows up as your message, the way Claude shows it;
   "CMD <command>" puts the same prompt on screen for another command. An idle one starts a short turn on what it is sent.
   It draws at its pane's width (100 columns at most) and again when that changes, as Claude Code does."""
import json, os, re, signal, sys, termios, textwrap, threading, time, tty

sp = json.load(open(sys.argv[1]))
box = ""
open("/proc/self/comm", "w").write("claude")          # baton tells a session by a claude process in the pane


def draw(*_):
    W = max(24, min(100, os.get_terminal_size(1).columns))      # a box wider than its pane wraps: baton can't read its command
    out = []
    for p in sp.get("said", []):
        out += ["", "● " + p]
    for p in sp.get("got", []):            # what you sent, as Claude shows it
        out += ["", "❯ " + p]
    if sp["state"] == "ask":
        out += ["", "╭" + "─" * (W - 2) + "╮", "│ " + sp.get("tool", "Bash command").ljust(W - 4) + " │",
                *("│   " + l.ljust(W - 6) + " │" for l in textwrap.wrap(sp.get("cmd", ""), W - 6) or [""]), "╰" + "─" * (W - 2) + "╯", "",
                " " + sp.get("question", "Do you want to proceed?")]
        for i, o in enumerate(sp.get("options", ["Yes", "No"]), 1):
            out.append((" ❯ " if i == 1 else "   ") + f"{i}. {o}")
        out += ["", " Esc to cancel · Tab to amend", "", f"  account {sp.get('acct', 1)} · 5h 20% · 7d 41%",
                "  ⏵⏵ bypass permissions on (shift+tab to cycle)"]
    elif sp["state"] == "busy":
        out += ["", "✢ Thinking… (2m 10s · ↓ 3.1k tokens)", "", "─" * W, "❯ " + box, "─" * W,
                f"  account {sp.get('acct', 1)} · 5h 20% · 7d 41%", "  ⏵⏵ bypass permissions on · esc to interrupt"]
    else:
        out += ["", "─" * (W - 20) + f" {sp.get('title', 'session')} ─", "❯ " + box, "─" * W,
                f"  account {sp.get('acct', 1)} · 5h 20% · 7d 41%", "  ⏵⏵ bypass permissions on (shift+tab to cycle)"]
    print("\x1b[2J\x1b[3J\x1b[H" + "\r\n".join(out), end="", flush=True)


def turn():
    """baton takes a reply as sent once it sees the turn start: the pane's state goes to busy and back, as tokenbaton-hook
    writes it (the seed wrote the first note)"""
    f = os.path.join(os.environ["TOKENBATON_HOME"], "panes", os.environ["TMUX_PANE"].lstrip("%"))
    try:
        _, _, rest = open(f).read().split(" ", 2)
    except (OSError, ValueError):
        return
    for state, wait in (("busy", 1.0), ("idle", 0)):
        open(f + ".tmp", "w").write(f"{state} {int(time.time())} {rest}")
        os.replace(f + ".tmp", f)
        time.sleep(wait)


def entered(line):
    if line.startswith("CMD "):
        sp["cmd"] = line[4:].strip()
    elif line.strip() or sp["state"] == "ask":
        sp.setdefault("got", []).append("GOT " + line.rstrip())
        if sp["state"] == "idle" and os.environ.get("TOKENBATON_HOME"):
            threading.Thread(target=turn, daemon=True).start()


tty.setraw(0, termios.TCSANOW)
signal.signal(signal.SIGWINCH, draw)
draw()
while data := os.read(0, 65536).decode("utf-8", "replace"):
    for ch in re.sub(r"\x1b(\[[0-9;?]*[ -/]*[@-~])?", "", data):      # no escape sequences (a paste's marks, arrows)
        if ch in "\r\n":
            line, box = box, ""
            entered(line)
        elif ch == "\x15":                     # C-u: to the start of the line
            box = ""
        elif ch in "\x7f\x08":
            box = box[:-1]
        elif ch.isprintable():
            box += ch
    draw()
