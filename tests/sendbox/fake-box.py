#!/usr/bin/env python3
"""A stand-in Claude whose input box takes keys the way Claude Code 2.1.355 was measured to (2026-12-22), for
tests/sendbox.py and tests/sendbox/e2e.sh:
  - text is drawn wrapped; C-u deletes back to the start of the line *as drawn*, at a line's start it does nothing
  - a paste of several lines, or 800+ characters in one burst, folds to '[Pasted text #N +M lines]'; Backspace and C-u take
    the whole fold
  - a burst of more than 64 control keys is taken for a paste and dropped
  - Enter in the same burst as text is a new line in the box; Enter alone submits everything in it
  - a submit starts a turn: a working line for $FAKE_TURN_S, and a user entry in $FAKE_TRANSCRIPT
$FAKE_OUT gets 'SUBMIT <json text>' per submit. $FAKE_CTL: {"draft": text, "paste": bool, "v": n} puts text in the box;
{"mode": "lost1"} drops the first Enter, "lost" every Enter, "noturn" empties the box on Enter and does nothing,
"nl1" turns the first Enter into a new line, "nl" every Enter, "stuck" ignores the keys that delete; {"hint": text}: the
dim suggestion an empty box shows"""
import json, os, select, sys, termios, time, tty
open("/proc/self/comm", "w").write("claude")
ctl, out = os.environ["FAKE_CTL"], os.environ["FAKE_OUT"]
TURN_S, W = float(os.environ.get("FAKE_TURN_S") or 1.0), int(os.environ.get("FAKE_W") or 80)
st, box, cur, folds, turn, v, enters, got = {}, [], 0, 0, 0.0, None, 0, []      # box: characters and (text, label) folds


def note_state(s):
    """as tokenbaton-hook does, when run under a test instance"""
    home, tm = os.environ.get("TOKENBATON_HOME"), os.environ.get("TMUX", "")
    if home and os.environ.get("FAKE_SID"):
        f = f"{home}/panes/{os.environ['TMUX_PANE'].lstrip('%')}"
        open(f + ".tmp", "w").write(f"{s} {int(time.time())} {os.environ['FAKE_SID']} {tm.split(',')[0]}\n")
        os.replace(f + ".tmp", f)


def rows():
    """[(start, end)] of the lines as drawn"""
    r, a, w = [], 0, 0
    for i, c in enumerate(box):
        n = len(c[1]) if isinstance(c, tuple) else 1
        if c == "\n":
            r.append((a, i)); a, w = i + 1, 0
        elif w + n > W - 3:
            r.append((a, i)); a, w = i, n
        else:
            w += n
    return r + [(a, len(box))]


def draw():
    lines = ["".join(c[1] if isinstance(c, tuple) else c for c in box[a:b]) for a, b in rows()]
    o = ["● Ready."] + ["❯ " + g[:60] for g in got[-3:]] + [""]
    o += ["✢ Thinking… (3s · ↓ 1.1k tokens)", ""] if time.time() < turn else []
    o += ["─" * W, "❯ " + (lines[0] if box else "\x1b[2m" + st.get("hint", 'Try "fix the tests"') + "\x1b[0m")] + ["  " + l for l in lines[1:]] + ["─" * W]
    o += ["  account 1 · 5h 20% · 7d 41%", "  ⏵⏵ bypass permissions on (shift+tab to cycle)"]
    sys.stdout.write("\x1b[H\x1b[2J" + "\r\n".join(o)); sys.stdout.flush()


def insert(text, pasted):
    global cur, folds
    if pasted and "\n" in text or len(text) >= 800:
        folds += 1
        n = text.count("\n")
        add = [(text, f"[Pasted text #{folds}" + (f" +{n} line{'s' * (n > 1)}" if n else "") + "]")]
    else:
        add = list(text)
    box[cur:cur] = add; cur += len(add)


def submit():
    global cur, turn, enters
    enters += 1
    mode = st.get("mode", "")
    if mode == "lost" or (mode == "lost1" and enters == 1) or not box:
        return
    if mode == "nl" or (mode == "nl1" and enters == 1):
        insert("\n", False); return
    text = "".join(c[0] if isinstance(c, tuple) else c for c in box)
    box.clear(); cur = 0
    if mode == "noturn":
        return
    with open(out, "a") as f:
        f.write("SUBMIT " + json.dumps(text) + "\n")
    if os.environ.get("FAKE_TRANSCRIPT"):
        with open(os.environ["FAKE_TRANSCRIPT"], "a") as f:
            f.write(json.dumps({"type": "user", "message": {"role": "user", "content": text},
                                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
    got.append(text.replace("\n", " ")); turn = time.time() + TURN_S; note_state("busy")


def key(k):
    global cur
    a = next(a for a, b in reversed(rows()) if a <= cur)
    b = next(b for x, b in reversed(rows()) if x <= cur)
    if st.get("mode") == "stuck" and k != "C-e":
        return
    if k == "C-e":
        cur = b if b == len(box) or box[b] == "\n" else max(a, b - 1)      # a wrapped line's end is still on that line
    elif k == "C-u":
        del box[a:cur]; cur = a
    elif k == "BSpace" and cur:
        del box[cur - 1]; cur -= 1
    elif k == "C-k":
        del box[cur:b]
    elif k == "DC":
        del box[cur:cur + 1]


KEYS = {"\x05": "C-e", "\x15": "C-u", "\x7f": "BSpace", "\x08": "BSpace", "\x0b": "C-k"}
fd = sys.stdin.fileno(); old = termios.tcgetattr(fd); tty.setraw(fd)
sys.stdout.write("\x1b[?2004h")
buf = ""
try:
    note_state("idle"); draw()
    while True:
        try:
            n = json.load(open(ctl))
        except (OSError, ValueError):
            n = st
        if n != st:
            if n.get("v") != v:
                v = n.get("v"); box.clear(); cur = enters = 0
                insert(n.get("draft", ""), n.get("paste", False))
                cur = min(cur, n.get("cur", cur))
            st = n; draw()
        if turn and time.time() >= turn:
            turn = 0.0; note_state("idle"); draw()
        if not select.select([fd], [], [], 0.05)[0]:
            continue
        buf += os.read(fd, 65536).decode("utf-8", "replace")
        while select.select([fd], [], [], 0.01)[0]:                 # one burst: what came without a pause
            buf += os.read(fd, 65536).decode("utf-8", "replace")
        while "\x1b[200~" in buf and "\x1b[201~" in buf:
            pre, rest = buf.split("\x1b[200~", 1)
            body, buf = rest.split("\x1b[201~", 1)
            for c in pre:
                key(KEYS[c]) if c in KEYS else None
            insert(body.replace("\r\n", "\n").replace("\r", "\n"), True)
        if "\x1b[200~" in buf:
            continue
        data, buf = buf.replace("\x1b[3~", "\x04"), ""
        ctrls = sum(c in KEYS or c == "\x04" for c in data)
        text = "".join(c for c in data if c.isprintable() or c in "\r\n")
        if ctrls > 64:
            pass
        elif ctrls:
            for c in data:
                if c in KEYS or c == "\x04":
                    key(KEYS.get(c, "DC"))
                elif c.isprintable():
                    insert(c, False)
        elif data in ("\r", "\n"):
            submit()
        elif text:
            insert(text.replace("\r", "\n"), False)
        draw()
finally:
    termios.tcsetattr(fd, termios.TCSADRAIN, old)
