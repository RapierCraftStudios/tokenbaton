#!/usr/bin/env python3
"""Standalone copies of the two copilot-mode directions (CSS, JS and the seeded data inlined), for a report folder.
   tests/copmode/export.py <outdir>       writes <outdir>/a.html and <outdir>/b.html"""
import json, os, sys, time
HERE = os.path.dirname(os.path.realpath(__file__)); sys.path.insert(0, HERE)
import data  # noqa: E402
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
D = os.path.join(HERE, "directions")
css, js = open(os.path.join(D, "cm.css")).read(), open(os.path.join(D, "cm.js")).read()
blob = json.dumps(data.build(time.time())).replace("</", "<\\/")
for n in ("a", "b"):
    h = open(os.path.join(D, f"{n}.html")).read()
    h = h.replace('<link rel="stylesheet" href="cm.css">', f"<style>{css}</style>")
    h = h.replace('<script src="cm.js"></script>', f"<script>window.CM_DATA = {blob};</script><script>{js}</script>")
    open(os.path.join(out, f"{n}.html"), "w").write(h)
    print("wrote", os.path.join(out, f"{n}.html"))
