#!/usr/bin/env python3
"""A stand-in Claude session whose turn is over but which waits on its own background job, for a test instance only.
While $FAKE_JOB exists its last words are 'Waiting for the background build to finish.' (baton reads that as 'waiting on
its own job'); once the file is gone it works for a second and reports, as Claude does when a job's result arrives. Every
line it receives goes to $FAKE_OUT; /exit ends it. Usage: FAKE_SID=<uuid> FAKE_OUT=<file> FAKE_JOB=<file> fake-job.py"""
import os, sys, threading, time
open("/proc/self/comm", "w").write("claude")          # baton tells a session by a claude process in the pane
home, sid, out, job = (os.environ[k] for k in ("TOKENBATON_HOME", "FAKE_SID", "FAKE_OUT", "FAKE_JOB"))
pane, sock = os.environ["TMUX_PANE"].lstrip("%"), os.environ["TMUX"].split(",")[0]
f = f"{home}/panes/{pane}"
PROMPT = "─" * 32 + "\n❯ "


def state(word):
    open(f + ".tmp", "w").write(f"{word} {int(time.time())} {sid} {sock}\n")
    os.replace(f + ".tmp", f)


def show(text):
    sys.stdout.write("\x1b[2J\x1b[H● " + text + "\n\n" + PROMPT); sys.stdout.flush()


def last_words():
    show("Waiting for the background build to finish." if os.path.exists(job) else "The build passed. All of it is pushed.")


def watch():
    while os.path.exists(job):
        time.sleep(0.2)
    state("busy"); time.sleep(1); last_words(); state("idle")


state("idle"); last_words()
threading.Thread(target=watch, daemon=True).start()
for line in sys.stdin:                                 # cooked mode: C-u/BSpace from baton's clear_input edit the line
    line = line.strip()
    if line:
        open(out, "a").write(line + "\n")
    if line == "/exit":
        sys.exit(0)
    if line:                                           # a turn of its own, then the same last words
        state("busy"); time.sleep(1); state("idle")
    last_words()
