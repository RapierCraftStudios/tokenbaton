"""The fallback every report page gets when it is served, so it reads on a phone. Bytes in, bytes out; no state, no I/O.

Used by baton (/r/<key>/..., bin/tokenbaton-board-web) and by the report server (bin/tokenbaton-reports). The file on disk
is never changed. What a page gets:
  - a phone width, when it sets no viewport of its own
  - only while it is at most 600 px wide: tables and code blocks scroll inside themselves, pictures fit, long words wrap
Every rule is in :where(), so any rule of the page's own wins, and above 600 px nothing applies.

A page opts out with a line in its <head>:   <meta name="baton-baseline" content="off">
"""
import re

CSS = ("@media screen and (max-width:600px){"
       ":where(html){-webkit-text-size-adjust:100%;text-size-adjust:100%}"
       ":where(body){overflow-wrap:break-word}"
       ":where(table){display:block;max-width:100%;overflow-x:auto}"
       ":where(pre){max-width:100%;overflow-x:auto}"
       ":where(figure){min-width:0;max-width:100%}"
       # a picture keeps its shape; one with only a height set keeps that height
       ":where(img,video,svg:not(svg *)){max-width:100%}"
       ":where(img[width][height],video[width][height],svg[viewBox][width][height]:not(svg *)){height:auto}"
       # not links (often a menu) nor table cells: there it would squeeze a word or a column to one letter per line
       ":where(p,li,dd) :where(code){overflow-wrap:anywhere}"
       # menu links written with no space between them: a line can end between two, not inside a word
       ":where(nav) :where(a){display:inline-block}}")
VIEWPORT = '<meta name="viewport" content="width=device-width,initial-scale=1">'

COMMENT = re.compile(rb"<!--.*?-->", re.S)
BODY = re.compile(rb"<body\b", re.I)
META = re.compile(rb"<meta\b[^>]*>", re.I)
STARTS = [re.compile(p, re.I) for p in (rb"<head\b[^>]*>", rb"<html\b[^>]*>", rb"<!doctype\b[^>]*>")]


def metas(body):
    """{name: content} of the page's own <meta name> tags, lower case, from what comes before its <body>"""
    m, out = BODY.search(body), {}
    for t in META.findall(COMMENT.sub(b"", body[:m.start()] if m else body)):
        a = {k.lower(): (x or y or z).strip().lower() for k, x, y, z in
             re.findall(rb"""([\w-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""", t)}
        if a.get(b"name"):
            out[a[b"name"].decode("latin-1")] = a.get(b"content", b"").decode("latin-1")
    return out


def insert(body, add):
    """add goes first in the page's <head>: after <head>, else <html>, else the doctype (before it, the page would be
    drawn by the browser's rules for pages without one)"""
    for r in STARTS:
        m = r.search(body[:20000])
        if m:
            return body[:m.end()] + add + body[m.end():]
    return add + body


def fallback(body, top_only=False):
    """what to add to this page, b'' when it opted out. top_only: only when the page is not in a frame. The report server
    can't tell a frame's request from a page's own, and a design shown in a narrow frame must stay as it was made"""
    has = metas(body)
    if has.get("baton-baseline") == "off":
        return b""
    add = ("" if "viewport" in has else VIEWPORT) + "<style>/* baton: page baseline */" + CSS + "</style>"
    if top_only:
        add = "<script>if(window.top===window)document.head.insertAdjacentHTML('beforeend','" + add.replace("</", "<\\/") + "')</script>"
    return add.encode()
