// safe temp cleanup in a real browser, against a TEST instance only (never :7461/:7465 or live).
//   BATON_TEST_TOKEN=<token> node tests/tempclean/page-e2e.mjs http://100.105.62.23:<test port> [shots dir]
// Started by tests/tempclean/e2e.sh (PAGE=1) before it creates a stand-in session on the prompt: the copilot panel
// must show the cleanup as it happens (a chip counting down, its Undo one click away in Decisions), then as pressed; the ⚡ panel lists the switch, on.
import {spawn} from "node:child_process";
import {mkdtempSync, mkdirSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2], shots = process.argv[3] || "tc-shots";
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton"); process.exit(2); }
const token = process.env.BATON_TEST_TOKEN || "";
const chrome = process.env.CHROME || `${process.env.HOME}/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome`;
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-tc-e2e-"));
mkdirSync(shots, {recursive: true});
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", "--no-sandbox", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--hide-scrollbars", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params})); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 300) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info ? "  · " + info : ""}`); };
const size = (w, h, mobile) => cdp("Emulation.setDeviceMetricsOverride", {width: w, height: h, deviceScaleFactor: mobile ? 2 : 1, mobile: !!mobile});
const shot = async name => { const r = await cdp("Page.captureScreenshot", {format: "png"}); writeFileSync(join(shots, name + ".png"), Buffer.from(r.data, "base64")); console.log("   shot", name); };
const CHIP = `(() => { const w = [...document.querySelectorAll("#cop .cm.wake")].filter(e => /safe temp cleanup/.test(e.textContent)).pop(), n = w && w.nextElementSibling, c = n && n.querySelector(".clab");
  return c ? {head: w.textContent, chip: c.textContent, title: c.title, due: !!c.querySelector("[data-due]"), text: n.textContent} : null; })()`;
const UNDO = `[...document.querySelectorAll('[data-cx="undo"]')].some(b => b.offsetParent && !b.disabled)`;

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
  await until(`typeof D === "object" && typeof COP === "object"`, 20000);
  await ev(`COP.open || document.querySelector("#copbtn").click(); 1`);
  await until(`Array.isArray(COP.items)`, 10000);
  console.log("READY");                                   // e2e.sh starts the session now
  const q = await until(`(() => { const c = ${CHIP}; return c && c.due ? c : null; })()`, 60000, 100);
  await ev(`[...document.querySelectorAll("#cop .clab [data-due]")].pop().closest(".clab").click(); 1`);
  const undo = await until(UNDO, 3000, 100).catch(() => false);
  await shot("queued-desktop");
  check("the cleanup shows in the copilot panel as it happens", /safe temp cleanup/.test(q.head) && /^press 1/.test(q.chip), q.head.slice(0, 90));
  check("its chip counts down", /auto in \d+ s/.test(q.chip), q.chip.slice(0, 160));
  check("a click on it shows Undo in Decisions, inside the window", undo);
  check("the command and why it passes are shown", /rm -rf \/tmp\/dec-shots/.test(q.text) && /Why it passes: every rm target/.test(q.text));
  const d = await until(`(() => { const c = ${CHIP}; return c && /pressed 1 \\(Yes\\)/.test(c.title) ? c : null; })()`, 45000);
  check("then reads as pressed by baton, no Undo left", !d.due && !(await ev(UNDO)), d.title.slice(0, 120));
  await shot("done-desktop");
  await size(360, 780, true); await sleep(600);
  const over = await ev(`(() => { const c = document.querySelector("#cop"); return c.scrollWidth - c.clientWidth; })()`);
  check("fits a 360 px phone (no sideways scroll in the panel)", over <= 1, `overflow ${over}px`);
  await ev(`document.querySelector("#cop .cm.wake:last-of-type")?.scrollIntoView(); 1`);
  await shot("done-360");
  await size(1440, 900);
  await ev(`document.querySelector("#copautob").click(); 1`);
  const sw = await until(`(() => { const i = document.querySelector('[data-ac="tempclean"]'); return i ? {on: i.checked, label: i.closest("label").textContent} : null; })()`, 8000);
  check("⚡ panel: 'safe temp cleanup' standing approval, on", sw.on && /safe temp cleanup/.test(sw.label), sw.label.slice(0, 80));
  await shot("switch");
} catch (e) {
  ok = false; console.log("FAIL  " + e.message.split("\n")[0].slice(0, 160));
  console.log("   panel:", await ev(`JSON.stringify({items: (COP.items || []).map(i => [i.k, i.kind, (i.acts || []).map(c => c.do + ":" + c.auto)]), cur: COP.cur, seq: AUTO.seq, v: AUTO.v, busy: COP.busy, html: (document.querySelector("#cop .cm.wake") || {parentElement: document.querySelector("#cop")}).parentElement.innerHTML.slice(-2500)})`).catch(x => x.message));
  await shot("failed").catch(() => {});
}
finally { try { proc.kill(); } catch (e) {} await sleep(300); rmSync(prof, {recursive: true, force: true}); }
console.log(ok ? "page: all passed" : "page: FAILED");
process.exit(ok ? 0 : 1);
