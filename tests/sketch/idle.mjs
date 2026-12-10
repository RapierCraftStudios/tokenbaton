// What an idle page costs with sketch tiles on, against a TEST baton (never the real one).
//   node tests/sketch/idle.mjs <sign-in url>          (sketches from tests/sketch/seed.py)
// The page makes one sketch frame ahead of time (skfWarm). A mounted Excalidraw runs an animation loop on the page's
// main thread even while hidden (display:none included), so the waiting frame sleeps once loaded: its animation frames
// are held (view.js). Measures main-thread task time per second over 10 s of idle, sketch tiles on and off (on may cost
// at most 15 ms/s more), and that the waiting frame, still mounted, draws its first sketch quickly.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const [base] = process.argv.slice(2);
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("a test instance only"); process.exit(2); }
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1]).map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync);
const prof = mkdtempSync(join(tmpdir(), "baton-skidle-")), port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, "--hide-scrollbars", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0, fails = 0, keep; const pend = {};
const cdp = (m, p = {}) => new Promise(res => { const id = ++seq; pend[id] = res; ws.send(JSON.stringify({id, method: m, params: p})); });
const ev = async e => { const r = await Promise.race([cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}), sleep(20000).then(() => ({exceptionDetails: {text: "no answer in 20 s"}}))]); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
const ok = (c, m) => { console.log((c ? "ok   " : "FAIL ") + m); if (!c) fails++; };
const until = async (e, ms = 20000) => { for (let t = 0; t < ms; t += 250) { if (await ev(e).catch(() => false)) return true; await sleep(250); } return false; };
const task = async () => (await cdp("Performance.getMetrics")).metrics.find(m => m.name === "TaskDuration").value * 1000;
async function idle(sktile) {
  await cdp("Page.navigate", {url: base + (base.includes("?") ? "&" : "?") + "h=" + encodeURIComponent("mode=term")});
  await until(`typeof D === "object" && !!D.sessions`);
  await ev(`localStorage.setItem("baton.sktile", ${JSON.stringify(sktile)}); ws.mode !== "term" && setMode("term"); 1`);
  await cdp("Page.reload"); await until(`typeof D === "object" && !!D.sessions`);
  if (sktile) {
    ok(await until(`(() => { const f = SKF.pool[0]; return !!f && f.contentDocument?.readyState === "complete" && !!f.contentWindow?.document.querySelector("#app"); })()`, 30000), "tiles on: a sketch frame is made ahead of time");
    await until(`SKF.pool[0].contentWindow.performance.getEntriesByType("resource").some(r => /excalidraw\\.js/.test(r.name))`, 30000);
    await sleep(4000);                  // loaded, mounted and laid out, then asleep
    ok(await ev(`SKF.pool[0]._sleep === true && SKF.pool[0].contentDocument.querySelector("#app").innerHTML.length > 0`), "…it has loaded and mounted Excalidraw, and sleeps");
    const raf = await ev(`new Promise(r => { let n = 0; const w = SKF.pool[0].contentWindow, t0 = performance.now(); (function f() { n++; if (performance.now() - t0 < 1000) w.requestAnimationFrame(f); })(); setTimeout(() => r(n), 1200); })`);
    ok(raf <= 1, `…asleep, its animation frames are held (${raf} ran in 1.2 s)`);
    await ev(`SKF.pool[0].contentWindow.postMessage({src: "baton", t: "sleep", on: true}, location.origin), 1`);   // the probe's own callback woke nothing, but be sure
  }
  await sleep(3000);
  const t0 = await task(), w0 = Date.now(); await sleep(10000);
  return (await task() - t0) / ((Date.now() - w0) / 1000);
}
try {
  let list; for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { pend[j.id](j.result); delete pend[j.id]; }
    if (j.method === "Page.javascriptDialogOpening") cdp("Page.handleJavaScriptDialog", {accept: true}); };
  keep = setInterval(() => {}, 1000);
  await new Promise(r => ws.onopen = r); await cdp("Page.enable"); await cdp("Runtime.enable"); await cdp("Performance.enable");
  await cdp("Emulation.setDeviceMetricsOverride", {width: 1440, height: 900, deviceScaleFactor: 1, mobile: false});
  const on = await idle(true);
  // the frame made ahead of time still draws its first sketch quickly: it wakes Excalidraw on the way
  const first = await ev(`(async () => { const sk = await api("/api/sketch?id=concepts"), f = SKF.pool[0], t0 = performance.now();
    await new Promise(r => { addEventListener("message", function h(e) { if (e.source === f.contentWindow && e.data?.t === "shown") { removeEventListener("message", h); r(); } });
      f.contentWindow.postMessage({src: "baton", t: "show", sketch: sk, edit: false, theme: "dark"}, location.origin); });
    return {ms: Math.round(performance.now() - t0), n: f.contentDocument.querySelectorAll("canvas").length}; })()`);
  ok(first.ms <= Number(process.env.FIRST_MS || 150) && first.n > 0, `the waiting frame draws its first sketch in ${first.ms} ms (at most ${process.env.FIRST_MS || 150})`);
  const off = await idle(false);
  ok(on - off <= 15, `idle main thread: ${on.toFixed(1)} ms/s with sketch tiles on, ${off.toFixed(1)} ms/s off (at most 15 ms/s more)`);
} catch (e) { console.log("FAIL " + e.message); fails++; }
finally { clearInterval(keep); proc.kill(); await sleep(800); try { rmSync(prof, {recursive: true, force: true, maxRetries: 5}); } catch (e) {} }
console.log(fails ? `${fails} FAILED` : "all passed");
process.exit(fails ? 1 : 0);
