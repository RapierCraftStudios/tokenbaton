// baton Overview → Usage & spend, in a real headless Chromium against a TEST instance only (never :7461/:7465).
//   BATON_TEST_TOKEN=… node tests/usage-e2e.mjs http://100.105.62.23:<test port> <out dir>
// Checks the section renders from /api/usage, every breakdown opens, and at 360 px nothing overflows the page;
// writes usage-desktop.png (1440 px) and usage-360.png.
import {spawn} from "node:child_process";
import {mkdtempSync, rmSync, writeFileSync, mkdirSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2], out = process.argv[3] || ".";
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton's"); process.exit(2); }
const token = process.env.BATON_TEST_TOKEN || "";
const chrome = process.env.CHROME || `${process.env.HOME}/.cache/ms-playwright/chromium-1234/chrome-linux64/chrome`;
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-usage-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, "--hide-scrollbars", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {}; const errors = [];
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params})); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 300) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined ? "  · " + info : ""}`); };

try {
  mkdirSync(out, {recursive: true});
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise(r => ws.onopen = r);
  ws.onmessage = m => { const d = JSON.parse(m.data);
    if (d.method === "Runtime.exceptionThrown") errors.push((d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text || "").slice(0, 300));
    if (d.id && pend[d.id]) { d.error ? pend[d.id].rej(new Error(d.error.message)) : pend[d.id].res(d.result); delete pend[d.id]; } };
  await cdp("Page.enable"); await cdp("Runtime.enable");
  const go = async url => { await cdp("Page.navigate", {url}); await sleep(1200); await until("document.readyState === 'complete'", 30000); };
  if (token) await go(`${base}/?t=${encodeURIComponent(token)}`);

  for (const [name, w, h, mobile] of [["desktop", 1440, 900, false], ["360", 360, 780, true]]) {
    await cdp("Emulation.setDeviceMetricsOverride", {width: w, height: h, deviceScaleFactor: mobile ? 2 : 1, mobile});
    await go(`${base}/`);
    await ev(`localStorage.setItem("baton.usage.open", JSON.stringify(["model","acct","project","day","session"])); true`);
    await go(`${base}/`);
    await until("typeof setMode === 'function' && !!document.querySelector('#ovw')", 20000);
    await ev("setMode('overview'); true");
    await until("!!document.querySelector('#ovw details.ubd')", 30000);
    const r = await ev(`(() => { const o = document.querySelector('#ovw');
      return {kpis: [...o.querySelectorAll('.kpi')].filter(k => /spend/.test(k.textContent)).map(k => k.querySelector('.v').textContent + ' ' + k.querySelector('.l').textContent),
        meters: o.querySelectorAll('.ulim .acct').length, accts: (USAGE.limits || []).length,
        details: [...o.querySelectorAll('details.ubd')].map(d => d.dataset.uk + (d.open ? ':open' : '')),
        days: o.querySelectorAll('.uspark i').length, sessions: o.querySelectorAll('details[data-uk=session] tr').length - 1,
        noHourly: /no hourly limit/.test(o.textContent), prices: /prices as of \\d{4}-\\d{2}-\\d{2}/.test(o.textContent),
        overflow: document.documentElement.scrollWidth - innerWidth, height: o.scrollHeight,
        // the usage section: nothing reaches past its right edge, except inside a table's own horizontal scroller
        secOverflow: (() => { const sec = o.querySelector('#usage'), R = sec.getBoundingClientRect().right;
          return Math.max(0, ...[...sec.querySelectorAll('*')].filter(x => !x.closest('.uscroll') || x.classList.contains('uscroll')).map(x => Math.round(x.getBoundingClientRect().right - R))); })(),
        tableOverflow: Math.max(0, ...[...o.querySelectorAll('#usage .uscroll')].map(x => x.scrollWidth - x.clientWidth)),
        wide: [...o.querySelectorAll('#usage .uscroll')].filter(x => x.scrollWidth > x.clientWidth).map(x => x.closest('details').dataset.uk + ' ' + (x.scrollWidth - x.clientWidth) + 'px').join(', ')}; })()`);
    console.log(`[${name}]`);
    check("headline: today, 7 days, all time", r.kpis.length === 3, r.kpis.join(" | "));
    check("limit meters: every account + the total", r.meters === r.accts + 1 && r.accts > 0, `${r.meters} cards for ${r.accts} accounts`);
    check("breakdowns open: model, account, project, day, session", r.details.join() === "model:open,acct:open,project:open,day:open,session:open", r.details.join());
    check("30 day bars", r.days === 30, r.days);
    check("top 20 sessions", r.sessions === 20, r.sessions);
    check("says there is no hourly limit", r.noHourly);
    check("dated price table", r.prices);
    check("no horizontal overflow: page and usage section", r.overflow <= 0 && r.secOverflow <= 0, `page ${r.overflow}px, section ${r.secOverflow}px`);
    check("usage tables fit without sideways scrolling", r.tableOverflow <= 0, r.wide || "0px");
    // full overview in one picture: make the viewport as tall as the overview's content
    const top = await ev("document.querySelector('#ovw').getBoundingClientRect().top");
    await cdp("Emulation.setDeviceMetricsOverride", {width: w, height: Math.ceil(top + r.height + 20), deviceScaleFactor: mobile ? 2 : 1, mobile});
    await sleep(800);
    const shot = await cdp("Page.captureScreenshot", {format: "png"});
    writeFileSync(join(out, `usage-${name}.png`), Buffer.from(shot.data, "base64"));
    const y = await ev("document.querySelector('#usage').getBoundingClientRect().top + scrollY");
    const top2 = await cdp("Page.captureScreenshot", {format: "png", clip: {x: 0, y, width: w, height: mobile ? 1500 : 900, scale: 1}});
    writeFileSync(join(out, `usage-${name}-top.png`), Buffer.from(top2.data, "base64"));
    // collapse one breakdown: it stays collapsed across re-renders
    await ev("document.querySelector('details[data-uk=session]').open = false; true"); await sleep(300); await ev("renderOverview(); true");
    check("a collapsed breakdown stays collapsed", await ev("!document.querySelector('details[data-uk=session]').open"));
  }
  check("no page exceptions", !errors.length, errors.join(" / "));
} catch (e) { ok = false; console.log("FAIL  " + (e.stack || e)); }
finally { try { ws?.close(); } catch {} proc.kill(); await sleep(300); rmSync(prof, {recursive: true, force: true}); }
console.log(ok ? "\nall passed" : "\nFAILED");
process.exit(ok ? 0 : 1);
