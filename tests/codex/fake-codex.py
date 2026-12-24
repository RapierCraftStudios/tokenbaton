#!/usr/bin/env python3
"""A stand-in Codex TUI for tests/codex-sessions.py (never a real model call). Named `codex` (its comm), it keeps a
rollout open under $CODEX_HOME/sessions like Codex 0.177 does (session_meta, task_started / task_complete,
token_count with rate_limits) and draws Codex's screen: transcript, the '›' box between two rules, the status line.
  FAKE_SCREEN=approve|trust: start on that prompt (its options answer by number)
Typing: text goes into the box; Enter right after fast typing is taken as part of a paste (a new line), as Codex does;
Enter after a pause submits: task_started, then task_complete with a reply 1 s later. /quit exits.
A control file ($FAKE_CTL, optional) takes lines: 'busy', 'idle', 'limits P5 P7', 'limit-hit', and 'limit-error' (a turn
that ends the way the real Codex ended one on a usage limit: task_complete with "You've hit your usage limit ...").
Arguments as Codex takes them: `resume <id> [prompt]` reopens that thread's rollout; a prompt is submitted at once.
FAKE_RESUME_FAIL=<file>: while the file exists, a resumed thread's turns end in an error (a login that can't use it).
For tests/sendq.py: 'work <header>' starts a turn that runs until 'done', its status line the model's own header the way
Codex draws it ('◦ <header> (1m 02s • esc to interrupt)', cut to the pane's width); 'spam <kB>' writes that much tool
output to the rollout; 'run <command>' runs it in a shell; 'die' exits at once, mid-turn (no turn end written). $FAKE_SUBMITS gets 'SUBMIT <text>' per
submit and 'KEY_WHILE_WORKING' for any key typed while a 'work' turn runs."""
import glob, json, os, select, subprocess, sys, termios, time, tty, uuid

open("/proc/self/comm", "w").write("codex")
home = os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex")
VALUED = ("-a", "-s", "-c", "-m", "--model", "--add-dir", "-C", "--cd", "-p", "--profile", "--disable")
args, words, i = sys.argv[1:], [], 0
while i < len(args):
    if args[i] in VALUED:
        i += 2
    elif args[i].startswith("-"):
        i += 1
    else:
        words.append(args[i]); i += 1
resumed = words[:1] == ["resume"]
if resumed:
    words = words[1:]
sid = (words.pop(0) if resumed and words else "") or os.environ.get("FAKE_SID") or str(uuid.uuid4())
first = " ".join(words).strip()
day = time.strftime("%Y/%m/%d")
os.makedirs(os.path.join(home, "sessions", day), exist_ok=True)
old = glob.glob(os.path.join(home, "sessions", "*", "*", "*", f"rollout-*-{sid}.jsonl")) if resumed else []
rpath = old[0] if old else os.path.join(home, "sessions", day, f"rollout-{time.strftime('%Y-%m-%dT%H-%M-%S')}-{sid}.jsonl")
roll = open(rpath, "a", buffering=1)
ctl = os.environ.get("FAKE_CTL")
with open(os.path.join(os.environ.get("FAKE_OUT", "/dev/null")), "a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "home": home, "sid": sid, "rollout": rpath, "resumed": resumed,
                        "acct": open(os.path.join(home, "tokenbaton-account")).read().strip()
                        if os.path.exists(os.path.join(home, "tokenbaton-account")) else ""}) + "\n")


def ev(typ, payload):
    t = time.time()                        # milliseconds, as Codex writes them
    roll.write(json.dumps({"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + ".%03dZ" % (t % 1 * 1000), "type": typ,
                           "payload": payload}) + "\n")


if not old:
    ev("session_meta", {"id": sid, "cwd": os.getcwd(), "originator": "codex-tui"})
    ev("response_item", {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "<environment_context>x</environment_context>"}]})
lines, box, state, prompt, last_key = [], "", "idle", os.environ.get("FAKE_SCREEN", ""), 0.0
header, subs = "", os.environ.get("FAKE_SUBMITS")


