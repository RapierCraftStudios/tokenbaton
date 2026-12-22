// Frames drawn and data sent to the GPU process while an open baton page sits still, against a TEST baton seeded by
// tests/perf/seed.py.     node tests/idle/e2e.mjs <sign-in url> [--out dir] [--no-budget] [--sources]
//   frames: frames the compositor submitted to the display (trace), a second; impl: frames it began, drawn or not; begin: main-thread frames
//   gpuMBs: MB a second the renderer sends to the other browser processes over its sockets (Windows: its write counter; Linux: strace, which
//           misses frames sent through shared memory): each frame it submits is sent whole, so this is what a page that never rests costs
// --sources: each infinite animation on screen is left running alone in turn, and what it costs is listed.
import {spawn, spawnSync} from "node:child_process";
import {existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync} from "node:fs";
import {gzipSync} from "node:zlib";
import {tmpdir} from "node:os";
import {join} from "node:path";
const args = process.argv.slice(2), base = args[0] || "", OUT = args.includes("--out") ? args[args.indexOf("--out") + 1] : "";
const SECS = +(process.env.SECS || 10), ONLY = process.env.ONLY || "", budgetOn = !args.includes("--no-budget"), SOURCES = args.includes("--sources");
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("a test instance only"); process.exit(2); }
if (OUT) mkdirSync(OUT, {recursive: true});
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1]).map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync);
const prof = mkdtempSync(join(tmpdir(), "baton-idle-")), port = 9300 + Math.floor(Math.random() * 600);
// a real GPU process and GPU raster (SwiftShader stands in for the card), so the page's traffic to it is there to measure
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-sandbox", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, "--hide-scrollbars",
  ...(process.platform === "win32" ? [] : ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]), "--ignore-gpu-blocklist", "--enable-gpu-rasterization", ...(process.env.CHROME_ARGS || "").split(" ").filter(Boolean), "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0, fails = 0; const pend = {}, R = {}, errs = []; let tev = [], traceDone = null;
const cdp = (m, p = {}, sessionId) => new Promise(res => { const id = ++seq; pend[id] = res; ws.send(JSON.stringify({id, method: m, params: p, sessionId})); });
let sid;
const ev = async e => { const r = await cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}, sid); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
const until = async (e, ms = 10000) => { for (let t = 0; t < ms; t += 100) { if (await ev(e).catch(() => false)) return true; await sleep(100); } return false; };
const pids = async () => { const {processInfo} = await cdp("SystemInfo.getProcessInfo"); const g = t => processInfo.filter(p => p.type === t).map(p => p.id); return {gpu: g("GPU"), renderer: g("renderer")}; };
// Windows: the renderer's own write counter (WriteTransferCount) has every byte it pipes to the GPU process, frames included.
// On Linux, frames go through shared memory: strace sees only the wake-ups, so there the frame count is the number to read
const WIN = process.platform === "win32", HZ = 100;
const winIo = ps => { const o = spawnSync("powershell", ["-NoProfile", "-Command", `Get-CimInstance Win32_Process -Filter '${ps.map(p => "ProcessId=" + p).join(" or ")}' | ForEach-Object { "$($_.WriteTransferCount) $($_.KernelModeTime + $_.UserModeTime)" }`], {encoding: "utf8"}).stdout.trim().split(/\r?\n/);
  return o.reduce((a, l) => { const [w, c] = l.split(" ").map(Number); a.w += w || 0; a.cpu += (c || 0) / 1e7; return a; }, {cpu: 0, w: 0, t: Date.now()}); };
