// baton's Sketch panel in a real browser, against a TEST instance only (tokenbaton-board-test), never the real baton.
// Sketches open as tiles by default now; this pins the page to the panel (baton.sktile = false), which phones use.
//   TOKENBATON_HOME=<the test's state dir> python3 tests/sketch/seed.py     (on the machine running the test baton)
//   node tests/sketch/e2e.mjs http://<host>:<port>/?t=<token> [--shots <dir>] [--width 360]
// A copilot answer is played into the page as a stream (fetch to /api/copilot is replaced; no copilot turn runs):
// its sketch event must open the panel and draw the sketch before the answer ends. Then: the self-hosted
// Excalidraw draws it (pixels, element count), nothing is loaded from any other origin, read-only by default,
// Edit turns editing on, PNG exports a real PNG, a newer version shows up, the link in the reply and the
// decision card open it, and on a phone the panel takes the screen.
import {spawn} from "node:child_process";
import {existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2];
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton (:7461/:7465)"); process.exit(2); }
const arg = (k, d) => process.argv.includes(k) ? process.argv[process.argv.indexOf(k) + 1] : d;
const SHOTS = arg("--shots", ""), WIDTH = +arg("--width", 0);
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-sketch-e2e-")), dl = join(prof, "dl");
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1500,950", ...(process.env.CHROME_FLAGS || "").split(" ").filter(Boolean), "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {}, reqs = [], rid = {}, failed = [], got = [];
const cdp = (method, params = {}, sessionId) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params, ...(sessionId ? {sessionId} : {})})); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
// the frame forbids eval (its CSP), so DevTools reads it from an isolated world: same DOM and canvas, no page JS
async function fev(expr) {
  const tree = (await cdp("Page.getFrameTree")).frameTree, fr = (tree.childFrames || []).find(f => /\/sketch\/view\.html/.test(f.frame.url) && f.frame.name === "skpanel");   // the panel's, not a tile's
  if (!fr) return null;
  const {executionContextId} = await cdp("Page.createIsolatedWorld", {frameId: fr.frame.id, worldName: "e2e"});
  const r = await cdp("Runtime.evaluate", {expression: expr, contextId: executionContextId, returnByValue: true, awaitPromise: true});
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
}
async function until(expr, ms, every = 100) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 400) : ""}`); };
async function shot(name) {
  if (!SHOTS) return; mkdirSync(SHOTS, {recursive: true});
  const {data} = await cdp("Page.captureScreenshot", {format: "png"});
  writeFileSync(join(SHOTS, name + ".png"), Buffer.from(data, "base64")); console.log("shot", name);
}
// how much of the frame's canvas is drawn (non-background pixels), sampled
const INK = `(() => { const c = [...document.querySelectorAll("canvas")].find(c => c.classList.contains("static")) || document.querySelector("canvas"); if (!c) return 0;
  const x = c.getContext("2d"), d = x.getImageData(0, 0, c.width, c.height).data, bg = [d[0], d[1], d[2]]; let n = 0;
  for (let i = 0; i < d.length; i += 4 * 97) if (Math.abs(d[i] - bg[0]) + Math.abs(d[i + 1] - bg[1]) + Math.abs(d[i + 2] - bg[2]) > 60) n++; return n; })()`;

const BLOCK = '```baton-sketch\n{"id": "concepts", "title": "Ad concepts A, B, C", "elements": [{"type": "rectangle", "x": 0, "y": 0, "width": 10, "height": 10}]}\n```';
const STREAM = `(() => {
  const real = window.fetch;
  window.__streamDone = false;
  window.fetch = (u, o) => {
    if (u !== "/api/copilot") return real(u, o);
    const enc = new TextEncoder(), L = o => enc.encode(JSON.stringify(o) + "\\n");
    return Promise.resolve(new Response(new ReadableStream({ async start(c) {
      const w = ms => new Promise(r => setTimeout(r, ms));
      c.enqueue(L({t: "delta", text: "Here are the three concepts side by side.\\n\\n"})); await w(150);
      c.enqueue(L({t: "delta", text: ${JSON.stringify(BLOCK)}})); await w(50);
      c.enqueue(L({t: "sketch", id: "concepts", v: 2, title: "Ad concepts A, B, C"})); window.__sketchAt = Date.now(); await w(12000);
      c.enqueue(L({t: "delta", text: "\\n\\nPick one in q1."}));
      c.enqueue(L({t: "done", actions: [{do: "ask", q: "q1", title: "Which ad concept?", options: ["A", "B", "C"], descs: ["Two visitors: lowest render risk", "Weight: most striking, 2-3 GPU-days", "Agent's eyes: explains the why best"], rec: 0, sketch: "concepts"}], memory: [], text: ""}));
      c.enqueue(L({t: "end"}));
      window.__streamDone = true; c.close(); } }), {status: 200, headers: {"Content-Type": "application/x-ndjson"}}));
  };
  window.poll = () => {};
  const rapi = window.api;                // keep q1 open for this test (the test baton has no such question)
  window.api = (p, b) => p === "/api/copilot/questions" ? Promise.resolve({questions: [{id: "q1", title: "Which ad concept?", options: ["A", "B", "C"], state: "open"}]}) : rapi(p, b);
  return true; })()`;

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej : pend[j.id].res)(j.result || j.error); delete pend[j.id]; }
    if (j.method === "Network.requestWillBeSent") { reqs.push(j.params.request.url); rid[j.params.requestId] = j.params.request.url; }
    if (j.method === "Network.loadingFailed") failed.push([rid[j.params.requestId], j.params.blockedReason || j.params.errorText]);
    if (j.method === "Network.responseReceived") got.push([j.params.response.url, j.params.response.status]);
    if (j.method === "Target.attachedToTarget") cdp("Network.enable", {}, j.params.sessionId).catch(() => {}); };
  await new Promise(r => ws.onopen = r);
  await cdp("Page.enable"); await cdp("Runtime.enable"); await cdp("Network.enable");
  await cdp("Target.setAutoAttach", {autoAttach: true, waitForDebuggerOnStart: false, flatten: true});
  await cdp("Browser.setDownloadBehavior", {behavior: "allow", downloadPath: dl});
  if (WIDTH) await cdp("Emulation.setDeviceMetricsOverride", {width: WIDTH, height: 780, deviceScaleFactor: 2, mobile: true});
  await cdp("Page.navigate", {url: base});
  await until(`typeof COP === "object" && typeof D === "object" && !!D.sessions`, 20000, 250);
  await sleep(800);
  await ev(`localStorage.setItem("baton.sktile", "false"); true`);   // the Sketch panel, not a tile (tests/panels covers tiles)
  await ev(`copToggle(true)`); await sleep(500);
  // opening the copilot loads its history in the background, and that load replaces the log when it lands: landing
  // after this test's streamed reply (slower on an instance other suites have used), it wiped it. Wait for it first.
  await until(`!COP.loading`, 20000, 200);
  await ev(STREAM);

  // 1. live: the answer streams; its sketch opens the panel and is drawn before the answer ends
  await ev(`COP.busy = false; copSend("show me the concepts"); true`);
  await until(`!document.querySelector("#skp").classList.contains("hidden")`, 5000);
  const shownLive = await until(`SK.shown && SK.shown.id === "concepts" ? SK.shown : null`, 20000, 100).catch(() => null);
  check("the sketch opens and is drawn while the answer still streams", shownLive && !(await ev(`__streamDone`)), shownLive);
  console.log("      drawn", await ev(`Date.now() - __sketchAt`), "ms after its event (first load of the bundle included)");
  check("Excalidraw drew its elements", shownLive && shownLive.n >= 6, shownLive);
  await sleep(700);
  const ink = await fev(INK);
  check("the canvas has ink on it", ink > 30, ink);
  await shot("1-live");
  await until(`__streamDone`, 15000);
  await sleep(300);
  check("the reply links the sketch", await ev(`!!document.querySelector('#coplog .skchip[data-sketch="concepts"]')`));
  await ev(`WAIT.open = true, (narrow() ? decSheet(true) : 0), DEC.v++, decDraw(), 1`);      // the decision lives in the tray since the chat labels (2026-12-13)
  check("the decision (in the tray) links it too", await until(`!!document.querySelector('.deci .dq [data-sketch="concepts"], .deci [data-dec="sketch"]')`, 5000).catch(() => false));
  await ev(`DEC.sheet && decSheet(false), 1`);
  check("the block's JSON isn't shown as text", await ev(`!/"elements"/.test(document.querySelector("#coplog").textContent)`));

  // 2. read-only by default; Edit turns editing on, and off again
  check("read-only by default", await fev(`document.body.classList.contains("ro") && !document.querySelector(".App-toolbar-container:not([hidden])")?.offsetParent`));
  await ev(`document.querySelector("#skedit").click()`); await sleep(600);
  check("Edit shows Excalidraw's tools", await fev(`!document.body.classList.contains("ro") && !!document.querySelector(".App-toolbar")`));
  await shot("2-edit");
  await ev(`document.querySelector("#skedit").click()`); await sleep(400);
  check("and read-only again", await fev(`document.body.classList.contains("ro")`));

  // 3. PNG export
  await ev(`document.querySelector("#skpng").click()`);
  let png = null; for (let i = 0; i < 40 && !png; i++) { await sleep(250); png = existsSync(dl) ? readdirSync(dl).find(f => f.endsWith(".png")) : null; }
  const bytes = png ? readFileSync(join(dl, png)) : Buffer.alloc(0);
  check("PNG export downloads a real PNG", bytes.length > 2000 && bytes.subarray(1, 4).toString() === "PNG", {png, n: bytes.length});

  // 4. versions and other sketches
  check("both versions are offered", await ev(`[...document.querySelectorAll("#sksel option")].map(o => o.value).join() .includes("concepts:1")`));
  await ev(`(() => { const s = document.querySelector("#sksel"); s.value = "concepts:1"; s.dispatchEvent(new Event("change", {bubbles: true})); })()`);
  await until(`SK.shown && SK.shown.v === 1`, 8000);
  check("an older version is drawn on request (3 labelled boxes = 6 elements)", (await ev(`SK.shown.n`)) === 6, await ev(`SK.shown`));
  await ev(`(narrow() && decSheet(true), WAIT.open = true, DEC.v++, decDraw(), document.querySelector('.deci .dq [data-sketch="concepts"], .deci [data-dec="sketch"]').click()), 1`);
  await until(`SK.shown && SK.shown.v === 2`, 8000);
  check("the decision card's button opens the latest", true);

  // 5. nothing from any other origin, in the page or the frame
  const origin = new URL(base).origin, foreign = reqs.filter(u => /^https?:/.test(u) && !u.startsWith(origin));
  const leaked = foreign.filter(u => got.some(g => g[0] === u));         // asked for AND answered: it left the machine
  check("nothing is loaded from another origin (no CDN)", leaked.length === 0, leaked);
  if (process.argv.includes("--debug")) console.log({foreign: foreign.slice(0, 4), failed: failed.filter(f => f[0] && !f[0].startsWith(origin)).slice(0, 4), fonts: got.filter(g => g[0].includes("/fonts/")).slice(0, 6)});
  check("the bundle is baton's own", reqs.some(u => u.startsWith(origin + "/sketch/vendor/excalidraw.js")), reqs.filter(u => u.includes("sketch")).slice(0, 5));
  const geo = await ev(`(() => { const p = document.querySelector("#skp").getBoundingClientRect(), c = document.querySelector("#cop").getBoundingClientRect(); return {p: [p.left, p.right, p.width, p.height], c: [c.left, c.right], w: innerWidth}; })()`);
  if (WIDTH) check("on a phone the panel takes the screen", Math.abs(geo.p[2] - geo.w) < 2, geo);
  else check("on a desktop it sits beside the copilot", geo.p[1] <= geo.c[0] + 1 && geo.p[2] > 400, geo);
  await shot("3-panel");
  await ev(`document.querySelector("#skx").click()`); await sleep(200);
  check("✕ closes it", await ev(`document.querySelector("#skp").classList.contains("hidden")`));
} catch (e) { ok = false; console.log("FAIL  " + e.message); }
finally { try { ws?.close(); } catch (e) {} proc.kill(); await sleep(300); rmSync(prof, {recursive: true, force: true}); }
console.log(ok ? "\nall passed" : "\nFAILED"); process.exit(ok ? 0 : 1);
