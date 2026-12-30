// the perf readout in a real browser, against a TEST instance only. Run by tests/perfwatch/e2e.sh:
//   node tests/perfwatch/e2e.mjs http://<host>:<port>/?t=<token>
// Screenshots go to stdout as "SHOT <name> <base64>" lines (the script runs on the test runner; e2e.sh writes them here).
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2];
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton"); process.exit(2); }
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-perf-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn("nice", ["-n19", chrome, "--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1500,950", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params}));
  setTimeout(() => { if (pend[id]) { delete pend[id]; rej(new Error("no answer to " + method)); } }, 30000); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 250) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 400) : ""}`); };
async function shot(name, clip) { const {data} = await cdp("Page.captureScreenshot", {format: "png", ...(clip ? {clip: {...clip, scale: 1}} : {})}); console.log(`SHOT ${name} ${data}`); }

try {
  let tgt;
  for (let i = 0; i < 60 && !tgt; i++) { await sleep(250); tgt = await fetch(`http://127.0.0.1:${port}/json`).then(r => r.json()).then(l => l.find(t => t.type === "page")).catch(() => null); }
  ws = new WebSocket(tgt.webSocketDebuggerUrl);
  await new Promise(r => ws.onopen = r);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { const p = pend[j.id]; delete pend[j.id]; j.error ? p.rej(new Error(j.error.message)) : p.res(j.result); } };
  await cdp("Page.enable"); await cdp("Runtime.enable");
  await cdp("Page.navigate", {url: base});
  // the readout is about the last minute, and a new instance's first request waits for its first scan (seconds on a busy
  // machine: rightly amber). Quiet starts once that request is over a minute old; then nothing slow may be left.
  const first = await until(`PF.r && PF.r.starts.up`, 20000), wait = Math.max(0, 65 - (first - +(process.env.ANSWERED_UP || 0)));
  await sleep(wait * 1000); await ev(`pfPoll()`); await sleep(2500); await ev(`pfPoll()`);
  console.log("   last minute, once quiet: " + JSON.stringify(await ev(`PF.r.recent.sessions`)) + ", load " + await ev(`PF.r.load[0]`));
  const txt = await until(`(() => { const t = document.querySelector("#perfro")?.textContent || ""; return /^sessions .+ · p95 .+ · load \\d+$/.test(t) && t; })()`, 20000);
  check("the readout is drawn", !!txt, txt);
  const hid = await ev(`(() => { const r = document.querySelector("#perfro").getBoundingClientRect(); return r.width === 0; })()`);
  check("while fine, the readout stays out of the top bar (it is under More)", hid);
  const cls0 = await ev(`document.querySelector("#perfro").className`);
  check("not amber or red on a quiet test instance", !/amber|red/.test(cls0), cls0);
  await ev(`hmOpen(true), 1`); await sleep(100);
  const mtxt = await ev(`document.querySelector("#hmspeed").textContent`);
  check("More shows the same readout", mtxt === txt, {mtxt, txt});
  await ev(`hmOpen(false), 1`);
  await shot("readout-ok", {x: 0, y: 0, width: 1500, height: 60});

  // a slow /api/sessions: 450 ms each, a few polls' worth
  await ev(`fetch("/api/perf?delay=0.45", {cache: "no-store"}).then(r => r.ok)`);
  const t0 = Date.now();
  await ev(`(async () => { for (let i = 0; i < 6; i++) await fetch("/api/sessions?e2e=" + i, {cache: "no-store"}); return 1; })()`);
  await ev(`pfPoll()`);
  const amber = await until(`document.querySelector("#perfro").classList.contains("amber") && document.querySelector("#perfro").textContent`, 20000).catch(() => "");
  check(`it turns amber under a slow /api/sessions (in ${((Date.now() - t0) / 1000).toFixed(1)} s)`, !!amber, amber);
  const p95 = await ev(`PF.r.recent.sessions.p95`);
  check("the server's 1-min p95 is over the 200 ms budget", p95 > 200, p95);
  check("the readout says so", /p95 [\d.]+ (ms|s)/.test(amber) && !/p95 [0-9]{1,2} ms/.test(amber), amber);
  check("the title explains it", /budget 200 ms/.test(await ev(`document.querySelector("#perfro").title`)));
  check("when slow, the readout is visible in the top bar", await ev(`(() => { const r = document.querySelector("#perfro").getBoundingClientRect(); return r.width > 40 && r.height > 10 && r.top < 60; })()`));
  await shot("readout-amber", {x: 0, y: 0, width: 1500, height: 60});

  // the panel: sparklines per endpoint, the phases of /api/sessions, the page's own numbers
  await ev(`document.querySelector("#perfro").click(), 1`);
  await until(`document.querySelector("#perfp .pft")`, 10000);
  const rows = await ev(`[...document.querySelectorAll("#perfp .pft td:first-child")].map(td => td.textContent.trim())`);
  check("the panel lists /api/sessions with its snapshot and build phases", rows.includes("/api/sessions · serve") && rows.some(r => /snapshot/.test(r)) && rows.some(r => /build/.test(r)), rows);
  check("the panel has the page's own numbers", ["poll round-trip", "click → feedback", "keystroke → screen"].every(k => rows.includes(k)) && rows.some(r => /^long tasks/.test(r)), rows);
  // each row by itself; only a slow client's has none (it lists who was slow to take replies in, /api/perf keeps no series for it)
  const bare = await ev(`[...document.querySelectorAll("#perfp .pft tbody tr")].filter(r => !r.querySelector("svg.pfsp")).map(r => r.cells[0].textContent.trim())`);
  check("every row has a sparkline", rows.length > 0 && bare.every(n => /^slow client /.test(n)), bare);
  const over = await ev(`document.querySelectorAll("#perfp svg.pfsp rect.ov").length`);
  check("over-budget bars are marked", over > 0, over);
  const rtt = await ev(`PF.rtt.length`);
  check("poll round-trips are measured", rtt >= 6, rtt);
  const k = await ev(`document.querySelector("#perfp .pfk").textContent`);
  check("the panel shows load, uptime, starts, sessions and test instances", /load .* on \d+ threads/.test(k) && /up .* start/.test(k) && /test instances \d+/.test(k), k);
  const pr = await ev(`(() => { const r = document.querySelector("#perfp").getBoundingClientRect(); return {x: Math.max(0, r.left - 10), y: 0, width: Math.min(1500, r.width + 20), height: Math.min(950, r.bottom + 10)}; })()`);
  await shot("panel", pr);
  await ev(`document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape"})), 1`);
  check("Escape closes the panel", await until(`!document.querySelector("#perfp")`, 3000).catch(() => false));
} catch (e) { ok = false; console.log("FAIL  " + e.message); }
finally {
  await ev(`fetch("/api/perf?delay=0", {cache: "no-store"}).then(r => r.ok)`).catch(() => {});
  try { ws?.close(); } catch {}
  proc.kill("SIGKILL"); await sleep(300); rmSync(prof, {recursive: true, force: true});
}
console.log(ok ? "perfwatch page: all passed" : "perfwatch page: failures");
process.exit(ok ? 0 : 1);
