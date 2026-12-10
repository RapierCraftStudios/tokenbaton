#!/usr/bin/env python3
"""bin/sketch/build.sh step: Excalidraw falls back to esm.sh for fonts; point that fallback at baton's own copy, so
the bundle names no CDN at all (the frame's CSP blocks other origins anyway).   no-cdn.py <outdir>"""
import glob, os, sys

n = 0
for f in glob.glob(os.path.join(sys.argv[1], "**", "*.js"), recursive=True):
    s = open(f, encoding="utf-8").read()
    while "https://esm.sh/" in s:
        i = s.index("https://esm.sh/")
        a, b = s.rindex("`", 0, i), s.index("/dist/prod/`", i) + len("/dist/prod/`")
        s = s[:a] + "`${location.origin}/sketch/vendor/`" + s[b:]
        n += 1
    if n:
        open(f, "w", encoding="utf-8").write(s)
if not n:
    sys.exit("no esm.sh fallback found: check the Excalidraw version")
print(f"esm.sh fallback → baton's own fonts ({n})")