const io = ps => WIN ? winIo(ps) : ps.reduce((a, p) => { try { const s = readFileSync(`/proc/${p}/stat`, "utf8").split(") ")[1].split(" "); a.cpu += (+s[11] + +s[12]) / HZ; } catch (e) {} return a; }, {cpu: 0});
const CATS = ["devtools.timeline", "disabled-by-default-devtools.timeline", "disabled-by-default-devtools.timeline.frame", "cc", "viz", "gpu", "blink.animations", "benchmark"];
// STRACE: a strace binary (default: the one on PATH); without one the bytes are left out
const STRACE = process.env.STRACE || "strace", hasStrace = process.platform !== "win32" && spawnSync("sudo", ["-n", STRACE, "-V"]).status === 0;
async function sent(ps, secs) {
  if (!hasStrace) return null;
  const f = join(prof, "strace.txt"), a = ps.flatMap(p => ["-p", String(p)]);
  const c = spawn("sudo", ["-n", "timeout", "-s", "INT", String(secs + 1), STRACE, "-f", "-qq", "-e", "trace=sendmsg,sendto", "-e", "abbrev=all", "-s", "0", "-o", f, ...a], {stdio: "ignore"});
  await new Promise(r => c.on("exit", r));
  let b = 0; for (const l of readFileSync(f, "utf8").split("\n")) { const m = /(?:send(?:msg|to)\(.*|send(?:msg|to) resumed>.*)= (\d+)$/.exec(l); if (m) b += +m[1]; }
  return b / (secs + 1) / 1e6;
}
let during = {};
async function record(name, secs = SECS, keep = true) {
  // CPU and socket bytes first, without tracing (a trace writes megabytes itself), then the trace
  const P = await pids(), r0 = io(P.renderer), g0 = io(P.gpu), t0 = Date.now(); await sleep(secs * 1000);
  const r1 = io(P.renderer), g1 = io(P.gpu), dt = (Date.now() - t0) / 1000, mb = WIN ? (r1.w - r0.w) / ((r1.t - r0.t) / 1000) / 1e6 : await sent(P.renderer, secs);
  tev = []; const done = new Promise(r => traceDone = r);
  await cdp("Tracing.start", {traceConfig: {includedCategories: CATS}, transferMode: "ReportEvents"});
  const t1 = Date.now(); during = {};
  for (let i = 0; i < 4; i++) { await sleep(secs * 250); Object.assign(during, await anims()); }
  const td = (Date.now() - t1) / 1000;
  await cdp("Tracing.end"); await done;
  const n = f => tev.filter(e => e.ph !== "E" && e.ph !== "e" && e.ph !== "M" && f(e)).length;
  const row = {
    frames: n(e => e.name === "DrawFrame") / td, begin: n(e => e.name === "BeginMainThreadFrame") / td, paint: n(e => e.name === "Paint") / td,
    raster: n(e => e.name === "RasterTask") / td, submit: n(e => e.name === "LayerTreeHostImpl::DrawLayers" ) / td,
    swap: n(e => /^(Display::DrawAndSwap|SkiaRenderer::SwapBuffers)$/.test(e.name)) / td, impl: n(e => e.name === "BeginFrame") / td,
    gpuMBs: mb, rcpu: (r1.cpu - r0.cpu) / dt * 100, gcpu: (g1.cpu - g0.cpu) / dt * 100};
  for (const k in row) if (row[k] != null) row[k] = Math.round(row[k] * 1000) / 1000;
  if (OUT && keep) writeFileSync(join(OUT, `trace-${name.replace(/\W+/g, "-")}.json.gz`), gzipSync(JSON.stringify({traceEvents: tev})));
  return row;
}
const show = (name, r) => console.log(name.padEnd(34) + Object.entries(r).map(([k, v]) => `${k} ${v}`).join(" · "));
const anims = () => ev(`(() => { const m = {}, docs = [document]; for (const f of document.querySelectorAll("iframe")) try { f.contentDocument && docs.push(f.contentDocument); } catch (e) {}
  for (const a of docs.flatMap(d => d.getAnimations())) { const e = a.effect, t = e?.target; if (!t) continue;
  const b = t.getBoundingClientRect(), seen = b.width && b.bottom > 0 && b.right > 0 && b.top < innerHeight && b.left < innerWidth;
  const k = (a.animationName || a.transitionProperty) + " on " + t.tagName.toLowerCase() + "." + [...t.classList].join(".") + (e.pseudoElement || "") + " " + a.playState + " x" + e.getTiming().iterations;
  (m[k] ||= [0, 0])[seen ? 0 : 1]++; } return m; })()`);
try {
  let v; for (let i = 0; i < 80 && !v; i++) { await sleep(250); v = await fetch(`http://127.0.0.1:${port}/json/version`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(v.webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { if (j.error) console.log("cdp:", j.error.message); pend[j.id](j.result || {}); delete pend[j.id]; }
    if (j.method === "Tracing.dataCollected") tev.push(...j.params.value); if (j.method === "Tracing.tracingComplete") traceDone?.();
    if (j.method === "Runtime.exceptionThrown") errs.push((j.params.exceptionDetails.exception?.description || j.params.exceptionDetails.text || "").split("\n")[0]); };
  await new Promise(r => ws.onopen = r);
  const {targetId} = await cdp("Target.createTarget", {url: "about:blank"}); sid = (await cdp("Target.attachToTarget", {targetId, flatten: true})).sessionId;
  await cdp("Page.enable", {}, sid); await cdp("Runtime.enable", {}, sid);
  const size = (w, h, m) => cdp("Emulation.setDeviceMetricsOverride", {width: w, height: h, deviceScaleFactor: m ? 3 : 1, mobile: m}, sid);
  await size(1500, 950, false);
  await cdp("Page.navigate", {url: base}, sid);
  if (!await until(`typeof D === "object" && D.sessions && D.sessions.length >= 30`, 40000)) throw new Error("the page did not come up");
  await ev(`(() => { const ids = D.sessions.map(s => s.id), busy = D.sessions.filter(s => s.state === "busy").map(s => s.id);
    const tab = (id, name, s) => ({id, name, kind: "manual", layout: "auto", slots: s.map(x => ({pin: x, cur: x})), focus: 0, max: null, cols: {}});
    ws.tabs = [tab("pa", "Alpha", ids.slice(0, 4)), tab("pb", "Working", busy.slice(0, 4)), tab("pc", "Twelve", ids.slice(0, 12)), tab("pd", "Twelve working", [...busy, ...ids.filter(i => !busy.includes(i))].slice(0, 12))]; ws.tab = "pa"; ws.mode = "term"; ws.rail = true; saveWs(); render(true); return 1; })()`);
  const rail = v => `(() => { railView = "${v}"; render(true); return 1; })()`;
  await sleep(12000);          // the browser's spare renderer comes and goes in the first seconds
  const scenes = [
    ["desktop 12 tiles", false, `COP.open && copToggle(false), setMode("term"), ws.tab = "pc", ${rail("all")}`],
    ["desktop 12 working", false, `COP.open && copToggle(false), setMode("term"), ws.tab = "pd", ${rail("all")}`],
    ["desktop working tiles", false, `COP.open && copToggle(false), setMode("term"), ws.tab = "pb", ${rail("all")}`],
    ["desktop terminals", false, `ws.tab = "pa", ${rail("wait")}`],
    ["desktop typing in a tile", false, `COP.open && copToggle(false), setMode("term"), document.querySelector("#ws > .panel[data-key] pre.scr")?.click(), 1`],
    ["desktop More menu", false, `document.activeElement?.blur(), hmOpen(true), 1`],
    ["desktop inbox", false, `hmOpen(false), setMode("inbox"), 1`],
    ["desktop copilot open", false, `setMode("term"), COP.open || copToggle(true), 1`],
    ["desktop 12 working copilot open", false, `setMode("term"), ws.tab = "pd", ${rail("all")}, COP.open || copToggle(true), 1`],
    ["desktop inbox after 12 working", false, `COP.open && copToggle(false), setMode("inbox"), 1`],
    ["phone working session", true, `COP.open && copToggle(false), setMode("term"), openMobile(D.sessions.find(s => s.state === "busy").id), 1`],
    ["phone", true, `mobId && openMobile(null), COP.open && copToggle(false), setMode("term"), ${rail("all")}`],
    ["phone copilot", true, `COP.open || copToggle(true), 1`]];
  for (const [name, mob, go] of scenes) {
    if (ONLY && !ONLY.split(",").some(o => name.includes(o))) continue;
    await size(mob ? 390 : name.includes("12") ? 1920 : 1500, mob ? 844 : name.includes("12") ? 1080 : 950, mob); await ev(go); await sleep(6000);
    console.log(`  ${name}: ${await ev(`[...document.querySelectorAll("#ws > .panel[data-key]")].filter(p => p.getBoundingClientRect().width).length + " tiles on screen, " + document.querySelectorAll(".d.busy").length + " working dots"`)}`);
    if (OUT) { const s = await cdp("Page.captureScreenshot", {format: "png"}, sid); writeFileSync(join(OUT, `shot-${name.replace(/\W+/g, "-")}.png`), Buffer.from(s.data, "base64")); }
    const a = await anims(), r = await record(name); Object.assign(a, during); R[name] = {...r, anims: a}; show(name, r);
    for (const [k, [on, off]] of Object.entries(a)) console.log(`     ${k}: ${on} on screen, ${off} off`);
    if (process.env.TRY) for (const js of process.env.TRY.split("@@")) { const o = await ev(js); await sleep(1500); show("   after " + js.slice(0, 60) + " => " + String(o).slice(0, 200), await record("try", 4, false)); }
    if (SOURCES) {
      const names = await ev(`[...new Set(document.getAnimations().filter(a => a.effect?.getTiming().iterations === Infinity).map(a => a.animationName))]`);
      for (const only of ["(none)", ...names]) {
        await ev(`(() => { let s = document.getElementById("__only"); if (!s) document.head.append(s = Object.assign(document.createElement("style"), {id: "__only"}));
          s.textContent = ""; const keep = new Set(); for (const a of document.getAnimations()) if (a.animationName === ${JSON.stringify(only)}) { a.effect.target.setAttribute("data-only", ""); }
          s.textContent = "*:not([data-only]),*:not([data-only])::before,*:not([data-only])::after{animation:none!important}"; return 1; })()`);
        await sleep(800); const q = await record(name + " only " + only, Math.min(SECS, 6), false); show("   only " + only, q); (R[name].only ||= {})[only] = q;
        await ev(`document.querySelectorAll("[data-only]").forEach(e => e.removeAttribute("data-only")), document.getElementById("__only").textContent = "", 1`);
      }
    }
  }
  // each moving mark on its own, on an otherwise still page: what it costs while it shows
  const FX = [["working dot", `<i class="d busy"></i>`], ["11 working dots, started apart", ""], ["running jobs ring", `<span class="cnt"><span class="d job"></span></span>`],
    ["copilot status line", `<div class="cstat">reading…</div>`], ["reply cursor", `<span class="ccur"></span>`], ["card being prepared", `<span class="cprep">preparing card…</span>`],
    ["refreshing label", `<span class="blink">refreshing</span>`], ["CI square, running", `<i class="q run" style="display:block;width:10px;height:10px"></i>`],
    ["answer being sent", `<div class="dqst sending">sending…</div>`], ["terminal cursor", `<div class="panel typing" style="width:40px;height:30px"><pre class="scr"><div><span class="cur">x</span></div></pre></div>`]];
  if (!ONLY || ONLY.includes("fx")) {
    await size(1500, 950, false); await ev(`mobId && openMobile(null), COP.open && copToggle(false), setMode("term"), ws.tab = "pa", ${rail("wait")}`); await sleep(3000);
    await ev(`document.body.insertAdjacentHTML("beforeend", '<div id="__fx" style="position:fixed;left:600px;top:400px;z-index:99;background:var(--bg)"></div>'), 1`);
    for (const [k, html] of FX) {
      await ev(`document.querySelector("#__fx").innerHTML = ${JSON.stringify(html)}, 1`);
      if (!html) for (let i = 0; i < 11; i++) { await ev(`document.querySelector("#__fx").insertAdjacentHTML("beforeend", '<i class="d busy"></i>'), 1`); await sleep(130); }
      await sleep(1000); const r = await record("fx " + k, Math.min(SECS, 6), false); R["fx " + k] = r; show("fx " + k, r);
    }
    // at rest although a working dot shows: less motion asked for, the page hidden, the dot out of view
    const still = async (k, on, off) => { await ev(`document.querySelector("#__fx").innerHTML = '<i class="d busy"></i>', 1`); await on(); await sleep(1500);
      const r = await record("still " + k, Math.min(SECS, 6), false); R["still: " + k] = r; show("still: " + k, r); await off(); };
    const motion = v => cdp("Emulation.setEmulatedMedia", {features: [{name: "prefers-reduced-motion", value: v}]}, sid);
    await still("reduced motion", () => motion("reduce"), () => motion(""));
    await still("page hidden", () => ev(`Object.defineProperty(document, "hidden", {value: true, configurable: true}), 1`), () => ev(`delete document.hidden, 1`));
    await still("out of view", () => ev(`document.querySelector("#__fx").style.top = "3000px", 1`), async () => {});
    await ev(`document.querySelector("#__fx").remove(), 1`);
  }
  // budgets: what each scene may cost a second. ticks: frames begun, drawn or not (a stepped CSS animation draws 2 and begins 60; here 4-10, 16 on the software GPU of the Linux run)
  if (budgetOn) for (const [k, r] of Object.entries(R)) { const lim = k.startsWith("still") ? {frames: 1, impl: 3, gpuMBs: 0.05} : {frames: 6, impl: 25, gpuMBs: 0.5};
    for (const m in lim) if (r[m] > lim[m]) { fails++; console.log(`FAIL ${k}: ${m} ${r[m]} a second, budget ${lim[m]}`); } }
  if (errs.length) { fails++; console.log("FAIL page errors: " + [...new Set(errs)].slice(0, 5).join(" | ")); }
} catch (e) { console.log("FAIL " + (e.stack || e)); fails++; }
finally { if (OUT) writeFileSync(join(OUT, "idle.json"), JSON.stringify(R, null, 1)); ws?.close(); proc.kill(); await sleep(500); rmSync(prof, {recursive: true, force: true, maxRetries: 5}); }
process.exit(fails ? 1 : 0);
