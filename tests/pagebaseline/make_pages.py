"""the report pages the browser looks at: python3 make_pages.py <folder> (page.mjs says what must hold for each)"""
import os, struct, sys, zlib

O = sys.argv[1]


def png(w, h):
    raw = b"".join(b"\0" + b"\x30\x60\x90" * w for _ in range(h))
    c = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + c(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + c(b"IDAT", zlib.compress(raw)) + c(b"IEND", b"")


CELLS = "".join(f"<td>column {i} value</td>" for i in range(12))
# says its size to whoever shows it: baton's frames are sandboxed, so the test can't look inside
SAY = """<script>addEventListener("load",()=>setTimeout(()=>{const d=document.documentElement,t=document.querySelector("table");
parent.postMessage({pb:1,w:d.clientWidth,sw:d.scrollWidth,table:t&&getComputedStyle(t).display},"*")},200))</script>"""
WIDE = f"""<style>body{{font:15px/1.5 sans-serif;margin:16px}} nav.f{{display:flex;gap:12px}} nav.t a{{margin-right:16px}} td{{white-space:nowrap;padding:4px}}</style>
<h1>A wide report</h1>
<nav class="f"><a href="#a">Overview</a><a href="#b">Findings</a><a href="#c">Evidence</a></nav>
<nav class="t"><a href="#a">Recommendation</a><a href="#b">Inventory</a><a href="#c">Options</a><a href="#d">Research</a><a href="#e">Notes</a></nav>
<p style="display:flex;gap:12px" class="strip"><a href="#a">Recommendation</a><a href="#b">Inventory</a><a href="#c">Options</a><a href="#d">Research</a></p>
<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px"><figure id="fig" style="margin:0"><img src="pic.png" style="width:100%;border:1px solid #ddd"><figcaption>One of three</figcaption></figure><figure style="margin:0"><img src="pic.png"></figure><figure style="margin:0"><img src="pic.png"></figure></div>
<p id="url">Source: <a href="#u">https://example.com/{"a-long-path-" * 12}</a></p>
<table id="t"><tr>{CELLS}</tr><tr>{CELLS}</tr></table>
<pre id="pre">{"a long line of code; " * 12}</pre>
<img id="big" src="pic.png" width="1200" height="600">
<img id="short" src="pic.png" height="40">
<svg id="icon" width="16" height="16" viewBox="0 0 16 16"><rect width="16" height="16"/></svg>
<svg id="bar" width="100%" height="60"><rect width="50%" height="60"/></svg>{SAY}"""
PAGES = {
    # no viewport, no <html> or <head>: as many sessions write them
    "wide": "<!doctype html><meta charset=utf-8><title>Wide</title>" + WIDE,
    "off": '<!doctype html><html><head><meta charset=utf-8><meta name="baton-baseline" content="off"><title>Off</title></head><body>' + WIDE + "</body></html>",
    # a page with rules of its own for the same things
    "own": '<!doctype html><html><head><meta name=viewport content="width=device-width"><title>Own</title><style>table{display:table;table-layout:fixed;width:100%}'
           'img{max-width:none;width:200px;height:90px}</style></head><body><table id="t"><tr><td>a<td>b</table><img id="big" src="pic.png" width=1200 height=600></body></html>',
    # a design shown in a narrow frame: the frame's page must stay as it was made
    "design": '<!doctype html><html><head><title>Design</title></head><body><iframe id="f" src="mail.html" width="375" height="500"></iframe></body></html>',
}
for n, b in PAGES.items():
    os.makedirs(f"{O}/{n}")
    open(f"{O}/{n}/index.html", "w").write(b)
    open(f"{O}/{n}/pic.png", "wb").write(png(1200, 600))
open(f"{O}/design/mail.html", "w").write('<!doctype html><html><head><title>Mail</title></head><body style="margin:0"><table id="t" width="600"><tr><td>A mail layout</td></tr></table></body></html>')
