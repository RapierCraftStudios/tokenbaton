// baton terminal-tile resize benchmark, against a TEST instance only (tokenbaton-board-test), never the real baton.
//   node tests/resize/bench.mjs http://<host>:<port>/?t=<token> [--runs 3] [--json out.json]
// A headless Chrome (CHROME=..., default /opt/google/chrome/chrome) opens baton, puts every session of the test
// instance in tab A (and half of them in tab B), then times three things the owner does:
//   drag   pulling a split divider 240 px in 60 moves, 16 ms apart
//   window the window narrowing 1600 -> 1100 px in 20 steps, 16 ms apart
//   tab    switching between tab A and tab B
// For each: how long the page's main thread was blocked (worst single move/step, total), the worst frame gap,
// how many terminal streams were opened (each one re-sizes the tmux windows), and "settle": the time from the
// last input until every tile shows a screen of exactly the size that fits it.
import {spawn} from "node:child_process";
import {mkdtempSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2];
if (!base || /:(7461|7465)\b/.test(base)) { console.error("give a test instance's address, never the real baton (:7461/:7465)"); process.exit(2); }
const arg = (k, d) => process.argv.includes(k) ? process.argv[process.argv.indexOf(k) + 1] : d;
const RUNS = +arg("--runs", 3), JSON_OUT = arg("--json", "");
const chrome = process.env.CHROME || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-resize-bench-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1600,1000", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params})); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 100) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }

// in the page: count terminal streams, watch frames and long tasks
const PROBE = `(() => {
  const B = window.__bench = {es: 0, frames: [], long: 0, log: []};
  const ES = window.EventSource;
  window.EventSource = function (u, o) { if (String(u).includes("/api/term")) { B.es++; B.log.push([Math.round(performance.now()), "open " + decodeURIComponent(String(u).split("ids=")[1] || "")]); } return new ES(u, o); };
  window.EventSource.prototype = ES.prototype;
  let last = performance.now(); const tick = t => { B.frames.push(t - last); last = t; requestAnimationFrame(tick); }; requestAnimationFrame(tick);
  try { new PerformanceObserver(l => l.getEntries().forEach(e => B.long += e.duration)).observe({type: "longtask"}); } catch (e) {}
})()`;
// every visible tile's screen is exactly the size that fits it, and has been drawn
const SETTLED = `(() => { const ps = [...document.querySelectorAll("#ws > .panel.tile")].filter(p => p.style.display !== "none");
  if (!ps.length) return false;
  return ps.every(p => { const id = p.dataset.key, sz = tileSize(p), s = screens[id]; if (!sz || !s) return false;
    const [c, r] = sz.split("x").map(Number); const pre = p.querySelector("pre.scr");
    return s.w === c && s.h === r && pre && pre.children.length === s.h; }); })()`;
const RESET = `(() => { const B = window.__bench; B.es = 0; B.frames = []; B.long = 0; })()`;
const READ = `(() => { const B = window.__bench, f = B.frames.slice(1); return {es: B.es, long: Math.round(B.long), maxFrame: Math.round(Math.max(0, ...f)), jank: f.filter(x => x > 50).length}; })()`;

async function settle() {             // ms from now until SETTLED holds (polled every 10 ms)
  const t0 = Date.now();
  await until(SETTLED, 20000, 10);
  return Date.now() - t0;
}
async function quiet() { await settle(); await sleep(2500); await settle(); }   // let the server drop old streams too

async function drag() {
  const g = await ev(`(() => { const d = document.querySelector("#ws > .tdiv.h"); if (!d) return null; const r = d.getBoundingClientRect(); return {x: r.x + r.width / 2, y: r.y + r.height / 2}; })()`);
  if (!g) throw new Error("no vertical divider to drag");
  await ev(RESET);
  const steps = [];
  await cdp("Input.dispatchMouseEvent", {type: "mousePressed", x: g.x, y: g.y, button: "left", buttons: 1, clickCount: 1});
  for (let i = 1; i <= 60; i++) {
    const t = performance.now();
    await cdp("Input.dispatchMouseEvent", {type: "mouseMoved", x: g.x + i * 4, y: g.y, button: "left", buttons: 1});
    steps.push(performance.now() - t); await sleep(16);
  }
  await cdp("Input.dispatchMouseEvent", {type: "mouseReleased", x: g.x + 240, y: g.y, button: "left", buttons: 0, clickCount: 1});
  const s = await settle(); const r = await ev(READ);
  await quiet();
  // put it back for the next run (not timed)
  await cdp("Input.dispatchMouseEvent", {type: "mousePressed", x: g.x + 240, y: g.y, button: "left", buttons: 1, clickCount: 1});
  await cdp("Input.dispatchMouseEvent", {type: "mouseMoved", x: g.x, y: g.y, button: "left", buttons: 1});
  await cdp("Input.dispatchMouseEvent", {type: "mouseReleased", x: g.x, y: g.y, button: "left", buttons: 0, clickCount: 1});
  await quiet();
  return {maxStep: Math.round(Math.max(...steps)), total: Math.round(steps.reduce((a, b) => a + b, 0)), settle: s, ...r};
}
async function windowResize() {
  await ev(RESET);
  const steps = [];
  for (let i = 1; i <= 20; i++) {
    const t = performance.now();
    await cdp("Emulation.setDeviceMetricsOverride", {width: 1600 - i * 25, height: 1000, deviceScaleFactor: 1, mobile: false});
    await ev("new Promise(r => requestAnimationFrame(() => r(1)))");      // the frame after the step
    steps.push(performance.now() - t); await sleep(16);
  }
  const s = await settle(); const r = await ev(READ);
  await quiet();
  await cdp("Emulation.setDeviceMetricsOverride", {width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false});
  await quiet();
  return {maxStep: Math.round(Math.max(...steps)), total: Math.round(steps.reduce((a, b) => a + b, 0)), settle: s, ...r};
}
async function tabSwitch(to) {
  await ev(RESET);
  const t = performance.now();
  await ev(`switchTab(${JSON.stringify(to)}); 1`);
  const step = performance.now() - t;
  const s = await settle(); const r = await ev(READ);
  await quiet();
  return {maxStep: Math.round(step), total: Math.round(step), settle: s, ...r};
}

