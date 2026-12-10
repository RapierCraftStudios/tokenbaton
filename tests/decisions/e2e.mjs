// baton decision items in a real browser, against a TEST instance only (tokenbaton-board-test), never the real baton.
//   node tests/decisions/e2e.mjs http://<host>:<port>/?t=<token> [--shots <dir>] [--width 360]
// A headless Chrome (CHROME=...) opens baton, puts a copilot reply with one ask (four options, each with a send card)
// into the copilot panel, and checks that the option cards never run on their own (their own buttons, keyboard,
// approve-all, auto mode), and that picking one option sends exactly that option's card and drops the others.
// Nothing reaches a session: the page's api() is replaced by a recorder, and copSend (a real copilot turn) too.
import {spawn} from "node:child_process";
import {existsSync, mkdirSync, mkdtempSync, readdirSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2];
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton (:7461/:7465)"); process.exit(2); }
const arg = (k, d) => process.argv.includes(k) ? process.argv[process.argv.indexOf(k) + 1] : d;
const SHOTS = arg("--shots", ""), WIDTH = +arg("--width", 0);
const pw = `${process.env.HOME}/.cache/ms-playwright`;   // default: the newest Playwright Chromium
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-dec-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1400,1000", ...(process.env.CHROME_FLAGS || "").split(" ").filter(Boolean), "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params})); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 100) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 400) : ""}`); };
async function shot(name, sel) {
  if (!SHOTS) return;
  mkdirSync(SHOTS, {recursive: true});
  let clip;
  if (sel) { const r = await ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return null; e.scrollIntoView({block: "start"}); const b = e.getBoundingClientRect(); return {x: b.x, y: b.y, width: b.width, height: Math.min(b.height, 2400)}; })()`);
    if (r && r.width) clip = {...r, scale: 1}; }
  const {data} = await cdp("Page.captureScreenshot", {format: "png", ...(clip ? {clip, captureBeyondViewport: true} : {})});
  writeFileSync(join(SHOTS, name + ".png"), Buffer.from(data, "base64")); console.log("shot", name);
}

// the reply: one ask with four options, a send card for each; the session is a stand-in only the page knows
const REPLY = {k: "ai", at: Date.now() / 1000, doneAt: Date.now(), t: "You have one decision: which ad concept to make.\n\nBackground: the renders are on Legion.", acts: [
  {do: "ask", q: "q1", title: "Which ad concept?", context: "A 'Two visitors': browser and terminal side by side. B 'Weight': the homepage exploded into 3D layers. C 'Through the agent's eyes': first-person from the agent.",
   recommend: "A + B's shot", options: ["A + B's shot", "A", "B", "C"], to: "%T1", why: ""},
  ...[["A + B's shot", "pick A+B"], ["A", "pick A"], ["B", "pick B"], ["C", "pick C"]].map(([f, t]) => ({do: "send", to: "%T1", text: t, for: f, q: "q1", state: "idle"}))]};
const SETUP = `(() => {
  window.__rec = []; window.__open = true;
  window.api = async (p, b) => { __rec.push([p, b ? JSON.parse(JSON.stringify(b)) : null]);
    if (p === "/api/copilot/question") __open = false;
    if (p === "/api/copilot/questions" || p === "/api/copilot/question") return {questions: __open ? [{id: "q1", title: "Which ad concept?", options: ${JSON.stringify(REPLY.acts[0].options)}, state: "open"}] : []};
    if (p === "/api/copilot/auto") return {wakes: [], seq: 0, v: 0};
    return {ok: true}; };
  window.copSend = m => __rec.push(["copSend", m]); window.copQueue = m => __rec.push(["copQueue", m]);
  window.poll = () => {};
  const fake = {id: "%T1", state: "idle", since: 1, title: "Agent-ready launch ad", label: "Agent-ready launch ad", options: [], paras: [], draft: ""};
  window.__fake = () => { for (const k of ["sessions", "all"]) if (D[k] && !D[k].some(s => s.id === "%T1")) D[k].push(fake); };
  __fake(); setInterval(__fake, 200);
  copToggle(true); COP.busy = false;
  COP.items = [{k: "you", t: "which concept?"}, ${JSON.stringify(REPLY)}];
  COP.qs = [{id: "q1", title: "Which ad concept?", options: ${JSON.stringify(REPLY.acts[0].options)}}]; COP.qsT = 0;
  AA.on = true; copDraw(); return true; })()`;
