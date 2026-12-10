#!/usr/bin/env python3
"""panel tiles, server side: web targets (reports under ~/reports and :7460, other URLs, what's refused), artifact
   markers and versions, rewritten reports, project roots and icons, the copilot's open card and what TABS tells it.
   Synthetic state in temp dirs (no tmux, no network).  python3 tests/panels.py"""
import importlib.machinery, importlib.util, json, os, sys, tempfile, time

HOME = os.path.realpath(os.path.expanduser("~"))
W = tempfile.mkdtemp(prefix="baton-panels-test-", dir=os.path.join(HOME, ".cache"))   # icons are only looked up under home
os.environ["TOKENBATON_HOME"] = os.path.join(W, "state-test")
os.makedirs(os.environ["TOKENBATON_HOME"])
os.environ["TOKENBATON_REPORTS"] = os.path.join(W, "reports")
os.environ.setdefault("TOKENBATON_TMUX_SOCKET", "baton-panels-unit-none")
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def mk(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(text)


R = os.path.join(W, "reports")
mk(f"{R}/demo/index.html", "<h1>hi</h1>")
mk(f"{R}/one.html", "one")
mk(f"{W}/secret.txt", "no")
k = bw.rkey()

# 1. web targets
check("a report folder (absolute path) becomes /r/<key>/demo/", bw.web_target(f"{R}/demo") == (f"/r/{k}/demo/", ""), bw.web_target(f"{R}/demo"))
check("its index.html too", bw.web_target(f"{R}/demo/index.html")[0] == f"/r/{k}/demo/index.html")
check("a :7460 URL maps onto the same file", bw.web_target("http://100.105.62.23:7460/demo/") == (f"/r/{k}/demo/", ""))
check("a path relative to the session's folder", bw.web_target("../reports/one.html", cwd=f"{W}/proj")[0] == f"/r/{k}/one.html")
check("another http(s) URL is kept as it is", bw.web_target("https://example.com/x?y=1") == ("https://example.com/x?y=1", ""))
for bad, why in [(f"{W}/secret.txt", "only pages under"), (f"{R}/../secret.txt", "only pages under"), ("http://h:7460/../secret.txt", "only pages under"),
                 ("javascript:alert(1)", "only http(s)"), ("file:///etc/passwd", "only http(s)"), (f"{R}/nope.html", "no such file"), ("", "no URL")]:
    u, err = bw.web_target(bad)
    check(f"refused: {bad[:40] or '(empty)'}", not u and why in err, (u, err))
check("report_file finds a folder's index.html", bw.report_file(f"/r/{k}/demo/") == f"{R}/demo/index.html")
check("report_file stays inside reports", bw.report_file(f"/r/{k}/../secret.txt") is None)

# 2. markers
txt = ("Done.\n\nBATON: ARTIFACT: ~/reports/demo/ | Demo report | tab: Reports\n"
       "```\nBATON: ARTIFACT: /in/a/code/block | no\n```\n  BATON: ARTIFACT: http://x:7460/one.html\nnot BATON: ARTIFACT: mid-line | no")
m = bw.art_markers(txt)
check("markers: lines outside code blocks, with title and tab", m == [("~/reports/demo/", "Demo report", "Reports"), ("http://x:7460/one.html", "", "")], m)

# 3. artifacts: printed again = a new version; a rewritten report = a new version; refused ones aren't kept
os.makedirs(f"{W}/proj/.git")
it, err = bw.art_add(f"{R}/demo/", "Demo", "Reports", "%5", "sid", cwd=f"{W}/proj/sub")
check("an artifact is kept with its page, title, tab and project", it and it["url"] == f"/r/{k}/demo/" and it["title"] == "Demo" and it["tab"] == "Reports"
      and it["dir"] == f"{W}/proj".replace(HOME, "~", 1) and it["v"] == 1 and it["p"] == 1, it)
it2, _ = bw.art_add(f"http://h:7460/demo/", "", "", "%5", "sid")
check("printed again (any spelling of the same page): v2, the title kept", it2["id"] == it["id"] and it2["v"] == 2 and it2["p"] == 2 and it2["title"] == "Demo", it2)
none, err = bw.art_add(f"{W}/secret.txt", "x", "", "%5", "sid")
check("a page outside reports is refused and not kept", none is None and len(bw.art_public()) == 1, err)
time.sleep(0.01)
f = f"{R}/demo/index.html"
os.utime(f, (time.time() + 5, time.time() + 5))
bw.TEST_MODE = True
bw._art_last[0] = 0
bw.panes_info = lambda: {}
bw.art_scan([])
a = bw.art_public()[0]
check("a report rewritten in place is a new version (not a new print)", a["v"] == 3 and a["p"] == 2, a)
st = bw.art_stamp()
check("the stamp the poll carries changes with it", st > 0)
# a scan that finds nothing new writes nothing, so the stamp (and the poll's ETag) stays put
mt = os.path.getmtime(bw.ART_F)
bw._art_last[0] = 0; bw.art_scan([])
check("a scan with nothing new does not rewrite the file", os.path.getmtime(bw.ART_F) == mt)
check("…and the stamp stays the same", bw.art_stamp() == st, (bw.art_stamp(), st))
d = bw.art_load(); d["seen"]["some-session"] = 123.0; bw.art_save(d, items=False)
check("baton's own bookkeeping (what it has read) does not change the stamp", bw.art_stamp() == st, (bw.art_stamp(), st))
time.sleep(0.01); bw.art_add(f"{R}/demo/", "Demo", "Reports", "%5", "sid")
check("a page printed again does", bw.art_stamp() > st)
st = bw.art_stamp()

# 4. a session's reply carries the marker: art_scan reads its transcript (the test instance's own)
sid = "11111111-2222-4333-8444-000000000001"
os.makedirs(os.path.join(bw.ACC, "test-transcripts"), exist_ok=True)
iso = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
json.dump(["%9"], open(bw.TEST_OWN_F, "w"))
with open(os.path.join(bw.ACC, "test-transcripts", sid + ".jsonl"), "w") as fh:
    fh.write(json.dumps({"type": "assistant", "timestamp": iso, "message": {"content": [{"type": "text", "text": "ok\nBATON: ARTIFACT: one.html | One | tab: Docs"}]}}) + "\n")


class S:
    id, state = "%9", "idle"


bw.session_id_for = lambda pid: sid if pid == "%9" else None
bw.panes_info = lambda: {"%9": {"cwd": R}}
bw._art_last[0] = 0
bw.art_scan([S()])
one = next((x for x in bw.art_public() if x["title"] == "One"), None)
check("a marker in a session's reply becomes an artifact (path relative to its folder)", one and one["url"] == f"/r/{k}/one.html" and one["tab"] == "Docs" and one["pid"] == "%9", bw.art_public())
bw._art_last[0] = 0
bw.art_scan([S()])
check("and only once", sum(1 for x in bw.art_public() if x["title"] == "One") == 1 and one["p"] == 1)

# 5. project roots and icons
P = f"{W}/proj"
check("the project root is the nearest folder with .git or .baton", bw.proj_root(f"{P}/sub/deeper") == P if os.makedirs(f"{P}/sub/deeper") is None else False)
check("no icon: none", bw.proj_icon(P)["icon"] == "")
mk(f"{P}/web/public/favicon.ico")
mk(f"{P}/assets/logo.png")
mk(f"{P}/assets/logo.svg")
mk(f"{P}/brand/logo.txt")
bw._pi_cache.clear()
check("brand files in order: assets/logo* before web/public/favicon*, svg first, unknown types skipped", bw.proj_icon(P)["icon"] == f"{P}/assets/logo.svg", bw.proj_icon(P))
mk(f"{P}/.baton/icon.png")
bw._pi_cache.clear()
check(".baton/icon.png wins over everything", bw.proj_icon(f"{P}/sub")["icon"] == f"{P}/.baton/icon.png" and bw.proj_icon(f"{P}/sub")["name"] == "proj")
mk(f"{W}/q/.git/x")
os.symlink(f"{W}/secret.txt", f"{W}/q/.baton") if False else None
os.makedirs(f"{W}/q/brand")
os.symlink(f"{W}/secret.txt", f"{W}/q/brand/logo.svg")
bw._pi_cache.clear()
check("a logo that is a link out of the project isn't served", bw.proj_icon(f"{W}/q")["icon"] == "", bw.proj_icon(f"{W}/q"))
check("nothing outside home", bw.proj_icon("/etc") is None and bw.proj_root("/tmp") is None)

# 6. the copilot's open card and what TABS tells it
c = bw.cop_card({"do": "open", "kind": "web", "target": f"{R}/demo/", "tab": "Reports", "why": "w"}, {})
check("open web: checked and mapped to baton's own URL", c["target"] == f"/r/{k}/demo/" and c["src"] == f"{R}/demo/" and c["tab"] == "Reports" and not c.get("invalid"), c)
c = bw.cop_card({"do": "open", "kind": "web", "target": "/etc/passwd"}, {})
check("open web outside reports: invalid", "only pages under" in c.get("invalid", ""), c)
bw.sketch_save(bw.sketch_clean({"id": "live-board", "title": "Live board", "elements": [{"type": "text", "x": 0, "y": 0, "text": "hi"}]}))
c = bw.cop_card({"do": "open", "kind": "sketch", "target": "live-board"}, {})
check("open sketch: its title filled in", c["target"] == "live-board" and c["title"] == "Live board" and not c.get("invalid"), c)
check("open sketch that doesn't exist: invalid", "no sketch" in bw.cop_card({"do": "open", "kind": "sketch", "target": "nope"}, {}).get("invalid", ""))
check("open a session still needs a live one", "no live session" in bw.cop_card({"do": "open", "id": "%77"}, {}).get("invalid", ""))
check("the card's summary names the page", "web Demo" in bw._card_sum({"do": "open", "kind": "web", "title": "Demo", "tab": "R"})[1])
bw.sessions = lambda: []
bw.panes_info = lambda: {}
snap = bw.cop_snapshot(tabs=[{"name": "Board", "kind": "manual", "on": True, "ids": ["@sketch:live-board"], "panels": [{"kind": "sketch", "id": "live-board", "title": "Live board"}]},
                             {"name": "Reports", "kind": "manual", "art": True, "ids": [], "panels": [{"kind": "web", "id": "~/reports/demo/", "title": "Demo"}]}])
tl = snap[snap.index("TABS"):]
check("TABS lists panel tiles (kind, id, title) and marks artifact tabs", 'panel tiles: sketch live-board "Live board"' in tl and "Reports: manual (artifact tab)" in tl
      and 'web ~/reports/demo/ "Demo"' in tl and "@sketch" not in tl.split("recent artifacts")[0], tl[:600])
check("and the recent artifacts, with how to open one", "recent artifacts" in tl and '"One" target one.html' in tl, tl[:900])
check("the system prompt documents the open variant and sketch tiles", '"kind": "web"' in bw.COP_SYSTEM and "BATON: ARTIFACT:" in bw.COP_SYSTEM and "tile in the tab on screen" in bw.COP_SYSTEM)

import shutil
shutil.rmtree(W, ignore_errors=True)
print(f"\n{'all passed' if not fails else f'{fails} FAILED'}")
sys.exit(1 if fails else 0)
