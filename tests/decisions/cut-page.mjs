// "Approve all recommended" in a real browser, against a TEST instance only (started by tests/decisions/cut-e2e.sh):
//   BATON_TEST_TOKEN=<token> node tests/decisions/cut-page.mjs http://<host>:<test port> <width> <height> <items>
// One click (a tap at phone width) on the tray's button: every item leaves and none comes back, with no error toast.
// (on a loaded machine a card can still be running then: it has 90 s more to finish; one that did nothing stays).
// A handled item is hidden for 20 s on the page's word alone (DEC.gone), so the tray is looked at again after 25 s.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2], [W, H, N] = process.argv.slice(3).map(Number);
if (!base || !N || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, a width, a height and a count, never the real baton"); process.exit(2); }
const token = process.env.BATON_TEST_TOKEN || "";
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-cut-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn("nice", ["-n19", chrome, "--headless=new", "--no-first-run", "--no-default-browser-check", "--no-sandbox", `--user-data-dir=${prof}`,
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
  if (W < 700) { await cdp("Emulation.setDeviceMetricsOverride", {width: W, height: H, deviceScaleFactor: 2, mobile: true}); await cdp("Emulation.setTouchEmulationEnabled", {enabled: true}); }
  await cdp("Page.navigate", {url: base.replace(/\/$/, "") + "/" + (token ? "?t=" + token : "")});
  await until(`typeof decOpen === "function" && !!D.sessions && decLive().length === ${N}`, 60000, 300);
  await ev(`window.TOASTS = []; { const t0 = toast; toast = (m, e) => { if (e) TOASTS.push(m); return t0(m, e); }; } decOpen(), 1`);
  const ALL = `document.querySelector('${W < 700 ? "#decsheetb" : "#copdec"} [data-dec="all"]')`;
  await until(`!!${ALL}`, 10000);
  check(`the tray offers 'Approve all recommended · ${N}'`, await ev(`${ALL}.textContent.includes("Approve all recommended · ${N}")`), await ev(`${ALL}.textContent`));
  const r = await ev(`(() => { const b = ${ALL}; b.scrollIntoView({block: "center"}); const x = b.getBoundingClientRect(); return {x: x.x + x.width / 2, y: x.y + x.height / 2}; })()`);
  if (W < 700) { await cdp("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [r]}); await cdp("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []}); }
  else for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", {type, x: r.x, y: r.y, button: "left", clickCount: 1});
  await until(`decLive().length === 0`, 5000);
  await sleep(25000);
  await until(`decLive().length === 0 && (D.decisions?.items || []).filter(x => !x.retired).length === 0`, 90000, 500).catch(() => null);
  check("25 s later nothing came back", await ev(`decLive().length === 0`), await ev(`decLive().map(x => x.title)`));
  check("no error toast", (await ev(`TOASTS`)).length === 0, await ev(`TOASTS`));
} catch (e) { ok = false; console.log("FAIL  " + e.message); }
finally { try { ws?.close(); } catch (e) {} proc.kill(); await sleep(300); try { rmSync(prof, {recursive: true, force: true, maxRetries: 10, retryDelay: 200}); } catch (e) {} }
console.log(ok ? "page: all passed" : "page: FAILED"); process.exit(ok ? 0 : 1);
