// Frames an open baton page draws while nothing on it changes: tests/perf/regress.py runs it against its test baton.
//   node tests/perf/regress-idle.mjs <sign-in url>      prints START and END around the measured seconds, then {"frames", "main"}
//   frames: what the compositor drew, a second; main: frames the main thread was asked for, a second
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const base = process.argv[2] || "", SECS = 12;
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("a test instance only"); process.exit(2); }
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1]).map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync);
const prof = mkdtempSync(join(tmpdir(), "baton-regress-chrome-"));
const proc = spawn(chrome, ["--headless=new", "--no-first-run", `--user-data-dir=${prof}`, "--remote-debugging-port=0", "--hide-scrollbars", "--window-size=1500,950", "about:blank"], {stdio: ["ignore", "ignore", "pipe"]});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0, tev = [], traceDone, rc = 0; const pend = {}, errs = [];
const cdp = (m, p = {}) => new Promise(res => { const id = ++seq; pend[id] = res; ws.send(JSON.stringify({id, method: m, params: p})); });
const ev = async e => { const r = await cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
try {
  const port = await new Promise((res, rej) => { let s = ""; proc.stderr.on("data", d => { s += d; const m = /127\.0\.0\.1:(\d+)\/devtools/.exec(s); if (m) res(m[1]); }); setTimeout(() => rej(new Error("Chrome didn't start: " + s.slice(-300))), 20000); });
  const list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json());
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { pend[j.id](j.result || {}); delete pend[j.id]; }
    if (j.method === "Tracing.dataCollected") tev.push(...j.params.value.filter(e => e.name === "DrawFrame" || e.name === "BeginMainThreadFrame"));
    if (j.method === "Tracing.tracingComplete") traceDone();
    if (j.method === "Runtime.exceptionThrown") errs.push((j.params.exceptionDetails.exception?.description || j.params.exceptionDetails.text || "").split("\n")[0]); };
  await new Promise(r => ws.onopen = r);
  await cdp("Page.enable"); await cdp("Runtime.enable");
  await cdp("Emulation.setDeviceMetricsOverride", {width: 1500, height: 950, deviceScaleFactor: 1, mobile: false});
  await cdp("Page.navigate", {url: base});
  let up = false; for (let i = 0; i < 400 && !up; i++) { up = await ev(`typeof D === "object" && !!D.sessions && D.sessions.length >= 30`).catch(() => false); await sleep(100); }
  if (!up) throw new Error("the page did not come up");
  // two tabs of four tiles, one of each state among them, the copilot closed: what the owner leaves open
  await ev(`(() => { const ids = D.sessions.map(s => s.id);
    const tab = (id, name, s) => ({id, name, kind: "manual", layout: "auto", slots: s.map(x => ({pin: x, cur: x})), focus: 0, max: null, cols: {}});
    ws.tabs = [tab("pa", "Alpha", ids.slice(0, 4)), tab("pb", "Beta", ids.slice(4, 8))]; ws.tab = "pa"; ws.mode = "term"; ws.rail = true; saveWs(); render(true);
    COP.open && copToggle(false); return 1; })()`);
  await sleep(6000);
  const tiles = await ev(`document.querySelectorAll("#ws .panel[data-key] pre.scr").length`);
  if (tiles < 4) throw new Error(`${tiles} tiles on screen, not 4: nothing worth measuring`);
  const done = new Promise(r => traceDone = r);
  await cdp("Tracing.start", {traceConfig: {includedCategories: ["devtools.timeline", "disabled-by-default-devtools.timeline.frame"], excludedCategories: ["*"]}, transferMode: "ReportEvents"});
  console.log("START"); const t0 = Date.now(); await sleep(SECS * 1000); const dt = (Date.now() - t0) / 1000; console.log("END");
  await cdp("Tracing.end"); await done;
  const n = k => Math.round(tev.filter(e => e.name === k && e.ph !== "M").length / dt * 10) / 10;
  if (errs.length) throw new Error("page errors: " + [...new Set(errs)].slice(0, 3).join(" | "));
  console.log(JSON.stringify({frames: n("DrawFrame"), main: n("BeginMainThreadFrame")}));
} catch (e) { console.log("FAIL " + (e.stack || e)); rc = 1; }
finally { ws?.close(); proc.kill(); await sleep(400); rmSync(prof, {recursive: true, force: true, maxRetries: 5}); }
process.exit(rc);
