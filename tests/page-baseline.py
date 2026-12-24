#!/usr/bin/env python3
"""The page baseline as text, and the report server that adds it: what is added, to which pages, and that everything else
is served as python's http.server does.        python3 tests/page-baseline.py"""
import contextlib, functools, http.client, importlib.machinery, importlib.util, io, os, shutil, socket, struct, sys, tempfile, threading, time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

BIN = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "bin")
sys.path[0] = BIN                                        # not tests/: its typing.py is not the stdlib's
import pagebase as pb

fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail!r})"[:400] if not cond else ""))
    fails += not cond


V = b'name="viewport"'
add = pb.fallback(b"<!doctype html><title>x</title><p>hi")
check("a page with no viewport gets one, and the rules", V in add and b"max-width:600px" in add)
check("a page with its own viewport keeps it", V not in pb.fallback(b"<head><meta content='width=1200' name=viewport></head>"))
check("a commented-out viewport, or one in the text, is not the page's", all(V in pb.fallback(b) for b in (
    b'<head><!-- <meta name="viewport" content="x"> --></head>', b'<head></head><body><meta name="viewport" content="x">')))
for off in (b'<meta name="baton-baseline" content="off">', b"<META content=OFF name='baton-baseline'/>", b"<meta name=baton-baseline content=off>"):
    check("opted out: " + off.decode(), pb.fallback(b"<head>" + off + b"</head>") == b"" == pb.fallback(b"<head>" + off, top_only=True))
check("an opt-out in a comment, or any other value, is none", all(pb.fallback(b) for b in (
    b'<head><!-- <meta name="baton-baseline" content="off"> --></head>', b'<meta name="baton-baseline" content="on">')))
check("it goes first in the head", pb.insert(b"<!doctype html><html lang=en><head class=a><title>", b"X") == b"<!doctype html><html lang=en><head class=a>X<title>")
check("a <header> is not a head", pb.insert(b"<html><header>", b"X") == b"<html>X<header>")
check("without head or html tags it goes after the doctype, never before", pb.insert(b"<!DOCTYPE html>\n<title>", b"X") == b"<!DOCTYPE html>X\n<title>")
check("a bare fragment gets it at the start", pb.insert(b"<p>hi", b"X") == b"X<p>hi")

L = importlib.machinery.SourceFileLoader("reports", os.path.join(BIN, "tokenbaton-reports"))
rep = importlib.util.module_from_spec(importlib.util.spec_from_loader("reports", L))
L.exec_module(rep)
W = tempfile.mkdtemp(prefix="baton-page-baseline-")
D = os.path.join(W, "reports")
FILES = {"a/index.html": "<!doctype html><meta charset=utf-8><title>é</title><p>hé".encode(), "a/x.png": b"\x89PNG....", "a/data.json": b"{}",
         "off/index.html": b'<!doctype html><meta name="baton-baseline" content="off"><p>x', "latin.html": "<meta charset=iso-8859-1><p>h\u00e9".encode("latin-1"),
         "list/one.txt": b"1", "note.txt": b"<html><head>not a page"}
for f, b in FILES.items():
    os.makedirs(os.path.dirname(os.path.join(D, f)), exist_ok=True)
    open(os.path.join(D, f), "wb").write(b)
open(os.path.join(W, "secret.html"), "w").write("secret")


class Plain(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


rep.Reports.log_message = Plain.log_message
srv = [ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(c, directory=D)) for c in (rep.Reports, Plain)]
for s in srv:
    threading.Thread(target=s.serve_forever, daemon=True).start()


def ask(s, path, method="GET", **h):
    c = http.client.HTTPConnection("127.0.0.1", srv[s].server_address[1], timeout=10)
    c.request(method, path, headers={k.replace("_", "-"): v for k, v in h.items()})
    r = c.getresponse()
    return r.status, {k: v for k, v in r.getheaders() if k not in ("Date", "Server")}, r.read()


st, h, b = ask(0, "/a/")
check("a folder's page is served with the baseline, in frames of other pages not", st == 200 and b"window.top===window" in b and "hé".encode() in b)
check("... with its real length and its charset", int(h["Content-Length"]) == len(b) and h["Content-Type"] == "text/html; charset=utf-8", h)
check("the file on disk is untouched", open(os.path.join(D, "a/index.html"), "rb").read() == FILES["a/index.html"])
check("HEAD says the same and sends nothing", ask(0, "/a/", "HEAD") == (200, h, b""))
check("/a/index.html?x is the same page", ask(0, "/a/index.html?x=1")[2] == b)
check("a copy kept from before the baseline is not called current", ask(0, "/a/", If_Modified_Since="Thu, 01 Jan 2099 00:00:00 GMT")[0] == 200)
check("a copy with this content is", ask(0, "/a/", If_None_Match=h["ETag"])[0::2] == (304, b""))
check("an opted-out page is served byte for byte", ask(0, "/off/")[2] == FILES["off/index.html"])
check("so is a page in another encoding, with no charset claimed", ask(0, "/latin.html")[2] == FILES["latin.html"] and ask(0, "/latin.html")[1]["Content-Type"] == "text/html")
for p in ("/a/x.png", "/a/data.json", "/note.txt", "/list/", "/", "/a", "/nope.html", "/a/index.html/", "/../secret.html", "/%2e%2e/secret.html"):
    got, want = ask(0, p), ask(1, p)
    check(f"{p}: as http.server serves it ({want[0]})", got == want and b"secret" not in got[2], (got, want))


# ── a browser that leaves before it has the whole file: not a word in the log; any other error still has its traceback ──
def leave(server, path):
    """ask for path, then hang up with a reset after the first bytes; what the server wrote to stderr"""
    done, err, end = threading.Event(), io.StringIO(), server.shutdown_request
    server.shutdown_request = lambda r: (end(r), done.set())      # after handle_error, when there was an error
    with contextlib.redirect_stderr(err):
        c = socket.create_connection(server.server_address)
        c.sendall(f"GET {path} HTTP/1.0\r\n\r\n".encode())
        c.recv(100)
        c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        c.close()
        ended = done.wait(20)
    return ended, err.getvalue()


class PlainServer(ThreadingHTTPServer):
    pass


BIG = b"<!doctype html><title>big</title>" + b"x" * (32 << 20)     # more than the socket buffers take
for f in ("big.html", "big.bin"):
    open(os.path.join(D, f), "wb").write(BIG)
mine, plain = (S(("127.0.0.1", 0), functools.partial(rep.Reports, directory=D)) for S in (rep.Server, PlainServer))
for s in (mine, plain):
    threading.Thread(target=s.serve_forever, daemon=True).start()
ended, out = leave(plain, "/big.bin")
check("the test does hang up early: python's own server prints a traceback", ended and "Traceback" in out, out)
for p in ("/big.html", "/big.bin"):
    ended, out = leave(mine, p)
    check(f"{p}: the browser left early: nothing in the log", ended and out == "", out)
rep.Reports.page_file, keep = lambda self: 1 / 0, rep.Reports.page_file
ended, out = leave(mine, "/a/")
rep.Reports.page_file = keep
check("any other error still prints its traceback", ended and "ZeroDivisionError" in out, out)
srv += [mine, plain]
[s.shutdown() for s in srv]
shutil.rmtree(W)
print("page baseline: " + ("all passed" if not fails else f"{fails} failed"))
sys.exit(1 if fails else 0)
