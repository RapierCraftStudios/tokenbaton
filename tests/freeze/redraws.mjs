// which parts of the page an accessibility client is told about, view by view: DOM nodes added, removed or changed outside
// aria-hidden, per second and by place (headless Chromium, a TEST baton).   node tests/freeze/redraws.mjs <sign-in url> [seconds a view]
// Each such node is one or more Windows events on the desktop app's main thread while Voice Access runs.
import {spawn} from "node:child_process"; import {mkdtempSync, readdirSync, rmSync} from "node:fs"; import {tmpdir} from "node:os"; import {join} from "node:path";
const url = process.argv[2], secs = +(process.argv[3] || 5); if (!url || /:(7461|7465|7471)\b/.test(url)) { console.error("a test instance only"); process.exit(2); }
const pw = `${process.env.HOME}/.cache/ms-playwright`, chrome = process.env.CHROME || readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1]).map(d => `${pw}/${d}/chrome-linux64/chrome`)[0];
const prof = mkdtempSync(join(tmpdir(), "baton-rd-")), port = 9300 + Math.floor(Math.random() * 600), sleep = ms => new Promise(r => setTimeout(r, ms));
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-sandbox", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, "--window-size=1880,1000", url], {stdio: "ignore"});
try {
  let t; for (let i = 0; i < 60 && !t; i++) { await sleep(250); t = (await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => [])).find(t => t.type === "page" && /^http/.test(t.url)); }
  const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r); let n = 0; const p = {}; ws.onmessage = m => { const d = JSON.parse(m.data); p[d.id]?.(d.result); };
  const ev = expression => new Promise(r => { p[++n] = d => r(d.exceptionDetails ? "ERR " + d.exceptionDetails.exception?.description?.slice(0, 200) : d.result?.value); ws.send(JSON.stringify({id: n, method: "Runtime.evaluate", params: {expression, returnByValue: true, awaitPromise: true}})); });
  for (let i = 0; i < 60 && await ev(`D.sessions.length >= 29 && (() => { const ids = D.sessions.map(s => s.id).sort((a, b) => a.slice(1) - b.slice(1)).slice(0, 12); const tab = (id, a) => ({id, name: id, kind: "manual", layout: "auto", slots: a.map(p => ({pin: p, cur: p})), focus: 0, max: null, cols: {}}); ws.tabs = [tab("t1", ids), tab("t3", ids.slice(0, 4))]; ws.tab = "t1"; render(true); return true; })()`) !== true; i++) await sleep(250);
  await sleep(4000);
  await ev(`(() => { const name = e => { const s = []; for (; e && e !== document.body && s.length < 4; e = e.parentElement) s.unshift(e.id ? "#" + e.id : e.tagName.toLowerCase() + [...e.classList].slice(0, 2).map(c => "." + c).join("")); return s.join(" > "); };
    const count = x => x.nodeType === 3 ? 1 : x.nodeType === 1 && !x.matches("[aria-hidden=true],script,style") ? 1 + [...x.childNodes].reduce((a, c) => a + count(c), 0) : 0;
    window.RD = {}; new MutationObserver(l => { for (const m of l) { const e = m.target.nodeType === 1 ? m.target : m.target.parentElement; if (!e?.isConnected || e.closest("[aria-hidden=true]") || !e.getClientRects().length) continue;
      const c = m.type === "childList" ? [...m.addedNodes, ...m.removedNodes].reduce((a, x) => a + count(x), 0) : 1; if (c) { const k = name(e); (RD[k] ||= [0, 0]); RD[k][0] += c; RD[k][1]++; } } }).observe(document.body, {subtree: true, childList: true, characterData: true}); })()`);
  for (const [w, js] of [["term, 12 tiles", `setMode("term")`], ["chat", `setMode("inbox")`], ["work", `setMode("work")`], ["overview", `setMode("overview")`], ["tab 3", `setMode("term"); ws.tab = "t3"; render(true)`], ["copilot", `copToggle(true)`], ["copilot closed", `copToggle(false)`]]) {
    const r = await ev(`RD = {}; ${js}; 1`); await sleep(w === "overview" ? 6000 : 1500); const so = await ev(`(() => { const s = RD; RD = {}; return s; })()`), top = o => Object.entries(o).sort((a, b) => b[1][0] - a[1][0]), sw = top(so).reduce((a, x) => a + x[1][0], 0); await sleep(secs * 1000); const rows = top(await ev("RD"));
    console.log(`${w}${String(r).startsWith("ERR") ? " " + r : ""}: ${Math.round(rows.reduce((a, x) => a + x[1][0], 0) / secs)} nodes/s, ${sw} in the switch`); for (const [k, [c, m]] of rows.slice(0, 6)) if (c / secs >= 2) console.log(`   ${Math.round(c / secs)}/s in ${m} changes  ${k}`);
    for (const [k, [c, m]] of top(so).slice(0, 5)) if (c >= 60) console.log(`   switch: ${c} in ${m} changes  ${k}`);
    if (/^(overview|chat|work|tab 3)$/.test(w)) console.log("   in view: " + await ev(`(() => { const r = {}; for (const e of document.querySelectorAll("#bodyel *")) if (e.getClientRects().length && !e.closest("[aria-hidden=true]")) { const k = e.tagName.toLowerCase() + (e.classList[0] ? "." + e.classList[0].replace(/^seg-.*/, "seg") : ""); r[k] = (r[k] || 0) + 1; } return Object.entries(r).sort((a, b) => b[1] - a[1]).slice(0, 14).map(x => x.join(" ")).join(", "); })()`));
  }
} finally { const gone = new Promise(r => proc.once("exit", r)); proc.kill(); await gone; try { rmSync(prof, {recursive: true, force: true, maxRetries: 5}); } catch (e) {} }
process.exit(0);