def note(w):
    if subs:
        with open(subs, "a") as f:
            f.write(w + "\n")
turn = 0


def limits(p5, p7, hit=None):
    now = int(time.time())
    ev("event_msg", {"type": "token_count", "info": {"total_token_usage": {"input_tokens": 10}},
                     "rate_limits": {"limit_id": "codex", "primary": {"used_percent": p5, "window_minutes": 300, "resets_at": now + 3600},
                                     "secondary": {"used_percent": p7, "window_minutes": 10080, "resets_at": now + 86400 * 3},
                                     "plan_type": "plus", "rate_limit_reached_type": hit}})


def draw():
    out = ["\x1b[H\x1b[2J", "  >_ OpenAI Codex (v0.177.4)\r\n\r\n"]
    for l in lines[-12:]:
        out.append(l + "\r\n")
    if prompt == "approve":
        out += ["• Running git push origin main\r\n", "\r\n", "  Would you like to run the following command?\r\n", "\r\n",
                "  Reason: `/bin/bash -lc 'git push origin main'` requires approval: tokenbaton: pushes to a remote\r\n", "\r\n",
                "  $ git push origin main\r\n", "\r\n", "› 1. Yes, proceed (y)\r\n",
                "  2. No, and tell Codex what to do differently (esc)\r\n", "\r\n", "  Press enter to confirm or esc to cancel"]
    elif prompt == "trust":
        out += ["  Folder access\r\n", "  Trust this folder? Codex can read, edit, and run files here.\r\n", "\r\n",
                "› 1. Trust and continue\r\n", "  2. Back to Agent Command Center\r\n", "\r\n", "  enter continue · esc back · ^c quit"]
    else:
        cols = os.get_terminal_size(1).columns if os.isatty(1) else 100
        if state == "work":
            out.append(("◦ " + header + " (1m 02s • esc to interrupt)")[:cols - 1] + "…\r\n")
        elif state == "busy":
            out.append("• Working (3s • esc to interrupt)\r\n")
        out.append("\r\n" + "─" * 100 + "\r\n")
        out.append("\x1b[1m›\x1b[0m " + (box.replace("\n", "\r\n  ") if box else "\x1b[2mAsk Codex to do anything\x1b[0m") + "\r\n")
        out.append("─" * 100 + "\r\n")
        out.append("  gpt-6.1-sol medium · " + os.getcwd() + " · Fix the upload test\r\n")
        out.append("  ← for agents · ? for shortcuts")
    sys.stdout.write("".join(out))
    sys.stdout.flush()


