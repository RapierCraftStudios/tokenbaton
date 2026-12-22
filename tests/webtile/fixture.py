"""a made-up gallery report: pages of its own in sandbox="" iframes, written in the HTML, added by script, reached by a
link into a named frame, and one more level down. Each nested page is one flat colour, so a screenshot tells it apart."""
import os, sys
d = sys.argv[1]
os.makedirs(d + "/messages")
COL = {"a": "#c03020", "b": "#2050c0", "c": "#108040", "d": "#a020a0", "e": "#c08000", "deep": "#206070"}
for n, c in COL.items():
    more = '<iframe id="in" sandbox="" src="deep.html" style="border:0;width:100%;height:60px"></iframe>' if n == "e" else ""
    open(f"{d}/messages/{n}.html", "w").write(f'<!doctype html><html><head><title>{n}</title><link rel="stylesheet" href="{n}.css"></head><body><p>message {n}</p>{more}</body></html>')
    open(f"{d}/messages/{n}.css", "w").write(f"html{{background:{c}}}body{{margin:0;color:{c}}}")      # colour from a file: subresources load too
open(d + "/index.html", "w").write("""<!doctype html><html><head><title>Gallery</title>
<style>body{margin:0;background:#fff}iframe{display:block;border:0;width:100%;height:120px;background:#fff}</style></head><body>
<iframe id="a" sandbox="" src="messages/a.html"></iframe>
<div id="js"></div>
<iframe id="d" name="pane" sandbox=""></iframe><a id="go" target="pane" href="messages/d.html">d</a> <a id="hash" href="#js">hash</a>
<iframe id="e" sandbox="" src="messages/e.html"></iframe>
<script>
const f = document.createElement("iframe"); f.id = "b"; f.setAttribute("sandbox", ""); f.src = "messages/b.html"; document.getElementById("js").append(f);
document.getElementById("js").insertAdjacentHTML("beforeend", '<iframe id="c" sandbox="" src="messages/c.html"></iframe>');
document.getElementById("go").click();
</script></body></html>""")
