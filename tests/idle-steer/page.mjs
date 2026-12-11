// idle steering in a real browser, against a TEST instance only (never :7461/:7465 or live).
//   BATON_TEST_TOKEN=<token> node tests/idle-steer/page.mjs http://<host>:<test port>
// Started by tests/idle-steer/e2e.sh once the server has copilot cards nobody clicked for card_stale: the ✦ Copilot
// button and the ⚡ button carry a badge with that count, and the ⚡ panel lists the 'steer' standing approval.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const base = process.argv[2];
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton"); process.exit(2); }
const token = process.env.BATON_TEST_TOKEN || "";
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-idle-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", "--no-sandbox", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1400,1000", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise(res => { const id = ++seq; pend[id] = res; ws.send(JSON.stringify({id, method, params})); });
const ev = async e => { const r = await cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(e, ms) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(e).catch(() => null); if (v) return v; await sleep(200); } return null; }
let good = true;
const check = (name, cond, info) => { if (!cond) good = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 300) : ""}`); };
try {
  let list; for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { pend[j.id](j.result); delete pend[j.id]; } };
  await new Promise(r => ws.onopen = r); await cdp("Page.enable"); await cdp("Runtime.enable");
  await cdp("Page.navigate", {url: base.replace(/\/$/, "") + "/" + (token ? "?t=" + token : "")});
  const n = await until(`document.querySelector("#copbtn .cstale")?.textContent`, 20000);
  check("✦ Copilot carries the waiting-cards badge", +n >= 1, n);
  const tip = await ev(`document.querySelector("#copbtn .cstale")?.title || ""`);
  check("its tooltip says what it counts", /waiting on you for 5\+ min/.test(tip), tip);
  const r = await ev(`(() => { const k = document.querySelector("#copbtn .cstale").getBoundingClientRect(), b = document.querySelector("#copbtn").getBoundingClientRect();
    return {w: k.width, h: k.height, inside: k.left < b.right && k.right > b.left && k.top < b.bottom && k.bottom > b.top}; })()`);
  check("the badge is small and sits on the button", r.w <= 30 && r.h <= 16 && r.inside, r);
  await ev(`copToggle(true), 1`);
  await until(`document.querySelector("#copautob")`, 5000);
  await ev(`document.querySelector("#copautob").click(), 1`);
  const m = await until(`document.querySelector("#copautob .cstale")?.textContent`, 8000);
  check("⚡ carries the same count, with the oldest card's wait", new RegExp(`^${n}·\\d+[mhd]$`).test(m || ""), [m, n]);
  const steer = await until(`[...document.querySelectorAll("#copauto [data-ac]")].find(x => x.dataset.ac === "steer")?.closest("label").textContent`, 8000);
  check("the ⚡ panel lists the 'steer' standing approval", /steering/.test(steer || ""), steer);
} catch (e) { check("page run", false, String(e)); }
proc.kill(); try { rmSync(prof, {recursive: true, force: true}); } catch {}
process.exit(good ? 0 : 1);
