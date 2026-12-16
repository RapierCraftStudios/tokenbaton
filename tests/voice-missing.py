#!/usr/bin/env python3
"""voice files: voice_missing() lists exactly the /stt/ files models.json names that aren't under STT_DIR, /voice/missing
reports them by name, and the background fetch is off with BATON_STT_AUTOFETCH=0. No server, no downloads.
   nice -n19 python3 tests/voice-missing.py"""
import importlib.machinery, importlib.util, json, os, sys, tempfile

T = tempfile.mkdtemp()
os.makedirs(f"{T}/home")
os.environ.update(TOKENBATON_HOME=f"{T}/home", TOKENBATON_BOARD_TEST="1", TOKENBATON_TMUX_SOCKET="voice-missing-none",
                  BATON_STT_DIR=f"{T}/stt", BATON_STT_AUTOFETCH="0")
L = importlib.machinery.SourceFileLoader("bw", os.path.join(os.path.dirname(__file__), "..", "bin", "tokenbaton-board-web"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
fails = []


def ok(c, msg):
    print(("PASS " if c else "FAIL ") + msg, flush=True)
    if not c:
        fails.append(msg)


conf = json.load(open(os.path.join(m.VOICE_DIR, "models.json")))
stt = {p: f for p, f in m.voice_files().items() if p.startswith("/stt/")}
ok(m.STT_DIR == f"{T}/stt", "STT_DIR follows BATON_STT_DIR")
miss = m.voice_missing()
ok(miss == sorted(stt), f"an empty STT_DIR: every listed file is missing ({len(miss)})")
ok("/stt/vendor/sherpa-onnx-asr.js" in miss and "/stt/stream/live-en/encoder.onnx" in miss, "the live-en runtime and model are among them")
ok(not any(p.startswith("/voice/") for p in miss), "the page's own files (bin/voice) are never counted")

# put the live-en runtime and model in place: only they drop out
live = [f"/stt/vendor/{d}" for d in conf["vendor"]["sherpa"]["files"].values()] + \
       [f"/stt/stream/live-en/{d}" for d in conf["stream"]["live-en"]["files"].values()]
for p in live:
    os.makedirs(os.path.dirname(stt[p]), exist_ok=True)
    open(stt[p], "w").write("x")
miss2 = m.voice_missing()
ok(not set(live) & set(miss2) and len(miss2) == len(miss) - len(live), "files on disk are no longer missing, the rest still are")
os.makedirs(stt["/stt/vendor/transformers.min.js"])           # a directory where a file should be is still missing
ok("/stt/vendor/transformers.min.js" in m.voice_missing(), "a directory in a file's place counts as missing")

st = m.voice_status(retry=True)
ok(st["fetching"] is False and m._stt_fetch["proc"] is None, "BATON_STT_AUTOFETCH=0: nothing is fetched, even on Retry")
ok("transformers.min.js" in st["missing"] and "sherpa-onnx-asr.js" not in st["missing"], "/voice/missing names the missing files")

for p in stt:                                                  # everything there
    if os.path.isdir(stt[p]):
        os.rmdir(stt[p])
    os.makedirs(os.path.dirname(stt[p]), exist_ok=True)
    open(stt[p], "w").write("x")
ok(m.voice_missing() == [] and m.voice_status()["missing"] == [], "all files present: nothing missing")
os.environ["BATON_STT_AUTOFETCH"] = "1"
ok(m.stt_fetch_kick(force=True) is False and m._stt_fetch["proc"] is None, "nothing missing: no fetch starts")

print("ok" if not fails else f"{len(fails)} failed")
sys.exit(1 if fails else 0)
