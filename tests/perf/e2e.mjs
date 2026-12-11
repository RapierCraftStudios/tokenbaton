// baton's speed budgets, in a real browser against a TEST baton seeded by tests/perf/seed.py (never the real one).
//   node tests/perf/e2e.mjs <sign-in url> [--json out.json] [--no-budget]
//   node tests/perf/e2e.mjs <the real baton's sign-in url> --live      read only, to check the numbers on live: first
//     paint, switching between its first two tabs, Waiting and back, opening the copilot panel, idle polling. Nothing
//     is sent, typed, approved, opened as a tile or rearranged (tab and view are this throwaway browser's own).
// Each interaction is a trusted click or key press (CDP Input), timed three ways:
//   feedback: from each input event to the end of the main thread's work on the next frame after its handlers
//             (style, layout, paint): what the page itself controls. The longest of the interaction's events.
//   inp:      the browser's Event Timing duration (as INP), shown for reference; it adds raster and present, which on
//             a busy headless machine swing by tens of ms, so budgets are on feedback
//   content:  from the input event to the end of the first frame in which what it asked for is on screen
// Budgets: feedback ≤ 50 ms for every interaction, tab switch content ≤ 100 ms, the rest as listed in BUDGET.
// Every number is the median of RUNS tries. THROTTLE=n slows the CPU n times (CDP), to stand in for a phone.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const args = process.argv.slice(2), base = args[0], out = args.includes("--json") ? args[args.indexOf("--json") + 1] : "";
const LIVE = args.includes("--live"), MIN = LIVE ? 1 : 30, budgetOn = !args.includes("--no-budget"), RUNS = +(process.env.RUNS || 5), THROTTLE = +(process.env.THROTTLE || 1);
if (!base || (!LIVE && /:(7461|7465|7471)\b/.test(base))) { console.error("a test instance only (--live: the read-only check)"); process.exit(2); }
const BUDGET = {   // ms. feedback: the 50 ms rule for every interaction. content: what the screen must show by then.
  // Server-bound numbers have looser budgets that only catch gross regressions: a new device's first paint waits for
  // the first /api/sessions; a new tile's screen comes from the terminal stream (tmux); the copilot's first token
  // waits for its CLI to start (here the stand-in, tests/stream/fake-claude.py)
  "first paint (cold)": {fcp: 1000, content: 3000}, "first paint (warm)": {fcp: 600, content: 500},
  "tab switch": {feedback: 50, content: 100}, "open a tile": {feedback: 50, content: 2000},
  "open the inbox": {feedback: 50, content: 150}, "back to terminals": {feedback: 50, content: 150},
  "open the copilot": {feedback: 50, content: 100}, "copilot send": {feedback: 50, content: 50, token: 5000},
  "card button": {feedback: 50, content: 100},
  "open the sketch panel": {feedback: 50, content: 100}, "sketch panel again": {feedback: 50, content: 100},
  "poll (idle)": {main: 15}, "poll (changing)": {main: 40}, "poll (live)": {main: 40},   // main-thread work while the page sits open (ms a second)
};
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1]).map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync);
const prof = mkdtempSync(join(tmpdir(), "baton-perf-")), port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, "--hide-scrollbars", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0, fails = 0; const pend = {}, R = {}, errs = [];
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
  // after the frame that follows now has been rendered on the main thread (style, layout, paint): a message posted
  // from that frame's animation callback runs once its rendering is done
  const frameEnd = f => requestAnimationFrame(() => { const c = new MessageChannel(); c.port1.onmessage = () => f(performance.now()); c.port2.postMessage(0); });
  // arm(cond): the next input event starts the clock. feedback: for each input event of the interaction, from its
  // timestamp to the end of the next frame after its handlers, the longest; content: to the end of the first frame
  // in which cond holds (checked every frame)
  P.arm = (cond, extra) => {
    const w = P.w = {start: 0, done: 0, extra: 0, fb: [], cond: new Function("return (" + cond + ")"), xc: extra ? new Function("return (" + extra + ")") : null};
    const go = e => { if (!w.start) w.start = e.timeStamp; const t0 = e.timeStamp; frameEnd(t => w.fb.push(t - t0)); };
    for (const k of ["pointerdown", "pointerup", "click", "keydown"]) addEventListener(k, go, {capture: true});
    w.off = () => { for (const k of ["pointerdown", "pointerup", "click", "keydown"]) removeEventListener(k, go, {capture: true}); };
    const tick = () => {
      if (w.start && !w.done && !w.dq) { try { if (w.cond()) { w.dq = 1; frameEnd(t => w.done = t); } } catch (e) {} }
      if (w.start && w.xc && !w.extra && !w.xq) { try { if (w.xc()) { w.xq = 1; frameEnd(t => w.extra = t); } } catch (e) {} }
      if (!w.dq || (w.xc && !w.xq)) requestAnimationFrame(tick); };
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
  return ev(`(() => { const w = __perf.w; w.off(); const es = __perf.ev.filter(e => e.s >= w.start - 1 && /^(pointer|mouse)(down|up)$|^click$|^keydown$/.test(e.n));
    return {feedback: w.fb.length ? Math.max(...w.fb) : null, inp: es.length ? Math.max(...es.map(e => e.d)) : 8,
      content: w.done ? w.done - w.start : null, extra: w.extra ? w.extra - w.start : null}; })()`);
}
function report(name, rows) {
  const m = {}; for (const k of ["fcp", "feedback", "inp", "content", "token", "main"]) { const v = med(rows.map(r => r[k])); if (v != null) m[k] = r1(v); }
  R[name] = m; const b = BUDGET[name] || {};
  const parts = Object.entries(m).map(([k, v]) => `${k} ${v} ms` + (b[k] != null ? (v <= b[k] ? ` ≤ ${b[k]}` : ` > ${b[k]} ✗`) : ""));
  const bad = Object.entries(m).some(([k, v]) => b[k] != null && v > b[k]);
  if (bad && budgetOn) fails++;
  console.log(`${bad ? (budgetOn ? "FAIL" : "over") : "ok  "} ${name.padEnd(20)} ${parts.join(" · ")}  (n=${rows.length})`);
}
const OPENW = "(location.search.includes('?') ? '&' : '?')";
// the Sketch panel: from a trusted click (on a button that calls skOpen, as a sketch chip does) to the frame saying the
// sketch is drawn. "open the sketch panel": the first open on a freshly loaded page that sat idle for 5 s after its
// first paint (what the owner meets); "sketch panel again": closed and opened on another sketch. Read only on live.
async function sketchPanel() {
  const ids = await ev(`api("/api/sketches").then(j => (j.sketches || []).map(s => s.id))`).catch(() => []);
  if (!ids.length) { console.log("     (no sketches: no Sketch panel to time)"); return; }
  const btn = id => `(() => { let b = document.getElementById("__skb"); if (!b) { b = document.createElement("button"); b.id = "__skb"; b.textContent = "sk";
    b.style.cssText = "position:fixed;left:2px;bottom:2px;z-index:2147483647;width:30px;height:20px"; document.body.appendChild(b); } b.onclick = () => skOpen(${JSON.stringify(id)}); return b; })()`;
  const shown = id => `SK.open && SK.shown?.id === ${JSON.stringify(id)} && document.querySelector("#skp")?.offsetWidth > 100`;
  const first = [], again = [];
  for (let i = 0; i < RUNS; i++) {
    await ev(`window.__old = 1`); await cdp("Page.reload");
    await until(`!window.__old && typeof COP === "object" && typeof D === "object" && D.sessions && D.sessions.length >= ${MIN}`, 20000);
    await ev(`COP.open && copToggle(false), 1`); await sleep(5000);
    first.push(await timed(() => click(btn(ids[0])), shown(ids[0]), "", 20000));
    await ev(`skClose(), SK.shown = null, 1`); await sleep(600);
    const id2 = ids[1] || ids[0];
    again.push(await timed(() => click(btn(id2)), shown(id2), "", 20000));
    await ev(`skClose(), SK.shown = null, document.getElementById("__skb")?.remove(), 1`); await sleep(300);
  }
  report("open the sketch panel", first); report("sketch panel again", again);
}
try {
  let list; for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { pend[j.id](j.result); delete pend[j.id]; }
    if (j.method === "Page.javascriptDialogOpening") cdp("Page.handleJavaScriptDialog", {accept: true});
    if (j.method === "Runtime.exceptionThrown") { const d = j.params.exceptionDetails; errs.push((d.exception?.description || d.text || "").split("\n")[0] + " @" + d.lineNumber); } };
  await new Promise(r => ws.onopen = r);
  await cdp("Page.enable"); await cdp("Runtime.enable"); await cdp("Network.enable");
  await cdp("Emulation.setDeviceMetricsOverride", {width: 1440, height: 900, deviceScaleFactor: 1, mobile: false});
  await cdp("Page.addScriptToEvaluateOnNewDocument", {source: PROBE});
  // sign in once (sets the cookie), then every load is the plain page
  await cdp("Page.navigate", {url: base}); await until(`typeof D === "object" && D.sessions && D.sessions.length >= ${MIN}`, 20000);
  const origin = await ev("location.origin");
  if (THROTTLE > 1) await cdp("Emulation.setCPUThrottlingRate", {rate: THROTTLE});
  let bytes = 0; ws.addEventListener("message", m => { const j = JSON.parse(m.data); if (j.method === "Network.loadingFinished") bytes += j.params.encodedDataLength; });

  // ── first paint: cold (no cache) and warm (a reload with the cache) ──
  for (const [name, cold] of [["first paint (cold)", true], ["first paint (warm)", false]]) {
    const rows = []; let b0 = 0;
    await cdp("Network.setCacheDisabled", {cacheDisabled: cold});
    for (let i = 0; i < RUNS; i++) {
      if (cold) {     // a device that has never been here: no cached files and no saved snapshot (pagehide saves one, so after it)
        await cdp("Page.navigate", {url: "about:blank"}); await sleep(200);
        await cdp("DOMStorage.enable"); await cdp("DOMStorage.removeDOMStorageItem", {storageId: {securityOrigin: origin, isLocalStorage: true}, key: "baton.snap"});
      }
      bytes = 0;
      await cdp("Page.navigate", {url: origin + "/"});
      await until(`window.__perf && __perf.content > 0 && __perf.fcp > 0`, 15000);
      await sleep(300);
      rows.push(await ev(`({fcp: __perf.fcp, content: __perf.content})`)); b0 = Math.max(b0, bytes);
    }
    report(name, rows); R[name].kb = Math.round(b0 / 1024);
    console.log(`     ${"".padEnd(20)} ${R[name].kb} kB over the wire (page and its first calls)`);
  }
  await cdp("Network.setCacheDisabled", {cacheDisabled: false});
  await until(`typeof D === "object" && D.sessions && D.sessions.length >= ${MIN}`, 15000);

  let rows = [];
  if (LIVE) {     // read only: its own two first tabs, Waiting and back, the copilot panel, idle polling
    const vis = `[...document.querySelectorAll("#ws > .panel[data-key]")].filter(p => p.offsetWidth).length >= Math.min(1, W().slots.length)`;
    await ev(`COP.open && copToggle(false), ws.mode !== "term" && setMode("term"), 1`); await sleep(2500);
    const T = await ev(`ws.tabs.slice(0, 2).map(t => t.id)`);
    if (T.length === 2) {
      for (let i = 0; i < RUNS; i++) { const t = T[(i + 1) % 2];
        rows.push(await timed(() => click(`document.querySelector('.tab[data-tab="${t}"] .tn')`), `ws.tab === "${t}" && document.querySelector('.tab.on')?.dataset.tab === "${t}" && ${vis}`)); await sleep(700); }
      report("tab switch", rows);
    } else console.log("     (one tab only: no tab switch on live)");
    rows = []; const back = [];
    for (let i = 0; i < RUNS; i++) {
      rows.push(await timed(() => click(`document.querySelector('#modes .md[data-mode="inbox"]')`), `ws.mode === "inbox" && document.querySelector(".wlv")?.offsetWidth > 0`)); await sleep(500);
      back.push(await timed(() => click(`document.querySelector('#modes .md[data-mode="term"]')`), `ws.mode === "term" && ${vis}`)); await sleep(700);
    }
    report("open the inbox", rows); report("back to terminals", back);
    rows = [];
    for (let i = 0; i < RUNS; i++) {
      rows.push(await timed(() => click(`document.querySelector('#copbtn')`), `COP.open && document.querySelector("#cop").offsetWidth > 200 && document.querySelector("#copin")`));
      await until(`!COP.loading`); await sleep(300); await ev(`copToggle(false), 1`); await sleep(400);
    }
    report("open the copilot", rows);
    await sketchPanel();
    await ev(`(() => { if (!window.__pw) { window.__pw = 1; window.__pollN = 0; const f = window.fetch; window.fetch = (u, o) => { if (String(u).includes("/api/sessions")) __pollN++; return f(u, o); }; } return 1; })()`);
    await cdp("Performance.enable"); const per = [];
    for (const mode of ["inbox", "term"]) {
      await ev(`ws.mode !== "${mode}" && setMode("${mode}"), 1`); await sleep(3000);
      const m0 = await cdp("Performance.getMetrics"), n0 = await ev(`__pollN`); await sleep(15000);
      const m1 = await cdp("Performance.getMetrics"), n1 = await ev(`__pollN`);
      const busy = (m1.metrics.find(x => x.name === "TaskDuration").value - m0.metrics.find(x => x.name === "TaskDuration").value) * 1000;
      console.log(`     ${mode}: ${n1 - n0} polls in 15 s, ${Math.round(busy / 15)} ms of main-thread work a second (sessions change on live, terminal streams included)`);
      per.push(busy / 15);
    }
    report("poll (live)", [{main: Math.max(...per)}]);
    if (errs.length) { fails++; console.log("FAIL page errors: " + [...new Set(errs)].slice(0, 5).join(" | ")); } else console.log("ok   no page errors");
    throw "done";
  }
  // ── terminals: two tabs of four tiles each ──
  await ev(`(() => { const ids = D.sessions.map(s => s.id);
    const tab = (id, name, s) => ({id, name, kind: "manual", layout: "auto", slots: s.map(x => ({pin: x, cur: x})), focus: 0, max: null, cols: {}});
    ws.tabs = [tab("pa", "Alpha", ids.slice(0, 4)), tab("pb", "Beta", ids.slice(4, 8))]; ws.tab = "pa"; ws.mode = "term"; ws.rail = true;
    if (COP.open) copToggle(false); saveWs(); render(true); return 1; })()`);
  await until(`document.querySelectorAll("#ws > .panel[data-key] pre.scr:not(:empty)").length >= 4`, 15000);
  await sleep(1500);
  const tabDone = t => `document.querySelector('.tab.on')?.dataset.tab === "${t}" && [...document.querySelectorAll("#ws > .panel[data-key]")].filter(p => p.offsetWidth && p.querySelector("pre.scr:not(:empty)")).length >= 4 && ws.tab === "${t}"`;
  for (let i = 0; i < RUNS; i++) {
    const t = i % 2 ? "pa" : "pb";
    rows.push(await timed(() => click(`document.querySelector('.tab[data-tab="${t}"] .tn')`), tabDone(t)));
  }
  report("tab switch", rows);

  // open a tile: a session from the list becomes a tile showing its screen (then closed again)
  rows = [];
  for (let i = 0; i < RUNS; i++) {
    const id = await ev(`D.sessions[${12 + i}].id`);
    await ev(`railView = "all", query = "", render(), 1`);
    rows.push(await timed(() => click(`document.querySelector('#rlist .row[data-id="${id}"] .t')`),
      `[...document.querySelectorAll('#ws > .panel[data-key="${id}"]')].some(p => p.offsetWidth && p.querySelector("pre.scr:not(:empty)"))`));
    await ev(`(() => { const w = W(); w.slots = w.slots.filter(s => s.pin !== "${id}"); w.focus = 0; saveWs(); render(); return 1; })()`);
  }
  report("open a tile", rows);

  // ── the inbox (Waiting) and back ──
  rows = []; const rowsBack = [];
  for (let i = 0; i < RUNS; i++) {
    rows.push(await timed(() => click(`document.querySelector('#modes .md[data-mode="inbox"]')`), `ws.mode === "inbox" && document.querySelectorAll(".wll > .wr").length >= 10 && document.querySelector(".wll > .wr").offsetWidth > 0`));
    rowsBack.push(await timed(() => click(`document.querySelector('#modes .md[data-mode="term"]')`), `ws.mode === "term" && [...document.querySelectorAll("#ws > .panel[data-key]")].filter(p => p.offsetWidth && p.querySelector("pre.scr:not(:empty)")).length >= 4`));
  }
  report("open the inbox", rows); report("back to terminals", rowsBack);

  // ── the copilot: open, send a message (first token), a card's button ──
  rows = [];
  for (let i = 0; i < RUNS; i++) {
    rows.push(await timed(() => click(`document.querySelector('#copbtn')`), `COP.open && document.querySelector("#cop").offsetWidth > 200 && document.querySelector("#copin")`));
    await until(`!COP.loading`); await sleep(300);
    if (i < RUNS - 1) { await ev(`copToggle(false), 1`); await sleep(400); }
  }
  report("open the copilot", rows);
  rows = [];
  for (let i = 0; i < Math.min(RUNS, 3); i++) {
    await until(`!COP.busy`, 30000);
    await ev(`(() => { const t = document.querySelector("#copin"); t.focus(); t.value = "perf check ${i} [fake:wide]"; return 1; })()`);
    const n = await ev(`COP.items.length`);
    const r = await timed(() => enter(), `COP.items.length >= ${n + 2} && [...document.querySelectorAll("#coplog .cm.you")].some(e => e.textContent.includes("perf check ${i}"))`,
      `[...document.querySelectorAll("#coplog .cm.ai")].at(-1)?.textContent.includes("release stands")`, 20000);
    rows.push({feedback: r.feedback, inp: r.inp, content: r.content, token: r.extra});
  }
  await until(`!COP.busy && document.querySelector('#coplog .card [data-cx="dismiss"]')`, 30000);
  report("copilot send", rows);
  // the card's Dismiss and Approve: something visible changes at once
  rows = [];
  for (let i = 0; i < 2; i++) {
    const sel = `[...document.querySelectorAll('#coplog .card:not(.spent) [data-cx="dismiss"]')].at(-1)`;
    if (!(await ev(`!!${sel}`))) break;
    const card = await ev(`${sel}.closest(".card").dataset.card`);
    rows.push(await timed(() => click(sel), `document.querySelector('#coplog .card[data-card="${card}"]')?.classList.contains("spent")`));
  }
  report("card button", rows);
  await sketchPanel();

  // ── polling: main-thread time a second while the page sits open and polls /api/sessions, on the inbox and on the terminals; idle (nothing changes)
  // and changing (a session on screen gets a line every 2 s, so its data and its terminal both move) ──
  await ev(`(() => { if (!window.__pw) { window.__pw = 1; window.__pollN = 0; const f = window.fetch; window.fetch = (u, o) => { if (String(u).includes("/api/sessions")) __pollN++; return f(u, o); }; } return 1; })()`);
  const g = (m, k) => m.metrics.find(x => x.name === k).value;
  await cdp("Performance.enable");
  for (const change of [false, true]) {
    const per = [];
    for (const mode of ["inbox", "term"]) {
      await ev(`COP.open && copToggle(false), ws.mode !== "${mode}" && setMode("${mode}"), 1`); await sleep(3000);
      if (change) await ev(`(() => { const id = (W().slots || []).map(s => s.pin).find(Boolean) || D.sessions[0].id; let n = 0;
        window.__tick = setInterval(() => fetch("/api/send", {method: "POST", headers: {"Content-Type": "application/json", "X-Board": "1"}, body: JSON.stringify({id, text: "perf tick " + (++n)})}), 2000); return 1; })()`);
      const m0 = await cdp("Performance.getMetrics"), n0 = await ev(`__pollN`);
      await sleep(12500);
      const m1 = await cdp("Performance.getMetrics"), n1 = await ev(`__pollN`);
      if (change) await ev(`clearInterval(__tick), 1`);
      const busy = (g(m1, "TaskDuration") - g(m0, "TaskDuration")) * 1000, polls = Math.max(1, n1 - n0);
      console.log(`     ${mode}${change ? ", changing" : ", idle"}: ${polls} polls in 12.5 s, ${Math.round(busy)} ms of main-thread work in all: ${Math.round(busy / 12.5)} ms a second (terminal streams included)`);
      per.push(busy / 12.5);
    }
    report(change ? "poll (changing)" : "poll (idle)", [{main: Math.max(...per)}]);
  }
  if (errs.length) { fails++; console.log("FAIL page errors: " + [...new Set(errs)].slice(0, 5).join(" | ")); } else console.log("ok   no page errors");
} catch (e) { if (e !== "done") { console.log("FAIL " + (e.stack || e)); fails++; } }
finally { if (out) writeFileSync(out, JSON.stringify({throttle: THROTTLE, runs: RUNS, results: R}, null, 1)); ws?.close(); proc.kill(); await sleep(300); rmSync(prof, {recursive: true, force: true}); }
console.log(fails ? `\nperf: ${fails} over budget` : budgetOn ? "\nperf: every budget met" : "\nperf: measured (budgets not enforced)"); process.exit(fails ? 1 : 0);
