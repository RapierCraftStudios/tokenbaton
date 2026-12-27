#!/usr/bin/env python3
"""A Markdown report as a page (bin/mdpage.py): what it draws, that hostile Markdown can't put anything live in it, that
odd input doesn't hang it, and how the report server and baton serve it.        python3 tests/md-page.py [file.md ...]"""
import functools, http.client, importlib.machinery, importlib.util, os, re, shutil, sys, tempfile, threading, time
from html.parser import HTMLParser
from http.server import ThreadingHTTPServer

BIN = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "bin")
W = tempfile.mkdtemp(prefix="baton-md-page-")
D = os.path.join(W, "reports")
os.makedirs(D)
os.environ.update(TOKENBATON_HOME=os.path.join(W, "home"), TOKENBATON_REPORTS=D)
os.makedirs(os.environ["TOKENBATON_HOME"])
sys.path[0] = BIN                                        # not tests/: its typing.py is not the stdlib's
import mdpage

fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail!r})"[:600] if not cond else ""))
    fails += not cond


def body(t, scheme=""):
    return mdpage.Doc(t, scheme).html()


# ── what it draws ──
P = lambda x: "<p>" + x + "</p>"
for t, want in (
    ("a *b* **c** ***d*** ~~e~~ `f<g`", P("a <em>b</em> <strong>c</strong> <em><strong>d</strong></em> <del>e</del> <code>f&lt;g</code>")),
    ("snake_case_name and 2 * 3 * 4", P("snake_case_name and 2 * 3 * 4")),
    ("**a *b* c** _x_ __y__", P("<strong>a <em>b</em> c</strong> <em>x</em> <strong>y</strong>")),
    ("*a **b***", P("<em>a <strong>b</strong></em>")),
    ("**open and `**`", P("**open and <code>**</code>")),
    (r"\*not\* \[x\] a\\b C:\dir", P(r"*not* [x] a\b C:\dir")),
    ("one\ntwo  \nthree\\\nfour", P("one\ntwo  <br>\nthree<br>\nfour")),
    ("AT&amp;T &lt;b&gt; & &hellip; x&copy=1", P("AT&amp;T &lt;b&gt; &amp; \u2026 x&amp;copy=1")),
    ("## Two ##", '<h2 id="two">Two</h2>'),
    ("Top\n===\nSub\n---", '<h1 id="top">Top</h1>\n<h2 id="sub">Sub</h2>'),
    ("# A\n# A", '<h1 id="a">A</h1>\n<h1 id="a-1">A</h1>'),
    ("- a\n- b\n  - c\n\ntext", "<ul>\n<li>a</li>\n<li>b\n<ul>\n<li>c</li>\n</ul></li>\n</ul>\n<p>text</p>"),
    ("- a\n\n- b", "<ul>\n<li><p>a</p></li>\n<li><p>b</p></li>\n</ul>"),
    ("3. a\n   more\n4. b", '<ol start="3">\n<li>a\nmore</li>\n<li>b</li>\n</ol>'),
    ("- [ ] a\n- [x] b", '<ul>\n<li class="k"><input type="checkbox" disabled>a</li>\n<li class="k"><input type="checkbox" disabled checked>b</li>\n</ul>'),
    ("> a\n> - b\nlazy", "<blockquote><p>a</p>\n<ul>\n<li>b\nlazy</li>\n</ul></blockquote>"),
    ("```py\nif a < b:\n\n    x\n```\nz", "<pre><code>if a &lt; b:\n\n    x\n</code></pre>\n<p>z</p>"),
    ("1. a\n   ```\n   b\n   ```", "<ol>\n<li>a\n<pre><code>b\n</code></pre></li>\n</ol>"),
    ("    code\n\ntext", "<pre><code>code\n</code></pre>\n<p>text</p>"),
    ("a\n\n---\n\nb", "<p>a</p>\n<hr>\n<p>b</p>"),
    ("| a | b |\n|:-:|--:|\n| `x|y` | 1\\|2 |\n| only |", '<div class="t"><table><thead><tr><th class="c">a</th><th class="r">b</th></tr>\n</thead><tbody>'
     '<tr><td class="c"><code>x|y</code></td><td class="r">1|2</td></tr>\n<tr><td class="c">only</td><td class="r"></td></tr>\n</tbody></table></div>'),
    ("[a](b.html \"t\") ![p *q*](shots/a_b_c.png)", P('<a href="b.html">a</a> <img src="shots/a_b_c.png" alt="p q">')),
    ("[a](x(1).png) [b](<c d.html>)", P('<a href="x(1).png">a</a> <a href="c%20d.html">b</a>')),
    ("[Doc][d], [d] and [none][x]\n\n[d]: https://e.com/a_b_c", P('<a href="https://e.com/a_b_c" target="_blank" rel="noopener noreferrer">Doc</a>, '
     '<a href="https://e.com/a_b_c" target="_blank" rel="noopener noreferrer">d</a> and [none][x]')),
    ("see https://e.com/a_b?x=1&copy=2. Then", P('see <a href="https://e.com/a_b?x=1&amp;copy=2" target="_blank" rel="noopener noreferrer">https://e.com/a_b?x=1&amp;copy=2</a>. Then')),
    ("<!-- gone -->\na <!-- too --> b\n\n<!--\ntwo\nlines\n-->\nc", "<p>a  b</p>\n<p>c</p>"),
    ("a\n\n<!-- never closed\n\nb", "<p>a</p>\n<p>&lt;!-- never closed</p>\n<p>b</p>"),
    ("---\nname: x\n---\n# T", '<pre><code>name: x\n</code></pre>\n<h1 id="t">T</h1>'),
    ("a <sha> and <br> b", P("a &lt;sha&gt; and <br> b")),
):
    check("draws " + repr(t)[:70], body(t) == want, body(t))
