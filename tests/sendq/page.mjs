// held sends in a real browser, against a TEST instance only. Run by tests/sendq/page.sh, which starts the instance and
// a stand-in Claude on a permission prompt, then runs this (headless Chromium) twice:
//   node tests/sendq/page.mjs http://<host>:<port>/?t=<token> <pane id> held|after
// held: on a desktop and at 390 px, a voice send (batonVoiceHost.send, what a dictation does) and a reply-box send to the
//   session on its prompt each show QUEUED on its tile at once; ✕ takes one back into the reply box; a reload keeps them.
// after (the prompt answered, the session working): the tile has nothing held, and a voice send goes straight in.
//   node tests/sendq/page.mjs <url> <codex pane id> cxhold|cxnow|cxgone <text>
// cxhold: a voice send to a working Codex shows QUEUED, 'sends when its turn ends', and a Send now; cxgone: it leaves the
// tile once delivered; cxnow: Send now types it at once and the tile lets it go.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2], pane = process.argv[3], phase = process.argv[4], arg = process.argv[5] || "";
if (!base || /:(7461|7465|7471)\b/.test(base) || !/^%\d+$/.test(pane || "")) { console.error("give a test instance's address and pane id, never the real baton"); process.exit(2); }
const BUDGET = +(process.env.SENDQ_BUDGET_MS || 600);     // click to QUEUED on the tile, over the tailnet
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-sendq-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1500,950", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {}, errs = [];
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params}));
  setTimeout(() => { if (pend[id]) { delete pend[id]; rej(new Error("no answer to " + method)); } }, 30000); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 50) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 600) : ""}`); };
const ID = JSON.stringify(pane);
const Q = JSON.stringify(ID).slice(1, -1);
// where the session is on screen: a terminal tile (desktop: voice goes there), the Waiting row (desktop's reply box) or
// the phone's own view
const HOSTS = {tile: `[...document.querySelectorAll('#ws > .panel[data-key=${Q}]')].find(p => p.offsetParent)`,
  row: `document.querySelector('.wr[data-k=${Q}]')`, mob: `document.querySelector('.panel.mob[data-key=${Q}]')`};
let HOST = HOSTS.tile;
const HELD = () => `[...(${HOST}?.querySelectorAll(":scope > .sq .sqt") || [])].map(x => x.textContent)`;
const BOX = () => `${HOST}.querySelector("textarea:not(.kin)")`;
const TOAST = `(document.querySelector("#toast")?.textContent || "")`;
const dump = async () => console.log("   page:", JSON.stringify(await ev(`({mode: ws.mode, phone: phone(), mobId, st: byId(${ID})?.state, sendq: byId(${ID})?.sendq, panels: [...document.querySelectorAll(".panel, .wr")].map(p => [p.dataset.key || p.dataset.k, p.className, !!p.offsetParent, p.querySelectorAll("textarea").length])})`)));

async function open(w) {
  if (w === 390) await cdp("Emulation.setDeviceMetricsOverride", {width: 390, height: 844, deviceScaleFactor: 2, mobile: true});
  else await cdp("Emulation.clearDeviceMetricsOverride");
  await cdp("Page.navigate", {url: base});
  await until(`typeof D === "object" && !!D.sessions && typeof booted !== "undefined" && booted && D.sessions.some(s => s.id === ${ID})`, 30000, 250);
}
async function show(view) {
  HOST = HOSTS[view];
  await ev(view === "mob" ? `COP.open && copToggle(false); setMode("inbox"); openMobile(${ID}); true` : view === "row" ? `setMode("inbox"); wlToggle(${ID}, true, true); true` : `setMode("term"); place(${ID}, W().focus); true`);
  await until(`!!${HOST}` + (view === "tile" ? "" : `?.querySelector("textarea:not(.kin)")`), 10000).catch(async e => { await dump(); throw e; });
}
const seen = text => `new Promise(res => { const t0 = performance.now(); GO;
  const f = () => ${HELD()}.includes(${JSON.stringify(text)}) ? res(performance.now() - t0) : performance.now() - t0 > 5000 ? res(-1) : requestAnimationFrame(f); f(); })`;
// a send from the reply box, the way a person does it: type, then its send button. ms until QUEUED shows
async function typed(text) {
  await ev(`(() => { const ta = ${BOX()}; ta.value = ${JSON.stringify(text)}; ta.dispatchEvent(new Event("input", {bubbles: true})); return true; })()`);
  return ev(seen(text).replace("GO", `${HOST}.querySelector(".send, .wsend").click()`));
}
async function voice(text) {                    // what voice.js does with a finished dictation for a session
  return ev(seen(text).replace("GO", `batonVoiceHost.send({kind: "session", id: ${ID}}, ${JSON.stringify(text)})`));
}

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.method === "Runtime.exceptionThrown") errs.push(j.params.exceptionDetails?.exception?.description || j.params.exceptionDetails?.text);
    if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej : pend[j.id].res)(j.result || j.error); delete pend[j.id]; } };
  await new Promise(r => ws.onopen = r);
  await cdp("Page.enable"); await cdp("Runtime.enable");

  if (phase === "held") {
    const kept = [];                               // held from the earlier width: still held, before this width's
    for (const w of [1500, 390]) {
      await open(w);
      check(`@${w}: the session shows its prompt ('needs you')`, await ev(`byId(${ID}).state === "ask"`));
      await show(w === 390 ? "mob" : "tile");
      const v = await voice(`voice to a prompt @${w}`);
      check(`@${w}: a voice send to a session on a prompt shows QUEUED on its ${w === 390 ? "view" : "terminal tile"} at once (${Math.round(v)} ms <= ${BUDGET})`, v >= 0 && v <= BUDGET, v);
      await until(`/Queued for|Not sent/.test(${TOAST})`, 3000).catch(() => {});      // the row can be pushed to the page before the send's own answer
      check(`@${w}: …and says so, not 'not sent'`, /Queued for/.test(await ev(TOAST)) && !/Not sent/.test(await ev(TOAST)), await ev(TOAST));
      if (w !== 390) await show("row");
      const t = await typed(`typed to a prompt @${w}`);
      check(`@${w}: a reply-box send shows QUEUED at once too (${Math.round(t)} ms)`, t >= 0 && t <= BUDGET, t);
      check(`@${w}: …and the reply box is emptied (the text is held, not lost)`, await ev(`!drafts[${ID}] && (${BOX()}?.value || "") === ""`));
      await voice(`cancel me @${w}`);
      check(`@${w}: held in order, oldest first`, JSON.stringify(await ev(HELD())) === JSON.stringify([...kept, `voice to a prompt @${w}`, `typed to a prompt @${w}`, `cancel me @${w}`]), await ev(HELD()));
      const X = `[...${HOST}.querySelectorAll(":scope > .sq .sqi")].pop().querySelector("[data-sqx]")`;
      const r = await ev(`(() => { const r = ${X}.getBoundingClientRect(); return {w: r.width, h: r.height}; })()`);
      check(`@${w}: the ✕ is big enough to tap (${r.w}x${r.h})`, r.w >= 24 && r.h >= 24, r);
      const sq = await ev(`(() => { const e = ${HOST}.querySelector(":scope > .sq"), r = e.getBoundingClientRect(); return {w: r.width, sw: e.scrollWidth, pw: ${HOST}.getBoundingClientRect().width, right: r.right, vw: innerWidth}; })()`);
      check(`@${w}: the QUEUED strip fits (no sideways overflow)`, sq.sw <= sq.w + 1 && sq.w <= sq.pw + 1 && sq.right <= sq.vw + 1, sq);
      if (process.env.SHOT) { const s = await cdp("Page.captureScreenshot", {format: "png"}); console.log(`SHOTB64:held-${w}:${s.data}`); }
      await ev(`${X}.click(); true`);
      await until(`!${HELD()}.includes(${JSON.stringify(`cancel me @${w}`)})`, 4000).catch(() => {});
      check(`@${w}: ✕ takes it back, into the reply box`, !(await ev(HELD())).includes(`cancel me @${w}`) && (await ev(`${BOX()}.value`)) === `cancel me @${w}`, [await ev(HELD()), await ev(`${BOX()}.value`)]);
      await ev(`(() => { const ta = ${BOX()}; ta.value = ""; ta.dispatchEvent(new Event("input", {bubbles: true})); drafts[${ID}] = ""; saveDrafts(); return true; })()`);
      await open(w); await show(w === 390 ? "mob" : "tile");
      kept.push(`voice to a prompt @${w}`, `typed to a prompt @${w}`);
      await until(`${HELD()}.length >= ${kept.length}`, 8000).catch(() => {});
      check(`@${w}: a reload keeps them all on the tile, in order`, JSON.stringify(await ev(HELD())) === JSON.stringify(kept), await ev(HELD()));
    }
  } else if (phase === "stuck") {          // tests/sendq/stuck.sh: 'arg' is held as NOT SENT; the session is idle again
    for (const w of [1500, 390]) {
      await open(w); await show(w === 390 ? "mob" : "tile");
      await until(`${HELD()}.includes(${JSON.stringify(arg)})`, 8000).catch(() => {});
      const row = await ev(`(() => { const e = ${HOST}.querySelector(":scope > .sq .sqi.stuck"); return e && {b: e.querySelector(".sqb").textContent, now: !!e.querySelector("[data-sqn]"), x: !!e.querySelector("[data-sqx]")}; })()`);
      check(`@${w}: the unconfirmed send shows NOT SENT, with Send now and ✕`, row?.b === "NOT SENT" && row.now && row.x, row);
      await ev(`batonVoiceHost.send({kind: "session", id: ${ID}}, "past the stuck one @${w}").then(() => true)`);
      check(`@${w}: a new send goes straight in, not behind it`, /Sent to/.test(await ev(TOAST)), await ev(TOAST));
      check(`@${w}: …and the stuck one is still there`, JSON.stringify(await ev(HELD())) === JSON.stringify([arg]), await ev(HELD()));
      const sq = await ev(`(() => { const e = ${HOST}.querySelector(":scope > .sq"), r = e.getBoundingClientRect(); return {w: r.width, sw: e.scrollWidth, right: r.right, vw: innerWidth}; })()`);
      check(`@${w}: the strip fits`, sq.sw <= sq.w + 1 && sq.right <= sq.vw + 1, sq);
    }
    await ev(`${HOST}.querySelector(":scope > .sq .sqi.stuck [data-sqn]").click(); true`);
    await until(`/Sent to|Not sent/.test(${TOAST}) && !${HELD()}.length`, 8000).catch(() => {});
    check("Send now sends it, and the tile lets it go", (await ev(HELD())).length === 0, [await ev(TOAST), await ev(HELD())]);
  } else if (phase === "cxhold") {
    await open(1500);
    await until(`byId(${ID})?.state === "busy"`, 10000).catch(() => {});
    check("the Codex session reads as working", await ev(`byId(${ID})?.state === "busy"`), await ev(`byId(${ID})?.state`));
    await show("tile");
    const v = await voice(arg);
    check(`a voice send to a working Codex shows QUEUED at once (${Math.round(v)} ms)`, v >= 0 && v <= BUDGET, v);
    await until(`[...${HOST}.querySelectorAll(":scope > .sq .sqw")].some(x => /its turn ends/.test(x.textContent))`, 4000).catch(() => {});
    const row = await ev(`(() => { const i = [...${HOST}.querySelectorAll(":scope > .sq .sqi")].find(x => x.querySelector(".sqt").textContent === ${JSON.stringify(arg)});
      const n = i?.querySelector("[data-sqn]"), r = n?.getBoundingClientRect(); return i && {why: i.querySelector(".sqw")?.textContent || "", now: !!n, h: r?.height || 0, x: !!i.querySelector("[data-sqx]")}; })()`);
    check("…it says it sends when its turn ends", /its turn ends/.test(row?.why || ""), row);
    check("…with Send now and ✕ on it, big enough to tap", row?.now && row?.x && row.h >= 24, row);
    if (process.env.SHOT) { const s = await cdp("Page.captureScreenshot", {format: "png"}); console.log(`SHOTB64:codex-held:${s.data}`); }
  } else if (phase === "cxgone") {
    await open(1500); await show("tile");
    await until(`!${HELD()}.includes(${JSON.stringify(arg)})`, 8000).catch(() => {});
    check(`delivered: '${arg}' is no longer held on the tile`, !(await ev(HELD())).includes(arg), await ev(HELD()));
  } else if (phase === "cxnow") {
    await open(1500); await show("tile");
    await until(`${HELD()}.includes(${JSON.stringify(arg)})`, 8000).catch(() => {});
    const t0 = Date.now();
    await ev(`[...${HOST}.querySelectorAll(":scope > .sq .sqi")].find(x => x.querySelector(".sqt").textContent === ${JSON.stringify(arg)}).querySelector("[data-sqn]").click(); true`);
    await until(`/Sent to|Not sent/.test(${TOAST})`, 8000).catch(() => {});
    check(`Send now: sent (${Date.now() - t0} ms)`, /Sent to/.test(await ev(TOAST)), await ev(TOAST));
    await until(`!${HELD()}.includes(${JSON.stringify(arg)})`, 4000).catch(() => {});
    check("…and the tile lets it go", !(await ev(HELD())).includes(arg), await ev(HELD()));
  } else {
    await open(390); await show("mob");
    await until(`byId(${ID})?.state === "busy" && !(byId(${ID}).sendq || []).length`, 15000).catch(() => {});
    check("after the prompt: nothing held on the tile", (await ev(HELD())).length === 0 && !(await ev(`(byId(${ID}).sendq || []).length`)), await ev(HELD()));
    const t0 = Date.now();
    await ev(`batonVoiceHost.send({kind: "session", id: ${ID}}, "voice while working @390").then(() => true)`);
    const ms = Date.now() - t0;
    check(`a voice send to a working session goes straight in, not held (${ms} ms)`, /Sent to/.test(await ev(TOAST)) && (await ev(HELD())).length === 0, [await ev(TOAST), await ev(HELD())]);
  }
  check("no page errors", !errs.length, errs);
} catch (e) { ok = false; console.log("FAIL  " + (e.stack || e)); }
finally { try { ws?.close(); } catch {} proc.kill("SIGKILL"); }
console.log(ok ? `sendq page ${phase}: all passed` : `sendq page ${phase}: FAILED`);
process.exit(ok ? 0 : 1);
