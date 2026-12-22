#!/usr/bin/env python3
"""The first page load after a restart: nothing on it waits for brotli (11 s for the page, 2026-12-22), a restart reuses
the compressed copy, and the copilot panel's first calls parse only what they use.        python3 tests/first-load.py"""
import os, sys
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [p for p in sys.path if os.path.realpath(p or ".") != HERE]      # tests/typing.py is not the stdlib's
import gzip, importlib.machinery, importlib.util, json, tempfile, threading, time

home = os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-first-load-")
fake = os.path.join(home, "fakebin")
os.makedirs(fake)
with open(os.path.join(fake, "brotli"), "w") as f:      # a slow brotli that counts its runs
    f.write(f'#!/bin/sh\necho x >> "{home}/runs"\nsleep 3\nprintf BR; cat | head -c 20\n')
os.chmod(os.path.join(fake, "brotli"), 0o755)
os.environ["PATH"] = fake + os.pathsep + os.environ["PATH"]
fails = 0


def load():
    L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
    L.exec_module(m)
    return m


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def runs():
    try:
        return len(open(os.path.join(home, "runs")).readlines())
    except OSError:
        return 0


def wait(f, s=30):
    t = time.time()
    while not f() and time.time() - t < s:
        time.sleep(0.05)
    return bool(f())


bw = load()
page = os.path.join(home, "page.html")
open(page, "w").write("<p>hello</p>" * 5000)
got = []
th = [threading.Thread(target=lambda: got.append(bw.static_variants(page))) for _ in range(6)]
[t.start() for t in th]
[t.join() for t in th]
check("six first requests are answered while brotli still runs", len(got) == 6 and not any(v.get("br") for v in got))
check("... with the page, gzipped", all(gzip.decompress(v["gzip"]) == open(page, "rb").read() for v in got))
check("... then brotli, made once", wait(lambda: bw.static_variants(page).get("br")) and runs() == 1, runs())
check("... under the same ETag", bw.static_variants(page)["etag"] == got[0]["etag"])
wait(lambda: os.path.isdir(bw.STATIC_DIR) and any(f.endswith(".br") for f in os.listdir(bw.STATIC_DIR)))
b2 = load()
check("a restart has the brotli copy at once", (b2.static_variants(page).get("br") or b"").startswith(b"BR") and runs() == 1, runs())
open(page, "w").write("<p>changed</p>" * 5000)
v = b2.static_variants(page)
check("a changed page never goes out as the old one", not v.get("br") and b"changed" in gzip.decompress(v["gzip"]) and v["etag"] != got[0]["etag"])
wait(lambda: b2.static_variants(page).get("br"))
check("only the current version is kept", wait(lambda: len(os.listdir(b2.STATIC_DIR)) == 1), os.listdir(b2.STATIC_DIR))

# ── the copilot panel's first calls ──
os.makedirs(bw.COP_DIR, exist_ok=True)
card = {"do": "send", "to": "%1", "text": "go"}
log = [{"t": 1, "ev": "turn", "msg": 'say "approve"', "actions": [card]}, {"t": 2, "ev": "approve", "card": card},
       {"t": 3, "ev": "reset"}, {"t": 4, "ev": "dismiss", "card": card}]
open(bw.COP_LOG, "w").write("".join(json.dumps(x) + "\n" for x in log) + '{"t": 5, "ev": "approve", "ca')
check("the log's tail: approvals and dismissals only", [x["t"] for x in bw.cop_log_tail()] == [2, 4])
check("... of its last n lines", [x["t"] for x in bw.cop_log_tail(3)] == [4])
rec = {"t": 0, "cards": [dict(card)]}
check("a card's outcome is still read from it", bw.cop_outcomes(rec, bw.cop_log_tail()) == ["approved"])
tr = os.path.join(home, "t.jsonl")
U = lambda t: {"type": "user", "timestamp": "", "message": {"role": "user", "content": t}}
A = {"type": "assistant", "timestamp": "", "message": {"role": "assistant", "content": [{"type": "text", "text": "yes"}]}}
rows = [U("one"), {"type": "queue-operation", "content": "one"}, A, {"type": "system", "subtype": "compact_boundary"}]
open(tr, "w").write("".join(json.dumps(x, separators=(",", ":")) + "\n" for x in rows) + json.dumps(U("two")) + "\n")   # the last one with spaces
check("a transcript reads the same without its other records", [(i["k"], i["t"]) for i in bw.transcript_items(tr)] ==
      [("you", "one"), ("ai", "yes"), ("meta", "context compacted"), ("you", "two")], bw.transcript_items(tr))
old = bw.transcript_items(tr)
snap = json.dumps(old)
T = lambda n: {"type": "assistant", "timestamp": "", "message": {"content": [{"type": "tool_use", "name": n, "input": {}}]}}
for more in ([T("A")], [T("B"), T("C")], [A, T("D")]):       # grown in steps: the same as one read of the whole file
    with open(tr, "a") as f:
        f.write("".join(json.dumps(x) + "\n" for x in more))
    grown = bw.transcript_items(tr)
    bw._hist_cache.clear()
    whole = bw.transcript_items(tr)
    check("a transcript read as it grows is the same as read whole", grown == whole, (grown, whole))
check("... and the list handed out before didn't change", json.dumps(old) == snap)
sid = "00000000-0000-4000-8000-000000000001"
bw.transcript_path = lambda s: tr
bw.cop_state({"sid": sid})
bw.os.utime(tr, (time.time() - 60,) * 2)
want = bw.cop_history()
check("a quiet conversation is kept, once", bw.hist_keep() and not bw.hist_keep() and len(want) > 2)
check("a warm server doesn't use the kept copy", bw.hist_saved() is None)
bw._hist_cache.clear()
bw._hist_kept.clear()
check("after a restart it is served as it was, without parsing", json.dumps(bw.hist_saved()) == json.dumps(want) and not bw._hist_cache)
check("... and isn't written again", not bw.hist_keep())
check("... readable by its owner only", os.stat(os.path.join(bw.HIST_DIR, "main.json")).st_mode & 0o77 == 0)
with open(tr, "a") as f:
    f.write(json.dumps(U("new")) + "\n")
check("a conversation that moved on is never served from the copy", bw.hist_saved() is None)
check("one still being written is left for later", not bw.hist_keep())
n = []
real = bw.aa_history
bw.aa_history = lambda *a: (n.append(1), time.sleep(0.5), real())[2]
th = [threading.Thread(target=bw.aa_types) for _ in range(4)]
[t.start() for t in th]
[t.join() for t in th]
check("four asks for the card types at once read the log once", len(n) == 1, len(n))
print("\nfirst load: " + ("all passed" if not fails else f"{fails} failed"))
sys.exit(1 if fails else 0)
