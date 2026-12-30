// a copilot reply that loses its stream mid-way recovers on its own, on the phone layout (390x844, touch) and on desktop.
// Against a TEST instance only (TOKENBATON_COP_FAKE=tests/stream/fake-claude.py, FAKE_DELAY set: an ~10 s reply).
// The browser reaches it through a TCP proxy of this script's own on 127.0.0.1:<same port>, so the network can really be
// cut (every socket destroyed, new ones refused: a phone that changed network or slept) or frozen (sockets kept open
// but silent: a socket that died without saying so). "Hidden" is the page's visibility, as a locked screen or another app.
//   BATON_TEST_TOKEN=<token> MODE=after|before node tests/copresume/page.mjs http://100.105.62.23:<port>
// MODE=before: only reports what the old page does when the stream drops (the bug), no checks.
import {spawn} from "node:child_process";
import {mkdtempSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
import net from "node:net";

const base = (process.argv[2] || "").replace(/\/$/, ""), MODE = process.env.MODE || "after";
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton"); process.exit(2); }
const U = new URL(base), PORT = +U.port, token = process.env.BATON_TEST_TOKEN || "";
const chrome = process.env.CHROME || "/opt/google/chrome/chrome";
const sleep = ms => new Promise(r => setTimeout(r, ms));

// the network between the page and baton
const NET = {mode: "up", socks: new Set(), hole: 0};      // hole: so many catch-up requests are taken and never answered
const px = net.createServer(c => {
  if (NET.mode === "down") return c.destroy();
  const u = net.connect(PORT, U.hostname); const pair = {c, u, frozen: false}; NET.socks.add(pair);
  const fwd = (a, b) => a.on("data", d => { if (!pair.frozen && NET.mode !== "down") b.write(d); });
  c.on("data", d => { if (NET.hole && d.includes("GET /api/copilot/run")) { NET.hole--; pair.frozen = true; } });
  fwd(c, u); fwd(u, c);
  const end = () => { NET.socks.delete(pair); c.destroy(); u.destroy(); };
  c.on("close", end); u.on("close", end); c.on("error", end); u.on("error", end);
});
await new Promise((res, rej) => { px.once("error", rej); px.listen(PORT, "127.0.0.1", res); });
const cut = () => { NET.mode = "down"; for (const p of [...NET.socks]) { p.c.destroy(); p.u.destroy(); } };
const freeze = () => { for (const p of NET.socks) p.frozen = true; };      // open, silent, for good
const up = () => { NET.mode = "up"; };
const PAGE = `http://127.0.0.1:${PORT}`;

const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-copresume-"));
const cport = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", "--no-sandbox", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${cport}`, "--hide-scrollbars", "about:blank"], {stdio: "ignore"});
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params})); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 100) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info ? "  · " + info : ""}`); };
const hide = on => ev(`window.__hid = ${on}; document.dispatchEvent(new Event("visibilitychange")); 1`);
const offline = on => cdp("Network.emulateNetworkConditions", {offline: on, latency: 0, downloadThroughput: -1, uploadThroughput: -1});
const LAST = `[...COP.items].reverse().find(it => it.k === "ai")`;
const state = () => ev(`(() => { const a = ${LAST}; const node = document.querySelector("#coplog").children[COP.items.indexOf(a)];
  return {t: a.t, len: a.t.length, live: !!a.live, err: a.err || "", status: a.status || "", busy: COP.busy, cards: (a.acts || []).length,
    shown: node ? node.textContent : "", es: LIVE.es ? LIVE.es.readyState : -1}; })()`);
const turnsOf = async msg => (await ev(`fetch("/api/copilot/history").then(r => r.json())`)).items.filter(i => i.k === "you" && i.t.includes(msg)).length;
async function finish(label, ms = 40000) {
  const end = Date.now() + ms; let s;
  while (Date.now() < end) { s = await state(); if (!s.busy && !s.live) return s; await sleep(150); }
  throw new Error(label + ": the reply never finished: " + JSON.stringify(s) + runs() + "; " + await ev(`JSON.stringify({hidden: document.hidden, online: navigator.onLine})`));
}
const RUNS = new Map(), runs = () => "; asked: " + JSON.stringify([...RUNS.values()].slice(-5));     // each catch-up request and what became of it
const RAW = /input stream|network error|Failed to fetch|NetworkError|TypeError|Load failed/i;

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${cport}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise(r => ws.addEventListener("open", r));
  ws.addEventListener("message", m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej(new Error(j.error.message)) : pend[j.id].res(j.result)); delete pend[j.id]; } });
  ws.addEventListener("message", m => { const {method, params: q} = JSON.parse(m.data), r = q && RUNS.get(q.requestId);
    if (method === "Network.requestWillBeSent" && q.request.url.includes("/api/copilot/run")) RUNS.set(q.requestId, {at: new Date().toISOString().slice(14, 23), after: q.request.url.split("after=")[1], is: "no answer"});
    else if (r && method === "Network.responseReceived") r.is = q.response.status, r.got = new Date().toISOString().slice(14, 23);
    else if (r && method === "Network.dataReceived") r.bytes = (r.bytes || 0) + q.dataLength;
    else if (r && method === "Network.loadingFailed") r.is = q.errorText; });
  await cdp("Page.enable"); await cdp("Runtime.enable"); await cdp("Network.enable");
  await cdp("Page.addScriptToEvaluateOnNewDocument", {source: `window.__hid = false;
    Object.defineProperty(Document.prototype, "hidden", {configurable: true, get() { return !!window.__hid; }});
    Object.defineProperty(Document.prototype, "visibilityState", {configurable: true, get() { return window.__hid ? "hidden" : "visible"; }});`});
  const open = async (w, h, mobile) => {
    await cdp("Emulation.setDeviceMetricsOverride", {width: w, height: h, deviceScaleFactor: mobile ? 2 : 1, mobile});
    await cdp("Emulation.setTouchEmulationEnabled", {enabled: mobile});
    await cdp("Page.navigate", {url: PAGE + "/" + (token ? "?t=" + token : "")});
    await until(`typeof D === "object" && typeof COP === "object"`, 20000);
    await ev(`COP.open || document.querySelector("#copbtn").click(); 1`);
    await until(`Array.isArray(COP.items) && !COP.loading && LIVE.es && LIVE.es.readyState === 1`, 15000);
  };
  await open(390, 844, true);
  check("phone layout (390 px): phone() is on", await ev(`phone()`));

  if (MODE === "before") {           // the bug, as the old page has it
    await ev(`copSend("resume test before"); 1`);
    await until(`${LAST}.t.length > 40`, 15000);
    await hide(true); cut(); await offline(true); await sleep(3000);
    await offline(false); up(); await hide(false); await sleep(12000);
    const s = await state();
    console.log("BEFORE: after a drop mid-reply: err=" + JSON.stringify(s.err) + " live=" + s.live + " busy=" + s.busy + " text " + s.len + " chars, cards " + s.cards);
    throw null;
  }

  // 0. a clean turn: the whole reply, to compare the others with
  await ev(`copSend("resume test clean"); 1`);
  const clean = await finish("clean");
  check("clean turn: whole reply, a card, no error", clean.len > 200 && clean.cards === 1 && !clean.err, `${clean.len} chars`);
  const FULL = clean.t;

  // 1. screen locked and the network gone mid-reply, back while the turn still runs
  await ev(`copSend("resume test drop"); 1`);
  await until(`${LAST}.t.length > 40`, 15000);
  const at1 = (await state()).len;
  await hide(true); cut(); await offline(true);
  await sleep(1500);
  const mid = await state();
  check("drop: no raw browser error while away", !RAW.test(mid.err + mid.shown), JSON.stringify(mid.err || mid.status));
  check("drop: the reply waits (still live), not ended", mid.live && mid.busy, JSON.stringify({live: mid.live, busy: mid.busy, err: mid.err}));
  await sleep(2000);
  await offline(false); up(); await hide(false);
  const t1 = Date.now();
  await until(`${LAST}.t.length > ${mid.len + 5}`, 8000).catch(() => null);
  const caught = Date.now() - t1;
  const r1 = await finish("drop");
  check("drop: caught up when back (text grows again within 3 s)", caught < 3000, `${caught} ms; cut at ${at1} chars`);
  check("drop: the whole reply, same as a clean turn, its card", r1.t === FULL && r1.cards === 1, `${r1.len}/${FULL.length} chars, ${r1.cards} card(s)`);
  check("drop: no error shown, never the browser's text", !r1.err && !RAW.test(r1.shown), JSON.stringify(r1.err));
  check("drop: the turn ran once on the server", await turnsOf("resume test drop") <= 1 && (await ev(`fetch("/api/copilot/history").then(r => r.json())`)).run === undefined);

  // 2. away for longer than the reply: it finished on the server meanwhile, the page gets the rest at once
  await ev(`copSend("resume test long"); 1`);
  await until(`${LAST}.t.length > 30`, 15000);
  await hide(true); cut(); await offline(true);
  await sleep(14000);
  await offline(false); up(); await hide(false);
  const t2 = Date.now(); const r2 = await finish("long", 10000);
  check("away past the end: whole reply within 2 s of coming back", r2.t === FULL && r2.cards === 1 && !r2.err && Date.now() - t2 < 2000, `${Date.now() - t2} ms, ${r2.len} chars, err ${JSON.stringify(r2.err)}` + runs());
  check("away past the end: the live feed (EventSource) is open again", (await until(`LIVE.es && LIVE.es.readyState === 1`, 6000).catch(() => false)) === true);

  // 3. a socket that dies silently (frozen phone): nothing errors; back in view, the page drops it and catches up
  await ev(`copSend("resume test frozen"); 1`);
  await until(`${LAST}.t.length > 40`, 15000);
  // every connection the browser keeps is one that dies: asking again must get past them all
  await ev(`Promise.all([...Array(6)].map(() => fetch("/api/copilot/history").then(r => r.text()))).then(() => 1)`);
  await hide(true); freeze(); await sleep(4500); await hide(false);
  const l3 = (await state()).len, t3 = Date.now(); await until(`${LAST}.t.length > ${l3 + 5}`, 8000).catch(() => null);
  const c3 = Date.now() - t3, r3 = await finish("frozen");
  check("frozen socket: picked up again within 3 s of coming back", c3 < 3000 && r3.t === FULL && !r3.err, `${c3} ms, ${r3.len} chars, err ${JSON.stringify(r3.err)}` + runs());

  // 4. frozen with the page in view (no visibility change): the 25 s watchdog
  await ev(`copSend("resume test stall"); 1`);
  await until(`${LAST}.t.length > 40`, 15000);
  freeze();
  const r4 = await finish("stall", 45000);
  check("silent stall in view: the watchdog catches up", r4.t === FULL && !r4.err, `${r4.len} chars`);

  // 4b. the stream drops and the request that catches up is never answered (its socket died on the way): asked again
  await ev(`copSend("resume test unanswered"); 1`);
  await until(`${LAST}.t.length > 40`, 15000);
  NET.hole = 1; cut(); up();
  const t4 = Date.now(), r4b = await finish("unanswered", 30000);
  check("a catch-up that is never answered: asked again, the whole reply", !NET.hole && r4b.t === FULL && !r4b.err, `${Date.now() - t4} ms, ${r4b.len} chars, err ${JSON.stringify(r4b.err)}`);

  // 5. the page reloads mid-turn (an update, or the phone threw the tab away): it joins the turn
  await ev(`copSend("resume test reload"); 1`);
  await until(`${LAST}.t.length > 40`, 15000);
  await cdp("Page.reload");
  await until(`typeof COP === "object" && Array.isArray(COP.items) && !COP.loading`, 20000);
  const j5 = await until(`COP.busy && ${LAST}.live`, 8000).catch(() => false);
  const r5 = await finish("reload");
  check("reload mid-turn: joins the running turn and streams the rest", j5 && r5.t === FULL && !r5.err, `${r5.len} chars`);
  check("reload mid-turn: the turn ran once", await turnsOf("resume test reload") <= 1);

  // 6. steer still stops the turn on the server and restarts it once
  await ev(`copSend("resume test steer"); 1`);
  await until(`${LAST}.t.length > 20`, 15000);
  await ev(`copQueue("steer correction"); copSteer(); 1`);
  await until(`COP.items.some(it => it.k === "you" && /steer: steer correction/.test(it.t))`, 8000);
  const st = await ev(`COP.items.filter(it => it.k === "ai").slice(-2)[0].err`);
  const r6 = await finish("steer");
  check("steer: the first answer stopped, the restart answered whole", st === "stopped to steer" && r6.t === FULL && !r6.err, JSON.stringify(st));

  // 7. the message never reached baton (cut before the POST): said plainly, put back in the box, never sent twice
  cut(); await offline(true);
  await ev(`copSend("resume test unsent"); 1`);
  await sleep(800); await offline(false); up();
  const r7 = await finish("unsent", 20000);
  check("never reached baton: plain message, text back in the box", /not sent/.test(r7.err) && await ev(`$("#copin").value`) === "resume test unsent" && !RAW.test(r7.shown), JSON.stringify(r7.err));
  await ev(`copClear(); 1`);

  // 8. desktop (1440 px) recovers the same way
  await open(1440, 900, false);
  check("desktop: phone() off", !(await ev(`phone()`)));
  await ev(`copSend("resume test desktop"); 1`);
  await until(`${LAST}.t.length > 40`, 15000);
  await hide(true); cut(); await sleep(2500); up(); await hide(false);
  const r8 = await finish("desktop");
  check("desktop: drop mid-reply recovers whole", r8.t === FULL && !r8.err, `${r8.len} chars`);
} catch (e) { if (e) { ok = false; console.log("FAIL  " + e.message); } }
proc.kill(); px.close(); for (const p of NET.socks) { p.c.destroy(); p.u.destroy(); }
console.log(MODE === "before" ? "before: reported" : ok ? "ALL PASS" : "SOME FAILED");
process.exit(ok ? 0 : 1);
