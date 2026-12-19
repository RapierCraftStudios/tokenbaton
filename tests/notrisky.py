#!/usr/bin/env python3
"""a session the owner marked not risky (meta "notrisky") is never flagged risky by words on its screen; what a card
says still is.   python3 tests/notrisky.py"""
import importlib.machinery, importlib.util, os, tempfile, types

TMP = tempfile.mkdtemp(prefix="baton-notrisky-test-")
os.environ["TOKENBATON_HOME"] = TMP
os.environ.pop("TOKENBATON_BOARD_TEST", None)
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


s = types.SimpleNamespace(id="%7", state="idle", body=["  - release/ — the current live build", "  - staging/"], tb_prompt=None)
card = {"do": "send", "to": "%7", "text": "summarize CONTRACT.md", "why": "owner asked"}
h = bw.aa_hard(card, s, {}, "%7")
check("a 'release' folder on screen flags the session", h and h[0] == "flagged risky", h)
check("... and screen_risky finds it", bool(bw.screen_risky(s)))
bw.meta_update("%7", notrisky=True)
meta = bw.meta_load()["panes"]["%7"]
check("marked not risky: aa_hard lets the classifier decide", bw.aa_hard(card, s, meta, "%7") is None,
      bw.aa_hard(card, s, meta, "%7"))
check("... screen_risky is quiet", bw.screen_risky(s) is None and bw.screen_risky(s, bw.GOAL_RISKY) is None)
h = bw.aa_hard({**card, "text": "promote staging to release"}, s, meta, "%7")
check("... but a card that itself says 'release' still asks", bool(h), h)
check("... and a risky tag still flags it",
      (bw.aa_hard(card, s, {**meta, "tags": ["prod"]}, "%7") or ("",))[0] == "flagged risky")
print("all passed" if not fails else f"{fails} failed")
raise SystemExit(1 if fails else 0)
