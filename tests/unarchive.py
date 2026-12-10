#!/usr/bin/env python3
"""request unarchive: only the exact marker line in a session's own reply, after it was archived, flags it; baton never
unarchives by itself.   python3 tests/unarchive.py"""
import importlib.machinery, importlib.util, json, os, sys, tempfile, time, types

TMP = tempfile.mkdtemp(prefix="baton-unarch-test-")
os.environ["TOKENBATON_HOME"] = TMP
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


m = bw.unarchive_marker
check("marker line", m("Payments look normal.\nBATON: UNARCHIVE: first live payment received ($49)") == "first live payment received ($49)")
check("indented marker", m("  BATON: UNARCHIVE: milestone") == "milestone")
check("mid-line mention doesn't count", m("I'll print BATON: UNARCHIVE: <reason> when it lands") == "")
check("lower case doesn't count", m("baton: unarchive: x") == "")
check("inside a code block doesn't count", m("Use this:\n```\nBATON: UNARCHIVE: example\n```") == "")
check("no reason doesn't count", m("BATON: UNARCHIVE:") == "")
check("last of several", m("BATON: UNARCHIVE: a\ntext\nBATON: UNARCHIVE: b") == "b")


def iso(t):
    import datetime
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat().replace("Z", "")


now = time.time()
path = os.path.join(TMP, "s.jsonl")


def write(recs):
    with open(path, "w") as f:
        for ty, t, text in recs:
            f.write(json.dumps({"type": ty, "timestamp": iso(t), "message": {"role": ty, "content": [{"type": "text", "text": text}] if ty == "assistant" else text}}) + "\n")


bw.session_id_for = lambda pid: "x"
bw.transcript_path = lambda sid: path
ss = [types.SimpleNamespace(id="%9", state="busy", title="payment watcher", body=[])]
# archived at now-100; an old marker before that, a user message quoting it after, then nothing
write([("assistant", now - 500, "BATON: UNARCHIVE: old milestone"),
       ("user", now - 50, "when it lands, print BATON: UNARCHIVE: payment received"),
       ("assistant", now - 40, "Watching. Nothing yet.")])
bw.meta_update("%9", archived=True, archived_at=now - 100, unarchive_seen=now - 100, label="payment watcher")
bw._unarch_last[0] = 0
check("old marker and user's quote don't fire", bw.unarchive_scan(ss, now=now) == [])
write([("assistant", now - 500, "BATON: UNARCHIVE: old milestone"),
       ("user", now - 50, "when it lands, print BATON: UNARCHIVE: payment received"),
       ("assistant", now - 40, "Watching. Nothing yet."),
       ("assistant", now + 5, "First payment is in.\nBATON: UNARCHIVE: first live payment received ($49)")])
bw._unarch_last[0] = 0
hits = bw.unarchive_scan(ss, now=now + 20)
e = bw.meta_load()["panes"]["%9"]
check("new marker fires once", hits == [("%9", "first live payment received ($49)")], hits)
check("flag set, still archived", e.get("archived") and e.get("unarchive_req", {}).get("reason") == "first live payment received ($49)", e)
check("copilot woken", any(x["kind"] == "unarchive" and x["id"] == "%9" for x in bw._auto_q), bw._auto_q)
log = [json.loads(l) for l in open(bw.UNARCH_LOG)]
check("logged", log and log[-1]["ev"] == "requested" and log[-1]["id"] == "%9", log)
bw._unarch_last[0] = 0
check("doesn't fire twice", bw.unarchive_scan(ss, now=now + 40) == [])
ss[0].id = "%10"
bw.meta_update("%10", archived=True)
bw._unarch_last[0] = 0
check("archived before markers existed: only from now on", bw.unarchive_scan(ss, now=now + 60) == []
      and bw.meta_load()["panes"]["%10"].get("archived_at"))
check("unarchived sessions are not scanned", not bw.meta_load()["panes"].get("%11"))

print(f"\n{'all passed' if not fails else str(fails) + ' failed'}")
sys.exit(1 if fails else 0)
