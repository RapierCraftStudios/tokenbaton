// How long a sketch takes to open, in a real browser against a TEST instance (seeded with tests/sketch/seed.py):
//   node tests/sketch/bench.mjs <sign-in url> [--runs 3] [--idle 8]
// For each run, a fresh browser profile (empty cache):
//   cold     the first sketch opened right after the page loaded (nothing cached yet)
//   idle     the page sat idle --idle seconds first (baton may preload the drawing code then)
//   warm     after a reload (the browser's cache is warm)
//   again    a second sketch on the same page
// "open" = from the call to the frame saying it has drawn. Tile when the page has panel tiles, else the Sketch panel.
// Prints medians and the bytes the browser fetched for /sketch/ (over the wire) on the cold open.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const base = process.argv[2];
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("a test instance only"); process.exit(2); }
const arg = (k, d) => process.argv.includes(k) ? process.argv[process.argv.indexOf(k) + 1] : d;
const RUNS = +arg("--runs", 3), IDLE = +arg("--idle", 8);
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const sleep = ms => new Promise(r => setTimeout(r, ms));
const med = a => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.floor(s.length / 2)] : NaN; };

async function browser() {
  const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-skbench-")), port = 9300 + Math.floor(Math.random() * 600);
  const proc = spawn(chrome, ["--headless=new", "--no-first-run", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, "--window-size=1500,950", "about:blank"], {stdio: "ignore"});
  let list; for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl); let seq = 0; const pend = {}, bytes = {sk: 0};
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej : pend[j.id].res)(j.result || j.error); delete pend[j.id]; }
    if (j.method === "Network.loadingFinished" && bytes.ids?.has(j.params.requestId)) bytes.sk += j.params.encodedDataLength;
    if (j.method === "Network.requestWillBeSent" && /\/sketch\//.test(j.params.request.url)) (bytes.ids ??= new Set()).add(j.params.requestId); };
  await new Promise(r => ws.onopen = r);
  const cdp = (method, params = {}, sessionId) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params, ...(sessionId ? {sessionId} : {})})); });
  const ev = async e => { const r = await cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
  await cdp("Page.enable"); await cdp("Runtime.enable"); await cdp("Network.enable");
  await cdp("Target.setAutoAttach", {autoAttach: true, waitForDebuggerOnStart: false, flatten: true});
  ws.addEventListener("message", m => { const j = JSON.parse(m.data); if (j.method === "Target.attachedToTarget") cdp("Network.enable", {}, j.params.sessionId).catch(() => {}); });
  const close = async () => { ws.close(); proc.kill(); await sleep(500); try { rmSync(prof, {recursive: true, force: true, maxRetries: 5}); } catch (e) {} };
  return {cdp, ev, close, bytes};
}
async function load(b, url) {
  await b.ev(`localStorage.setItem("baton.guard", "false"); true`).catch(() => {});
  await b.cdp("Page.navigate", {url});
  for (let i = 0; i < 100; i++) { await sleep(200); if (await b.ev(`typeof D === "object" && !!D.sessions && typeof booted !== "undefined" && booted`).catch(() => false)) break; }
  await b.ev(`localStorage.setItem("baton.guard", "false"); window.__shown = {}; addEventListener("message", e => { if (e.data?.src === "baton-sketch" && e.data.t === "shown") window.__shown[e.data.id] ??= performance.now(); }); true`);
}
async function open(b, id) {               // ms from the call to "shown"
  const tile = await b.ev(`typeof ptOpen === "function"`);
  const t0 = await b.ev(`(() => { const t = performance.now(); ${tile} ? ptOpen("sketch", "${id}") : skOpen("${id}"); return t; })()`);
  for (let i = 0; i < 1200; i++) { const t = await b.ev(`window.__shown["${id}"] || 0`); if (t) return Math.round(t - t0); await sleep(50); }
  return NaN;
}
const R = {cold: [], idle: [], warm: [], again: [], kb: []};
for (let r = 0; r < RUNS; r++) {
  let b = await browser();
  try {
    await load(b, base); b.bytes.sk = 0;
    R.cold.push(await open(b, "concepts")); R.kb.push(Math.round(b.bytes.sk / 1024));
    R.again.push(await open(b, "flow"));
    await b.ev(`(() => { for (const t of ws.tabs || []) { t.slots = []; t.tree = null; } ws.panels = {}; saveWs(); return true; })()`).catch(() => {});
    await load(b, base); R.warm.push(await open(b, "concepts"));
  } finally { await b.close(); }
  b = await browser();
  try { await load(b, base); await sleep(IDLE * 1000); R.idle.push(await open(b, "concepts")); } finally { await b.close(); }
  console.log(`run ${r + 1}: cold ${R.cold[r]} ms (${R.kb[r]} kB) · idle ${R.idle[r]} · warm ${R.warm[r]} · again ${R.again[r]}`);
}
console.log(`MEDIAN cold ${med(R.cold)} ms · after ${IDLE} s idle ${med(R.idle)} ms · warm ${med(R.warm)} ms · second sketch ${med(R.again)} ms · cold fetch ${med(R.kb)} kB`);
