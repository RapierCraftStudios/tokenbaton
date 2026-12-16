#!/usr/bin/env python3
"""Seeds a TEST baton for tests/askmatch/page.mjs: the tray's seed (tests/tray/seed.py), plus asks answered in
the owner's own words, and one (qe) answered by a click with words left in the box. Never the real baton (seed.py refuses it).
   seed.py <test home> <tmux socket> <base url> <token> <outdir>      prints the pane ids as JSON"""
import json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "tray"))
import seed as tray

home, sock, base, tok, out = sys.argv[1:6]
P = tray.sessions(home, sock, base, tok, out)
tray.files(home, P)
I3, now = P["I"][2], time.time()
f = os.path.join(home, "copilot", "questions.json")
qs = json.load(open(f))
card = lambda text, opt: {"do": "send", "to": I3, "text": text, "for": opt, "why": text}
qs += [tray.question("qa", now - 900, "Cut a release now, without the redesign?", ["Cut now, subs off", "Wait for the redesign"], 0,
                     cards=[card("QCARD cut the release", "Cut now, subs off"), card("QCARD wait for the redesign", "Wait for the redesign")],
                     descs=["release/<id> from develop with subscriptions dark; the redesign follows in a later release",
                            "keep this morning's plan: one big release after you sign off the redesigned site"]),
       tray.question("qb", now - 800, "Merge #12 now?", ["Merge #12 now", "Hold it"], -1,
                     cards=[card("QCARD merge 12", "Merge #12 now"), card("QCARD hold 12", "Hold it")]),
       tray.question("qd", now - 700, "Ship the hotfix?", ["Ship it", "Hold"], 0,
                     cards=[card("QCARD ship the hotfix", "Ship it"), card("QCARD hold the hotfix", "Hold")]),
       tray.question("qe", now - 600, "Product page template OK?", ["Template OK", "Changes needed"], -1,
                     cards=[card("QCARD qe template ok", "Template OK"), card("QCARD qe changes", "Changes needed")])]
json.dump(qs, open(f, "w"))
print(json.dumps(P))
