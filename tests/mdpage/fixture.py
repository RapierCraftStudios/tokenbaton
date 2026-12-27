"""python3 tests/mdpage/fixture.py <reports folder>: all/ (everything a report uses) and hostile/, for tests/mdpage/e2e.sh"""
import os, struct, sys, zlib

R = sys.argv[1]


def png(w, h):
    """a plain blue picture"""
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress((b"\0" + b"\x30\x60\xc0" * w) * h)) + chunk(b"IEND", b""))


ALL = """# A report

27 December 2026. Some **bold**, *italic*, `code` and a [link](https://example.com/), then [the next file](next.md).

## Findings

- one
- two
  1. first
  2. second
- [x] done
- [ ] not done

### A wide table

| Name | Works? | A long column | Another long one | Picture |
|---|:-:|---|---|--:|
| Example | Yes | A first column with a good deal of text in it, so that it has to wrap | Another one with about as much text, which wraps as well | [1](shots/a.png) |
| A | No | b | c | 2 |

```bash
echo "a long line that is wider than a phone, so it has to scroll inside its own block and not push the page" | wc -c
```

> A quote, with a_very_long_word_that_has_no_place_to_break_and_would_push_the_page_wider_than_the_phone_it_is_read_on.

![A picture wider than the page](shots/a.png)
"""
X = "window.pwned=1;alert(1)"
HOSTILE = f"""# Hostile <script>{X}</script>

<script>{X}</script>

<img src=x onerror="{X}"> <svg onload="{X}"></svg> <iframe srcdoc="<script>parent.pwned=1;alert(2)</script>"></iframe>

[a](javascript:{X}) [b](JaVaScRiPt:alert%281%29) [c](java&#10;script&colon;alert%281%29) [d](data:text/html,<script>alert(1)</script>) <javascript:alert(1)>

![x](x"onerror="{X}) ![" onerror="{X}](x) ![y](javascript:alert%281%29) [e](a "\\" onclick=\\"{X}")

[ref][r] ![ref][r]

[r]: javascript:alert(1)

<base href="https://example.com/"><form action="https://example.com/"><input name=p autofocus onfocus="{X}"></form>

</style></head></body></html><script>{X}</script><style>*{{display:none}}</style>

```html"><script>{X}</script>
</code></pre><script>{X}</script>
```

| <img src=x onerror={X}> | `</code><script>{X}</script>` |
|---|---|
| <a onclick="{X}" href="javascript:alert(1)">z</a> | <br onload={X}> |
"""
for f, b in {"all/index.md": ALL.encode(), "all/next.md": b"# Next\n\nThe next file.\n", "all/shots/a.png": png(1600, 400), "hostile/index.md": HOSTILE.encode()}.items():
    os.makedirs(os.path.dirname(os.path.join(R, f)), exist_ok=True)
    open(os.path.join(R, f), "wb").write(b)