check("a link to another .md keeps the theme; other links don't get it", 'href="b.md?scheme=dark#x"' in body("[a](b.md#x)", "dark")
      and 'href="b.html"' in body("[a](b.html)", "dark") and 'href="https://e.com/b.md"' in body("[a](https://e.com/b.md)", "dark"))
pg = mdpage.page("# Tïtle & more\n\nx".encode(), "dark").decode()
check("the page has the first heading as its title, and one scheme", "<title>Tïtle &amp; more</title>" in pg and 'content="dark"' in pg and "prefers-color-scheme" not in pg)
check("with no scheme given it follows the device", "prefers-color-scheme:dark" in mdpage.page(b"x").decode() and "<title>n.md</title>" in mdpage.page(b"x", "", "n.md").decode())
check("not UTF-8: still a page", "caf\ufffd" in mdpage.page(b"caf\xe9").decode())

# ── hostile Markdown: whatever is written, the page holds only these tags and attributes, and no address with another scheme ──
TAGS = {"html": set(), "head": set(), "meta": {"charset", "name", "content"}, "title": set(), "style": set(), "body": set(), "p": set(), "br": set(), "hr": set(),
        "h1": {"id"}, "h2": {"id"}, "h3": {"id"}, "h4": {"id"}, "h5": {"id"}, "h6": {"id"}, "ul": set(), "ol": {"start"}, "li": {"class"}, "blockquote": set(),
        "input": {"type", "disabled", "checked"}, "pre": set(), "code": set(), "em": set(), "strong": set(), "del": set(), "div": {"class"}, "table": set(), "thead": set(),
        "tbody": set(), "tr": set(), "th": {"class"}, "td": {"class"}, "a": {"href", "target", "rel"}, "img": {"src", "alt"}}


class Look(HTMLParser):
    def __init__(self):
        super().__init__()
        self.bad, self.n = [], {}

    def handle_starttag(self, tag, attrs):
        self.n[tag] = self.n.get(tag, 0) + 1
        names = [k for k, _ in attrs]
        if tag not in TAGS or set(names) - TAGS[tag] or len(names) != len(set(names)):
            self.bad.append((tag, attrs))
        for k, v in attrs:
            if k in ("href", "src"):
                bare = re.sub(r"[\x00-\x20\x7f-\xa0]", "", v or "")          # what a browser makes of it
                m = re.match(r"([a-zA-Z][a-zA-Z0-9+.-]*):", bare)
                if m and m[1].lower() not in ("http", "https", "mailto"):
                    self.bad.append((tag, k, v))

    handle_startendtag = handle_starttag

    def handle_comment(self, c):
        self.bad.append(("comment", c))


