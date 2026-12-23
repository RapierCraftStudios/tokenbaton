// node tests/freeze/morph.html.test.mjs : setHtml (bin/tokenbaton-board-web.html) in headless Chromium: 600 random changes end as innerHTML would
import {launch} from "../tray/lib.mjs"; import fs from "node:fs"; import os from "node:os"; import path from "node:path"; import {fileURLToPath} from "node:url";
const src = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), "../../bin/tokenbaton-board-web.html"), "utf8"), a = src.indexOf("function setHtml("), b = src.indexOf("function renderRail()", a);
const dir = fs.mkdtempSync(path.join(os.tmpdir(), "baton-mo-")), page = dir + "/t.html";
fs.writeFileSync(page, `<div id="x"></div><div id="y"></div><pre id="out"></pre><script>${src.slice(a, b)}
const R = n => Math.floor(Math.random() * n), out = [], x = document.getElementById("x"), y = document.getElementById("y"), ok = (c, m) => out.push((c ? "ok   " : "FAIL ") + m);
const gen = d => [...Array(R(6))].map(() => { const k = R(7), kids = d ? gen(d - 1) : "t" + R(9); return k === 0 ? "text " + R(5) : k === 1 ? '<div data-id="' + R(6) + '" class="c' + R(3) + '">' + kids + "</div>" : k === 2 ? "<table><tr data-id=r" + R(4) + "><td>" + R(9) + "</td></tr></table>" : k === 3 ? '<svg viewBox="0 0 ' + R(9) + ' 9"><path d="M' + R(9) + ' 0"/></svg>' : k === 4 ? "<details " + (R(2) ? "open" : "") + "><summary>s" + R(3) + "</summary>" + kids + "</details>" : k === 5 ? '<b title="' + R(4) + '">' + R(5) + "</b>" : "<!--c" + R(3) + "--><div>" + kids + "</div>"; }).join("");
let bad = 0; for (let i = 0; i < 600; i++) { const h = gen(3); setHtml(x, h); y.innerHTML = h; if (x.innerHTML !== y.innerHTML) { if (!bad++) out.push(x.innerHTML.slice(0, 300) + " <> " + y.innerHTML.slice(0, 300)); } } ok(!bad, "600 random changes end as innerHTML would (" + bad + " differ)");
const rows = (...a) => a.map(([k, v]) => '<div class="row" data-id="' + k + '"><span>' + v + "</span></div>").join("");
setHtml(x, rows([1, "a"], [2, "b"], [3, "c"])); const [r1, r2, r3] = x.children; setHtml(x, rows([1, "a"], [3, "c2"])); ok(x.children[0] === r1 && x.children[1] === r3 && !r2.isConnected, "a row that goes leaves the others in place");
setHtml(x, rows([4, "d"], [3, "c"], [1, "a"])); ok(x.children[1] === r3 && x.children[2] === r1, "sorted rows are moved, not made again"); r1.classList.add("mine"); setHtml(x, rows([4, "d"], [3, "c"], [1, "a9"])); ok(r1.className === "row", "a class the page added goes, as with innerHTML");
setHtml(x, "<p>1</p><div>2</div><h3>3</h3>"); const h3 = x.children[2]; setHtml(x, "<div>2</div><h3>3</h3>"); ok(x.children[1] === h3, "without ids, what follows a removed element stays"); 
document.getElementById("out").textContent = out.join("\\n"); </script>`);
// over CDP, as the other suites: Chrome's --dump-dom never ends on some machines, whatever the page (Arch, Chromium 1234)
const B = await launch("file://" + page, "", {tag: "morph"}); await B.cdp("Page.navigate", {url: "file://" + page});
const t = await B.until(`document.getElementById("out")?.textContent`, 60000) || "FAIL no output after 60 s";
B.close(); fs.rmSync(dir, {recursive: true, force: true}); console.log(t); process.exit(/FAIL/.test(t) || !/ok/.test(t) ? 1 : 0);
