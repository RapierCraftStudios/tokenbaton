// baton trackers in a real browser, against a TEST instance only (never :7461/:7465 or live).
//   BATON_TEST_TOKEN=<sign-in token> node tests/trackers-e2e.mjs http://100.105.62.23:<test port> [shots dir]
// Seed the instance first with tests/trackers-seed (sample trackers k1..k5 and a timer watch linked to k1).
// Headless Chromium driven over the DevTools protocol: desktop and 360 px phone widths, expand/collapse, the done fold,
// stop tracking, and baton's own update when the linked watch fires. Screenshots go to the shots dir.
import {spawn} from "node:child_process";
import {mkdtempSync, mkdirSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2], shots = process.argv[3] || "trackers-shots";
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton"); process.exit(2); }
const token = process.env.BATON_TEST_TOKEN || "";
const chrome = process.env.CHROME || `${process.env.HOME}/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome`;
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-trk-e2e-"));
mkdirSync(shots, {recursive: true});
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", "--no-sandbox", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--hide-scrollbars", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params})); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 400) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info ? "  · " + info : ""}`); };
const size = (w, h, mobile) => cdp("Emulation.setDeviceMetricsOverride", {width: w, height: h, deviceScaleFactor: mobile ? 2 : 1, mobile: !!mobile});
const shot = async (name, clip) => { const r = await cdp("Page.captureScreenshot", {format: "png", ...(clip ? {clip: {...clip, scale: 1}} : {})}); writeFileSync(join(shots, name + ".png"), Buffer.from(r.data, "base64")); console.log("   shot", name); };
const rect = sel => ev(`(() => { const r = document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect(); return {x: r.x, y: r.y, width: r.width, height: r.height}; })()`);

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise(r => ws.addEventListener("open", r));
  ws.addEventListener("message", m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej(new Error(j.error.message)) : pend[j.id].res(j.result)); delete pend[j.id]; } });
  await cdp("Page.enable"); await cdp("Runtime.enable");
  await cdp("Emulation.setEmulatedMedia", {features: [{name: "prefers-color-scheme", value: "dark"}]});
  await size(1440, 900);
  await cdp("Page.navigate", {url: base.replace(/\/$/, "") + "/" + (token ? "?t=" + token : "")});
  await until(`typeof D === "object" && Array.isArray(D.trackers)`, 20000);
  await ev(`api("/api/topic", {op: "old", on: true}).then(() => poll()), 1`); await until(`oldV()`, 8000);     // hidden unless asked for
  await ev(`window.confirm = () => true; localStorage.setItem("baton.tkopen", "true"); 1`);
  await ev(`WAIT.stat = true; COP.open || document.querySelector("#copbtn").click(); statDraw(); copWaitSync(); 1`);   // copilot mode: the status line, open
  await until(`document.querySelectorAll("#coptrack .tk").length > 0`, 10000);

  // ── desktop ──
  const rows = await ev(`[...document.querySelectorAll("#coptrack .trlist > .tk")].map(r => r.dataset.tk)`);
  check("one row per open or recently done tracker, blocked first", JSON.stringify(rows) === JSON.stringify(["k2", "k3", "k1", "k4"]), rows.join(","));
  check("strip sits above Task results and goals", await ev(`(() => { const c = [...document.querySelectorAll("#cop [id]")].map(e => e.id); return c.indexOf("coptrack") < c.indexOf("copgoals") && c.indexOf("coptrack") < c.indexOf("coptasks"); })()`));
  const k1 = await ev(`(() => { const r = document.querySelector('[data-tk="k1"]'); return {cur: r.querySelector(".tks i.cur")?.textContent, past: r.querySelectorAll(".tks i.past").length,
      st: r.querySelector(".tkst").textContent, eta: r.querySelector(".tkh small")?.textContent || "", upd: r.querySelector(".tkn").textContent,
      color: getComputedStyle(r).borderLeftColor, curColor: getComputedStyle(r.querySelector(".tks i.cur")).borderTopColor}; })()`);
  check("stepper highlights the current stage", k1.cur === "deploy" && k1.past === 3, JSON.stringify(k1));
  check("status, ETA and 'updated N ago' shown", k1.st === "on track" && /^ETA \d\d:\d\d/.test(k1.eta) && /updated 4m ago/.test(k1.upd), `${k1.eta} | ${k1.upd}`);
  const c2 = await ev(`getComputedStyle(document.querySelector('[data-tk="k2"]')).borderLeftColor`);
  check("status colour differs for blocked", c2 !== k1.color, `${c2} vs ${k1.color}`);
  check("done within the hour fades", +(await ev(`getComputedStyle(document.querySelector('[data-tk="k4"]')).opacity`)) < 0.95);
  check("older done tracker is folded under 'done'", await ev(`document.querySelector("[data-tkdone]")?.textContent.includes("done · 1") && !document.querySelector('[data-tk="k5"]')`));
  await shot("desktop-strip", {...(await rect("#cop")), height: Math.min(560, (await rect("#cop")).height)});

  await ev(`document.querySelector('[data-tk="k1"] .tkh').click(); 1`);
  await until(`document.querySelector('[data-tk="k1"].open .tkhist')`, 3000);
  const body = await ev(`(() => { const b = document.querySelector('[data-tk="k1"] .tkb'); return {links: [...b.querySelectorAll(".tkl a")].map(a => a.textContent.trim() + " " + a.href), chips: [...b.querySelectorAll(".tkl span")].map(s => s.textContent), hist: b.querySelectorAll(".tkhist > div").length}; })()`);
  check("expanded row shows PR and run links", body.links.some(l => /PR alterlab#44037 https:\/\/github.com\/.*\/pull\/44037/.test(l)) && body.links.some(l => /run alterlab#48571821198/.test(l)), body.links.join(" | "));
  check("expanded row shows linked session, task and watch", body.chips.some(c => c.startsWith("%38")) && body.chips.some(c => c.startsWith("task t12")) && body.chips.some(c => /^watch w\d+/.test(c)), body.chips.join(" | "));
  check("history listed", body.hist >= 2, String(body.hist));
  await shot("desktop-expanded", {...(await rect("#cop")), height: Math.min(700, (await rect("#cop")).height)});
  await ev(`document.querySelector("[data-tkdone]").click(); 1`);
  check("'done' fold opens to the older ones", !!(await until(`document.querySelector('[data-tk="k5"]')`, 3000)));
  await ev(`document.querySelector("[data-tkdone]").click(); document.querySelector('[data-tk="k1"] .tkh').click(); 1`);

  // ── phone, 360 px ──
  await size(360, 780, true);
  await sleep(600); await ev(`bsOpen("status"), 1`); await sleep(300);   // a phone: the status sheet
  const ov = await ev(`(() => { const el = document.querySelector("#coptrack"); const bad = [...el.querySelectorAll("*")].filter(e => e.getBoundingClientRect().right > innerWidth + 0.5).map(e => e.className); return {w: el.getBoundingClientRect().width, sw: el.scrollWidth, cw: el.clientWidth, bad: bad.slice(0, 5)}; })()`);
  check("360 px: no horizontal overflow", ov.sw <= ov.cw + 1 && !ov.bad.length && ov.w <= 360, JSON.stringify(ov));
  const cur360 = await ev(`(() => { const i = document.querySelector('[data-tk="k1"] .tks i.cur'); return i.scrollWidth <= i.clientWidth + 1; })()`);
  check("360 px: current stage name not cut", cur360);
  await shot("mobile-360");
  await ev(`document.querySelector('[data-tk="k2"] .tkh').click(); 1`); await sleep(300);
  await shot("mobile-360-expanded");
  await ev(`document.querySelector('[data-tk="k2"] .tkh').click(); 1`);

  // ── collapse: on a desktop; a phone's status sheet always shows the list (06079c0) ──
  await ev(`document.querySelector("[data-tkfold]")?.click(); 1`);
  check("360 px: the list stays open", await ev(`!!document.querySelector("#coptrack .tk")`));
  await size(1440, 900);
  await until(`!narrow() && document.querySelector("#coptrack .tk")`, 3000);
  await ev(`document.querySelector("[data-tkfold]").click(); 1`);
  check("collapses to one bar with the counts", await ev(`!document.querySelector("#coptrack .tk") && /3/.test(document.querySelector("#coptrack .trn").textContent) && /1 blocked/.test(document.querySelector("#coptrack").textContent)`));
  await shot("desktop-collapsed", {...(await rect("#cop")), height: 200});
  await ev(`document.querySelector("[data-tkfold]").click(); 1`);
  check("and opens again", await ev(`!!document.querySelector("#coptrack .tk")`));

  // ── live: the linked timer watch fires in the server, baton updates k1 by itself ──
  const live = await until(`(() => { const k = (D.trackers || []).find(k => k.id === "k1"); return k && k.upd_by === "baton" && /watch w[0-9]+ (info|success)/.test(k.note) ? k.note : null; })()`, 120000, 1000).catch(() => null);
  check("linked watch fired: baton updated the tracker by itself", !!live, live || "");
  check("row shows 'by baton'", live && await until(`/by baton/.test(document.querySelector('[data-tk="k1"] .tkn').textContent)`, 8000).catch(() => false));
  await shot("desktop-live-update", {...(await rect("#cop")), height: Math.min(560, (await rect("#cop")).height)});

  // ── stop tracking ──
  await ev(`document.querySelector('[data-tk="k3"] .tkh').click(); 1`);
  await until(`document.querySelector('[data-tk="k3"] [data-tkx]')`, 3000);
  await ev(`document.querySelector('[data-tk="k3"] [data-tkx]').click(); 1`);
  check("stop tracking removes it on the server", await until(`fetch("/api/sessions").then(r => r.json()).then(j => !j.trackers.some(k => k.id === "k3"))`, 8000).catch(() => false));
} catch (e) {
  ok = false; console.log("FAIL  " + e.message);
} finally {
  try { ws?.close(); } catch (e) {}
  proc.kill(); await sleep(300); rmSync(prof, {recursive: true, force: true, maxRetries: 10, retryDelay: 200});
}
console.log(ok ? "\nALL PASS" : "\nSOME FAILED");
process.exit(ok ? 0 : 1);