const sends = () => ev(`__rec.filter(r => r[0] === "/api/send").map(r => r[1].text)`);

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej : pend[j.id].res)(j.result || j.error); delete pend[j.id]; } };
  await new Promise(r => ws.onopen = r);
  await cdp("Page.enable"); await cdp("Runtime.enable");
  if (WIDTH) await cdp("Emulation.setDeviceMetricsOverride", {width: WIDTH, height: 780, deviceScaleFactor: 2, mobile: true});
  await cdp("Page.navigate", {url: base});
  await until(`typeof COP === "object" && typeof D === "object" && !!(D.sessions)`, 20000, 250);
  await sleep(800);
  await ev(SETUP);
  const mi = 1;

  // 1. no Approve/Dismiss of their own, and the keyboard never selects them
  check("option cards have no Approve button", await ev(`document.querySelectorAll('.dq [data-cx="ok"]').length === 0`));
  check("option cards say they run with the pick", await ev(`[...document.querySelectorAll('.dq .card')].every(e => /runs when you pick/.test(e.textContent))`));
  check("the keyboard never selects an option card", await ev(`pendingCards().every(x => !x.c.q)`));
  await shot("1-ask-open", ".dq");

  // 2. auto mode: an "approve" from the classifier queues nothing for them
  await ev(`COP.items[${mi}].acts.forEach((c, i) => aaSet(c, {decision: "approve", reason: "routine", conf: 0.99})); copDraw()`);
  check("auto mode queues no option card", await ev(`COP.items[${mi}].acts.every(c => !c.aauto)`));
  // a card that somehow got queued still does not run (the guard in copApprove)
  await ev(`(async () => { const c = COP.items[${mi}].acts[4]; c.aauto = "queued"; c.adue = 0; await aaRun(${mi}, 4); })()`);
  await sleep(300);
  check("even a queued option card doesn't run by itself", (await sends()).length === 0, await sends());

  // 3. approving one card directly (old button, any caller) is refused; approve-all skips them
  await ev(`(async () => { for (let i = 1; i <= 4; i++) await copApprove(${mi}, i, null); })()`);
  check("approving an option card on its own is refused", (await sends()).length === 0, await sends());
  await ev(`COP.items[${mi}].acts.forEach(c => { delete c.aauto; c.done = ""; c.stale = ""; }); copDraw()`);
  check("approve-all isn't offered for them", await ev(`!document.querySelector('[data-all="ok"]')`));

  // 4. the owner picks C: exactly C's card is sent, the others are dropped, the ask is answered
  await ev(`(() => { const b = [...document.querySelectorAll('.dq [data-qo]')].find(b => b.textContent.trim().startsWith("C")); b.click(); })()`);
  await until(`__rec.some(r => r[0] === "copSend" || r[0] === "copQueue")`, 5000);
  await sleep(300);
  const s = await sends();
  check("picking C sends exactly C's card", s.length === 1 && s[0] === "pick C", s);
  check("the other options' cards are dropped", await ev(`COP.items[${mi}].acts.slice(1, 4).every(c => c.dismissed && !c.done)`));
  check("C's card is done", await ev(`COP.items[${mi}].acts[4].done === "sent"`));
  check("the ask is answered on the server", await ev(`__rec.some(r => r[0] === "/api/copilot/question" && r[1].op === "answer" && r[1].text === "C")`));
  const msg = await ev(`(__rec.find(r => r[0] === "copSend" || r[0] === "copQueue") || [])[1]`);
  check("the copilot is told the answer", /^ANSWER \[q1\] Which ad concept\?: C \(I approved the card for it\)/.test(msg || ""), msg);
  check("dropped options are logged as dismissed", (await ev(`__rec.filter(r => r[0] === "/api/copilot/log" && r[1].ev === "dismiss").length`)) === 3);
  await shot("2-ask-answered", ".dq");
  await shot("3-panel");
} catch (e) { ok = false; console.log("FAIL  " + e.message); }
finally { try { ws?.close(); } catch (e) {} proc.kill(); await sleep(300); rmSync(prof, {recursive: true, force: true}); }
console.log(ok ? "\nall passed" : "\nFAILED"); process.exit(ok ? 0 : 1);
