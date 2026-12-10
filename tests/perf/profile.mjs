// Where the time goes, for tests/perf/e2e.mjs: the same setup against a TEST baton seeded by tests/perf/seed.py, then a
// CPU profile (self and total time per function) of one scenario repeated 6 times; TRACE=1 adds the browser's own
// work (style, layout, paint, raster) from a trace.
//   SC=tab|inbox|copilot|poll|pollinbox [TRACE=1] node tests/perf/profile.mjs <sign-in url>
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const args = process.argv.slice(2), base = args[0], out = args.includes("--json") ? args[args.indexOf("--json") + 1] : "";
const SC = process.env.SC || "tab", LIVE = false, MIN = 30, budgetOn = !args.includes("--no-budget"), RUNS = +(process.env.RUNS || 5), THROTTLE = +(process.env.THROTTLE || 1);
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("a test instance only"); process.exit(2); }
const BUDGET = {   // ms; feedback is the 50 ms rule; content budgets are what the screen must show by then
  "first paint (cold)": {fcp: 1000, content: 1500}, "first paint (warm)": {fcp: 600, content: 900},
  "tab switch": {feedback: 50, content: 100}, "open a tile": {feedback: 50, content: 150},
  "open the inbox": {feedback: 50, content: 100}, "open the copilot": {feedback: 50, content: 100},
  "copilot send": {feedback: 50, token: 1500}, "card button": {feedback: 50},
  "back to terminals": {feedback: 50, content: 100},
  "poll": {main: 25},     // main-thread work per /api/sessions poll with nothing changing (ms, median)
};
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1]).map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync);
const prof = mkdtempSync(join(tmpdir(), "baton-perf-")), port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, "--hide-scrollbars", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0, fails = 0; const pend = {}, R = {};
const cdp = (m, p = {}) => new Promise(res => { const id = ++seq; pend[id] = res; ws.send(JSON.stringify({id, method: m, params: p})); });
const ev = async e => { const r = await cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
const until = async (e, ms = 10000) => { for (let t = 0; t < ms; t += 100) { if (await ev(e).catch(() => false)) return true; await sleep(100); } return false; };
const med = a => { const s = a.filter(x => x != null).sort((x, y) => x - y); return s.length ? s[Math.floor((s.length - 1) / 2)] : null; };
const r1 = x => x == null ? null : Math.round(x * 10) / 10;

// in the page from the start: Event Timing entries, and a per-frame watcher for "what it asked for is on screen"
const PROBE = `const LIVE_RUN = ${LIVE};
(() => {
  if (window !== window.top) return;      // the page only, not its frames (a sketch frame made ahead)
  // sketch tiles off: once idle the page makes a hidden Excalidraw frame ahead, whose own animation loop costs ~50 ms
  // a second (the panel-tiles lane's, measured by tests/sketch/bench.mjs); these budgets are the rest of the page
  if (!LIVE_RUN) try { localStorage.setItem("baton.sktile", "false"); } catch (e) {}
  const P = window.__perf = {ev: [], w: null, fcp: 0, content: 0};
  try { new PerformanceObserver(l => { for (const e of l.getEntries()) P.ev.push({n: e.name, s: e.startTime, d: e.duration, id: e.interactionId}); })
    .observe({type: "event", durationThreshold: 16, buffered: true}); } catch (e) {}
  try { new PerformanceObserver(l => { for (const e of l.getEntries()) if (e.name === "first-contentful-paint") P.fcp = e.startTime; })
    .observe({type: "paint", buffered: true}); } catch (e) {}
  const first = () => { if (document.querySelector("#rlist .row, .wll > .wr, .panel[data-key] pre.scr:not(:empty)")) P.content = performance.now(); else requestAnimationFrame(first); };
  requestAnimationFrame(first);
  // arm(cond): the next input event starts the clock; every frame checks cond until it holds
  P.arm = (cond, extra) => {
    const w = P.w = {start: 0, done: 0, extra: 0, cond: new Function("return (" + cond + ")"), xc: extra ? new Function("return (" + extra + ")") : null};
    const go = e => { if (!w.start) w.start = e.timeStamp; };
    addEventListener("pointerdown", go, {capture: true, once: true}); addEventListener("keydown", go, {capture: true, once: true});
    const tick = t => { const now = performance.now();
      if (w.start && !w.done) { try { if (w.cond()) w.done = now; } catch (e) {} }
      if (w.start && w.xc && !w.extra) { try { if (w.xc()) w.extra = now; } catch (e) {} }
      if (!w.done || (w.xc && !w.extra)) requestAnimationFrame(tick); };
    requestAnimationFrame(tick);
  };
})()`;
async function click(sel) {
  const b = await ev(`(() => { const e = ${sel}; if (!e) return null; e.scrollIntoView({block: "nearest"}); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()`);
  if (!b) throw new Error("nothing to click: " + sel);
  await cdp("Input.dispatchMouseEvent", {type: "mouseMoved", x: b[0], y: b[1]});
  await cdp("Input.dispatchMouseEvent", {type: "mousePressed", x: b[0], y: b[1], button: "left", clickCount: 1});
  await cdp("Input.dispatchMouseEvent", {type: "mouseReleased", x: b[0], y: b[1], button: "left", clickCount: 1});
}
const enter = () => cdp("Input.dispatchKeyEvent", {type: "keyDown", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, text: "\r"}).then(() => cdp("Input.dispatchKeyEvent", {type: "keyUp", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13}));
// one timed interaction: arm, act, wait for it, read the numbers
async function timed(act, cond, extra, ms = 8000) {
  await sleep(150);                                    // let the previous frame settle
  await ev(`__perf.ev.length = 0, __perf.arm(${JSON.stringify(cond)}, ${JSON.stringify(extra || "")}), 1`);
  await act();
  await until(`__perf.w.done && (!__perf.w.xc || __perf.w.extra)`, ms);
  await sleep(120);                                    // the Event Timing entry lands after its frame
  return ev(`(() => { const w = __perf.w, es = __perf.ev.filter(e => e.s >= w.start - 1 && (e.n === "pointerdown" || e.n === "pointerup" || e.n === "click" || e.n === "keydown" || e.n === "mousedown" || e.n === "mouseup"));
    return {feedback: es.length ? Math.max(...es.map(e => e.d)) : 8, content: w.done ? w.done - w.start : null, extra: w.extra ? w.extra - w.start : null}; })()`);
}
function report(name, rows) {
  const m = {}; for (const k of ["fcp", "feedback", "content", "token", "main"]) { const v = med(rows.map(r => r[k])); if (v != null) m[k] = r1(v); }
  R[name] = m; const b = BUDGET[name] || {};
  const parts = Object.entries(m).map(([k, v]) => `${k} ${v} ms` + (b[k] != null ? (v <= b[k] ? ` ≤ ${b[k]}` : ` > ${b[k]} ✗`) : ""));
  const bad = Object.entries(m).some(([k, v]) => b[k] != null && v > b[k]);
  if (bad && budgetOn) fails++;
  console.log(`${bad ? (budgetOn ? "FAIL" : "over") : "ok  "} ${name.padEnd(20)} ${parts.join(" · ")}  (n=${rows.length})`);
}

function summarize(p, ms) {
  const byId = new Map(p.nodes.map(n => [n.id, n])), self = new Map(), parent = new Map();
  for (const n of p.nodes) for (const c of n.children || []) parent.set(c, n.id);
  const dt = new Map(); for (let i = 0; i < p.samples.length; i++) dt.set(p.samples[i], (dt.get(p.samples[i]) || 0) + (p.timeDeltas[i + 1] || 0) / 1000);
  const tot = new Map(), selfF = new Map();
  for (const [id, t] of dt) { const n = byId.get(id); const k = n.callFrame.functionName || "(anon)"; const key = k + ":" + n.callFrame.lineNumber;
    selfF.set(key, (selfF.get(key) || 0) + t);
    const seen = new Set(); for (let x = id; x != null; x = parent.get(x)) { const m = byId.get(x); const kk = (m.callFrame.functionName || "(anon)") + ":" + m.callFrame.lineNumber; if (!seen.has(kk)) { seen.add(kk); tot.set(kk, (tot.get(kk) || 0) + t); } } }
  const top = (m, n) => [...m].sort((a, b) => b[1] - a[1]).slice(0, n).map(([k, v]) => `${v.toFixed(1).padStart(7)} ${k}`).join("\n");
  console.log("── self ──\n" + top(selfF, 25) + "\n── total ──\n" + top(tot, 40));
}
try {
  let list; for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { pend[j.id](j.result); delete pend[j.id]; } };
  await new Promise(r => ws.onopen = r);
  await cdp("Page.enable"); await cdp("Runtime.enable");
  await cdp("Emulation.setDeviceMetricsOverride", {width: 1440, height: 900, deviceScaleFactor: 1, mobile: false});
  await cdp("Page.addScriptToEvaluateOnNewDocument", {source: PROBE});
  await cdp("Page.navigate", {url: base}); await until(`typeof D === "object" && D.sessions && D.sessions.length >= 30`, 30000);
  await ev(`(() => { const ids = D.sessions.map(s => s.id);
    const tab = (id, name, s) => ({id, name, kind: "manual", layout: "auto", slots: s.map(x => ({pin: x, cur: x})), focus: 0, max: null, cols: {}});
    ws.tabs = [tab("pa", "Alpha", ids.slice(0, 4)), tab("pb", "Beta", ids.slice(4, 8))]; ws.tab = "pa"; ws.mode = "term"; ws.rail = true;
    if (COP.open) copToggle(false); saveWs(); render(true); return 1; })()`);
  await sleep(4000);
  await cdp("Profiler.enable"); await cdp("Profiler.setSamplingInterval", {interval: 100});
  if (SC === "pollinbox") { await ev(`setMode("inbox"), 1`); await sleep(3000); }
  if (SC === "copilot") { await click(`document.querySelector('#copbtn')`); await until(`!COP.loading`); await ev(`copToggle(false),1`); await sleep(1000); }
  const TR = process.env.TRACE === "1", tev = [];
  if (TR) { ws.addEventListener("message", m => { const j = JSON.parse(m.data); if (j.method === "Tracing.dataCollected") tev.push(...j.params.value); });
    await cdp("Tracing.start", {traceConfig: {includedCategories: ["devtools.timeline", "blink.user_timing", "disabled-by-default-devtools.timeline"]}, transferMode: "ReportEvents"}); }
  await cdp("Profiler.start"); const t0 = Date.now();
  for (let i = 0; i < 6; i++) {
    if (SC === "tab") await click(`document.querySelector('.tab[data-tab="${i % 2 ? "pa" : "pb"}"] .tn')`);
    if (SC === "inbox") await click(`document.querySelector('#modes .md[data-mode="${i % 2 ? "term" : "inbox"}"]')`);
    if (SC === "copilot") await click(`document.querySelector('#copbtn')`);
    if (SC === "poll" || SC === "pollinbox") { await sleep(2500); continue; }
    await sleep(600);
  }
  const {profile} = await cdp("Profiler.stop");
  if (TR) {
    const done = new Promise(r => ws.addEventListener("message", m => { if (JSON.parse(m.data).method === "Tracing.tracingComplete") r(); }));
    await cdp("Tracing.end"); await done;
    const main = tev.filter(e => e.ph === "X" && e.name === "RunTask"); const pid = main.length ? null : null;
    const agg = {}; for (const e of tev) if (e.ph === "X" && e.dur) agg[e.name] = (agg[e.name] || 0) + e.dur / 1000;
    console.log("── trace (ms, all threads, nested) ──\n" + Object.entries(agg).sort((a, b) => b[1] - a[1]).slice(0, 30).map(([k, v]) => v.toFixed(1).padStart(8) + " " + k).join("\n"));
    const evs = tev.filter(e => e.name === "EventTiming" && e.ph === "b"); console.log("event timings:", evs.length);
  }
  summarize(profile, Date.now() - t0);
} catch (e) { console.log("FAIL " + (e.stack || e)); }
finally { ws?.close(); proc.kill(); await sleep(300); rmSync(prof, {recursive: true, force: true}); }
