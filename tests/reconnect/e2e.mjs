// A terminal tile's scrollback across reconnects, in a real browser, against a TEST instance only. Run by
// tests/reconnect/e2e.sh, which starts the instance and a session whose tmux history keeps growing
// (tests/reconnect/fake-session.py), then runs this (headless Chromium) on the test runner:
//   node tests/reconnect/e2e.mjs http://<host>:<port>/?t=<token> <pane id>
// On desktop (1500×950) and a 390 px phone, with the tile showing that session:
//   1. a /api/scrollback reply cut short (a 200 with no body, what a restart or a dropped link mid-reply leaves)
//   2. the network gone for 5 s, then back
//   3. baton restarted (prints "RESTART-NOW"; e2e.sh restarts the unit)
// and after each: the history catches up again, no request ever says have=undefined (or anything not a number), no
// error in the console, no full refetch of the history (have=0) and no page reload, and /api/sessions stays quick.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2], pane = process.argv[3];
if (!base || /:(7461|7465|7471)\b/.test(base) || !/^%\d+$/.test(pane || "")) { console.error("give a test instance's address and pane id, never the real baton"); process.exit(2); }
const origin = new URL(base).origin;
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-reconnect-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1500,950", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {}, handlers = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params}));
  setTimeout(() => { if (pend[id]) { delete pend[id]; rej(new Error("no answer to " + method)); } }, 30000); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 150) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 600) : ""}`); };

// what the page asked for and logged, all along
let sbReqs = [], errors = [], navs = 0, cutNext = 0;
const inflight = new Map();
handlers["Network.requestWillBeSent"] = p => { inflight.set(p.requestId, [p.request.url.replace(origin, ""), Date.now()]); if (p.request.url.includes("/api/scrollback")) sbReqs.push(p.request.url); };
handlers["Network.loadingFinished"] = handlers["Network.loadingFailed"] = p => inflight.delete(p.requestId);
const openReqs = () => [...inflight.values()].map(([u, t]) => `${u.slice(0, 60)} ${((Date.now() - t) / 1000).toFixed(1)}s`);
handlers["Runtime.exceptionThrown"] = p => errors.push("exception: " + (p.exceptionDetails.exception?.description || p.exceptionDetails.text));
handlers["Runtime.consoleAPICalled"] = p => { if (p.type === "error") errors.push("console.error: " + p.args.map(a => a.value ?? a.description).join(" ")); };
handlers["Log.entryAdded"] = p => { if (p.entry.level === "error" && !/net::ERR_INTERNET_DISCONNECTED|net::ERR_CONNECTION_REFUSED|net::ERR_CONNECTION_RESET|ERR_EMPTY_RESPONSE|Failed to load resource/.test(p.entry.text + " " + (p.entry.url || ""))) errors.push("log: " + p.entry.text + " " + (p.entry.url || "")); };
handlers["Page.frameNavigated"] = p => { if (!p.frame.parentId) navs++; };
handlers["Fetch.requestPaused"] = async p => {
  if (cutNext > 0 && p.request.url.includes("/api/scrollback")) {     // a 200 whose body never came
    cutNext--;
    await cdp("Fetch.fulfillRequest", {requestId: p.requestId, responseCode: 200, responseHeaders: [{name: "Content-Type", value: "application/json"}], body: ""});
  } else await cdp("Fetch.continueRequest", {requestId: p.requestId});
};

const P = `document.querySelector('.panel.tile[data-key="${pane}"]')`;
const SBK = `(${P}?.querySelector("pre.sbk")?.textContent || "")`;
const lastTick = `(() => { const m = [...${SBK}.matchAll(/tick (\\d+)/g)]; return m.length ? +m[m.length - 1][1] : 0; })()`;
const STATE = `Promise.race([fetch("/api/sessions", {cache: "no-store"}).then(r => r.status).catch(() => 0), new Promise(r => setTimeout(() => r(-1), 4000))])`;
const badHave = () => sbReqs.filter(u => !/[?&]have=-?\d+(&|$)/.test(u));
const fullRefetch = () => sbReqs.filter(u => /[?&]have=0(&|$)/.test(u));
async function sessionsMs() {
  const t = [];
  for (let i = 0; i < 5; i++) t.push(await ev(`(async () => { const t0 = performance.now(); await fetch("/api/sessions", {cache: "no-store"}); return performance.now() - t0; })()`));
  return t.sort((a, b) => a - b)[2];
}
// the history catches up past where it was, and holds each line once
async function caughtUp(vp, what, since) {
  const t0 = Date.now();
  const got = await until(`${lastTick} > ${since} && ${lastTick}`, 20000).catch(() => 0);
  check(`${vp}: ${what}: the history catches up again`, got > since, {since, got, reqs: sbReqs.slice(-4)});
  if (got) console.log(`   ${vp}: ${what}: caught up in ${Date.now() - t0} ms (tick ${since} -> ${got})`);
  const dup = await ev(`(() => { const s = ${SBK}, seen = new Set(), d = []; for (const m of s.matchAll(/^(?:line|tick) \\d+$/gm)) { if (seen.has(m[0])) d.push(m[0]); seen.add(m[0]); } return {d: d.slice(0, 5), first: s.includes("line 1\\n") || s.startsWith("line 1")}; })()`);
  check(`${vp}: ${what}: each history line shows once, the oldest still there`, !dup.d.length && dup.first, dup);
  // the sketch frames the page makes ahead (not on a phone) load during all this: whatever they missed, they end up whole
  if (vp === "desktop") {
    const fr = `[...document.querySelectorAll("#skframe, #ptlayer iframe.skf")].map(f => { let up = false; try { up = !!f.contentDocument.querySelector(".excalidraw canvas"); } catch (e) {} return {f: f.id || f.name || "waiting", up, bad: f._bad || ""}; })`;
    const whole = await until(`(l => l.length > 1 && l.every(f => f.up && !f.bad))(${fr})`, 40000).catch(() => false);
    check(`${vp}: ${what}: every sketch frame is loaded`, whole, await ev(fr));
  }
  check(`${vp}: ${what}: no request with have= anything but a number`, !badHave().length, badHave().slice(0, 3));
}

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej : pend[j.id].res)(j.result || j.error); delete pend[j.id]; } else if (j.method && handlers[j.method]) handlers[j.method](j.params); };
  await new Promise(r => ws.onopen = r);
  await cdp("Page.enable"); await cdp("Runtime.enable"); await cdp("Network.enable"); await cdp("Log.enable");
  await cdp("Fetch.enable", {patterns: [{urlPattern: "*/api/scrollback*", requestStage: "Response"}]});

  for (const [vp, w, h, mobile] of [["desktop", 1500, 950, false], ["phone", 390, 844, true]]) {
    await cdp("Emulation.setDeviceMetricsOverride", {width: w, height: h, deviceScaleFactor: mobile ? 2 : 1, mobile});
    await cdp("Emulation.setTouchEmulationEnabled", {enabled: mobile});
    await cdp("Page.navigate", {url: base});
    await until(`typeof D === "object" && !!D.sessions && booted && D.sessions.some(s => s.id === ${JSON.stringify(pane)})`, 30000, 250);
    await ev(`setMode("term"); place(${JSON.stringify(pane)}, W().focus); true`);
    await until(`${SBK}.includes("line 999") && ${lastTick} > 0`, 20000).catch(async e => {
      console.log("   page:", JSON.stringify(await ev(`({mode: ws.mode, tiles: [...document.querySelectorAll(".panel")].map(p => p.dataset.key + ":" + p.className), SB, sbk: ${SBK}.length})`))); throw e; });
    sbReqs = []; errors = []; navs = 0;
    await ev(`window.__noReload = 1; true`);
    const before = await sessionsMs();
    console.log(`   ${vp}: history shown; /api/sessions ${before.toFixed(0)} ms`);

    // 1. a reply cut short
    let t = await ev(lastTick); cutNext = 1;
    const end = Date.now() + 10000; while (cutNext && Date.now() < end) await sleep(100);
    check(`${vp}: a cut-short reply was served`, cutNext === 0);
    await caughtUp(vp, "after a reply cut short", t);

    // 2. the network gone for 5 s
    t = await ev(lastTick);
    await cdp("Network.emulateNetworkConditions", {offline: true, latency: 0, downloadThroughput: -1, uploadThroughput: -1});
    await sleep(5000);
    await cdp("Network.emulateNetworkConditions", {offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1});
    await caughtUp(vp, "after a network drop", t);

    // 3. baton restarted
    t = await ev(lastTick);
    console.log(`RESTART-NOW ${vp}`);
    await until(`${STATE}.then(s => s === 0 || s >= 500)`, 30000, 100);       // it went away
    await until(`${STATE}.then(s => s === 200)`, 30000, 250).catch(e => { console.log("   open requests:", JSON.stringify(openReqs())); throw e; });   // and came back
    await caughtUp(vp, "after a baton restart", t);

    check(`${vp}: no full refetch of the history (have=0) through all of it`, !fullRefetch().length, fullRefetch().slice(0, 3));
    check(`${vp}: no page reload`, navs === 0 && await ev(`window.__noReload === 1`), {navs});
    check(`${vp}: no error logged`, !errors.length, errors.slice(0, 5));
    await sleep(3000);                     // a freshly started baton's first scan is not what this measures
    const after = await sessionsMs();
    console.log(`   ${vp}: /api/sessions ${after.toFixed(0)} ms after (was ${before.toFixed(0)})`);
    check(`${vp}: /api/sessions stays quick`, after < Math.max(300, before * 3), {before, after});
  }
} catch (e) {
  ok = false; console.log("FAIL  " + (e.stack || e.message));
} finally {
  proc.kill("SIGKILL");
}
console.log(ok ? "all passed" : "some failed");
process.exit(ok ? 0 : 1);
