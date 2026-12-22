// baton pop-out windows, in a real browser against a TEST baton seeded by tests/perf/seed.py (never the real one).
//   POPOUT_IDS='{"Perf session 00":"%1",...}' node tests/popout/e2e.mjs <sign-in url>      (tests/popout/e2e.sh does both)
// Browser fallback path: the pop-outs are real window.open popups, each a CDP target of its own.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const base = process.argv[2] || "", SEED = JSON.parse(process.env.POPOUT_IDS || "{}");
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("a test instance only"); process.exit(2); }
const ID = i => SEED["Perf session " + String(i).padStart(2, "0")];   // idle ones: 1 2 4 7 8
const [A, B, C, D4, E] = [1, 2, 4, 7, 8].map(ID);
if (!A || !E) { console.error("POPOUT_IDS (seed.py's output) missing"); process.exit(2); }
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1]).map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync);
const prof = mkdtempSync(join(tmpdir(), "baton-popout-e2e-")), port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-sandbox", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, "--hide-scrollbars", "--window-size=1440,900", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let fails = 0; const errs = [], tabs = new Set(), reqs = {n: 0, on: false};
const ok = (c, m) => { console.log((c ? "ok   " : "FAIL ") + m); if (!c) fails++; };
const med = a => [...a].sort((x, y) => x - y)[Math.floor((a.length - 1) / 2)];

class Tab {     // one page target over its own CDP socket
  constructor(info, name) { this.info = info; this.id = info.id; this.name = name; this.seq = 0; this.pend = {}; this.closed = false; }
  async open() {
    this.ws = new WebSocket(this.info.webSocketDebuggerUrl);
    this.ws.onmessage = m => { const j = JSON.parse(m.data);
      if (j.id && this.pend[j.id]) { this.pend[j.id](j.result || {error: j.error}); delete this.pend[j.id]; }
      if (j.method === "Page.javascriptDialogOpening") this.cdp("Page.handleJavaScriptDialog", {accept: true});
      if (j.method === "Network.requestWillBeSent" && reqs.on && /\/api\/sessions(\?|$)/.test(j.params.request.url)) reqs.n++;
      if (j.method === "Runtime.exceptionThrown") { const d = j.params.exceptionDetails; errs.push(`[${this.name}] ` + (d.exception?.description || d.text || "").split("\n")[0]); } };
    this.ws.onclose = () => { this.closed = true; };
    await new Promise((r, x) => { this.ws.onopen = r; this.ws.onerror = x; });
    await this.cdp("Page.enable"); await this.cdp("Runtime.enable"); await this.cdp("Network.enable");
    await this.cdp("Emulation.setDeviceMetricsOverride", {width: 1280, height: 800, deviceScaleFactor: 1, mobile: false}).catch(() => {});
    await this.cdp("Emulation.setFocusEmulationEnabled", {enabled: true}).catch(() => {});
    return this;
  }
  cdp(m, p = {}) { return new Promise(res => { const id = ++this.seq; this.pend[id] = res; try { this.ws.send(JSON.stringify({id, method: m, params: p})); } catch (e) { res({error: String(e)}); } }); }
  async ev(e) { const r = await this.cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true, userGesture: true});
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result?.value; }
  async until(e, ms = 8000) { for (let t = 0; t < ms; t += 100) { if (await this.ev(e).catch(() => false)) return true; await sleep(100); } return false; }
  async click(sel) {
    const b = await this.ev(`(() => { const e = ${sel}; if (!e) return null; e.scrollIntoView({block: "nearest"}); const r = e.getBoundingClientRect(); return r.width && r.height ? [r.x + r.width / 2, r.y + r.height / 2] : null; })()`);
    if (!b) throw new Error("nothing to click: " + sel);
    for (const [type, extra] of [["mouseMoved", {}], ["mousePressed", {button: "left", clickCount: 1}], ["mouseReleased", {button: "left", clickCount: 1}]]) await this.cdp("Input.dispatchMouseEvent", {type, x: b[0], y: b[1], ...extra});
  }
  async close() { try { await this.cdp("Page.close"); } catch (e) {} try { this.ws.close(); } catch (e) {} }
}
const list = async () => (await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => [])).filter(t => t.type === "page");
async function attachNew(match, ms = 8000) {
  for (let t = 0; t < ms; t += 100) {
    const f = (await list()).find(x => !tabs.has(x.id) && match(x.url)); if (f) { tabs.add(f.id); return new Tab(f, decodeURIComponent((f.url.match(/view=([^&]*)/) || [])[1] || "?")).open(); }
    await sleep(100);
  }
  return null;
}
const viewUrl = v => u => u.includes("view=" + encodeURIComponent(v)) || decodeURIComponent(u).includes("view=" + v);
const gone = async (tab, ms = 6000) => { for (let t = 0; t < ms; t += 150) { if (tab.closed || !(await list()).some(x => x.id === tab.id)) return true; await sleep(150); } return false; };
const SK = id => `.panel[data-key="${id}"]`;
const tileKeys = `[...document.querySelectorAll("#ws > .panel[data-key]")].map(p => p.dataset.key).filter(k => !k.startsWith("⧉"))`;

