// The header's counts in a real browser, against a TEST instance only. Run by tests/counts/e2e.sh:
//   node tests/counts/e2e.mjs http://<host>:<port>/?t=<token>
// 1. the header matches the instance's own /api/sessions (archived left out)
// 2. a poll answering the fixture (tests/counts/sessions.json: every state, archived ones too) shows 2 need you,
//    3 your move, 1 working, 4 running jobs; a later poll with changed states updates them on its own
// 3. no extra requests: drawing the header asks nothing, and a poll window makes only the /api/sessions polls
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {dirname, join} from "node:path";
import {fileURLToPath} from "node:url";

const base = process.argv[2];
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton (:7461/:7465)"); process.exit(2); }
const HERE = dirname(fileURLToPath(import.meta.url));
const FIX = JSON.parse(readFileSync(join(HERE, "sessions.json"), "utf8")).sessions;
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-counts-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1800,950", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params}));
  setTimeout(() => { if (pend[id]) { delete pend[id]; rej(new Error("no answer to " + method)); } }, 30000); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 150) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 500) : ""}`); };
// what More shows: state of each count's dot → its number, and the labels
const HEAD = `Object.fromEntries([...document.querySelectorAll("#counts .cnt")].map(e => [e.querySelector(".d").classList[1], +e.querySelector("b").textContent]))`;
const LABELS = `[...document.querySelectorAll("#counts .cnt .cl")].map(e => e.textContent.trim())`;
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const want = S => Object.fromEntries(["ask", "idle", "busy", "job"].map(st => [st, S.filter(s => !s.archived && s.state === st).length]));

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej : pend[j.id].res)(j.result || j.error); delete pend[j.id]; } };
  await new Promise(r => ws.onopen = r);
  await cdp("Page.enable"); await cdp("Runtime.enable");
  await cdp("Page.navigate", {url: base});
  await until(`typeof D === "object" && !!D.sessions && booted`, 20000, 250); await sleep(300);
  await ev(`hmOpen(true), 1`); await sleep(100);       // the counts live under the header's More menu (2026-12-13), drawn while it is open

  // 1. against the instance's own sessions
  const real = await ev(`fetch("/api/sessions", {cache: "no-cache"}).then(r => r.json()).then(j => j.sessions)`);
  check("More shows four counts: need you, your move, working, running jobs", same(await ev(LABELS), ["need you", "your move", "working", "running jobs"]), await ev(LABELS));
  check(`More matches this instance's /api/sessions (${real.length} sessions, archived left out)`, same(await ev(HEAD), want(real)), {head: await ev(HEAD), want: want(real)});

  // 2. polls answer the fixture: the real reply with its sessions swapped, so everything else on the page is as served
  // (asked for whole, as an answer without versions; no socket, which would push the real sessions over the fixture)
  await ev(`ttyOpen = () => {}, TTY.ws?.close(), 1`);
  await ev(`(() => { window.__fix = ${JSON.stringify(FIX)}; window.__req = []; const real = window.fetch;
    window.fetch = (u, o) => { const url = String(u?.url || u); window.__req.push(url);
      if (url.startsWith("/api/sessions") && window.__fix) return real("/api/sessions", o).then(async r => { const j = JSON.parse(await r.text()); j.sessions = window.__fix;
        return new Response(JSON.stringify(j), {status: 200, headers: {"Content-Type": "application/json", Date: r.headers.get("Date") || new Date().toUTCString()}}); });
      return real(u, o); }; return true; })()`);
  const W1 = {ask: 2, idle: 3, busy: 1, job: 4};
  check("the fixture's own expectation", same(want(FIX), W1), want(FIX));
  const t0 = Date.now();
  await until(`JSON.stringify(${HEAD}) === ${JSON.stringify(JSON.stringify(W1))}`, 8000, 100).catch(() => null);
  check("a poll of every state + archived shows 2 need you · 3 your move · 1 working · 4 running jobs", same(await ev(HEAD), W1), await ev(HEAD));
  console.log(`      (on screen ${Date.now() - t0} ms after the fixture was served; routine poll every 2.5 s)`);
  check("the running-jobs dot is its own icon (a ring, not the working dot)", await ev(`(() => { const c = getComputedStyle(document.querySelector("#counts .d.job")), b = getComputedStyle(document.querySelector("#counts .d.busy"));
    return c.backgroundImage === "none" && c.backgroundColor !== b.backgroundColor && c.boxShadow.includes("inset") && c.animationName === "none" && [..."0123"].map(n => { document.documentElement.dataset.beat = n; return getComputedStyle(document.querySelector("#counts .d.job")).transform; }).every((t, i, l) => l.indexOf(t) === i); })()`));
  if (process.env.SHOT) { const r = await ev(`(() => { const b = document.querySelector("#counts").getBoundingClientRect(); return {x: b.x - 4, y: b.y - 4, width: b.width + 8, height: b.height + 8, scale: 2}; })()`);
    writeFileSync(process.env.SHOT, Buffer.from((await cdp("Page.captureScreenshot", {format: "png", clip: r})).data, "base64")); }

  // the owner's case: every live session waiting on its own job
  await ev(`window.__fix = window.__fix.map(s => s.archived ? s : {...s, state: s.state === "gone" ? "gone" : "job"}); true`);
  const W2 = {ask: 0, idle: 0, busy: 0, job: 10};
  await until(`JSON.stringify(${HEAD}) === ${JSON.stringify(JSON.stringify(W2))}`, 8000, 100).catch(() => null);
  check("every live session waiting on its job: 0 · 0 · 0 · 10 running jobs (not all zeros)", same(await ev(HEAD), W2), await ev(HEAD));

  // archiving and state changes land on the next poll with nothing else asked for
  await ev(`window.__fix = ${JSON.stringify(FIX)}.map((s, i) => s.id === "%1" ? {...s, archived: true} : s.id === "%7" ? {...s, state: "busy"} : s); window.__req = []; true`);
  const W3 = {ask: 1, idle: 3, busy: 2, job: 3}, t1 = Date.now();
  await until(`JSON.stringify(${HEAD}) === ${JSON.stringify(JSON.stringify(W3))}`, 8000, 100).catch(() => null);
  check("an archived session and a job that went back to work update on the next poll (1 · 3 · 2 · 3)", same(await ev(HEAD), W3), await ev(HEAD));
  await sleep(Math.max(0, 7500 - (Date.now() - t1)));
  const req = await ev(`window.__req`), polls = req.filter(u => u.startsWith("/api/sessions")).length, other = req.filter(u => !u.startsWith("/api/sessions") && !u.startsWith("/api/perf"));   // the perf readout polls on its own
  check(`a 7.5 s window makes at most the routine polls (changes are pushed) (${polls} /api/sessions, nothing else but the perf readout)`, polls <= 4 && !other.length, {polls, other});
  const draw = await ev(`(() => { window.__req = []; const t = performance.now(); for (let i = 0; i < 50; i++) renderTop(); return {ms: (performance.now() - t) / 50, req: window.__req.length}; })()`);
  check(`drawing the header asks for nothing and costs ${draw.ms.toFixed(2)} ms (< 2 ms)`, draw.req === 0 && draw.ms < 2, draw);
} catch (e) { ok = false; console.log("FAIL  " + e.message); }
finally { try { ws?.close(); } catch (e) {} proc.kill("SIGKILL"); await sleep(300); rmSync(prof, {recursive: true, force: true}); }
console.log(ok ? "\ncounts e2e: all passed" : "\ncounts e2e: failed"); process.exit(ok ? 0 : 1);
