// approve all in a real browser, against a TEST instance only (never :7461/:7465 or live).
//   BATON_TEST_TOKEN=<token> node tests/decisions/batch-page.mjs http://<host>:<test port> <pane>,<pane>,...
// Started by tests/decisions/batch-e2e.sh: the instance answers every POST 2 s late (TOKENBATON_TEST_POST_DELAY) and
// runs stand-in sessions that record what they're sent. A reply with 8 send cards (2 per session) goes into the
// copilot panel; a real mouse click on the Decisions tray's "Approve all recommended" (the reply's own approve-all left
// the chat with the chat labels, 2026-12-13) must show all 8 labels approved within 100 ms and see all 8 sent within
// about 3 s (one batch request, sessions in parallel), not 8 x 2 s one after another.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2], P = (process.argv[3] || "").split(",").filter(Boolean);
if (!base || P.length < 2 || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address and its panes, never the real baton"); process.exit(2); }
const token = process.env.BATON_TEST_TOKEN || "";
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-batch-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", "--no-sandbox", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1400,1000", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params})); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
const evT = (expr, ms = 3000) => Promise.race([ev(expr), sleep(ms).then(() => null)]);
async function until(expr, ms, every = 50) { const end = Date.now() + ms; while (Date.now() < end) { const v = await evT(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 400) : ""}`); };

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise(r => ws.addEventListener("open", r));
  ws.addEventListener("message", m => { const j = JSON.parse(m.data);
    if (j.method === "Page.javascriptDialogOpening") cdp("Page.handleJavaScriptDialog", {accept: true});
    if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej(new Error(j.error.message)) : pend[j.id].res(j.result)); delete pend[j.id]; } });
  await cdp("Page.enable"); await cdp("Runtime.enable");
  await cdp("Page.navigate", {url: base.replace(/\/$/, "") + "/" + (token ? "?t=" + token : "")});
  await until(`typeof D === "object" && typeof COP === "object" && !!D.sessions && ${JSON.stringify(P)}.every(p => D.sessions.some(s => s.id === p))`, 60000, 300);
  await ev(`COP.open || copToggle(true); WAIT.open = true; 1`);
  await until(`Array.isArray(COP.items) && !COP.loading`, 10000);
  // the reply: 8 send cards, 2 per session, written a minute ago (not outdated)
  const cards = []; for (let k = 0; k < 8; k++) { const p = P[k % P.length]; cards.push({do: "send", to: p, text: `BATCH-E2E card ${k} to ${p}`, why: "", state: "idle"}); }
  await ev(`(() => { const s = ${JSON.stringify(P)}.map(p => byId(p)); const cs = ${JSON.stringify(cards)}.map(c => Object.assign(c, {state: byId(c.to).state, since: byId(c.to).since}));
    COP.items.push({k: "you", t: "send the round"}, {k: "ai", at: Date.now() / 1000 - 60, doneAt: Date.now(), t: "Eight sends.", acts: cs}); copDraw(); return 1; })()`);
  const mi = await ev(`COP.items.length - 1`);
  const ALL = `document.querySelector('#copdec [data-dec="all"]')`, OK = n => `[...document.querySelectorAll('#coplog .clab[data-lab^="${n}:"]')].filter(e => /· (approved|sending…|sent)$/.test(e.title)).length`;
  await ev(`DEC.v++, decDraw(), 1`);
  await until(`!!${ALL}`, 5000);
  check("the tray offers 'Approve all recommended · 8'", await ev(`/Approve all recommended · 8/.test(${ALL}.textContent)`), await ev(`${ALL}?.textContent`));
  // click-to-feedback: from the click (capture, before baton) to all 8 cards reading approved (after baton's handlers)
  await ev(`(() => { window.__fb = {}; document.addEventListener("click", e => { if (e.target.closest('#copdec [data-dec="all"]')) { __fb.t0 = performance.now(); requestAnimationFrame(() => { __fb.frame = performance.now() - __fb.t0; }); } }, true);
    window.addEventListener("click", () => { if (__fb.t0 === undefined || __fb.dom !== undefined) return;
      const n = ${OK(mi)}; __fb.n = n; __fb.dom = performance.now() - __fb.t0; }); return 1; })()`);
  const r = await ev(`(() => { const b = ${ALL}; b.scrollIntoView({block: "center"}); const x = b.getBoundingClientRect(); return {x: x.x + x.width / 2, y: x.y + x.height / 2}; })()`);
  const t0 = Date.now();
  await cdp("Input.dispatchMouseEvent", {type: "mousePressed", x: r.x, y: r.y, button: "left", clickCount: 1});
  await cdp("Input.dispatchMouseEvent", {type: "mouseReleased", x: r.x, y: r.y, button: "left", clickCount: 1});
  await sleep(150);
  const fb = await ev(`__fb`);
  console.log(`   click-to-feedback: all ${fb.n} cards approved in the DOM ${fb.dom?.toFixed(1)} ms after the click, first frame ${fb.frame?.toFixed(1)} ms`);
  check("all 8 labels read approved within 100 ms of the click", fb.n === 8 && fb.dom < 100, fb);
  check("and painted within 100 ms", fb.frame < 100, fb);
  check("nothing offers Approve any more (the tray's items left in the click's frame)", await ev(`!document.querySelector('#copdec [data-cx="ok"], #copdec [data-dec="approve"]')`));
  await until(`COP.items[${mi}].acts.every(c => c.done === "sent" || c.stale)`, 20000, 50);
  const ran = Date.now() - t0;
  const st = await ev(`COP.items[${mi}].acts.map(c => c.done || "✕ " + c.stale)`);
  console.log(`   all 8 ran ${ran} ms after the click (server delay 2000 ms per request)`);
  check("all 8 sent", st.every(x => x === "sent"), st);
  check("all 8 ran within about 3 s (one batch, sessions in parallel)", ran < 3500, ran);
  console.log(`CLICK1 ${t0}`);

  // round 2: a reply written 30 minutes ago (outdated), 6 cards over 3 sessions, Approve all double-clicked (an
  // impatient owner): each card runs once, no per-card "click again to approve", the whole batch in about 3 s
  // Once round 1's turns are over: a session that goes idle between the card and the click makes the card read "sent (it had
  // changed: ...)", which is right, but isn't what this round looks at.
  await until(`${JSON.stringify(P)}.every(p => byId(p).state === "idle")`, 15000, 200);
  const P3 = P.slice(0, 3), cards2 = []; for (let k = 0; k < 6; k++) { const p = P3[k % 3]; cards2.push({do: "send", to: p, text: `DBL-E2E card ${k} to ${p}`, why: "", state: "idle"}); }
  await ev(`(() => { const at = Date.now() / 1000 - 1800; const cs = ${JSON.stringify(cards2)}.map(c => Object.assign(c, {state: byId(c.to).state, since: byId(c.to).since}));
    COP.items.push({k: "you", t: "another round"}, {k: "ai", at, doneAt: Date.now(), t: "Six sends.", acts: cs}); copDraw(); DEC.v++; decDraw(); return 1; })()`);
  const mi2 = await ev(`COP.items.length - 1`);
  await until(`!!${ALL} && /· 6/.test(${ALL}.textContent)`, 5000);
  check("round 2: the reply is outdated", await ev(`!!cardOutdated(${mi2})`));
  await ev(`window.__fb2 = {}; document.addEventListener("click", e => { if (e.target.closest('#copdec [data-dec="all"]') && __fb2.t0 === undefined) __fb2.t0 = performance.now(); }, true);
    window.addEventListener("click", () => { if (__fb2.t0 === undefined || __fb2.dom !== undefined) return; __fb2.n = ${OK(mi2)}; __fb2.dom = performance.now() - __fb2.t0; }); 1`);
  const r2 = await ev(`(() => { const b = ${ALL}; b.scrollIntoView({block: "center"}); const x = b.getBoundingClientRect(); return {x: x.x + x.width / 2, y: x.y + x.height / 2}; })()`);
  const t1 = Date.now();
  for (const n of [1, 2]) {                                         // a real double click
    await cdp("Input.dispatchMouseEvent", {type: "mousePressed", x: r2.x, y: r2.y, button: "left", clickCount: n});
    await cdp("Input.dispatchMouseEvent", {type: "mouseReleased", x: r2.x, y: r2.y, button: "left", clickCount: n});
  }
  // and, worse than any double click, the same batch called again directly while the first is in flight
  await ev(`copApproveAll(${mi2}, null), 1`);
  await sleep(150);
  const fb2 = await ev(`__fb2`);
  console.log(`   round 2 click-to-feedback: all ${fb2.n} cards approved ${fb2.dom?.toFixed(1)} ms after the click`);
  check("round 2: all 6 show approved within 100 ms, no second click needed for the outdated reply", fb2.n === 6 && fb2.dom < 100, fb2);
  await until(`COP.items[${mi2}].acts.every(c => c.done === "sent" || c.stale)`, 20000, 50);
  const ran2 = Date.now() - t1;
  console.log(`   round 2: all 6 ran ${ran2} ms after the double click`);
  check("round 2: all 6 sent", await ev(`COP.items[${mi2}].acts.every(c => c.done === "sent")`), await ev(`COP.items[${mi2}].acts.map(c => c.done || c.stale)`));
  check("round 2: the batch finished in under 3 s", ran2 < 3000, ran2);
  console.log(`CLICK2 ${t1}`);
  console.log(`RESULT ${JSON.stringify({dom: fb.dom, frame: fb.frame, ran, dom2: fb2.dom, ran2})}`);
} catch (e) { ok = false; console.log("FAIL  " + e.message); }
finally { try { ws?.close(); } catch (e) {} proc.kill(); await sleep(300); rmSync(prof, {recursive: true, force: true, maxRetries: 10, retryDelay: 200}); }
console.log(ok ? "\npage: all passed" : "\npage: FAILED"); process.exit(ok ? 0 : 1);
