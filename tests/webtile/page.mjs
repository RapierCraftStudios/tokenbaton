// MODE=desktop|phone|outside node tests/webtile/page.mjs <test instance sign-in link> <its /r/<key>> <outside page>
// run by tests/webtile/e2e.sh. Colours are read from a real screenshot: what the owner would see, not only the DOM.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const [, , base, rep, outside] = process.argv, {MODE, PROBE, REAL, SHOT} = process.env, PHONE = MODE === "phone";
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton"); process.exit(2); }
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-webtile-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn("nice", ["-n19", chrome, "--headless=new", "--no-first-run", "--no-default-browser-check", "--no-sandbox", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1400,1000", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0, good = true; const pend = {}, said = [], SESS = new Set();
const cdp = (method, params = {}, sessionId) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params, ...(sessionId ? {sessionId} : {})})); });
const ev = async e => { const r = await cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(f, ms) { const end = Date.now() + ms; for (;;) { const v = await (typeof f === "string" ? ev(f) : f()).catch(() => null); if (v) return v; if (Date.now() > end) return null; await sleep(150); } }
const check = (name, cond, info) => { if (!cond) good = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 500) : ""}`); };
const png = async () => (await cdp("Page.captureScreenshot", {format: "png"})).data;
async function shot(n) { if (SHOT) console.log(`SHOTB64:${n}:${await png()}`); }
// how much of the screen (0..1) has each colour, from a screenshot decoded in a page of its own
async function share(cols) {
  const b = await png();
  return ev(`(async () => { const i = await createImageBitmap(await (await fetch("data:image/png;base64,${b}")).blob()), c = new OffscreenCanvas(i.width, i.height), x = c.getContext("2d");
    x.drawImage(i, 0, 0); const d = x.getImageData(0, 0, i.width, i.height).data, cols = ${JSON.stringify(cols)}, o = {}; for (const k in cols) o[k] = 0;
    for (let p = 0; p < d.length; p += 4) for (const k in cols) { const w = parseInt(cols[k].slice(1), 16); if (Math.abs(d[p] - (w >> 16)) + Math.abs(d[p + 1] - (w >> 8 & 255)) + Math.abs(d[p + 2] - (w & 255)) < 12) o[k]++; }
    for (const k in o) o[k] = o[k] * 4 / d.length; return o; })()`);
}
const COL = {a: "#c03020", b: "#2050c0", c: "#108040", d: "#a020a0", e: "#c08000", deep: "#206070"};
try {
  let list; for (let i = 0; i < 60 && !list; i++) { await sleep(200); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data);
    if (j.id && pend[j.id]) { j.error ? pend[j.id].rej(new Error(j.error.message)) : pend[j.id].res(j.result); delete pend[j.id]; }
    else if (j.method === "Log.entryAdded") said.push(j.params.entry.level + ": " + j.params.entry.text.trim() + " " + (j.params.entry.url || ""));
    else if (j.method === "Target.detachedFromTarget") SESS.delete(j.params.sessionId);
    else if (j.method === "Target.attachedToTarget") { const s = j.params.sessionId; SESS.add(s);       // sandboxed frames are targets of their own
      Promise.all([cdp("Log.enable", {}, s), cdp("Network.enable", {}, s), cdp("Target.setAutoAttach", {autoAttach: true, waitForDebuggerOnStart: true, flatten: true}, s)]).catch(() => {}).then(() => cdp("Runtime.runIfWaitingForDebugger", {}, s).catch(() => {})); } };
  await new Promise(r => ws.onopen = r);
  await Promise.all([cdp("Page.enable"), cdp("Runtime.enable"), cdp("Log.enable"), cdp("Network.enable"), cdp("Target.setAutoAttach", {autoAttach: true, waitForDebuggerOnStart: true, flatten: true})]);
  if (PHONE) { await cdp("Emulation.setDeviceMetricsOverride", {width: 390, height: 844, deviceScaleFactor: 1, mobile: true}); await cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5}); }
  const blocked = () => said.filter(x => /frame-ancestors/.test(x));
  if (MODE === "outside") {
    await cdp("Page.navigate", {url: outside});
    await until(async () => blocked().length >= 2, 8000);
    const s = await share(COL);
    check("a page from another origin can't frame a report or a page inside one", blocked().length >= 2 && Object.values(s).every(v => v < .001), {said, s});
    // the same report opened on its own (the tile's ↗): its nested pages are drawn there too
    said.length = 0; await cdp("Page.navigate", {url: rep + "/gallery/"});
    const w = await until(async () => { const s = await share(COL); return Object.values(s).every(v => v > .003) && s; }, 8000);
    check("opened full size in its own tab, the nested pages are drawn", w, {s: await share(COL), said});
  } else {
    await cdp("Page.navigate", {url: base});
    check("baton is up", await until(`typeof booted !== "undefined" && booted && !!D.sessions && typeof ptOpen === "function"`, 25000));
    await ev(`copToggle(false)`).catch(() => {});
    const open = t => ev(`(() => { const r = ptOpen("web", ${JSON.stringify(t)}, {init: {title: "Gallery"}}); return !!r; })()`);
    const path = new URL(rep).pathname;
    const t0 = Date.now(); await open(path + "/gallery/");
    const s = await until(async () => { const s = await share(COL); return Object.values(s).every(v => v > .003) && s; }, 10000);
    console.log(`      drawn after ${Date.now() - t0} ms (screenshots included)`);
    check("every sandboxed nested page is drawn in the tile: in the HTML, by script, by a link into a frame, two levels down", s, {s: await share(COL), said: said.filter(x => /frame-anc/.test(x))});
    const f = await ev(`(() => { const f = [...document.querySelectorAll("iframe.ptf")].find(f => f.getClientRects().length); return {sb: f.getAttribute("sandbox"), w: f.clientWidth}; })()`);
    check("the tile itself stays sandboxed, without allow-same-origin", /allow-scripts/.test(f.sb) && !/same-origin/.test(f.sb), f);
    await shot(MODE + "-gallery");
    if (REAL) {
      said.length = 0; if (PHONE) await ev(`webSheet(null)`);
      const t1 = Date.now(); await open(path + "/real/");
      // the frames under the tile, from the tile's own target; a blocked one has an unreachableUrl
      const walk = t => [t.frame, ...(t.childFrames || []).flatMap(walk)];
      const nested = async () => { const o = []; for (const s of SESS) { const t = await cdp("Page.getFrameTree", {}, s).catch(() => null); if (t) for (const f of walk(t.frameTree))
        if (/\/real\/.+\.html/.test(f.url + (f.unreachableUrl || ""))) o.push({url: f.url, blocked: !!f.unreachableUrl, s}); } return o; };
      const n = await until(async () => { const n = await nested(); return n.length && n.every(f => !f.blocked && /-[0-9a-f]{20}\//.test(f.url)) && n; }, 8000);
      console.log(`      real report: ${n?.length || 0} nested pages after ${Date.now() - t1} ms`);
      check("the real report's nested pages load in the tile", n, {now: await nested(), said: blocked().slice(0, 2)});
      for (const s of SESS) await cdp("Runtime.evaluate", {expression: `/\\/real\\/$/.test(location.pathname) && document.querySelector("iframe")?.scrollIntoView()`}, s).catch(() => {});
      await sleep(1200);
      await shot(MODE + "-real");
    }
  }
  if (PROBE) for (const x of new Set(said)) console.log("      " + x.slice(0, 300));
} catch (e) { check("the run itself: " + e.message, false); }
finally { ws?.close(); proc.kill(); await sleep(300); rmSync(prof, {recursive: true, force: true, maxRetries: 5}); }
process.exit(good ? 0 : 1);
