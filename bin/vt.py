"""A terminal's screen, from the bytes a program writes: what tmux keeps for a pane, for bin/panehost.py.

Screen.feed(text) takes output (escape sequences may be cut anywhere), Screen.line(row, True) gives a row back the way
`tmux capture-pane -e` prints it. No dependencies. Test: tests/winboard.py."""
import collections, functools, re, unicodedata

BOLD, DIM, ITALIC, UNDER, BLINK, REV, HIDE, STRIKE = (1 << i for i in range(8))
SGR_ON = {1: BOLD, 2: DIM, 3: ITALIC, 4: UNDER, 5: BLINK, 7: REV, 8: HIDE, 9: STRIKE}
SGR_OFF = {22: BOLD | DIM, 23: ITALIC, 24: UNDER, 25: BLINK, 27: REV, 28: HIDE, 29: STRIKE}
PLAIN = (0, "", "", "")                    # attributes, colour, background, link
BLANK = (" ", PLAIN)
GRAPH = dict(zip("`afgjklmnopqrstuvwxyz{|}~", "◆▒°±┘┐┌└┼⎺⎻─⎼⎽├┤┴┬│≤≥π≠£·"))
TOKEN = re.compile(r"\x1b\[([0-?]*)([ -/]*)([@-~])|\x1b([\]PX^_])((?:[^\x07\x1b\x9c]|\x1b(?!\\))*)(?:\x07|\x1b\\|\x9c)"
                   r"|\x1b([ -/]+)([0-~])|\x1b([0-OQ-WYZ\\`-~])|([\x00-\x1a\x1c-\x1f\x7f])|([^\x00-\x1f\x7f]+)")
MAX_HELD = 1 << 20                         # an unfinished escape string longer than this isn't one


@functools.lru_cache(8192)
def width(ch):
    if ch < "\u0300":
        return 1
    if unicodedata.combining(ch) or unicodedata.category(ch) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in "WF" else 1


class Row:
    __slots__ = ("cells", "wrapped")

    def __init__(self, n, st=PLAIN):
        self.cells, self.wrapped = [(" ", st)] * n, False


def _sgr(st):
    a, fg, bg, _ = st
    return "".join(f"\x1b[{n}m" for n, bit in SGR_ON.items() if a & bit) + (f"\x1b[{fg}m" if fg else "") + (f"\x1b[{bg}m" if bg else "")


