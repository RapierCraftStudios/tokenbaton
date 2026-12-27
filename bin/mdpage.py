"""A Markdown report as a web page. Text in, bytes out; no state, no I/O, no script in the page.

Used by baton (/r/<key>/...md, bin/tokenbaton-board-web) and by the report server (bin/tokenbaton-reports). The file on
disk is never changed.

The file is untrusted. Its text only ever reaches the page through esc(), so HTML in it is shown as text (only <br> works,
and comments are left out), and an address is kept only when url() knows its scheme. CSP says the same again: the page may
run nothing. What it reads is GitHub's Markdown without raw HTML: headings, paragraphs, lists, tasks, tables, quotes,
code, links (also [text][id]), images, emphasis. Relative addresses are left relative: the page has the file's own address.
"""
import html, re

MAX = 1 << 20                   # a longer file is shown as its text
DEPTH = 12                      # quotes and lists inside each other; deeper ones are text

# baton's black and light themes (:root and [data-theme="light"] in tokenbaton-board-web.html)
DARK = ("color-scheme:dark;--bg:oklch(0.115 0 0);--panel:oklch(0.19 0 0);--line:oklch(0.285 0 0);--text:oklch(0.96 0 0);--body:oklch(0.88 0 0);"
        "--dim:oklch(0.76 0 0);--hl:oklch(0.76 0.11 255)")
LIGHT = ("color-scheme:light;--bg:oklch(0.975 0 0);--panel:oklch(0.94 0 0);--line:oklch(0.8 0 0);--text:oklch(0.2 0 0);--body:oklch(0.28 0 0);"
         "--dim:oklch(0.38 0 0);--hl:oklch(0.5 0.16 255)")
CSS = ("*{box-sizing:border-box}html{background:var(--bg);-webkit-text-size-adjust:100%;text-size-adjust:100%}"
       "body{margin:0 auto;max-width:900px;padding:28px 32px 64px;color:var(--body);font:16px/1.6 Inter,system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;overflow-wrap:break-word}"
       "h1,h2,h3,h4,h5,h6{color:var(--text);line-height:1.3;margin:1.7em 0 .6em;text-wrap:balance}h1{font-size:1.75em}h2{font-size:1.35em;padding-bottom:.3em;border-bottom:1px solid var(--line)}"
       "h3{font-size:1.13em}h4,h5,h6{font-size:1em}body>:first-child{margin-top:0}"
       "p,ul,ol,pre,blockquote,.t{margin:0 0 1em}ul,ol{padding-left:1.6em}li{margin:.3em 0}li>ul,li>ol{margin:.3em 0}li.k{list-style:none;margin-left:-1.5em}li.k input{margin:0 .5em 0 0}"
       "a{color:var(--hl);text-underline-offset:2px}strong{color:var(--text)}img{max-width:100%;height:auto;vertical-align:middle}"
       "code,pre{font-family:'JetBrains Mono','SF Mono',Menlo,Consolas,ui-monospace,monospace}code{font-size:.88em;background:var(--panel);border-radius:4px;padding:.12em .35em;overflow-wrap:anywhere}"
       "pre{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px;overflow-x:auto;font-size:13.5px;line-height:1.5}pre code{font-size:1em;background:none;padding:0;overflow-wrap:normal}"
       "blockquote{border-left:3px solid var(--line);padding-left:1em;color:var(--dim)}hr{border:0;border-top:1px solid var(--line);margin:2em 0}"
       ".t{overflow-x:auto}table{border-collapse:collapse;font-size:.93em;line-height:1.45}th,td{border:1px solid var(--line);padding:7px 11px;text-align:left;vertical-align:top}th{background:var(--panel);color:var(--text)}"
       ".c{text-align:center}.r{text-align:right}"
       # as baton's own: WebKit's would be light in a dark tile on a light device
       "::-webkit-scrollbar{width:10px;height:10px;background:var(--bg)}::-webkit-scrollbar-thumb{background:var(--line);border-radius:10px;border:3px solid var(--bg)}"
       # a wide table scrolls inside itself on a phone; its columns stay wide enough to read
       "@media(max-width:600px){body{padding:18px 16px 48px}th,td{min-width:6.5em;padding:6px 9px}}")

