#!/usr/bin/env python3
"""A stand-in Claude for tests/exit-submit.py: draws Claude's input box (two rules, '❯ <text>', the account line) and
reads keys raw, as Claude does (C-e, C-u and BSpace edit; Enter submits). Every Enter is counted in $FAKE_OUT.
  FAKE_MODE=exits    /exit: Claude's last frame ('❯ /exit' and its slash menu) for FAKE_SHUTDOWN s, then it exits
  FAKE_MODE=stays    a submit empties the box; the process stays
  FAKE_MODE=menu     the first Enter after typing a slash command only picks it from the menu; the next submits
  FAKE_MODE=swallow  Enter does nothing: the text stays in the box"""
import os, select, sys, termios, time, tty
open("/proc/self/comm", "w").write("claude")
mode, out = os.environ.get("FAKE_MODE", "exits"), os.environ["FAKE_OUT"]
box, menu_open, log = "", False, ["● Ready for the next step.", ""]


def note(w):
    with open(out, "a") as f:
        f.write(w + "\n")


def draw(menu=False):
    rule = "\x1b[38;5;246m" + "─" * 100 + "\x1b[0m"
    lines = log[-10:] + ["", rule, "❯ " + (box if box else "\x1b[2mTry \"fix the tests\"\x1b[0m"), rule]
    lines += (["  /exit                    Exit the REPL"] if menu else ["  account 2 · 5h 12% · 7d 30%", "  ⏵⏵ bypass permissions on (shift+tab to cycle)"])
    sys.stdout.write("\x1b[H\x1b[2J" + "\r\n".join(lines)); sys.stdout.flush()


fd = sys.stdin.fileno(); old = termios.tcgetattr(fd); tty.setraw(fd)
try:
    draw()
    while True:
        r, _, _ = select.select([fd], [], [], 0.2)
        if not r:
            continue
        for ch in os.read(fd, 1024).decode("utf-8", "replace"):
            if ch in "\r\n":
                note("ENTER " + box)
                if mode == "swallow" or not box:
                    continue
                if mode == "menu" and box.startswith("/") and menu_open:
                    menu_open = False; box = box.rstrip() + " "; draw(); continue
                if box.strip() in ("/exit", "/quit") and mode in ("exits", "menu"):
                    draw(menu=True); time.sleep(float(os.environ.get("FAKE_SHUTDOWN", "2"))); sys.exit(0)
                log.append("❯ " + box); box = ""; draw()
            elif ch == "\x15":
                box = ""
            elif ch in "\x7f\x08":
                box = box[:-1]
            elif ch == "\x05":
                pass
            elif ch.isprintable():
                box += ch; menu_open = box.startswith("/")
        draw(menu=menu_open and mode == "menu")
finally:
    termios.tcsetattr(fd, termios.TCSADRAIN, old)