def bad(t):
    out = []
    for s in ("", "dark"):
        p = Look()
        p.feed(mdpage.page(t.encode("utf-8", "surrogatepass") if isinstance(t, str) else t, s).decode())
        p.close()
        out += p.bad + ([("tags", p.n)] if any(p.n.get(k, 0) != 1 for k in ("html", "head", "body", "title", "style")) else [])
    return out


JS = ["javascript:alert(1)", "JaVaScRiPt:alert(1)", "java\tscript:alert(1)", " javascript:alert(1)", "\x01javascript:alert(1)", "javascript&#58;alert(1)", "javascript&colon;alert(1)",
      "&#106;avascript:alert(1)", "&#x6A;avascript:alert(1)", "java&#10;script:alert(1)", "java&NewLine;script:alert(1)", "java&Tab;script&colon;alert(1)", "javascript\\:alert(1)", "j\\avascript:alert(1)",
      "vbscript:x", "data:text/html,<script>alert(1)</script>", "data:text/html;base64,PHNjcmlwdD4=", "file:///etc/passwd", "blob:x", "\u00a0javascript:alert(1)", "\u2028javascript:alert(1)", "%6aavascript&colon;alert(1)",
      'x" onmouseover="alert(1)', "x' onerror='alert(1)", 'x"><script>alert(1)</script>', "x&quot; onerror=&quot;alert(1)", "x\"onerror=alert(1) ", "//e.com/\"onx=1"]
RAW = ["<script>alert(1)</script>", "<SCRIPT SRC=//e.com/x.js></SCRIPT>", "<img src=x onerror=alert(1)>", "<iframe src=javascript:alert(1)></iframe>", "<svg/onload=alert(1)>", "<body onload=alert(1)>",
       "<a href='javascript:alert(1)'>x</a>", "<base href=//e.com>", "<meta http-equiv=refresh content='0;url=//e.com'>", "<form action=//e.com><input name=p></form>", "<style>*{display:none}</style>",
       "<object data=x>", "<embed src=x>", "<br onload=alert(1)>", "<br/onclick=alert(1)>", "<!-- --><script>alert(1)</script>", "<!--><script>alert(1)</script>-->", "</style><script>alert(1)</script>",
       "</title><script>alert(1)</script>", "</pre></code><script>alert(1)</script>", "</body></html><script>alert(1)</script>", "<![CDATA[<script>alert(1)</script>]]>", "<?php x ?>", "&lt;script&gt;alert(1)&lt;/script&gt;",
       "&#60;script&#62;alert(1)", "<scr<!-- -->ipt>alert(1)</script>", "<<br>script>alert(1)<<br>/script>", "\0<script\0>alert(1)", "<https://e.com/\"onclick=alert(1)>", "<https://e.com/><script>", "<javascript:alert(1)>"]
cases = [f(u) for u in JS for f in ("[x]({})".format, "[x](<{}>)".format, "![x]({})".format, "![x](<{}>)".format, "[x][r]\n\n[r]: {}".format, "![x][r]\n\n[r]: <{}>".format, "<{}>".format,
                                    '[x](a "{}")'.format, "![{}](a.png)".format, "[{}](a)".format, "[![x]({0})]({0})".format)]
cases += [f(h) for h in RAW for f in ("{}".format, "a {} b".format, "# {}".format, "{}\n===".format, "- {}".format, "> {}".format, "| {} |\n|---|\n| {} |".format if False else (lambda h: f"| {h} |\n|---|\n| {h} |"),
                                      "`{}`".format, "```\n{}\n```".format, "```{}\nx\n```".format, "    {}".format, "**{}**".format, "[{}](a)".format, "![{}](a)".format, "---\nt: {}\n---".format,
                                      "<!-- a\n--> {}".format, "\\{}".format, "1. [ ] {}".format, "[a]: {}".format)]