# no script, frame, form or <base>, whatever the text says. {} : baton's own script, by its hash
CSP = "default-src 'none'; img-src http: https:; style-src 'unsafe-inline'; script-src {}; base-uri 'none'; form-action 'none'"

esc = html.escape
PUNCT = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})([^\n]*)$")
HEAD = re.compile(r" {0,3}(#{1,6})(?:[ \t]+(.*))?$")
RULE = re.compile(r" {0,3}([-*_])[ \t]*(?:\1[ \t]*){2,}$")
ITEM = re.compile(r"( {0,3})([-*+]|\d{1,9}[.)])( +|$)")
QUOTE = re.compile(r" {0,3}> ?")
CELL = re.compile(r"[ \t]*:?-+:?[ \t]*$")
REF = re.compile(r" {0,3}\[([^\[\]]{1,200})\]:[ \t]{0,20}<?([^\s<>]+)>?[ \t]{0,20}(?:\"[^\"]*\"|'[^']*'|\([^()]*\))?[ \t]{0,20}$")
TITLE = re.compile(r"\s+(?:\"[^\"]{0,500}\"|'[^']{0,500}'|\([^()]{0,500}\))\s*\)|\s*\)")
STOP = re.compile(r"[\\() \n]")
AUTO = re.compile(r"<((?:https?://|mailto:)[^\s<>]{1,2000})>", re.I)
BR = re.compile(r"<br\s{0,3}/?>", re.I)
BARE = re.compile(r"https?://[^\s<>`|\"]{1,2000}", re.I)
SPECIAL = re.compile(r"[\\`*_~!\[\]<\n]|\bhttps?://", re.I)
ENTITY = re.compile(r"&(?:#\d{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z]\w{1,31});")


def plain(t):
    """&amp; and the like as the characters they stand for; only with their ; (an address may hold &copy=1)"""
    return ENTITY.sub(lambda m: html.unescape(m[0]), t)


def url(u):
    """an address that may go in the page, or None. Known schemes only; anything else that has one (javascript:, data:,
    file:) is refused, also when it is written with entities, spaces or control characters"""
    u = re.sub(r"[\x00-\x20\x7f-\xa0\u2028\u2029]", lambda m: "%20" if m[0] == " " else "", plain(u).strip())
    m = re.match(r"([^/?#]*?):", u)
    return u if not m or m[1].lower() in ("http", "https", "mailto") else None


