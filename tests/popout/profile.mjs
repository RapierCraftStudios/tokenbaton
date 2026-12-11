// Where a pop-out's boot time goes (tests/popout/e2e.mjs fails over 300 ms from the call to the first draw).
//   POPOUT_SCRIPT=profile.mjs tests/popout/e2e.sh        (or: node tests/popout/profile.mjs <sign-in url>, on a test instance)
// The main window stays open (it answers "need"); a fresh target opens the view URL RUNS times with the CPU profiler,
// a trace (parse, compile, eval, layout, paint) and the network log on. Prints, per phase, the median ms from the start
// of navigation, then the top functions by self time and the fetches before popready.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const base = process.argv[2] || "", SEED = JSON.parse(process.env.POPOUT_IDS || "{}"), RUNS = +(process.env.RUNS || 5);
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("a test instance only"); process.exit(2); }
const VIEW = process.env.VIEW || ("session:" + SEED["Perf session 01"]);
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1]).map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync);
const prof = mkdtempSync(join(tmpdir(), "baton-popprof-")), port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-sandbox", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, "--hide-scrollbars", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {}, ev_ = [];
const send = (method, params = {}, sessionId) => new Promise(res => { const id = ++seq; pend[id] = res; ws.send(JSON.stringify({id, method, params, sessionId})); });
const med = a => { const s = a.filter(x => x != null && !isNaN(x)).sort((x, y) => x - y); return s.length ? s[Math.floor((s.length - 1) / 2)] : null; };
const r1 = x => x == null ? "n/a" : (Math.round(x * 10) / 10).toString();
const ev = async (sid, e) => { const r = await send("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}, sid); if (r.exceptionDetails) throw new Error(r.exceptionDetails.text); return r.result.value; };
const until = async (sid, e, ms = 10000) => { for (let t = 0; t < ms; t += 50) { if (await ev(sid, e).catch(() => false)) return true; await sleep(50); } return false; };
try {
  let v; for (let i = 0; i < 40 && !v; i++) { await sleep(250); v = await fetch(`http://127.0.0.1:${port}/json/version`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(v.webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { pend[j.id](j.result || {error: j.error}); delete pend[j.id]; } else if (j.method) ev_.push(j); };
  await new Promise(r => ws.onopen = r);
  const attach = async url => { const {targetId} = await send("Target.createTarget", {url}); const {sessionId} = await send("Target.attachToTarget", {targetId, flatten: true}); return {targetId, sid: sessionId}; };
  const main = await attach("about:blank"); await send("Page.enable", {}, main.sid); await send("Runtime.enable", {}, main.sid);
  await send("Page.navigate", {url: base}, main.sid);
  if (!await until(main.sid, `typeof D === "object" && D.sessions && D.sessions.length >= 10 && !!window.batonPop`, 25000)) throw new Error("main page did not come up");
  await ev(main.sid, `localStorage.setItem("baton.sktile", "false"), 1`);
  const origin = await ev(main.sid, "location.origin"), url = origin + "/?view=" + encodeURIComponent(VIEW);
  const rows = [], self = {}, incl = {}, fetches = {}, evs = {};
  for (let run = 0; run < RUNS + 1; run++) {       // the first run is a warm-up (not counted)
    const t = await attach("about:blank"), sid = t.sid;
    await send("Page.enable", {}, sid); await send("Runtime.enable", {}, sid); await send("Network.enable", {}, sid); await send("Profiler.enable", {}, sid);
    await send("Profiler.setSamplingInterval", {interval: 100}, sid);
    await send("Emulation.setDeviceMetricsOverride", {width: 1280, height: 800, deviceScaleFactor: 1, mobile: false}, sid);
    ev_.length = 0;
    await send("Tracing.start", {traceConfig: {recordMode: "recordAsMuchAsPossible", includedCategories: ["devtools.timeline", "v8", "v8.compile", "blink", "loading", "disabled-by-default-devtools.timeline"]}, transferMode: "ReturnAsStream"});
    await send("Profiler.start", {}, sid);
    await send("Page.navigate", {url}, sid);
    await until(sid, `document.body?.dataset.popready === "1"`, 10000); await sleep(150);
    const p = (await send("Profiler.stop", {}, sid)).profile;
    await send("Tracing.end"); let stream; for (let i = 0; i < 100 && !stream; i++) { const e = ev_.find(x => x.method === "Tracing.tracingComplete"); if (e) stream = e.params.stream; else await sleep(100); }
    let trace = ""; if (stream) for (;;) { const r = await send("IO.read", {handle: stream}); trace += r.data; if (r.eof) break; }
    const evts = (JSON.parse(trace).traceEvents || JSON.parse(trace));
    const nav = await ev(sid, `(() => { const n = performance.getEntriesByType("navigation")[0]; return {resp: n.responseStart, respEnd: n.responseEnd, domInt: n.domInteractive, dcl: n.domContentLoadedEventEnd, ready: batonPop.readyMs, fcp: performance.getEntriesByName("first-contentful-paint")[0]?.startTime,
      res: performance.getEntriesByType("resource").map(r => [r.name.replace(location.origin, ""), r.startTime, r.responseEnd, r.initiatorType, r.transferSize])}; })()`);
    // trace: the pop-out's main thread = the thread of the ParseHTML for this view
    const ph = evts.find(e => e.name === "ParseHTML" && (e.args?.beginData?.url || "").includes("view="));
    const mine = ph ? evts.filter(e => e.pid === ph.pid && e.tid === ph.tid && e.ph === "X") : [];
    const t0 = p.startTime;   // µs, same clock as trace ts
    const sum = n => mine.filter(e => e.name === n).reduce((a, e) => a + e.dur / 1000, 0);
    const first = n => { const e = mine.filter(e => e.name === n).sort((a, b) => a.ts - b.ts)[0]; return e ? (e.ts - t0) / 1000 : null; };
    const evalMain = mine.filter(e => e.name === "EvaluateScript").sort((a, b) => b.dur - a.dur)[0];
    const compMain = mine.filter(e => /^v8\.compile$|^V8\.CompileCode|^v8\.compile/.test(e.name)).sort((a, b) => b.dur - a.dur)[0];
    // CPU profile: self time per function, and each function's first/last sample (inclusive via the parent chain)
    const nodes = new Map(p.nodes.map(n => [n.id, n])), par = new Map(); for (const n of p.nodes) for (const c of n.children || []) par.set(c, n.id);
    const fnOf = n => `${n.callFrame.functionName || "(anon)"} ${n.callFrame.url.replace(/.*\//, "") || ""}:${n.callFrame.lineNumber + 1}`;
    let tt = 0; const firstS = {}, lastS = {}, selfRun = {};
    p.samples.forEach((id, i) => { tt += p.timeDeltas[i]; const dt = p.timeDeltas[i + 1] ?? 100; const n = nodes.get(id); const f = fnOf(n); selfRun[f] = (selfRun[f] || 0) + dt / 1000;
      for (let c = id; c; c = par.get(c)) { const nm = nodes.get(c).callFrame.functionName; if (nm) { firstS[nm] ??= tt / 1000; lastS[nm] = tt / 1000; incl[nm] = (incl[nm] || 0); } } });
    const inclRun = {}; { let t2 = 0; p.samples.forEach((id, i) => { const dt = (p.timeDeltas[i + 1] ?? 100) / 1000; const seen = new Set(); for (let c = id; c; c = par.get(c)) { const nm = nodes.get(c).callFrame.functionName; if (nm && !seen.has(nm)) { seen.add(nm); inclRun[nm] = (inclRun[nm] || 0) + dt; } } }); }
    const row = {resp: nav.resp, respEnd: nav.respEnd, domInt: nav.domInt, dcl: nav.dcl, fcp: nav.fcp, ready: nav.ready,
      parse: sum("ParseHTML"), evalMain: evalMain ? evalMain.dur / 1000 : null, evalAt: evalMain ? (evalMain.ts - t0) / 1000 : null,
      compile: mine.filter(e => /compile/i.test(e.name)).reduce((a, e) => a + (e.dur || 0) / 1000, 0), layout: sum("Layout") + sum("UpdateLayoutTree"), paint: sum("Paint") + sum("PrePaint") + sum("Layerize"),
      gc: sum("MinorGC") + sum("MajorGC") + sum("V8.GC_MC_BACKGROUND_MARKING"), snapBootAt: firstS.snapBoot, snapBootEnd: lastS.snapBoot, popReadyAt: lastS.popReady, renderAt: firstS.render, renderIncl: inclRun.render, snapBootIncl: inclRun.snapBoot,
      busy: p.samples.length ? (p.endTime - p.startTime) / 1000 : null};
    if (run > 0) { rows.push(row); for (const [k, x] of Object.entries(selfRun)) self[k] = (self[k] || []).concat(x);
      for (const [k, x] of Object.entries(inclRun)) (evs[k] ||= []).push(x);
      for (const r of nav.res) (fetches[r[0].split("?")[0] + " (" + r[3] + ")"] ||= []).push([r[1], r[2]]); }
    await send("Target.closeTarget", {targetId: t.targetId}); await sleep(300);
  }
  console.log(`pop-out boot of ${VIEW}, median of ${RUNS} runs, ms from the start of navigation`);
  for (const [k, l] of [["resp", "response starts"], ["respEnd", "response ends (HTML downloaded)"], ["domInt", "domInteractive (HTML parsed)"], ["dcl", "DOMContentLoaded done"], ["evalAt", "main <script> evaluation starts"], ["evalMain", "  its duration (EvaluateScript, includes top-level init + first render if sync)"],
    ["snapBootAt", "snapBoot first sample"], ["snapBootEnd", "snapBoot last sample"], ["renderAt", "first render() sample"], ["renderIncl", "  render() inclusive ms"], ["snapBootIncl", "  snapBoot inclusive ms"], ["popReadyAt", "popReady last sample"], ["fcp", "first contentful paint"], ["ready", "popready (batonPop.readyMs)"]])
    console.log(`  ${l.padEnd(76)} ${r1(med(rows.map(r => r[k])))}`);
  console.log("  main thread totals while booting (ms): parse " + r1(med(rows.map(r => r.parse))) + ", compile(all v8 compile events) " + r1(med(rows.map(r => r.compile))) + ", layout+style " + r1(med(rows.map(r => r.layout))) + ", paint " + r1(med(rows.map(r => r.paint))) + ", gc " + r1(med(rows.map(r => r.gc))));
  console.log("top functions by self time (median ms per boot):");
  for (const [k, a] of Object.entries(self).map(([k, a]) => [k, med(a.concat(Array(Math.max(0, RUNS - a.length)).fill(0)))]).sort((a, b) => b[1] - a[1]).slice(0, 18)) console.log(`  ${r1(a).padStart(7)}  ${k}`);
  console.log("top functions by inclusive time (named, median ms):");
  for (const [k, a] of Object.entries(evs).map(([k, a]) => [k, med(a)]).filter(([k]) => !/^(\(anon\)|)$/.test(k)).sort((a, b) => b[1] - a[1]).slice(0, 18)) console.log(`  ${r1(a).padStart(7)}  ${k}`);
  console.log("fetches in the pop-out (start-end ms, median) before/around popready:");
  for (const [k, a] of Object.entries(fetches)) console.log(`  ${r1(med(a.map(x => x[0]))).padStart(7)} -> ${r1(med(a.map(x => x[1]))).padStart(7)}  ${k}${a.length < RUNS ? " (in " + a.length + "/" + RUNS + " runs)" : ""}`);
} catch (e) { console.log("profile failed: " + (e.stack || e)); process.exitCode = 1; }
finally { try { proc.kill("SIGKILL"); } catch (e) {} await sleep(300); try { rmSync(prof, {recursive: true, force: true}); } catch (e) {} process.exit(process.exitCode || 0); }
