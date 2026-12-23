// the tab bar with many tabs, in a real browser at desktop width (1500 px) and on a phone (390 px), against a TEST
// instance only (ledger a144, 2026-12-19: the owner switched to a new SSB tab and couldn't see it: seven empty
// "Tab 8".."Tab 14" sat before it, made by one session no tab took). Run by tests/tabs/e2e.sh (ONLY=bar for this alone):
//   node tests/tabs/bar.mjs http://<host>:<port>/?t=<token>
// Checks: one session no tab takes makes exactly one tab; empty manual tabs go by themselves, never one that holds
// anything or one another window shows; the active tab is scrolled into view on a switch (a click, ⋯, the copilot's
// switch card) and on creation; ⋯ lists every tab with the active one marked; switching never rebuilds the bar and
// stays fast with 18 tabs.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2];
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton (:7461/:7465)"); process.exit(2); }
const {PT_W: WD, PT_CTL: CTL, PT_CTL_SECRET: SECRET, PT_HOME_DIR: HOME_R} = process.env;
if (!WD || !CTL || !SECRET || !HOME_R) { console.error("run it through tests/tabs/e2e.sh"); process.exit(2); }
const ctl = (path, body = {}) => fetch(CTL + path, {method: "POST", headers: {"X-Ctl": SECRET}, body: JSON.stringify(body)}).then(async r => { const t = await r.text(); if (!r.ok) throw new Error(path + ": " + t); return t; });
const tilde = p => p.startsWith(HOME_R + "/") ? "~" + p.slice(HOME_R.length) : p;
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-tabbar-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1500,950", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params}));
  setTimeout(() => { if (pend[id]) { delete pend[id]; rej(new Error("no answer to " + method)); } }, 30000); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 150) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 600) : ""}`); };
const STUB = `(() => { const real = window.fetch; window.fetch = (u, o) => {
  if (u === "/api/new" && window.__next) { const id = window.__next; window.__next = ""; return Promise.resolve(new Response(JSON.stringify({ok: true, id}), {status: 200})); }
  return real(u, o); }; return true; })()`;
const approve = (card, id = "") => ev(`(() => { window.__next = ${JSON.stringify(id)}; COP.items.push({k: "ai", t: "", acts: [${JSON.stringify(card)}]}); copDraw(); copApprove(COP.items.length - 1, 0); return true; })()`);
const lastCard = () => ev(`(() => { const c = COP.items[COP.items.length - 1].acts[0]; return c.done || c.stale || ""; })()`);
// the active tab (desktop: #tabs, phone: #ptabs) and whether all of it is inside its scroller's box
const VIS = sel => `(() => { const sc = document.querySelector("${sel} .tscroll"), on = sc?.querySelector(".tab.on"); if (!sc || !on) return {on: null};
  const a = sc.getBoundingClientRect(), b = on.getBoundingClientRect();
  return {on: on.dataset.tab, name: on.querySelector(".tn")?.textContent, vis: b.left >= a.left - 1 && b.right <= a.right + 1 && b.width > 0, over: sc.scrollWidth > sc.clientWidth, x: sc.scrollLeft}; })()`;
const frame = () => ev(`new Promise(r => requestAnimationFrame(() => setTimeout(r)))`);

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej : pend[j.id].res)(j.result || j.error); delete pend[j.id]; } };
  await new Promise(r => ws.onopen = r);
  await cdp("Page.enable"); await cdp("Runtime.enable");
  const errs = []; ws.addEventListener("message", m => { const j = JSON.parse(m.data); if (j.method === "Runtime.exceptionThrown") { errs.push(j.params.exceptionDetails?.exception?.description || j.params.exceptionDetails?.text); console.log("page error: " + String(errs.at(-1)).slice(0, 400)); } });
  ws.addEventListener("message", m => { const j = JSON.parse(m.data); if (j.method === "Page.javascriptDialogOpening") cdp("Page.handleJavaScriptDialog", {accept: true}).catch(() => {}); });
  await cdp("Emulation.setDeviceMetricsOverride", {width: 1500, height: 950, deviceScaleFactor: 1, mobile: false});
  await cdp("Page.navigate", {url: base});
  await until(`typeof COP === "object" && typeof D === "object" && !!D.sessions && booted`, 30000, 250)
    .catch(async e => { console.log("page: " + JSON.stringify(await ev(`({u: location.href, t: document.title, cop: typeof COP, d: typeof D, b: typeof booted !== "undefined" && booted, body: document.body?.innerText.slice(0, 200)})`).catch(x => String(x)))); throw e; });
  await sleep(500);
  await ev(`copToggle(true); true`); await until(`!!COP.items && !COP.loading`, 15000);
  await ev(STUB); await ev(`copToggle(false); setMode("term"); true`);

  // 1. the 19:10 case: only a project tab and an artifact tab, a new session in a folder neither takes → ONE new tab
  const proj = tilde(WD + "/proj");
  await ev(`(() => { ws.tabs = [{id: "tproj", name: "Proj", kind: "project", rule: ${JSON.stringify(proj)}, layout: "auto", slots: [], focus: 0, max: null, cols: {}},
    {id: "treview", name: "review", kind: "manual", art: 1, layout: "auto", slots: [{pin: "@web:x", cur: "@web:x"}], focus: 0, max: null, cols: {}}];
    ws.panels = Object.assign(ws.panels || {}, {"@web:x": {kind: "web", target: "/r/x/", title: "x"}}); ws.tab = "treview"; saveWs(); render(true); return true; })()`);
  const s1 = await ctl("/fake", {text: "working", dir: "other"});
  const n0 = await ev(`ws.tabs.length`);
  await approve({do: "new", dir: tilde(WD + "/other"), prompt: "e2e", why: "e2e"}, s1);
  await until(`ws.tabs.some(t => t.slots.some(sl => sl.pin === "${s1}"))`, 20000).catch(() => null);
  await sleep(2500);
  const made = await ev(`ws.tabs.slice(${n0}).map(t => ({name: t.name, pins: t.slots.map(sl => sl.pin)}))`);
  check("a session no tab takes makes exactly one tab (was one per tab there was)", made.length === 1, made);
  check("…with the session in it, on screen", made[0]?.pins.includes(s1) && await ev(`curTab().slots.some(sl => sl.pin === "${s1}")`), made);

  // 2. 18 tabs: overflow, the bar's ⋯, the active tab in view
  await ev(`(() => { for (let i = 1; i <= 15; i++) { const id = "tbar" + i; ws.tabs.push({id, name: "Project number " + i, kind: "manual", layout: "auto", slots: [{pin: "@web:x", cur: "@web:x"}], focus: 0, max: null, cols: {}}); }
    ws.tab = ws.tabs[0].id; saveWs(); render(true); return true; })()`);
  await frame();
  const T = await ev(`ws.tabs.map(t => t.id)`);
  let v = await ev(VIS("#tabs"));
  check("desktop: 18 tabs overflow the bar", v.over, v);
  const tall = await ev(`(() => { const b = document.querySelector("#tabs .tall"); return b && b.getBoundingClientRect().width > 0 ? {n: b.textContent, more: b.classList.contains("more")} : null; })()`);
  check("desktop: ⋯ shows, with the tab count, lit while tabs are cut off", tall && /18/.test(tall.n) && tall.more, tall);
  // the copilot's switch card to the last tab
  await approve({do: "tab", op: "show", tab: "Project number 15", why: "e2e"});
  await until(`curTab().name === "Project number 15"`, 8000).catch(() => null); await frame();
  v = await ev(VIS("#tabs"));
  check("desktop: the copilot's switch card scrolls its tab into view", v.name === "Project number 15" && v.vis, {v, done: await lastCard()});
  // a click on the first tab (scrolled out of view now: the arrow keys' way, Alt+[ ], and ⋯ get there)
  await ev(`switchTab(${JSON.stringify(T[0])}, true); true`); await frame();
  v = await ev(VIS("#tabs"));
  check("desktop: switching back to the first tab scrolls back to it", v.on === T[0] && v.vis && v.x < 5, v);
  // a new tab while the start of the bar is in view
  await ev(`addTab({name: "Fresh one", slots: [{pin: "@web:x", cur: "@web:x"}]}); true`); await frame();
  v = await ev(VIS("#tabs"));
  check("desktop: a new tab is scrolled into view", v.name === "Fresh one" && v.vis, v);
  // ⋯: every tab, the active one marked; a pick goes there
  await ev(`document.querySelector("#tabs .tall").click(); true`);
  const menu = await until(`(() => { const b = [...document.querySelectorAll("#ov .tlist [data-tl]")]; return b.length ? {n: b.length, on: b.filter(x => x.classList.contains("on")).map(x => x.dataset.tl), cur: b.filter(x => x.getAttribute("aria-current") === "page").length} : null; })()`, 3000).catch(() => null);
  const nt = await ev(`ws.tabs.length`), cid = await ev(`curTab().id`);
  check("desktop: ⋯ lists every tab, exactly one marked: the active one", menu && menu.n === nt && menu.on.length === 1 && menu.on[0] === cid && menu.cur === 1, {menu, nt, cid});
  await ev(`document.querySelector('#ov .tlist [data-tl="${T[9]}"]').click(); true`); await frame();
  v = await ev(VIS("#tabs"));
  check("desktop: a pick in ⋯ switches there and shows it", v.on === T[9] && v.vis && !(await ev(`!!document.querySelector("#ov .tlist")`)), v);

  // 3. speed: switching moves a class, never rebuilds the bar; each switch's own work stays well under a frame
  const perf = await ev(`(async () => {
    const sc = document.querySelector("#tabs .tscroll"), ids = ws.tabs.map(t => t.id); let muts = 0;
    const mo = new MutationObserver(l => { for (const m of l) if (m.type === "childList") muts++; }); mo.observe(sc, {childList: true, subtree: true});
    const n0 = TB.n, times = [], lay = [];
    for (let k = 0; k < 30; k++) {
      const id = ids[(k * 7) % ids.length]; if (id === ws.tab) continue;
      const t0 = performance.now(); switchTab(id, true); const t1 = performance.now(); void document.querySelector("#tabs").offsetHeight; times.push(t1 - t0); lay.push(performance.now() - t1);
      await new Promise(r => requestAnimationFrame(() => setTimeout(r)));
    }
    mo.disconnect(); times.sort((a, b) => a - b); lay.sort((a, b) => a - b);
    const t1 = performance.now(); for (let k = 0; k < 20; k++) renderTabs(); const idle = (performance.now() - t1) / 20;
    return {muts, rebuilt: TB.n - n0, med: times[times.length >> 1], max: times[times.length - 1], n: times.length, idle, layMed: lay[lay.length >> 1], layMax: lay[lay.length - 1]};
  })()`);
  check("switching tabs never rebuilds the tab bar", perf.muts === 0 && perf.rebuilt === 0, perf);
  check(`a switch's own work (the bar lit, the tiles queued) under 4 ms (median ${perf.med.toFixed(2)} ms, worst ${perf.max.toFixed(2)} ms over ${perf.n})`, perf.med < 4 && perf.max < 12, perf);
  check(`a render with nothing changed costs the bar under 2 ms (${perf.idle.toFixed(3)} ms)`, perf.idle < 2, perf);
  console.log(`      tab switch: median ${perf.med.toFixed(2)} ms, worst ${perf.max.toFixed(2)} ms (+ layout ${perf.layMed.toFixed(2)} / ${perf.layMax.toFixed(2)} ms); idle bar render ${perf.idle.toFixed(3)} ms; 18 tabs`);
  const full = await ev(`(async () => { const ids = ws.tabs.map(t => t.id), out = [];
    for (let k = 0; k < 10; k++) { const id = ids[(k * 5 + 3) % ids.length]; if (id === ws.tab) continue; const t0 = performance.now(); switchTab(id, true);
      await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); out.push(performance.now() - t0); }
    out.sort((a, b) => a - b); return {med: out[out.length >> 1], max: out[out.length - 1]}; })()`);
  console.log(`      switch to the next painted frame (tiles too): median ${full.med.toFixed(1)} ms, worst ${full.max.toFixed(1)} ms`);
  check("a switch, tiles and all, is on screen within a few frames (median under 100 ms)", full.med < 100, full);

  // 4. empty manual tabs go by themselves; never one that holds anything; never one another window shows
  const old = JSON.stringify("t" + (Date.now() - 10 * 60000).toString(36)), elsewhere = JSON.parse(old) + "a7";   // made ten minutes ago
  const other = () => fetch(new URL("/api/sessions", base), {headers: {"X-Baton-On": "zzother1 " + elsewhere, Cookie: "bt=" + new URL(base).searchParams.get("t")}}).catch(() => null);
  await other(); await sleep(2500); await other();      // another window has shown it all along (the reply is rebuilt each second)
  await ev(`(() => { const mk = (x, o = {}) => ws.tabs.push(Object.assign({id: ${old} + x, name: "Empty " + x, kind: "manual", layout: "auto", slots: [], focus: 0, max: null, cols: {}}, o));
    mk("a1"); mk("a2"); mk("a3"); mk("a4", {slots: [{pin: "@web:x", cur: "@web:x"}]}); mk("a5", {extra: ["%999"]}); mk("a6", {board: 1}); mk("a7", {name: "on screen elsewhere"});
    ws.tabs.push({id: "t" + Date.now().toString(36) + "zz", name: "Just made", kind: "manual", layout: "auto", slots: [], focus: 0, max: null, cols: {}});
    switchTab(ws.tabs.find(t => t.name === "Empty a3").id); return true; })()`);
  await ev(`poll(); true`).catch(() => null);
  await until(`!ws.tabs.some(t => t.name === "Empty a1")`, 25000, 300).catch(() => null);
  await other(); await sleep(1500); await ev(`poll(); true`).catch(() => null); await sleep(1500);
  const left = await ev(`ws.tabs.map(t => t.name)`);
  check("an empty manual tab nobody shows goes by itself", !left.includes("Empty a1") && !left.includes("Empty a2"), left);
  check("the empty tab on screen here stays", left.includes("Empty a3"), left);
  check("tabs holding a tile, a session kept aside, or the Board stay", ["Empty a4", "Empty a5", "Empty a6"].every(n => left.includes(n)), left);
  check("an empty tab another window shows stays", left.includes("on screen elsewhere"), {left, tabson: await ev(`TABSON`)});
  check("an empty tab made a moment ago stays", left.includes("Just made"), left);
  check("project and artifact tabs stay", left.includes("Proj") && left.includes("review"), left);
  check("this window reports its tab to the server", await ev(`(async () => { await poll(); const j = await api("/api/tabson"); return Object.entries(j.tabson).some(([w, ids]) => w === WIN && ids.includes(ws.tab)); })()`).catch(() => false));
  check("the report is not in /api/sessions (a switch elsewhere costs no page a full reply)", await ev(`(async () => !("tabson" in JSON.parse(await (await fetch("/api/sessions")).text())))()`).catch(() => false));

  // 5. a phone (390 px): the tabs as chips over the session list, the active one in view, ⋯ lists them all
  await cdp("Emulation.setDeviceMetricsOverride", {width: 390, height: 844, deviceScaleFactor: 3, mobile: true});
  await cdp("Emulation.setTouchEmulationEnabled", {enabled: true});
  await sleep(400); await ev(`copToggle(false); setMode("term"); railView = "all"; render(true); true`); await frame();
  v = await ev(VIS("#ptabs"));
  const chips = await ev(`[...document.querySelectorAll("#ptabs .tab")].length`), ntabs = await ev(`ws.tabs.length`);
  check("phone: the tab strip shows every tab (and All)", chips === ntabs + 1 && await ev(`document.querySelector("#ptabs").getBoundingClientRect().height > 30`), {chips, ntabs});
  check("phone: the strip overflows at 390 px and scrolls sideways", v.over, v);
  await approve({do: "tab", op: "show", tab: "Project number 14", why: "e2e"});
  await until(`mTab === tabByName("Project number 14").id`, 8000).catch(() => null); await frame();
  v = await ev(VIS("#ptabs"));
  check("phone: the copilot's switch card selects the tab and scrolls it into view", v.name === "Project number 14" && v.vis, {v, done: await lastCard()});
  const rows = await ev(`({sessions: document.querySelectorAll("#rlist .row[data-id]").length, pages: [...document.querySelectorAll("#rlist .row[data-pg]")].map(r => r.dataset.pg), tiles: curTab().slots.map(s => s.pin)})`);
  check("phone: the list shows only that tab's sessions (none) and its pages", rows.sessions === 0 && JSON.stringify(rows.pages) === JSON.stringify(rows.tiles), rows);
  await ev(`document.querySelector("#ptabs .tall").click(); true`);
  const pm = await until(`(() => { const b = [...document.querySelectorAll("#ov .tlist [data-tl]")]; return b.length ? {n: b.length, on: b.filter(x => x.classList.contains("on")).map(x => x.dataset.tl), w: document.querySelector("#ov .dlg").getBoundingClientRect().width} : null; })()`, 3000).catch(() => null);
  check("phone: ⋯ lists every tab (and All), the active one marked, inside the screen", pm && pm.n === ntabs + 1 && pm.on.length === 1 && pm.on[0] === await ev(`mTab`) && pm.w <= 390, pm);
  const home = made[0] ? await ev(`ws.tabs.find(t => t.name === ${JSON.stringify(made[0].name)})?.id`) : null;
  if (home) {
    await ev(`document.querySelector('#ov .tlist [data-tl="${home}"]').click(); true`); await frame();
    v = await ev(VIS("#ptabs"));
    const rows2 = await ev(`[...document.querySelectorAll("#rlist .row")].map(r => r.dataset.id)`);
    check("phone: a pick in ⋯ shows that tab's sessions and its chip", v.on === home && v.vis && rows2.includes(s1), {v, rows2});
  }
  await ev(`document.querySelector('#ptabs .tab[data-tab=""]').click(); true`); await frame();
  check("phone: All shows every session again", (await ev(`[...document.querySelectorAll("#rlist .row")].length`)) >= 1);
} catch (e) { ok = false; console.log("FAIL  " + e.message); }
finally { try { ws?.close(); } catch (e) {} proc.kill(); await sleep(1000); try { rmSync(prof, {recursive: true, force: true, maxRetries: 5}); } catch (e) {} }
console.log(ok ? "\nall passed" : "\nFAILED"); process.exit(ok ? 0 : 1);