class Doc:
    """one file: its link definitions, the ids of its headings, its first heading"""

    def __init__(self, text, scheme=""):
        self.scheme, self.refs, self.ids, self.title = scheme, {}, {}, ""
        text = re.sub(r"\r\n?", "\n", text).lstrip("\ufeff").replace("\0", "\ufffd")
        self.lines, fence, comment = [], "", False
        raw = text.split("\n")
        end = max((k for k, x in enumerate(raw) if "-->" in x), default=-1)       # a <!-- after this is never closed: text
        for k, x in enumerate(raw):
            m = FENCE.match(x.lstrip(" \t"))
            if fence:
                if m and m[1].startswith(fence) and not m[2].strip():
                    fence = ""
            elif comment:                                        # <!-- ... --> on lines of its own
                comment = "-->" not in x
                continue
            elif m and not (m[1][0] == "`" and "`" in m[2]):
                fence = m[1]
            elif k <= end and re.match(r" {0,3}<!--", x) and (k < end or "-->" in x):
                comment = "-->" not in x
                if comment or not x.split("-->", 1)[1].strip():
                    continue
                x = x.split("-->", 1)[1]
            else:
                r = REF.match(x)
                if r and not r[1].startswith("^"):
                    self.refs.setdefault(" ".join(r[1].lower().split()), r[2])
                    continue
            # tabs only at the start of a line, where they are indentation
            n = len(x) - len(x.lstrip(" \t"))
            self.lines.append(x[:n].expandtabs(4) + x[n:] if "\t" in x[:n] else x)

    # ── text inside a block ──
    def link(self, u, label):
        u = url(u)
        if u is None:
            return label
        away = re.match(r"(?i)https?:|//", u)
        if self.scheme and not away and re.match(r"(?i)[^?#:]+\.(md|markdown)(#|$)", u):      # another report: the same theme
            p, h, f = u.partition("#")
            u = p + "?scheme=" + self.scheme + h + f
        return f'<a href="{esc(u)}"' + (' target="_blank" rel="noopener noreferrer"' if away else "") + f">{label}</a>"

    def dest(self, s, i):
        """the (address "title") that starts at s[i]: (address, where it ends), or None"""
        i += 1
        while i < len(s) and s[i] in " \n":
            i += 1
        if s[i:i + 1] == "<":
            e = s.find(">", i, i + 2000)
            if e < 0:
                return None
            u, i = s[i + 1:e], e + 1
        else:
            j, deep, end = i, 0, min(len(s), i + 2000)
            while j < end:
                m = STOP.search(s, j, end)
                j = m.start() if m else end
                if not m or m[0] in " \n" or m[0] == ")" and not deep:
                    break
                if m[0] == "\\":
                    j += s[j + 1:j + 2] in PUNCT          # the next one is only itself
                else:
                    deep += 1 if m[0] == "(" else -1
                    if deep > 8:                                 # no real address has more, and they would be read over and over
                        return None
                j += 1
            u, i = s[i:j], j
        m = TITLE.match(s, i)
        return (re.sub(r"\\([!-/:-@\[-`{-~])", r"\1", u), m.end()) if m else None

    def inline(self, s, links=True):
        """emphasis as CommonMark does it: a list of text and delimiter runs, matched up at the end"""
        out, runs, i, n = [], [], 0, len(s)
        ticks, closing, stack, uncommented = {}, {}, [], False
        for m in re.finditer(r"`+", s):                          # where a run of each length is, for the end of a code span
            ticks.setdefault(len(m[0]), []).append(m.start())
        for v in ticks.values():
            v.reverse()
        j = 0
        while j < n:                                             # each [ and its ]
            c = s[j]
            if c == "\\":
                j += 1
            elif c == "[":
                stack.append(j)
            elif c == "]" and stack:
                closing[stack.pop()] = j
            j += 1
        text = lambda t: out.append(esc(plain(t)))
        while i < n:
            m = SPECIAL.search(s, i)
            if not m:
                text(s[i:])
                break
            if m.start() > i:
                text(s[i:m.start()])
                i = m.start()
            c = s[i]
            if c == "\\":
                if s[i + 1:i + 2] == "\n":
                    out.append("<br>\n")
                    i += 2
                elif i + 1 < n and s[i + 1] in PUNCT:
                    out.append(esc(s[i + 1]))
                    i += 2
                else:
                    out.append("\\")
                    i += 1
            elif c == "`":
                k = i
                while k < n and s[k] == "`":
                    k += 1
                v = ticks.get(k - i, [])
                while v and v[-1] < k:
                    v.pop()
                if v:
                    t = s[k:v[-1]].replace("\n", " ")
                    if t[:1] == t[-1:] == " " and t.strip():
                        t = t[1:-1]
                    out.append("<code>" + esc(t) + "</code>")
                    i = v[-1] + (k - i)
                else:
                    out.append(s[i:k])
                    i = k
            elif c in "*_~":
                k = i
                while k < n and s[k] == c:
                    k += 1
                a, b = s[i - 1:i] or " ", s[k:k + 1] or " "
                pa, pb = not a.isalnum() and not a.isspace(), not b.isalnum() and not b.isspace()
                left = not b.isspace() and (not pb or a.isspace() or pa)
                right = not a.isspace() and (not pa or b.isspace() or pb)
                if c == "_":
                    left, right = left and (not right or pa), right and (not left or pb)
                if (left or right) and (c != "~" or k - i == 2):
                    runs.append([len(out), c, k - i, left, right, k - i])
                out.append(s[i:k])
                i = k
            elif c == "\n":
                hard = len(out) and s[max(0, i - 2):i] == "  "
                out.append("<br>\n" if hard else "\n")
                i += 1
            elif c == "[" or c == "!" and s[i + 1:i + 2] == "[":
                img = c == "!"
                o = i + img
                e, got = closing.get(o), None
                if e is not None and (img or links):
                    if s[e + 1:e + 2] == "(":
                        got = self.dest(s, e + 1)
                    if not got and self.refs:
                        a, b, end = o + 1, e, e + 1
                        if s[e + 1:e + 2] == "[" and closing.get(e + 1):
                            end = closing[e + 1] + 1
                            a, b = (e + 2, end - 1) if end - e > 3 else (a, b)
                        u = self.refs.get(" ".join(s[a:b].lower().split())) if b - a <= 200 else None
                        got = (u, end) if u else None
                if got:
                    label = s[o + 1:e]
                    if img:
                        u, alt = url(got[0]), esc(plain(re.sub(r"[*_`\[\]]", "", label)))
                        out.append(alt if u is None else f'<img src="{esc(u)}" alt="{alt}">')
                    else:
                        out.append(self.link(got[0], self.inline(label, False)))
                    i = got[1]
                else:
                    out.append(s[i:o + 1])
                    i = o + 1
            elif c == "<":
                m = BR.match(s, i)
                if m:
                    out.append("<br>")
                    i = m.end()
                    continue
                m = AUTO.match(s, i)
                if m:
                    t = esc(m[1])
                    out.append(self.link(m[1], t) if links else t)
                    i = m.end()
                    continue
                e = s.find("-->", i + 4) if not uncommented and s.startswith("<!--", i) else 0
                uncommented = uncommented or e < 0
                if e > 0:
                    i = e + 3
                else:
                    out.append("&lt;")
                    i += 1
            elif c in "hH":
                m = BARE.match(s, i) if links else None
                if m:
                    t = m[0].rstrip(".,;:!?'*_~")
                    while t.endswith(")") and t.count(")") > t.count("("):
                        t = t[:-1].rstrip(".,;:!?'*_~")
                    out.append(self.link(t, esc(plain(t))))
                    i += len(t)
                else:
                    out.append(c)
                    i += 1
            else:
                out.append(esc(c))
                i += 1
        self.emphasis(out, runs)
        return "".join(out)

    @staticmethod
    def emphasis(out, runs):
        """puts the tags in: CommonMark's "process emphasis". run: [place in out, char, left, opens, closes, length]"""
        opened, closed = {}, {}                                  # tags that go right after / right before a run's leftover
        stack, floor = [], {}
        for r in runs:
            at, c, _, opens, closes, size = r
            while closes and r[2]:
                key, k = (c, opens, size % 3), len(stack) - 1
                low = floor.get(key, -1)
                while k >= 0 and stack[k][0] > low:
                    o = stack[k]
                    if o[1] == c and not ((o[4] or opens) and (o[5] + size) % 3 == 0 and (o[5] % 3 or size % 3)):
                        break
                    k -= 1
                else:
                    k = -1
                if k < 0:
                    floor[key] = stack[-1][0] if stack else -1     # nothing before here will ever match this kind
                    break
                o = stack[k]
                del stack[k + 1:]
                use = 2 if c == "~" or min(o[2], r[2]) >= 2 else 1
                tag = "del" if c == "~" else "strong" if use == 2 else "em"
                opened.setdefault(o[0], []).insert(0, f"<{tag}>")
                closed.setdefault(at, []).append(f"</{tag}>")
                o[2] -= use
                r[2] -= use
                if not o[2]:
                    stack.pop()
            if opens and r[2]:
                stack.append(r)
        for at, c, left, *_ in runs:
            out[at] = "".join(closed.get(at, ())) + c * left + "".join(opened.get(at, ()))

    # ── blocks ──
    def heading(self, n, s):
        t = self.inline(s.strip())
        name = html.unescape(re.sub(r"<[^>]*>", "", t)).strip()
        self.title = self.title or name
        i = re.sub(r"[^\w\- ]", "", name.lower()).replace(" ", "-") or "section"          # as GitHub names them
        k = self.ids[i] = self.ids.get(i, -1) + 1
        return f'<h{n} id="{esc(i)}{"-%d" % k if k else ""}">{t}</h{n}>'

    @staticmethod
    def cells(x):
        """a table row's cells: | splits, but not \\| or one inside `code`"""
        x = x.strip()
        x = x[1:] if x.startswith("|") else x
        out, cur, i, code = [], "", 0, 0
        last = {len(m[0]): m.start() for m in re.finditer(r"`+", x)}
        while i < len(x):
            c = x[i]
            if c == "\\" and x[i + 1:i + 2] == "|":
                cur += "|"
                i += 2
                continue
            if c == "`":
                k = i
                while k < len(x) and x[k] == "`":
                    k += 1
                if code == k - i:
                    code = 0
                elif not code and last.get(k - i, 0) >= k:
                    code = k - i
                cur += x[i:k]
                i = k
                continue
            if c == "|" and not code:
                out.append(cur)
                cur = ""
            else:
                cur += c
            i += 1
        return out + [cur] if cur.strip() else out

    def starts(self, x, para=True):
        """does this line start a block of its own (so it ends the paragraph before it)?"""
        m = ITEM.match(x)
        if m and not (para and (not x[m.end():].strip() or m[2][0].isdigit() and int(m[2][:-1]) != 1)):
            return True
        f = FENCE.match(x)
        return bool(f and not (f[1][0] == "`" and "`" in f[2]) or HEAD.match(x) or RULE.match(x) or QUOTE.match(x))

    def table(self, L, i):
        """the cells' alignment when a table starts at line i, else None"""
        if i + 1 >= len(L) or "|" not in L[i] or "-" not in L[i + 1]:
            return None
        d = self.cells(L[i + 1])
        if not d or not all(CELL.match(x) for x in d) or len(self.cells(L[i])) != len(d):
            return None
        return [{(1, 1): ' class="c"', (0, 1): ' class="r"'}.get((x.strip()[0] == ":", x.strip()[-1] == ":"), "") for x in d]

    def blocks(self, L, deep=0, tight=False):
        out, i, n = [], 0, len(L)
        if deep > DEPTH:
            return "<p>" + esc("\n".join(L)) + "</p>"
        while i < n:
            x = L[i]
            if not x.strip():
                i += 1
                continue
            if x.startswith("    "):                             # indented code
                j = i
                while j < n and (L[j].startswith("    ") or not L[j].strip()):
                    j += 1
                out.append("<pre><code>" + esc("\n".join(y[4:] for y in L[i:j]).rstrip()) + "\n</code></pre>")
                i = j
                continue
            m = FENCE.match(x)
            if m and not (m[1][0] == "`" and "`" in m[2]):
                pad, j, end = len(x) - len(x.lstrip()), i + 1, re.compile(r" {0,3}" + re.escape(m[1]) + re.escape(m[1][0]) + r"*[ \t]*$")
                while j < n and not end.match(L[j]):
                    j += 1
                body = [y[min(pad, len(y) - len(y.lstrip(" "))):] for y in L[i + 1:j]]
                out.append("<pre><code>" + esc("\n".join(body)) + "\n</code></pre>")
                i = j + 1
                continue
            m = HEAD.match(x)
            if m:
                t = (m[2] or "").rstrip()
                u = t.rstrip("#")                                # "## Name ##"
                out.append(self.heading(len(m[1]), u if not u or u[-1] in " \t" else t))
                i += 1
                continue
            if RULE.match(x):
                out.append("<hr>")
                i += 1
                continue
            if QUOTE.match(x):
                body = []
                while i < n and L[i].strip():
                    m = QUOTE.match(L[i])
                    if not m and (self.starts(L[i]) or not body[-1].strip()):
                        break
                    body.append(L[i][m.end():] if m else L[i])
                    i += 1
                out.append("<blockquote>" + self.blocks(body, deep + 1) + "</blockquote>")
                continue
            if ITEM.match(x):
                h, i = self.list(L, i, deep)
                out.append(h)
                continue
            al = self.table(L, i)
            if al:
                row = lambda y, t: "<tr>" + "".join(f"<{t}{a}>{self.inline(c.strip())}</{t}>" for c, a in zip(self.cells(y) + [""] * len(al), al)) + "</tr>\n"
                h = '<div class="t"><table><thead>' + row(x, "th") + "</thead><tbody>"
                i += 2
                while i < n and L[i].strip() and not self.starts(L[i], False):
                    h += row(L[i], "td")
                    i += 1
                out.append(h + "</tbody></table></div>")
                continue
            j, level = i + 1, 0                                  # a paragraph, or a heading underlined with === or ---
            while j < n and L[j].strip():
                if re.match(r" {0,3}(=+|-+)[ \t]*$", L[j]):
                    level = 1 if "=" in L[j] else 2
                    break
                if self.starts(L[j]) or self.table(L, j):
                    break
                j += 1
            t = "\n".join(y.lstrip() for y in L[i:j]).rstrip()
            if level:
                out.append(self.heading(level, t))
                j += 1
            else:
                t = self.inline(t)
                out.append(t if tight else "<p>" + t + "</p>")
            i = j
        return "\n".join(out)

    def list(self, L, i, deep):
        first, n, items, loose = ITEM.match(L[i]), len(L), [], False
        kind = first[2][-1]
        while i < n:
            m = ITEM.match(L[i])
            if not m or m[2][-1] != kind or RULE.match(L[i]):
                break
            gap = len(m[3])
            w = len(m[1]) + len(m[2]) + (gap if 1 <= gap <= 4 else 1)
            body, i, blank = [L[i][w:]], i + 1, False
            while i < n:
                x = L[i]
                if not x.strip():
                    if len(body) == 1 and not body[0].strip():     # an empty item ends at a blank line
                        break
                    blank = True
                    body.append("")
                elif len(x) - len(x.lstrip(" ")) >= w:
                    body.append(x[w:])
                    blank = False
                elif blank or self.starts(x, False):
                    break
                else:
                    body.append(x.lstrip())                      # the paragraph goes on, not indented
                i += 1
            while body and not body[-1].strip():
                body.pop()
            while i < n and not L[i].strip():
                i += 1
                blank = True
            m = ITEM.match(L[i]) if i < n else None
            if blank and m and m[2][-1] == kind and not RULE.match(L[i]):
                loose = True
            items.append(body)
        # blank lines between an item's own paragraphs make the list a loose one too; not those in its code or sub-lists
        loose = loose or any(not a.strip() and b.strip() and not b.startswith(" ") and not self.starts(b, False)
                             for body in items for a, b in zip(body, body[1:]) if not any(FENCE.match(y) for y in body))
        h = ""
        for body in items:
            t = re.match(r"\[([ xX])\][ \t]+(?=\S)", body[0]) if body else None
            if t:
                body[0] = body[0][t.end():]
            box = f'<input type="checkbox" disabled{"" if t[1] == " " else " checked"}>' if t else ""
            b = self.blocks(body, deep + 1, not loose)
            h += f'<li{" class=" + chr(34) + "k" + chr(34) if t else ""}>' + ("<p>" + box + b[3:] if box and b.startswith("<p>") else box + b) + "</li>\n"
        num = first[2][:-1]
        tag = "ol" if num else "ul"
        return f"<{tag}" + (f' start="{int(num)}"' if num and int(num) != 1 else "") + f">\n{h}</{tag}>", i

    def html(self):
        L, front = self.lines, ""
        if L and L[0].rstrip() == "---":                         # front matter: shown as it is written
            e = next((k for k in range(1, min(len(L), 100)) if L[k].rstrip() in ("---", "...")), 0)
            if e and re.match(r"[\w-]+:", L[1]):
                front, L = "<pre><code>" + esc("\n".join(L[1:e])) + "\n</code></pre>\n", L[e + 1:]
        return front + self.blocks(L)


def page(body, scheme="", name="Report"):
    """the file's bytes as a page (bytes). scheme: "dark" or "light", baton's theme; else the device's own. name: the
    title when the file has no heading"""
    text = body.decode("utf-8", "replace")
    d = Doc(text if len(text) <= MAX else "", scheme)
    if len(text) > MAX:
        h = "<pre>" + esc(text) + "</pre>"
    else:
        h = d.html()
    css = f":root{{{DARK if scheme == 'dark' else LIGHT}}}" + ("" if scheme else "@media(prefers-color-scheme:dark){:root{" + DARK + "}}")
    return ('<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="color-scheme" content="{scheme or "light dark"}"><meta name="baton-baseline" content="off">'
            f"<title>{esc(d.title or name)}</title><style>{css}{CSS}</style></head><body>\n{h}\n</body></html>").encode("utf-8", "replace")


def is_md(f):
    return f.lower().endswith((".md", ".markdown"))


def wants_page(accept, query):
    """a browser that opens a .md file gets the page. ?raw=1, curl and a report's own fetch() get the file"""
    return "raw=1" not in query.split("&") and "text/html" in (accept or "").lower()