def submit(text):
    global state, turn, box
    turn += 1
    lines.append("› " + text.replace("\n", " "))
    note("SUBMIT " + text)
    ev("event_msg", {"type": "task_started", "turn_id": f"t{turn}"})
    ev("response_item", {"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]})
    state, box = "busy", ""
    if text.strip() == "/quit":
        sys.exit(0)


fd = sys.stdin.fileno()
old = termios.tcgetattr(fd)
tty.setraw(fd)
due, seen_ctl = 0.0, (open(ctl).read() if ctl and os.path.exists(ctl) else "")   # a resumed Codex starts from now
try:
    draw()
    if first:
        submit(first); draw()
    while True:
        r, _, _ = select.select([fd], [], [], 0.2)
        now = time.time()
        if ctl and os.path.exists(ctl):
            c = open(ctl).read()
            if c != seen_ctl:
                for cmd in c[len(seen_ctl):].split("\n"):
                    w = cmd.split()
                    if not w:
                        continue
                    if w[0] == "work":
                        turn += 1; ev("event_msg", {"type": "task_started", "turn_id": f"t{turn}"})
                        state, header = "work", " ".join(w[1:]) or "Working"
                    elif w[0] == "done":
                        ev("event_msg", {"type": "task_complete", "turn_id": f"t{turn}", "last_agent_message": "ok"})
                        lines.append(f"• Reply {turn}: done."); lines.append(f"  Worked for 1m 2s • {time.strftime('%-I:%M %p')}")
                        state = "idle"
                    elif w[0] == "spam":
                        for _ in range(int(w[1])):
                            ev("response_item", {"type": "function_call_output", "call_id": f"c{turn}", "output": "x" * 1000})
                    elif w[0] == "run":                # a shell command, as a tool call would run it
                        subprocess.Popen(cmd[4:], shell=True, stdin=subprocess.DEVNULL)
                    elif w[0] == "die":
                        sys.exit(0)
                    elif w[0] == "busy":
                        turn += 1; ev("event_msg", {"type": "task_started", "turn_id": f"t{turn}"})
                    elif w[0] == "idle":
                        ev("event_msg", {"type": "task_complete", "turn_id": f"t{turn}", "last_agent_message": "ok"})
                    elif w[0] == "limits":
                        limits(float(w[1]), float(w[2]))
                    elif w[0] == "limit-hit":
                        limits(100, 100, "primary")
                    elif w[0] == "limit-error":
                        turn += 1; ev("event_msg", {"type": "task_started", "turn_id": f"t{turn}"})
                        limits(100, 64)
                        ev("event_msg", {"type": "task_complete", "turn_id": f"t{turn}", "last_agent_message": None,
                                         "error": {"message": "You've hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), or try again at 6:40 PM."}})
                        lines.append("■ You've hit your usage limit. Upgrade to Pro, or try again at 6:40 PM.")
                seen_ctl = c
                draw()
        if state == "busy" and due == 0.0:
            due = now + 1.0
        if state == "busy" and now >= due and resumed and os.path.exists(os.environ.get("FAKE_RESUME_FAIL") or "/nonexistent"):
            ev("event_msg", {"type": "task_complete", "turn_id": f"t{turn}", "last_agent_message": None,
                             "error": {"message": "stream error: this thread's encrypted content is not valid for this account"}})
            lines.append("■ stream error: this thread's encrypted content is not valid for this account")
            state, due = "idle", 0.0
            draw()
            continue
        if state == "busy" and now >= due:
            ev("response_item", {"type": "function_call", "name": "exec_command", "call_id": f"c{turn}",
                                 "arguments": json.dumps({"cmd": "npm test -- upload"})})
            ev("response_item", {"type": "function_call_output", "call_id": f"c{turn}", "output": "42 passing"})
            ev("response_item", {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": f"Reply {turn}: all tests pass."}]})
            ev("event_msg", {"type": "task_complete", "turn_id": f"t{turn}", "last_agent_message": f"Reply {turn}"})
            lines.append(f"• Reply {turn}: all tests pass.")
            lines.append("")
            lines.append(f"  Worked for 1s • {time.strftime('%-I:%M %p')}")
            state, due = "idle", 0.0
            draw()
        if not r:
            continue
        data = os.read(fd, 4096).decode("utf-8", "replace")
        if state == "work":                            # a held send must never type into a turn that runs
            note("KEY_WHILE_WORKING " + repr(data))
        for ch in data:
            if prompt:
                if ch in "12":
                    lines.append("✓ approved" if ch == "1" and prompt == "approve" else "✗ You canceled the request" if prompt == "approve" else "trusted")
                    prompt = ""
                continue
            if ch in ("\r", "\n"):
                if box and now - last_key < 0.15:          # a paste burst: Enter is a new line, not a send
                    box += "\n"
                elif box:
                    submit(box)
            elif ch in ("\x7f", "\x08"):
                box = box[:-1]
            elif ch == "\x15":
                box = box.rsplit("\n", 1)[0] if "\n" in box else ""
            elif ch == "\x05":
                pass
            elif ch == "\x1b":
                pass
            elif ch.isprintable():
                box += ch
                last_key = now
        draw()
finally:
    termios.tcsetattr(fd, termios.TCSADRAIN, old)
