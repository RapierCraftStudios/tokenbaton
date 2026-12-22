#!/usr/bin/env python3
"""A stand-in Claude session with a transcript, for a test instance only. It sits idle; each line it gets starts a turn: the
line goes into its transcript, it works for FAKE_BUSY s (2), and ends with the text of the file FAKE_REPLY as its final
message. FAKE_SID, FAKE_TR (its transcript), FAKE_REPLY."""
import datetime, json, os, sys, time

open("/proc/self/comm", "w").write("claude")          # baton tells a session by a claude process in the pane
E = os.environ
f = f"{E['TOKENBATON_HOME']}/panes/{E['TMUX_PANE'].lstrip('%')}"
sock = E["TMUX"].split(",")[0]


def note(state):
    open(f + ".tmp", "w").write(f"{state} {int(time.time())} {E['FAKE_SID']} {sock}\n")
    os.replace(f + ".tmp", f)


def say(who, text):
    ts = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    with open(E["FAKE_TR"], "a") as t:
        t.write(json.dumps({"type": who, "timestamp": ts, "sessionId": E["FAKE_SID"], "message": {"role": who, "content": [{"type": "text", "text": text}]}}) + "\n")


prompt = "─" * 32 + "\n❯ "
os.makedirs(os.path.dirname(E["FAKE_TR"]), exist_ok=True)
say("user", "hello")
say("assistant", "Ready for the next step.")
note("idle")
sys.stdout.write("● Ready for the next step.\n\n" + prompt); sys.stdout.flush()
for line in sys.stdin:
    if not line.strip():
        continue
    say("user", line.strip())
    note("busy")
    sys.stdout.write("\n✢ Thinking… (2s · ↓ 31 tokens)\n"); sys.stdout.flush()
    time.sleep(float(E.get("FAKE_BUSY") or 2))
    reply = open(E["FAKE_REPLY"]).read()
    say("assistant", reply)
    note("idle")
    sys.stdout.write("\x1b[2J\x1b[3J\x1b[H● " + reply + "\n\n" + prompt); sys.stdout.flush()
