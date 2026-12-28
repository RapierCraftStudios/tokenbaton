#!/usr/bin/env python3
"""A stand-in Claude for tests/sendq.py: draws Claude Code's screen in one of three states, read from $FAKE_CTL
({"state": "idle"|"busy"|"ask", "draft": text, "v": n}; a new v puts draft in the box, as if typed by hand) and reads
keys raw. A bracketed paste goes into the box whole (its newlines kept as ↵, never a submit). Enter with text in the box: 'SUBMIT <text>' in $FAKE_OUT (while busy Claude Code queues it: the same, it is
delivered); an idle one works for $FAKE_TURN_S (0.6 s) after it, as a turn does. "deaf": idle, but no key arrives (a send to it is 'nothing was submitted'). A new "rv" runs the shell command "run", as a tool call would. Any key while a permission prompt is on screen: 'PROMPTKEY <key>' (a held send must never cause one)."""
import json, os, select, subprocess, sys, termios, time, tty
open("/proc/self/comm", "w").write("claude")
ctl, out = os.environ["FAKE_CTL"], os.environ["FAKE_OUT"]
st, box, v, got, W, inpaste = {"state": "idle"}, "", None, [], 100, False
TURN_S, turn = float(os.environ.get("FAKE_TURN_S") or 0.6), 0.0      # until when the turn a submit started runs


def note(w):
    with open(out, "a") as f:
        f.write(w + "\n")


def draw():
    shown = box.replace("↵", "\r\n  ")            # a pasted newline is a new line in the box
    o = ["● Ready."] + ["❯ " + g.replace("↵", "\r\n  ") for g in got[-6:]]
    if st.get("state") == "ask":
        o += ["", "╭" + "─" * (W - 2) + "╮", "│ Bash command".ljust(W - 1) + "│", "│   git push".ljust(W - 1) + "│",
              "╰" + "─" * (W - 2) + "╯", "", " Do you want to proceed?", " ❯ 1. Yes", "   2. No", "",
              " Esc to cancel · Tab to amend", "", "  account 1 · 5h 20% · 7d 41%"]
    elif st.get("state") == "busy" or time.time() < turn:
        o += ["", "✢ Thinking… (2m 10s · ↓ 3.1k tokens)", "", "─" * W, "❯ " + shown, "─" * W,
              "  account 1 · 5h 20% · 7d 41%", "  ⏵⏵ bypass permissions on · esc to interrupt"]
    else:
        o += ["", "─" * W, "❯ " + (shown or "\x1b[2mTry \"fix the tests\"\x1b[0m"), "─" * W,
              "  account 1 · 5h 20% · 7d 41%", "  ⏵⏵ bypass permissions on (shift+tab to cycle)"]
    at = max((k for k, l in enumerate(o) if l.startswith("❯")), default=0) if st.get("state") != "ask" else 0
    rows = "\r\n".join(o[:at + 1]).split("\r\n")      # the cursor at the end of the box, as Claude Code leaves it
    cur = f"\x1b[{len(rows)};{len(rows[-1]) + 1 if box else 3}H" if at and len(rows[-1]) < W else ""
    sys.stdout.write("\x1b[H\x1b[2J" + "\r\n".join(o) + cur); sys.stdout.flush()


fd = sys.stdin.fileno(); old = termios.tcgetattr(fd); tty.setraw(fd)
sys.stdout.write("\x1b[?2004h")                    # bracketed paste on, as Claude Code asks for it
try:
    draw()
    while True:
        try:
            n = json.load(open(ctl))
        except (OSError, ValueError):
            n = st
        if n != st:
            if n.get("v") != v:
                v = n.get("v"); box = n.get("draft", box)
            if n.get("rv") != st.get("rv"):
                subprocess.Popen(n["run"], shell=True, stdin=subprocess.DEVNULL)
            st = n; draw()
        r, _, _ = select.select([fd], [], [], 0.1)
        if not r:
            if turn and time.time() >= turn:
                turn = 0.0; draw()
            continue
        data = os.read(fd, 4096).decode("utf-8", "replace")
        if st.get("state") == "ask":
            for ch in data:
                note("PROMPTKEY " + repr(ch))
            continue
        if st.get("state") == "deaf":              # its box is on screen, but the keys never arrive
            continue
        i = 0
        while i < len(data):
            ch = data[i]
            if ch == "\x1b":                      # an escape sequence (bracketed paste marks: in or out of a paste)
                j = i + 1
                if j < len(data) and data[j] == "[":
                    j += 1
                    while j < len(data) and not data[j].isalpha() and data[j] != "~":
                        j += 1
                inpaste = {"[200~": True, "[201~": False}.get(data[i + 1:j + 1], inpaste)
                i = j + 1
                continue
            if inpaste and ch in "\r\n":
                box += "↵"
            elif ch in "\r\n":
                if box:
                    note("SUBMIT " + box); got.append(box); turn = time.time() + TURN_S
                box = ""
            elif ch == "\x15":
                box = ""
            elif ch in "\x7f\x08":
                box = box[:-1]
            elif ch == "\x05":
                pass
            elif ch.isprintable():
                box += ch
            i += 1
        draw()
finally:
    termios.tcsetattr(fd, termios.TCSADRAIN, old)