got = [(t, bad(t)) for t in cases]
got = [g for g in got if g[1]]
check(f"{len(cases)} hostile snippets: only known tags, attributes and schemes in the page", not got, got[:3])
allof = "\n\n".join(cases)
check("all of them in one file too", not bad(allof), bad(allof)[:3])
check("a refused link keeps its words, a refused image its description", body("[read](javascript:alert(1)) ![pic](data:text/html,x)") == P("read pic"), body("[read](javascript:alert(1)) ![pic](data:text/html,x)"))
check("... and the check itself sees what it should", all(Look_ for Look_ in (lambda p: (p.feed("<a href=' java\nscript:x' onclick=1>"), p.bad)[1],) if Look_(Look())))
import random
R, bits = random.Random(7), RAW + JS + list("[]()<>!`*_~|#>-\n\n\n \"'\\&") + ["](", "![", "[r]: ", "\n- ", "\n> ", "\n```\n", "\n|---|\n", "    ", "-->", "<!--", "<br>", "https://e.com/"]
mix = next((m for m in ("".join(R.choice(bits) for _ in range(R.randint(3, 40))) for _ in range(3000)) if bad(m)), None)
check("3000 random mixes of them", mix is None, (mix, bad(mix)[:2]) if mix else "")
check("the page's own rules say no script, frame, form or base either", all(x in mdpage.CSP for x in ("default-src 'none'", "script-src {}", "base-uri 'none'", "form-action 'none'")) and "frame-src" not in mdpage.CSP)

# ── odd input ends soon ──
N = 60000
for name, t in {"[": "[" * N, "[ ]": "[" * N + "]" * N, "[](": "[a](" * N, "[]( )": "[a](" * N + ")" * N, "![": "![" * N, "`": "".join("`" * (k % 300) + "a" for k in range(1, N // 100)), "*a": "*a " * N, "a**b": "a**b_c*" * (N // 4),
                ">": ">" * N, "- - -": "- " * N + "x", "nested": "\n".join("  " * k + "- a" for k in range(400)), "<!--": "<!-- " * N, "|": "|" * N + "\n" + "|-" * N, "| `": ("| `" * 900 + "\n") * 40,
                "spaces": "#" + " " * N + "x\n[a]:" + " " * N + "b\nc" + " " * N + "\\", "http": "https://" * N, "&": "&" * N, "refs": "[a]: b\n\n" + "[" * N + "]" * N, "table rows": "a|b\n-|-\n" + "x|y\n" * 9000,
                "a|b lines": "a|b\n- -|\n" * 9000}.items():
    t0 = time.process_time()
    mdpage.page(t.encode())
    check(f"{len(t) // 1000} KB of {name}: {time.process_time() - t0:.2f} s", time.process_time() - t0 < 3)
check("over 1 MB: shown as its text", b"<pre># a\n" in mdpage.page(b"# a\n" + b"x\n" * mdpage.MAX))

# ── the report server ──
rep = importlib.util.module_from_spec(importlib.util.spec_from_loader("reports", L := importlib.machinery.SourceFileLoader("reports", os.path.join(BIN, "tokenbaton-reports"))))
L.exec_module(rep)
SRC = "# Héllo\n\n![p](shots/a.png) <script>alert(1)</script>\n".encode()
for f, b in {"r/index.md": SRC, "both/index.md": SRC, "both/index.html": b"<!doctype html><title>x</title>", "both/notes.md": SRC, "r/shots/a.png": b"\x89PNG"}.items():
    os.makedirs(os.path.dirname(os.path.join(D, f)), exist_ok=True)
    open(os.path.join(D, f), "wb").write(b)
os.symlink(os.path.join(W, "home"), os.path.join(D, "away"))
BROWSER = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}


def ask(srv, path, h=BROWSER, method="GET"):
    c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
    c.request(method, path, headers=h)
    r = c.getresponse()
    return r.status, dict(r.getheaders()), r.read()


def serve(handler):
    handler.log_message = lambda *a: None
    s = ThreadingHTTPServer(("127.0.0.1", 0), handler if handler is not rep.Reports else functools.partial(handler, directory=D))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


s = serve(rep.Reports)
st, h, b = ask(s, "/r/index.md")
check("report server: a browser gets the page", st == 200 and h["Content-Type"] == "text/html; charset=utf-8" and "<h1 id=\"héllo\">".encode() in b and b'src="shots/a.png"' in b and int(h["Content-Length"]) == len(b), h)
check("... with no script in it, and none allowed", b"<script" not in b and "script-src 'none'" in h["Content-Security-Policy"], h)
check("... checked again each time, and not mixed up with the file", h["Vary"] == "Accept" and h["Cache-Control"] == "no-cache" and ask(s, "/r/index.md", {**BROWSER, "If-None-Match": h["ETag"]})[0] == 304
      and ask(s, "/r/index.md", {"If-None-Match": h["ETag"]})[0::2] == (200, SRC))
for name, got in (("?raw=1", ask(s, "/r/index.md?raw=1")), ("curl", ask(s, "/r/index.md", {"Accept": "*/*"})), ("no Accept", ask(s, "/r/index.md", {}))):
    check(f"... {name}: the file itself, as text", got[2] == SRC and got[1]["Content-Type"] == "text/plain; charset=utf-8", got)
check("... HEAD says the same", ask(s, "/r/index.md", method="HEAD")[1]["Content-Length"] == str(len(b)))
check("... a missing file is still a 404", ask(s, "/r/none.md")[0] == 404)
s.shutdown()

# ── baton ──
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L := importlib.machinery.SourceFileLoader("bw", os.path.join(BIN, "tokenbaton-board-web"))))
L.exec_module(bw)
k = bw.rkey()
s = serve(bw.H)
for q, want in (("?scheme=dark", 'content="dark"'), ("?scheme=light", 'content="light"'), ("", 'content="light dark"')):
    st, h, b = ask(s, f"/r/{k}/r/index.md{q}")
    csp = h.get("Content-Security-Policy", "")
    check(f"baton{q}: the page, in that scheme", st == 200 and want.encode() in b and b'src="shots/a.png"' in b and h["Content-Type"].startswith("text/html"), (st, h))
    check("... sandboxed, framable by baton only, and only baton's own script may run", csp.startswith("sandbox allow-scripts") and "allow-same-origin" not in csp and "frame-ancestors 'self'" in csp
          and bw.REPORT_GH_SHA in csp and b.count(b"<script") == 1 and bw.REPORT_GH_JS in b and "unsafe-inline" not in csp.split("script-src")[1], csp)
