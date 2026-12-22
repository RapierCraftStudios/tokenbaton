#!/usr/bin/env python3
"""A stand-in Claude session for tests/typing (test instance only): an input box the way Claude Code draws one. Raw
   mode; every key redraws the whole screen after a short delay (TUI_DELAY, default 0.008 s, like Ink's next frame),
   with the cursor left after the typed text. Backspace deletes, Ctrl+U clears, Enter 'sends' (shown above the box).
   It marks its pane idle like tokenbaton-hook, so baton lists it as a session in 'your move'."""
import os, select, sys, termios, threading, time, tty

open("/proc/self/comm", "w").write("claude")          # baton tells a session by a claude process in the pane
home, pane, sock = os.environ["TOKENBATON_HOME"], os.environ["TMUX_PANE"].lstrip("%"), os.environ["TMUX"].split(",")[0]
sid = "33333333-4444-4555-8666-" + str(int(time.time() * 1000))[-12:]
os.makedirs(home + "/panes", exist_ok=True)
f = f"{home}/panes/{pane}"
open(f + ".tmp", "w").write(f"idle {int(time.time())} {sid} {sock}\n")
os.replace(f + ".tmp", f)
idle_note = open(f).read()


def turn():
    """a prompt starts a short turn: the pane goes to busy and back, as tokenbaton-hook notes it"""
    for text, wait in ((f"busy {int(time.time())} {sid} {sock}\n", 1.0), (idle_note, 0)):
        open(f + ".tmp", "w").write(text); os.replace(f + ".tmp", f); time.sleep(wait)


delay = float(os.environ.get("TUI_DELAY") or 0.008)
fd = sys.stdin.fileno()
old = termios.tcgetattr(fd)
tty.setraw(fd)
buf, sent = "", []


def draw():
    out = ["\x1b[H\x1b[2J", "● Ready when you are.\r\n\r\n"]
    for x in sent[-5:]:
        out.append(f"> sent: {x}\r\n")
    out.append("\r\n" + "─" * 60 + "\r\n")
    out.append("❯ " + buf + "\r\n")
    out.append("─" * 60 + "\r\n  ⏵⏵ bypass permissions on (shift+tab to cycle)")
    row = 4 + len(sent[-5:]) + 1                       # 1-based row of the input line
    out.append(f"\x1b[{row};{3 + len(buf)}H")
    sys.stdout.write("".join(out))
    sys.stdout.flush()


try:
    draw()
    while True:
        r, _, _ = select.select([fd], [], [], 3600)
        if not r:
            continue
        data = os.read(fd, 4096).decode("utf-8", "replace")
        i = 0
        while i < len(data):
            c = data[i]
            if c == "\x1b":                            # an escape sequence (arrows, bracketed paste marks): skip it
                j = i + 1
                if j < len(data) and data[j] == "[":
                    j += 1
                    while j < len(data) and not data[j].isalpha() and data[j] != "~":
                        j += 1
                i = j + 1
                continue
            if c in ("\x7f", "\x08"):
                buf = buf[:-1]
            elif c == "\x15":
                buf = ""
            elif c in ("\r", "\n"):
                if buf:
                    sent.append(buf)
                    threading.Thread(target=turn, daemon=True).start()
                buf = ""
            elif c == "\x03":
                pass
            elif c >= " ":
                buf += c
            i += 1
        time.sleep(delay)
        draw()
finally:
    termios.tcsetattr(fd, termios.TCSADRAIN, old)
