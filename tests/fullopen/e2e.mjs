// a web tile's ↗ button in a real browser, against a TEST instance only. Run by tests/fullopen/e2e.sh:
//   TILES='[{src, target, want}]' node tests/fullopen/e2e.mjs http://<host>:<port>/?t=<token>
// Each tile is opened, its ↗ gets a real mouse click (CDP Input events: a user gesture, as a person's click), and a
// new browser tab must open showing the page itself, at an absolute URL.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2], TILES = JSON.parse(process.env.TILES || "[]");
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton"); process.exit(2); }
if (!TILES.length) { console.error("run it through tests/fullopen/e2e.sh"); process.exit(2); }
const origin = new URL(base).origin;
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-fullopen-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1500,950", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {}, pages = [];
const cdp = (method, params = {}, sessionId) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params, ...(sessionId ? {sessionId} : {})}));
  setTimeout(() => { if (pend[id]) { delete pend[id]; rej(new Error("no answer to " + method)); } }, 30000); });
let S;   // baton's page session
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}, S); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(f, ms, every = 150) { const end = Date.now() + ms; while (Date.now() < end) { const v = await f().catch(() => null); if (v) return v; await sleep(every); } return null; }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 400) : ""}`); };
// a real click at the middle of an element of baton's page
async function click(sel) {
  const b = await ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return null; const r = e.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2}; })()`);
  if (!b) return false;
  for (const type of ["mouseMoved", "mousePressed", "mouseReleased"])
    await cdp("Input.dispatchMouseEvent", {type, x: b.x, y: b.y, button: type === "mouseMoved" ? "none" : "left", clickCount: 1}, S);
  return true;
}
// what a page target shows, read in a session of its own
async function heading(targetId) {
  const {sessionId} = await cdp("Target.attachToTarget", {targetId, flatten: true});
  try { const r = await cdp("Runtime.evaluate", {expression: `document.readyState === "complete" ? (document.querySelector("h1")?.textContent || "") : ""`, returnByValue: true}, sessionId); return r.result?.value || ""; }
  finally { cdp("Target.detachFromTarget", {sessionId}).catch(() => {}); }
}

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/version`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data);
    if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej : pend[j.id].res)(j.result || j.error); delete pend[j.id]; }
    if ((j.method === "Target.targetCreated" || j.method === "Target.targetInfoChanged") && j.params.targetInfo.type === "page") {
      const t = j.params.targetInfo, k = pages.find(p => p.targetId === t.targetId); if (k) Object.assign(k, t); else pages.push({...t}); } };
  await new Promise(r => ws.onopen = r);
  await cdp("Target.setDiscoverTargets", {discover: true});
  await sleep(300);
  const first = pages.find(p => p.url === "about:blank") || pages[0];
  S = (await cdp("Target.attachToTarget", {targetId: first.targetId, flatten: true})).sessionId;
  await cdp("Page.enable", {}, S); await cdp("Runtime.enable", {}, S);
  await cdp("Page.navigate", {url: base}, S);
  check("baton boots", !!await until(() => ev(`typeof ptOpen === "function" && !!ws.tabs && typeof booted !== "undefined" && booted`), 25000, 250));
  await sleep(500);
  let baton = first.targetId;
  for (const mode of ["browser", "app"]) {
  if (mode === "app") {     // the desktop app: baton again in a page of its own with the app's user agent
    const ua = (await cdp("Browser.getVersion")).userAgent + " baton-app/0.5.0";
    await cdp("Target.closeTarget", {targetId: baton}).catch(() => {});
    baton = (await cdp("Target.createTarget", {url: "about:blank"})).targetId;
    S = (await cdp("Target.attachToTarget", {targetId: baton, flatten: true})).sessionId;
    await cdp("Page.enable", {}, S); await cdp("Runtime.enable", {}, S);
    await cdp("Emulation.setUserAgentOverride", {userAgent: ua}, S);
    await cdp("Page.navigate", {url: base}, S);
    check("as the desktop app, baton boots and knows the report server", !!await until(() => ev(`typeof booted !== "undefined" && booted && inApp() && !!ART.rep`), 25000, 250));
  }
  for (const t of TILES) {
    const r = await ev(`(() => { const r = ptOpen("web", ${JSON.stringify(t.target)}, {init: {src: ${JSON.stringify(t.src)}, title: "t"}}); render(); return r && r.id; })()`);
    const sel = `#ws > .panel[data-key="${r}"] [data-pact="full"]`;
    await until(() => ev(`!!document.querySelector(${JSON.stringify(sel)})`), 5000);
    const before = new Set(pages.map(p => p.targetId));
    const clicked = await click(sel);
    const want = mode === "app" ? t.app : /^https?:/.test(t.want) ? t.want : origin + t.want;
    const got = await until(async () => pages.find(p => !before.has(p.targetId) && p.targetId !== baton && p.url && p.url !== "about:blank"), 6000);
    check(`${mode}: ↗ on a tile for ${t.src} opens a new browser tab`, clicked && !!got, {clicked, pages: pages.map(p => p.url)});
    if (!got) continue;
    check(`  at the page itself (${want})`, got.url === want, got.url);
    if (mode === "app") check("  not at baton's own address, which the app keeps to itself", new URL(got.url).origin !== origin, got.url);
    const h = await until(() => heading(got.targetId), 8000);
    check(`  and it shows the page`, /^full-open /.test(h || ""), h);
    await cdp("Target.closeTarget", {targetId: got.targetId}).catch(() => {});
    await ev(`(() => { const i = curTab().slots.findIndex(sl => sl.pin === ${JSON.stringify(r)}); if (i >= 0) untile(i); return true; })()`);
  }
  }
  check("baton stays where it was", await ev(`location.origin`) === origin);
} catch (e) { ok = false; console.log("FAIL  " + (e.stack || e)); }
finally { try { ws?.close(); } catch (e) {} proc.kill("SIGKILL"); await sleep(300); rmSync(prof, {recursive: true, force: true}); }
process.exit(ok ? 0 : 1);