import base64, hashlib
js = re.search(rb"<script>(.*?)</script>", b, re.S)[1]
check("... whose hash is that script's", base64.b64encode(hashlib.sha256(js).digest()).decode() in bw.REPORT_GH_SHA)
check("baton ?raw=1, and anything but a page: the file itself", ask(s, f"/r/{k}/r/index.md?raw=1")[2] == SRC == ask(s, f"/r/{k}/r/index.md", {})[2])
nk = bw.rkey_nested("127.0.0.1")
st, h, b = ask(s, f"/r/{k}-{nk}/r/index.md")
check("in a report's own frame: the page, with no script at all", st == 200 and b"<script" not in b and "script-src 'none'" in h["Content-Security-Policy"], (st, h))
s.shutdown()
R = f"/r/{k}/"
for t, want in ((f"{D}/both/index.md", "both/index.html"), ("http://h:7460/both/index.md", "both/index.html"), (f"{D}/both/notes.md", "both/notes.md"), (f"{D}/r/index.md", "r/index.md"),
                (f"{D}/both/", "both/"), (f"{D}/r/", "r/index.md"), (f"{D}/both/index.html", "both/index.html")):
    check(f"announced {t.replace(D, '~/reports')} opens {want}", bw.web_target(t) == (R + want, ""), bw.web_target(t))
os.remove(os.path.join(D, "both/index.html"))
open(os.path.join(W, "home", "secret.html"), "w").write("x")
os.symlink(os.path.join(W, "home", "secret.html"), os.path.join(D, "both/index.html"))
check("an index.html that leads out of reports is not opened", bw.web_target(f"{D}/both/index.md") == (R + "both/index.md", ""), bw.web_target(f"{D}/both/index.md"))

# real files, when some are named: nothing in them trips it, and how long they take
for f in sys.argv[1:]:
    t0 = time.process_time()
    x = open(f, "rb").read()
    if bad(x) or time.process_time() - t0 > 2:
        check(f, False, (bad(x)[:2], time.process_time() - t0))
shutil.rmtree(W)
print("Markdown pages: " + ("all passed" if not fails else f"{fails} failed"))
sys.exit(1 if fails else 0)