const out = {drag: [], window: [], tab: []};
try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  const page = list.find(t => t.type === "page");
  ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise(r => ws.onopen = r);
  ws.onmessage = m => { const d = JSON.parse(m.data);
    if (d.method === "Runtime.exceptionThrown") console.log("  [page exception]", (d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text || "").slice(0, 300));
    if (d.id && pend[d.id]) { d.error ? pend[d.id].rej(new Error(d.error.message)) : pend[d.id].res(d.result); delete pend[d.id]; } };
  await cdp("Page.enable"); await cdp("Runtime.enable");
  await cdp("Emulation.setDeviceMetricsOverride", {width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false});
  await cdp("Page.addScriptToEvaluateOnNewDocument", {source: PROBE});
  await cdp("Page.navigate", {url: base}); await sleep(1500);
  const expect = +arg("--sessions", 1);
  await until(`document.readyState === 'complete' && typeof D !== 'undefined' && D && D.sessions && D.sessions.length >= ${expect}`, 30000, 250);
  const ids = await ev("D.sessions.map(s => s.id)");
  console.log(`sessions: ${ids.length}`);
  await ev(`(() => { const a = addTab({name: "bench A", slots: ${JSON.stringify(ids)}.map(id => ({pin: id, cur: id}))});
    const b = addTab({name: "bench B", slots: ${JSON.stringify(ids.slice(0, Math.ceil(ids.length / 2)))}.map(id => ({pin: id, cur: id}))});
    window.__tabs = [a, b]; switchTab(a); if (ws.mode !== "term") setMode("term"); return 1; })()`);
  await until(`document.querySelectorAll("#ws > .panel.tile").length === ${ids.length}`, 20000, 200);
  await quiet();
  const [A, B] = await ev("window.__tabs");
  if (process.argv.includes("--eval")) { console.log(JSON.stringify(await ev(arg("--eval", "1")))); process.exit(0); }
  if (process.argv.includes("--profile")) {          // where the page's time goes in one window resize (self time by function)
    await cdp("Profiler.enable"); await cdp("Profiler.setSamplingInterval", {interval: 200}); await cdp("Profiler.start");
    const r = await windowResize();
    const {profile} = await cdp("Profiler.stop");
    const self = {}, byId = new Map(profile.nodes.map(n => [n.id, n])), dt = profile.timeDeltas;
    profile.samples.forEach((id, k) => { const n = byId.get(id), f = n.callFrame; const key = (f.functionName || "(anon)") + " " + f.url.split("/").pop() + ":" + f.lineNumber; self[key] = (self[key] || 0) + (dt[k] || 0) / 1000; });
    console.log(JSON.stringify(r));
    Object.entries(self).sort((a, b) => b[1] - a[1]).slice(0, 25).forEach(([k, v]) => console.log(Math.round(v) + "ms", k));
    process.exit(0);
  }
  if (process.argv.includes("--trace")) {            // one tab switch, step by step: streams opened, sizes each tile gets
    await ev("window.__bench.log = []; window.__t0 = performance.now(); 1");
    await ev(`switchTab(${JSON.stringify(B)}); 1`);
    let prev = "";
    for (let i = 0; i < 400; i++) {
      const st = await ev(`(() => [...document.querySelectorAll("#ws > .panel.tile")].filter(p => p.style.display !== "none").map(p => p.dataset.key + " want " + tileSize(p) + " got " + (screens[p.dataset.key] ? screens[p.dataset.key].w + "x" + screens[p.dataset.key].h : "-")).join(" | "))()`);
      if (st !== prev) { console.log(Math.round(await ev("performance.now() - window.__t0")), st); prev = st; }
      if (await ev(SETTLED)) break; await sleep(10);
    }
    console.log(JSON.stringify(await ev("window.__bench.log.map(([t, m]) => [Math.round(t - window.__t0), m])")));
    process.exit(0);
  }
  for (let i = 0; i < RUNS; i++) {
    out.drag.push(await drag());
    out.window.push(await windowResize());
    out.tab.push(await tabSwitch(B)); out.tab.push(await tabSwitch(A));
  }
  const med = xs => { const s = [...xs].sort((a, b) => a - b); return s[Math.floor(s.length / 2)]; };
  const summary = {};
  for (const [k, rs] of Object.entries(out)) {
    summary[k] = Object.fromEntries(["maxStep", "total", "settle", "long", "maxFrame", "jank", "es"].map(f => [f, med(rs.map(r => r[f]))]));
    console.log(`${k.padEnd(6)} ` + Object.entries(summary[k]).map(([f, v]) => `${f} ${v}`).join("  ") + "   (medians of " + rs.length + ")");
  }
  if (JSON_OUT) writeFileSync(JSON_OUT, JSON.stringify({summary, runs: out}, null, 2));
} catch (e) {
  console.error("bench failed:", e.message); process.exitCode = 1;
} finally {
  try { ws?.close(); } catch (e) {}
  proc.kill("SIGKILL"); await sleep(300);
  rmSync(prof, {recursive: true, force: true});
}
