#!/usr/bin/env python3
"""Unit checks of the top header, read from bin/tokenbaton-board-web.html (no browser):
what the header holds, that every action moved out of it is under More, one icon set and no emoji, the style rules of its
CSS block (two weights, a tight type scale, one 140 ms ease-out, reduced motion, no gradient, glow or blur), and that
renderTop draws the menu's sections only while the menu is open.
  python3 tests/header/static.py"""
import os, re, sys

HERE = os.path.dirname(os.path.realpath(__file__))
SRC = open(os.path.join(HERE, "..", "..", "bin", "tokenbaton-board-web.html"), encoding="utf-8").read()
ok = True


def check(name, cond, info=None):
    global ok
    ok &= bool(cond)
    print(("PASS" if cond else "FAIL") + "  " + name + ("" if cond or info is None else "  · " + str(info)[:400]))


head = SRC[SRC.index('<header class="top">'):SRC.index("</header>")]
menu = SRC[SRC.index('<div class="hmenu hidden" id="hmenu"'):SRC.index('<div class="body" id="bodyel">')]
ids = re.findall(r'<(?:button|div)[^>]*\bid="([^"]+)"', head)
check("the header holds only the constant needs",
      ids == ["menubtn", "railbtn", "live", "modes", "mwait", "perfro", "micbtn", "cmdk", "decbtn", "copbtn", "bell", "bellc", "newbtn", "hmore"] or
      [i for i in ids if i not in ("live", "mwait", "bellc")] == ["menubtn", "railbtn", "modes", "perfro", "micbtn", "cmdk", "decbtn", "copbtn", "bell", "newbtn", "hmore"], ids)
check("four views in the header", re.findall(r'data-mode="(\w+)"', head) == ["term", "inbox", "overview", "work"])
for gone in ("counts", "layouts", "fsz", "themebtn"):
    check(f"#{gone} is not in the header", f'id="{gone}"' not in head)
for k in ("counts", "layouts", "fsz", "fsv", "hmspeed"):
    check(f"#{k} is under More", f'id="{k}"' in menu)
for k in ("speed", "voice", "voiceset", "theme", "jump"):
    check(f"More has {k}", f'data-hm="{k}"' in menu)
check("More is a labelled menu button", re.search(r'id="hmore"[^>]*aria-label="More"[^>]*aria-haspopup="menu"[^>]*aria-expanded="false"', head))
text = re.sub(r"<[^>]+>", " ", head + menu)
glyphs = sorted({c for c in text if ord(c) > 0x2000 and c not in "−·…"})
check("no emoji or glyph icons in the header or menu", not glyphs, glyphs)
svgs = re.findall(r"<svg[^>]*>", head + menu)
check("one icon set: every icon is a 16 px .hic", svgs and all('class="hic"' in s for s in svgs if 'class="mark"' not in s), [s for s in svgs if "hic" not in s])
for b in re.findall(r"<button[^>]*>", head):
    if 'class="md"' in b:
        continue
    m = re.search(r'id="(\w+)"', b)
    check(f"button {m.group(1) if m else b[:40]} has a name", "aria-label=" in b or "title=" in b)

css = SRC[SRC.index("/* ══ the top header (2026-12-13)"):SRC.index("/* per-project copilots: the switcher")]
rules = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
weights = set(re.findall(r"font-weight:(\d+)", rules)) | set(re.findall(r"font:(\d{3}) ", rules))
check("two font weights (400, 600)", weights <= {"400", "600"}, weights)
sizes = set(re.findall(r"font-size:([\d.]+px)", rules)) | set(re.findall(r"font:\d{3} ([\d.]+px)", rules))
check("a tight type scale (11.5 / 13, phone menu 15)", sizes <= {"11.5px", "13px", "15px"}, sizes)
durs = set(re.findall(r"(\d+ms) ease-out", rules)) | set(re.findall(r"animation:\w+ (\d+ms)", rules))
check("one motion: 140 ms ease-out", durs == {"140ms"} and not re.search(r"\d+ms (?!ease-out)", rules), durs)
check("reduced motion turns it off", "prefers-reduced-motion:reduce" in rules and "transition:none" in rules)
for bad in ("gradient", "backdrop-filter", "blur(", "drop-shadow", "glow"):
    check(f"no {bad}", bad not in rules)
check("shadows only removed", all(v.startswith("none") for v in re.findall(r"(?:box|text)-shadow:([^;}]+)", rules)))
check("square corners", "border-radius:0!important" in rules)
check("visible keyboard focus", re.search(r"header\.top :focus-visible,#hmenu :focus-visible\{outline:2px solid", rules))
accent = re.findall(r"([^{}]+)\{[^}]*var\(--idle\)", rules)
check("one accent (amber), only on counts of what waits on you and the slow-speed readout",
      all(re.search(r"decn|md b|cstale|perfro", sel) for sel in accent), accent)
check("no other accent colour in the header", not re.search(r"var\(--(hl|ask|busy|sug|accent)\)", rules))

rt = SRC[SRC.index("function renderTop() {"):SRC.index("function hmFill(")]
check("renderTop draws counts and layouts only through hmFill, while More is open", "#counts" not in rt and "#layouts" not in rt and "if (HM.open) hmFill(hc)" in rt)
check("closing More empties its sections", re.search(r'if \(!on\) \{[^}]*#counts,#layouts', SRC))
print("\nheader static: " + ("all passed" if ok else "failed"))
sys.exit(0 if ok else 1)
