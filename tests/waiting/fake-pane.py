#!/usr/bin/env python3
"""A stand-in Claude session for the Waiting view tests: draws one screen the way Claude Code does and waits.
   fake-pane.py <spec.json>   spec: {"state": "ask"|"idle"|"busy", "said": [paragraphs], "question": str,
   "options": [str], "title": str, "acct": n}. What is typed shows in its input box (idle, busy) until Enter, as in
   Claude Code (baton presses Enter only on text it sees there); then it shows up as your message, the way Claude shows it;
   "CMD <command>" puts the same prompt on screen for another command."""
import json, os, re, sys, termios, tty

sp = json.load(open(sys.argv[1]))
W, box = 100, ""
open("/proc/self/comm", "w").write("claude")          # baton tells a session by a claude process in the pane


def draw():
    out = []
    for p in sp.get("said", []):
        out += ["", "● " + p]
    for p in sp.get("got", []):            # what you sent, as Claude shows it
        out += ["", "❯ " + p]
    if sp["state"] == "ask":
        out += ["", "╭" + "─" * (W - 2) + "╮", "│ " + sp.get("tool", "Bash command").ljust(W - 4) + " │",
                "│   " + sp.get("cmd", "").ljust(W - 6) + " │", "╰" + "─" * (W - 2) + "╯", "",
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


def entered(line):
    if line.startswith("CMD "):
        sp["cmd"] = line[4:].strip()
    elif line.strip() or sp["state"] == "ask":
        sp.setdefault("got", []).append("GOT " + line.rstrip())


tty.setraw(0, termios.TCSANOW)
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