try {
  let first; for (let i = 0; i < 40 && !first; i++) { await sleep(250); first = (await list())[0]; }
  tabs.add(first.id); const main = await new Tab(first, "main").open();
  await main.cdp("Page.navigate", {url: base});
  ok(await main.until(`typeof D === "object" && D.sessions && D.sessions.length >= 10 && !!window.batonPop`, 25000), "the main page is up with sessions and window.batonPop");
  const origin = await main.ev("location.origin");
  await main.ev(`localStorage.removeItem("baton.drafts"), localStorage.setItem("baton.sktile", "false"), 1`);

  // ── a. two tiles in a tab, a second tab ──
  const t1 = await main.ev(`(() => { const t = curTab(); t.layout = "auto"; t.slots = [${JSON.stringify(A)}, ${JSON.stringify(B)}].map(id => ({pin: id, cur: id})); t.focus = 0; ws.mode = "term"; saveWs(); render(true); return t.id; })()`);
  const t2 = await main.ev(`(() => { const id = addTab({name: "Second"}); const t = ws.tabs.find(t => t.id === id); t.layout = "auto";
    t.slots = [${JSON.stringify(C)}, ${JSON.stringify(D4)}].map(id => ({pin: id, cur: id})); t.focus = 0; saveWs(); switchTab(${JSON.stringify(t1)}); render(true); return id; })()`);
  ok(await main.until(`ws.tab === ${JSON.stringify(t1)} && ${tileKeys}.join() === ${JSON.stringify([A, B].join())}`), `tab 1 shows its two tiles, and there is a second tab (${t2})`);

  // ── b. pop the second tab out (a real click on its button) ──
  await main.ev(`document.querySelector('.tab[data-tab="${t2}"]').scrollIntoView(), 1`);
  const pw1 = attachNew(viewUrl("tab:" + t2));
  try { await main.click(`document.querySelector('.tab[data-tab="${t2}"] [data-tpop]')`); }
  catch (e) { console.log("  (no clickable [data-tpop], using batonPop.popOut: " + e.message.slice(0, 60) + ")"); await main.ev(`batonPop.popOut("tab:${t2}"), 1`); }
  const popT = await pw1;
  ok(!!popT, "the tab pops out into a window of its own (window.open)");
  if (popT) {
    ok(await popT.until(`document.body.classList.contains("popwin") && document.body.dataset.popready === "1"`, 10000), "pop-out: body.popwin and drawn (popready)");
    ok(await popT.until(`${tileKeys}.join() === ${JSON.stringify([C, D4].join())}`), "pop-out shows only that tab's tiles");
    ok(await popT.ev(`(() => { const r = document.getElementById("rail"); return !r || !r.offsetWidth || getComputedStyle(r).display === "none"; })()`), "pop-out has no rail");
    ok(await popT.ev(`(() => { const t = document.getElementById("tabs"); return (!t || !t.offsetHeight) && !!document.getElementById("popbar") && !!document.querySelector("[data-popdock]"); })()`), "pop-out has no tab bar, has #popbar and Dock back");
  }
  ok(await main.until(`!!document.querySelector('.tab.popd[data-tab="${t2}"]')`), "main window marks the popped tab: .tab.popd");

  // ── c. pop a session out (it is tile 1 of the tab the main window shows) ──
  const pw2 = attachNew(viewUrl("session:" + A));
  await main.ev(`batonPop.popOut(${JSON.stringify("session:" + A)}), 1`);
  const popS = await pw2;
  ok(!!popS, "a session pops out into a window of its own");
  ok(await main.until(`!!document.querySelector('#ws .panel.popd')`), "main window: the session's tile becomes .panel.popd (not its terminal)");
  ok(await main.ev(`(() => { const p = document.querySelector('#ws .panel.popd'); return !!p && !p.querySelector("pre.scr, .xterm, textarea.kin") && !!p.querySelector("[data-popdock]") && !!p.querySelector("[data-popfocus]"); })()`), "…without a terminal, with focus and dock buttons");
  ok(await main.until(`!!document.querySelector('#rlist .row.popd[data-id="${A}"], .row.popd[data-id="${A}"]')`), "main window: the rail row is .row.popd");
  if (popS) ok(await popS.until(`document.body.classList.contains("popwin") && document.body.dataset.popready === "1" && !!document.querySelector('.panel[data-key="${A}"]')`, 10000), "session pop-out shows that session's tile");

  if (popS) {
    const sz = JSON.parse(await popS.ev(`JSON.stringify((r => r ? [Math.round(r.width), Math.round(r.height)] : [0, 0])(document.querySelector('${SK(A)}')?.getBoundingClientRect()))`));
    ok(sz[0] >= 300 && sz[1] >= 200, `the session pop-out's tile has a real size (${sz.join("x")}, window ${await popS.ev("innerWidth + 'x' + innerHeight")})`);
    if (sz[0] < 300) console.log("     .body grid: " + await popS.ev(`(() => { const b = document.querySelector(".body"); return getComputedStyle(b).gridTemplateColumns + " | " + [...b.children].map(c => (c.id || c.className) + "[" + Math.round(c.getBoundingClientRect().width) + "x" + Math.round(c.getBoundingClientRect().height) + " " + getComputedStyle(c).display + "]").join(" "); })()`));
  }
  // ── d. state sync ──
  if (popS) {
    const reply = `document.querySelector('${SK(A)} .cmp textarea:not(.kin)')`;
    await popS.click(`document.querySelector('${SK(A)} [data-act="chat"]')`).catch(() => popS.ev(`document.querySelector('${SK(A)} [data-act="chat"]')?.click(), 1`));
    if (!await popS.until(`!!${reply}`, 1500)) { console.log("     (the real click on the chat button did not switch to chat: using el.click())"); await popS.ev(`document.querySelector('${SK(A)} [data-act="chat"]')?.click(), 1`); }
    await popS.until(`!!${reply}`, 6000);
    const hasBox = await popS.ev(`!!${reply}`);
    ok(hasBox, "the pop-out has a reply box");
    if (!hasBox) console.log("     mode=" + await popS.ev(`ws.mode + " | " + [...document.querySelectorAll("#ws .panel")].map(p => p.dataset.key + "/" + p.dataset.mode + "/" + p.className + " ta=" + [...p.querySelectorAll("textarea")].map(t => t.className + (t.offsetParent ? "" : "(h)")).join("+")).join(", ")`));
    if (hasBox) {
      await popS.ev(`${reply}.focus(), 1`);
      await popS.cdp("Input.insertText", {text: "popout-draft-1"});
      const dd = await main.until(`drafts[${JSON.stringify(A)}] === "popout-draft-1"`, 3000);
      if (!dd) console.log("     pop-out: value=" + await popS.ev(`${reply}.value + " active=" + (document.activeElement === ${reply}) + " drafts=" + JSON.stringify(drafts)`) + " main drafts=" + await main.ev(`JSON.stringify(drafts)`));
      ok(dd, "a draft typed in the pop-out reaches the main window (drafts[key])");
      await popS.ev(`${reply}.value = "", ${reply}.dispatchEvent(new Event("input", {bubbles: true})), 1`);
      ok(await main.until(`!drafts[${JSON.stringify(A)}]`, 3000), "clearing the draft in the pop-out clears it in the main window");
      await popS.ev(`${reply}.focus(), 1`);
      await popS.cdp("Input.insertText", {text: "popout-reply-42"});
      await popS.cdp("Input.dispatchKeyEvent", {type: "keyDown", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, text: "\r"});
      await popS.cdp("Input.dispatchKeyEvent", {type: "keyUp", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13});
      const got = await main.until(`fetch("/api/sessions").then(r => r.json()).then(j => JSON.stringify(j.sessions.find(s => s.id === ${JSON.stringify(A)})?.paras || []).includes("popout-reply-42"))`, 20000);
      if (!got) console.log("     box=" + await popS.ev(`${reply}?.value`) + " screen=" + await main.ev(`fetch("/api/sessions").then(r => r.json()).then(j => JSON.stringify(j.sessions.find(s => s.id === ${JSON.stringify(A)})).slice(-900))`));
      ok(got, "a message sent from the pop-out reaches the session");
    }
  }
  if (popT) {
    await popT.ev(`document.querySelector('${SK(D4)} [data-act="untile"]').click(), 1`);
    const t0 = Date.now();
    const sync = await main.until(`ws.tabs.find(t => t.id === ${JSON.stringify(t2)}).slots.length === 1`, 1000);
    ok(sync, `closing a tile in the pop-out reaches the main window's ws within 1 s (${Date.now() - t0} ms)`);
  }

  // ── e. dock back ──
  if (popS) {
    const g = gone(popS);
    await popS.click(`document.querySelector('[data-popdock]')`).catch(() => popS.ev(`document.querySelector('[data-popdock]')?.click(), 1`));
    ok(await g, "Dock back closes the session's pop-out window");
    ok(await main.until(`!!document.querySelector('${SK(A)}') && !document.querySelector('#ws .panel.popd') && !document.querySelector('.row.popd[data-id="${A}"]')`, 6000), "main window shows the session's tile again, no .popd left");
  }
  if (popT) {
    const g = gone(popT);
    await main.ev(`batonPop.dock("tab:${t2}"), 1`);
    ok(await g, "batonPop.dock closes the tab's pop-out");
    ok(await main.until(`!document.querySelector('.tab.popd')`, 5000), "main window: the tab is no longer .popd");
  }

  // ── f. speed: pop-out call to its first draw ──
  const times = [];
  for (let i = 0; i < 3; i++) {
    const v = "session:" + E, pp = attachNew(viewUrl(v), 10000);
    const call = await main.ev(`(() => { const t = performance.timeOrigin + performance.now(); batonPop.popOut(${JSON.stringify(v)}); return t; })()`);
    const p = await pp; if (!p) { times.push(1e9); continue; }
    await p.until(`document.body.dataset.popready === "1"`, 10000);
    const r = await p.ev(`performance.timeOrigin + (window.batonPop?.readyMs ?? NaN)`);
    times.push(r - call); const to = await p.ev(`performance.timeOrigin`); console.log(`     (window up ${Math.round(to - call)} ms after the call, drawn ${Math.round(r - to)} ms into its life)`);
    const g = gone(p); await main.ev(`batonPop.dock(${JSON.stringify(v)}), 1`); await g; await sleep(300);
  }
  const m3 = med(times); ok(m3 <= 300, `pop-out call to first draw: median ${Math.round(m3)} ms (${times.map(x => Math.round(x)).join(", ")}) <= 300`);

  // ── g. polling cost: /api/sessions requests in 20 s, 1 window vs 3 ──
  await main.ev(`document.querySelector('.tab[data-tab="${t1}"]')?.click(), 1`);
  const count = async () => { await sleep(3000); reqs.n = 0; reqs.on = true; await sleep(20000); reqs.on = false; return reqs.n; };
  const one = await count();
  const pa = attachNew(viewUrl("tab:" + t2)), pb = attachNew(viewUrl("session:" + B));
  await main.ev(`batonPop.popOut("tab:${t2}"), 1`); const wa = await pa;
  await main.ev(`batonPop.popOut("session:${B}"), 1`); const wb = await pb;
  ok(!!wa && !!wb, "two pop-outs open for the polling check");
  if (wa) await wa.until(`document.body.dataset.popready === "1"`, 10000); if (wb) await wb.until(`document.body.dataset.popready === "1"`, 10000);
  const three = await count();
  // flat: 3 windows make no more requests than 1 (its 1.3x, or one window's nominal 20 s / 2.5 s + 1 when the 1-window
  // count came in low on a busy machine); without the shared poll they would make about 3x
  const lim = Math.max(one * 1.3, one + 1, 9);
  ok(three <= lim, `/api/sessions in 20 s: ${one} with 1 window, ${three} with 3 (<= ${lim.toFixed(1)})`);
  console.log(`     (${(await list()).length} windows were open for the 3-window count)`);
  // idle cost with pop-outs open: main-thread ms a second in each window, the main window showing a running job (its
  // ring, under the header's More menu, turns: a smoothly turning ring cost ~37 ms a second by itself). Same budget as tests/perf: 15 ms/s
  if (!process.env.NOJOB) await main.ev(`(() => { const s = D.sessions[0]; if (s) s.state = "job"; hmOpen(true); renderTop(); return !!document.querySelector(".cnt .d.job:not(.none)"); })()`);
  const idleCost = async t => { await t.cdp("Performance.enable"); const g = (m, k) => (m.metrics || []).find(x => x.name === k)?.value || 0;
    const m0 = await t.cdp("Performance.getMetrics"); await sleep(10000); const m1 = await t.cdp("Performance.getMetrics");
    return (g(m1, "TaskDuration") - g(m0, "TaskDuration")) * 100; };
  // windows opened with window.open share the main window's renderer, so this is the three windows' work together
  const cost = await idleCost(main);
  ok(cost <= 15, `idle with 2 pop-outs open: ${cost.toFixed(1)} ms/s for the three windows together <= 15`);
  ok(errs.length === 0, "no uncaught page errors" + (errs.length ? ": " + errs.slice(0, 3).join(" | ") : ""));
} catch (e) { console.log("FAIL e2e crashed: " + (e.stack || e).toString().split("\n").slice(0, 4).join(" / ")); fails++; }
finally {
  try { proc.kill("SIGKILL"); } catch (e) {} await sleep(300); try { rmSync(prof, {recursive: true, force: true}); } catch (e) {}
  console.log(fails ? `popout e2e: ${fails} failed` : "popout e2e: all passed"); process.exit(fails ? 1 : 0);
}