class Screen:
    def __init__(self, cols=120, rows=40, history=5000, reply=None):
        self.cols, self.rows, self.reply = cols, rows, reply or (lambda s: None)
        self.history = collections.deque(maxlen=history)
        self.title, self._held = "", ""
        self.reset()

    def reset(self):
        self.lines = [Row(self.cols) for _ in range(self.rows)]
        self.x = self.y = 0
        self.st, self.top, self.bot, self.pend = PLAIN, 0, self.rows - 1, False
        self.modes, self.main, self.saved, self.g, self.last = {7, 25}, None, None, [False, False, 0], " "

    alt = property(lambda s: s.main is not None)
    mouse = property(lambda s: 1006 in s.modes and bool(s.modes & {1000, 1002, 1003}))

    # ── output ──
    def feed(self, data):
        s, i = self._held + data, 0
        self._held = ""
        while i < len(s):
            m = TOKEN.match(s, i)
            if not m:
                if s[i] == "\x1b" and len(s) - i < MAX_HELD:      # cut off mid-sequence: the rest is on its way
                    self._held = s[i:]
                    return
                i += 1
                continue
            i = m.end()
            if m[10]:
                self.text(m[10])
            elif m[9]:
                self.control(m[9])
            elif m[3]:
                self.csi(m[1], m[2], m[3])
            elif m[4]:
                if m[4] == "]":
                    self.osc(m[5])
            elif m[6]:
                if m[6] in "()":
                    self.g["()".index(m[6])] = m[7] == "0"
            elif m[8]:
                self.esc(m[8])

    def text(self, s):
        for ch in s:
            if self.g[self.g[2]]:
                ch = GRAPH.get(ch, ch)
            n = width(ch)
            row = self.lines[self.y]
            if not n:                                              # joins the character before it
                at = self.x if self.pend else self.x - 1
                while at > 0 and row.cells[at][0] == "":
                    at -= 1
                if at >= 0:
                    c, st = row.cells[at]
                    row.cells[at] = (c + ch, st)
                continue
            if self.pend or self.x + n > self.cols:
                if 7 in self.modes:
                    row.wrapped = True
                    self.x = 0
                    self.linefeed()
                    row = self.lines[self.y]
                else:
                    self.x = max(0, self.cols - n)
                self.pend = False
            c = row.cells
            if c[self.x][0] == "" and self.x:                      # over half of a wide character: the other half goes
                c[self.x - 1] = (" ", c[self.x - 1][1])
            if self.x + n < self.cols and c[self.x + n][0] == "":
                c[self.x + n] = (" ", c[self.x + n][1])
            c[self.x] = (ch, self.st)
            if n == 2 and self.x + 1 < self.cols:
                c[self.x + 1] = ("", self.st)
            self.last = ch
            self.x += n
            if self.x >= self.cols:
                self.x, self.pend = self.cols - 1, True

    def control(self, c):
        if c in "\n\x0b\x0c":
            self.lines[self.y].wrapped = False
            self.pend = False
            self.linefeed()
        elif c == "\r":
            self.x, self.pend = 0, False
        elif c == "\b":
            self.x, self.pend = max(0, self.x - 1), False
        elif c == "\t":
            self.x = min(self.cols - 1, (self.x // 8 + 1) * 8)
        elif c in "\x0e\x0f":
            self.g[2] = int(c == "\x0e")

    def linefeed(self):
        if self.y == self.bot:
            self.scroll(1)
        elif self.y < self.rows - 1:
            self.y += 1

    def blank(self):
        return Row(self.cols, (0, "", self.st[2], "") if self.st[2] else PLAIN)

    def scroll(self, n, top=None):
        """n lines up (or down, negative) inside the margins; what leaves the top of the whole screen is history"""
        t, b = self.top if top is None else top, self.bot
        for _ in range(min(abs(n), b - t + 1)):
            if n > 0:
                gone = self.lines.pop(t)
                if t == 0 and top is None and not self.alt:
                    self.history.append(gone)
                self.lines.insert(b, self.blank())
            else:
                self.lines.pop(b)
                self.lines.insert(t, self.blank())

    def esc(self, c):
        if c == "7":
            self.saved = (self.x, self.y, self.st)
        elif c == "8":
            x, y, self.st = self.saved or (0, 0, PLAIN)
            self.move(x, y)
        elif c in "DE":
            self.x = 0 if c == "E" else self.x
            self.linefeed()
        elif c == "M":
            if self.y == self.top:
                self.scroll(-1)
            else:
                self.y = max(0, self.y - 1)
        elif c == "c":
            self.reset()

    def osc(self, s):
        k, _, v = s.partition(";")
        if k in ("0", "2"):
            self.title = v[:300]
        elif k == "8":
            _, _, url = v.partition(";")
            self.st = (*self.st[:3], v if url else "")

    def move(self, x, y):
        self.x, self.y, self.pend = max(0, min(self.cols - 1, x)), max(0, min(self.rows - 1, y)), False

    def erase(self, y, a, b):
        self.lines[y].cells[a:b] = self.blank().cells[a:b]

    def csi(self, p, mid, c):
        priv = p[:1] if p[:1] in ("?", ">", "<", "=") else ""
        if c == "m" and not priv and not mid:
            return self.sgr(p)
        ns = [int(x.split(":")[0]) if x.split(":")[0].isdigit() else 0 for x in p[len(priv):].split(";")]
        n = max(1, ns[0])
        if priv == "?" and c in "hl":
            for m in ns:
                self.mode(m, c == "h")
        elif c == "c" and not mid:                                 # what terminal is this? ConPTY waits for the answer
            if priv in ("", ">"):
                self.reply("\x1b[?62;22c" if not priv else "\x1b[>0;10;1c")
        elif c == "n" and ns[0] == 6:
            self.reply(f"\x1b[{self.y + 1};{self.x + 1}R")
        elif priv or mid:
            return
        elif c == "A":
            self.move(self.x, max(self.y - n, self.top if self.y >= self.top else 0))
        elif c in "Be":
            self.move(self.x, min(self.y + n, self.bot if self.y <= self.bot else self.rows - 1))
        elif c in "Ca":
            self.move(self.x + n, self.y)
        elif c == "D":
            self.move(self.x - n, self.y)
        elif c == "E":
            self.move(0, self.y + n)
        elif c == "F":
            self.move(0, self.y - n)
        elif c in "G`":
            self.move(n - 1, self.y)
        elif c == "d":
            self.move(self.x, n - 1)
        elif c in "Hf":
            self.move((max(1, ns[1]) if len(ns) > 1 else 1) - 1, n - 1)
        elif c == "J":
            self.pend = False
            if ns[0] == 3:
                self.history.clear()
            else:
                if ns[0] == 0:
                    self.erase(self.y, self.x, self.cols)
                elif ns[0] == 1:
                    self.erase(self.y, 0, self.x + 1)
                for y in {0: range(self.y + 1, self.rows), 1: range(self.y), 2: range(self.rows)}.get(ns[0], ()):
                    self.lines[y] = self.blank()
        elif c == "K":
            self.pend = False
            a, b = {0: (self.x, self.cols), 1: (0, self.x + 1), 2: (0, self.cols)}.get(ns[0], (0, 0))
            self.erase(self.y, a, b)
        elif c in "LM" and self.top <= self.y <= self.bot:
            self.scroll(n if c == "M" else -n, top=self.y)
        elif c in "@PX":
            cs, blank = self.lines[self.y].cells, self.blank().cells
            n = min(n, self.cols - self.x)
            if c == "@":
                cs[self.x:] = blank[:n] + cs[self.x:self.cols - n]
            elif c == "P":
                cs[self.x:] = cs[self.x + n:] + blank[:n]
            else:
                cs[self.x:self.x + n] = blank[:n]
        elif c == "S":
            self.scroll(n)
        elif c == "T":
            self.scroll(-n)
        elif c == "b":
            self.text(self.last * min(n, self.cols * self.rows))
        elif c == "r":
            t, b = n - 1, (ns[1] if len(ns) > 1 and ns[1] else self.rows) - 1
            if t < min(b, self.rows - 1):
                self.top, self.bot = t, min(b, self.rows - 1)
                self.move(0, 0)
        elif c == "s":
            self.esc("7")
        elif c == "u":
            self.esc("8")

    def mode(self, m, on):
        if m in (47, 1047, 1049):
            if on and not self.alt:
                self.main = (self.lines, self.x, self.y, self.st)
                self.lines = [Row(self.cols) for _ in range(self.rows)]
            elif not on and self.alt:
                self.lines, x, y, self.st = self.main
                self.main = None
                self.move(x, y)
            self.top, self.bot = 0, self.rows - 1
        elif on:
            self.modes.add(m)
        else:
            self.modes.discard(m)

    def sgr(self, p):
        a, fg, bg, link = self.st
        ps = p.replace(":", ";").split(";") if ":" not in p else [x for y in p.split(";") for x in self._sub(y)]
        i = 0
        while i < len(ps):
            n = int(ps[i]) if ps[i].isdigit() else 0
            if n == 0:
                a, fg, bg = 0, "", ""
            elif n in SGR_ON:
                a |= SGR_ON[n]
            elif n in SGR_OFF:
                a &= ~SGR_OFF[n]
            elif 30 <= n <= 37 or 90 <= n <= 97:
                fg = str(n)
            elif 40 <= n <= 47 or 100 <= n <= 107:
                bg = str(n)
            elif n == 39:
                fg = ""
            elif n == 49:
                bg = ""
            elif n in (38, 48, 58):
                k = {"5": 3, "2": 5}.get(ps[i + 1] if i + 1 < len(ps) else "", 1)
                if k > 1 and i + k <= len(ps):
                    v = ";".join(x or "0" for x in ps[i:i + k])
                    fg, bg = (v, bg) if n == 38 else (fg, v) if n == 48 else (fg, bg)
                i += k - 1
            i += 1
        self.st = (a, fg, bg, link)

    @staticmethod
    def _sub(p):
        """one parameter with colons: 38:2::r:g:b and 38:5:n as the plain form, 4:3 as underline, 4:0 as none"""
        f = p.split(":")
        if len(f) == 1:
            return f
        if f[0] == "4":
            return ["24" if f[1] == "0" else "4"]
        return [f[0], "2", *f[-3:]] if f[1] == "2" else f[:3]

    # ── size ──
    def resize(self, cols, rows):
        def fit(lines, y, keep):
            for r in lines:
                if len(r.cells) != cols:
                    r.cells = r.cells[:cols] + [BLANK] * (cols - len(r.cells))
                    if r.cells[-1][0] and width(r.cells[-1][0][0]) == 2:
                        r.cells[-1] = BLANK
            while len(lines) > rows:
                if len(lines) - 1 > y:                             # what is below the cursor goes first
                    lines.pop()
                else:
                    gone = lines.pop(0); y -= 1
                    if keep:
                        self.history.append(gone)
            lines += [Row(cols) for _ in range(rows - len(lines))]
            return max(0, y)
        self.y = fit(self.lines, self.y, not self.alt)
        if self.alt:
            l, x, y, st = self.main
            self.main = (l, min(x, cols - 1), fit(l, y, True), st)
        self.cols, self.rows, self.top, self.bot, self.pend = cols, rows, 0, rows - 1, False
        self.x = min(self.x, cols - 1)

    # ── reading it back ──
    def line(self, row, styled=False):
        cells = row.cells
        n = len(cells)
        while n and cells[n - 1][0] == " " and not (styled and (cells[n - 1][1][2] or cells[n - 1][1][0] & REV)):
            n -= 1
        if not styled:
            return "".join(c[0] for c in cells[:n])
        out, cur = [], PLAIN
        for ch, st in cells[:n]:
            if st != cur:
                if st[3] != cur[3]:
                    out.append(f"\x1b]8;{st[3] or ';'}\x1b\\")
                if st[:3] != cur[:3]:
                    out.append(("\x1b[0m" if cur[:3] != PLAIN[:3] else "") + _sgr(st))
                cur = st
            out.append(ch)
        if cur[3]:
            out.append("\x1b]8;;\x1b\\")
        if cur[:3] != PLAIN[:3]:
            out.append("\x1b[0m")
        return "".join(out)

    def capture(self, start=None, end=None, styled=False, join=False):
        """rows start..end as text: 0 is the screen's first, negative is history, None is the screen's own edge"""
        h = len(self.history)
        a = h + (0 if start is None else -h if start == "-" else max(-h, start))
        b = h + (self.rows - 1 if end in (None, "-") else min(self.rows - 1, end))
        rows = [self.history[i] if i < h else self.lines[i - h] for i in range(a, b + 1)]
        out, more = [], False
        for r in rows:
            t = self.line(r, styled)
            if join and more:
                out[-1] += t
            else:
                out.append(t)
            more = r.wrapped
        return "\n".join(out) + "\n" if out else ""
