#!/usr/bin/env python3
"""A stand-in for a Claude session in the resize benchmark: a full-screen program that redraws on every SIGWINCH
   (as Claude does), keeps printing coloured output, and shows the footer baton recognises a session by."""
import os, shutil, signal, sys, time
n, resized = 0, False


def draw():
    c, r = shutil.get_terminal_size()
    out = ["\x1b[H\x1b[2J"]
    for y in range(r - 3):
        k = (n + y) % 7
        out.append(f"\x1b[3{1 + k}m{('line %d of tick %d ' % (y, n) * 20)[:c]}\x1b[0m\r\n")
    out.append("─" * c + "\r\n")
    out.append(f"❯ \x1b[2msize {c}x{r}\x1b[0m\r\n")
    out.append("  ? for shortcuts · account 1 · fake")
    sys.stdout.write("".join(out)); sys.stdout.flush()


def winch(*_):                       # only note it: drawing from the handler could re-enter a write in progress
    global resized
    resized = True


signal.signal(signal.SIGWINCH, winch)
tick = float(os.environ.get("FAKE_TICK", "0.5"))
while True:
    draw(); n += 1
    end = time.time() + tick
    while time.time() < end and not resized:
        time.sleep(0.005)
    resized = False
