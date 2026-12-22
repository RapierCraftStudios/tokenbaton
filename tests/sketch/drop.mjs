// A sketch opened after the network dropped while its frame was loading (run by drop.sh, against a test instance only):
// whichever file was lost, the tile and the panel draw once baton can be reached again, with no page reload; while it
// can't, the tile says so. One browser per case, all at once.
import {browser, sleep} from "../delta/cdp.mjs";
const url = process.argv[2], old = process.argv.includes("--report");      // --report: only print, for a baton without the fix
if (!url || /:(7461|7465|7471)\b/.test(url)) { console.error("give a test instance's address, never the real baton"); process.exit(2); }
const cases = {"its page": /\/sketch\/view\.html/, "its script": /\/sketch\/view\.js/, "its stylesheet": /excalidraw\.css/, "Excalidraw": /vendor\/excalidraw\.js/,
  "a part Excalidraw loads by itself": /chunks\/(file|directory)-(open|save)-/, "the sketch itself": /\/api\/sketch\?/};
let bad = 0; const ok = (c, m, info) => { if (!c) bad++; console.log(`${c ? "ok  " : "FAIL"} ${m}${c ? "" : " · " + JSON.stringify(info)}`); };
await Promise.all(Object.entries(cases).map(async ([name, re]) => {
  const B = await browser(), P = await B.page(1500, 950); let cut = true, n = 0, asked = 0;
  P.on((m, p) => { if (m !== "Fetch.requestPaused") return; const hit = re.test(p.request.url); if (hit) asked++;
    if (cut && hit) { n++; P.cdp("Fetch.failRequest", {requestId: p.requestId, errorReason: "InternetDisconnected"}); } else P.cdp("Fetch.continueRequest", {requestId: p.requestId}); });
  try {
    await P.cdp("Fetch.enable", {patterns: [{urlPattern: "*/sketch/*"}, {urlPattern: "*/api/sketch?*"}]});
    await P.cdp("Page.navigate", {url}); await P.until(`typeof D === "object" && booted`, 30000);
    // a lost page's own retries can't be intercepted (below), so until "back" baton counts as not answering for it
    if (name === "its page") await P.ev(`typeof skfRetry === "function" && (window.__retry = skfRetry, skfRetry = () => {}), 1`);
    await P.ev(`window.__same = 1, setMode("term"), 1`);
    await P.until(`$("#skframe") && SKF.pool.length`, 15000);
    await P.until(`skList().then(() => SK.list.length > 0)`, 20000); const id = await P.ev(`SK.list[0].id`), tile = "@sketch:" + id;
    for (let i = 0; i < 120 && !n; i++) { if (i === 8) await P.ev(`ptOpen("sketch", ${JSON.stringify(id)}), 1`); await sleep(250); }
    await P.ev(`SKF.by.has(${JSON.stringify(tile)}) || ptOpen("sketch", ${JSON.stringify(id)}), 1`);
    const late = name.startsWith("a part");
    if (!late) { const says = await P.until(`/trying again/.test($("#ws > .panel.ptile .pterr:not(.hidden)")?.textContent)`, 8000);
      ok(says, `${name} lost: the tile says so`, await P.ev(`$("#ws > .panel.ptile .pterr")?.textContent`)); }
    ok(n > 0, `${name}: it was really cut (${n} requests)`, n);
    const a0 = asked; cut = false; await P.ev(`window.__retry && (skfRetry = __retry), 1`);
    if (late) {      // a drawn sketch keeps its place while it is on screen; off screen its frame is loaded whole
      ok(await P.until(`PT.shown[${JSON.stringify(tile)}]`, 15000), `${name} lost: the sketch still draws`);
      await P.ev(`setMode("inbox"), skfSync(), skfRetry(), 1`);
      const st = `[...SKF.pool, ...SKF.by.values(), $("#skframe")].map(f => [f._id || f.id || "waiting", f._bad || "", f._tries || 0, f._next ? f._next - Date.now() : 0])`;
      ok(await P.until(`${st}.some(f => f[2] > 0)`, 15000), `${name} lost: the page knows`, await P.ev(st));
      const was = await P.ev(st), re = await P.until(`!${st}.some(f => f[1])`, 30000);
      ok(re, `${name}: every frame that missed it is loaded again once off screen`, {was, now: await P.ev(st)}); await P.ev(`setMode("term"), 1`);
    }
    // drawn: the frame said so for this sketch, it is on screen, and Excalidraw's canvas has ink in it
    const drawn = f => `(() => { const f = ${f}; if (!f || !f.offsetWidth) return false; const c = [...f.contentDocument.querySelectorAll("canvas")].find(c => c.width > 50); if (!c) return false;
      const d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data, s = new Set(); for (let i = 0; i < d.length; i += 4 * 97) s.add(d[i] + "," + d[i + 1] + "," + d[i + 2]); return s.size > 2; })()`;
    ok(await P.until(`PT.shown[${JSON.stringify(tile)}]?.n > 0 && ${drawn(`SKF.by.get(${JSON.stringify(tile)})`)}`, 25000), `${name} back: the tile draws by itself`, await P.ev(`({shown: PT.shown, bad: SKF.by.get(${JSON.stringify(tile)})?._bad, tries: SKF.by.get(${JSON.stringify(tile)})?._tries, live: $("#live").className, doc: (() => { try { const f = SKF.by.get(${JSON.stringify(tile)}), d = f.contentDocument; return [f.src, d.readyState, !!f.contentWindow.batonSketch, d.querySelectorAll("canvas").length, f.style.display]; } catch (e) { return String(e).slice(0, 80); } })(), says: $("#ws > .panel.ptile .pterr")?.textContent})`));
    // (a lost page: Chrome moves its error page to another process, out of this interception; that it drew shows it was loaded again)
    if (name !== "its page") for (let i = 0; i < 80 && asked <= a0; i++) await sleep(250);
    if (name !== "its page") ok(asked > a0, `${name}: asked for again`, {asked, a0});
    ok(await P.ev(`!$("#ws > .panel.ptile .pterr:not(.hidden)")`), `${name} back: no error left on the tile`);
    await P.ev(`skOpen(${JSON.stringify(id)}), 1`);
    ok(await P.until(`SK.shown?.n > 0 && !$("#skframe").classList.contains("skwait") && ${drawn(`$("#skframe")`)}`, 20000), `${name} back: the Sketch panel draws too`, await P.ev(`({ready: SK.ready, shown: SK.shown, bad: $("#skframe")._bad})`));
    ok(await P.ev(`window.__same === 1`), `${name}: no page reload`);
  } catch (e) { ok(false, name + ": " + String(e).slice(0, 300)); }
  await B.close();
}));
console.log(bad ? `sketch drop: ${bad} failed` : "sketch drop: all passed"); process.exit(bad && !old ? 1 : 0);
