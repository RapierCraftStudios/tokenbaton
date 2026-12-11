// idle steering vs waiting cards, in a real browser, against a TEST instance only (never :7461/:7465 or live).
//   BATON_TEST_TOKEN=<token> node tests/idle-cards/page.mjs http://<host>:<test port>
// Started by tests/idle-cards/e2e.sh while copilot cards sit unclicked past card_stale: ✦ Copilot shows the count,
// ⚡ shows the count and how long the oldest has waited ("4·1m"), both tooltips say it, and the ⚡ panel has a line
// saying idle steering leaves those sessions alone until a click, a dismiss or 60 min.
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
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-idlecards-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn("nice", ["-n19", chrome, "--headless=new", "--no-first-run", "--no-default-browser-check", "--no-sandbox", `--user-data-dir=${prof}`,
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
  check("✦ Copilot carries the count", /^\d+$/.test(n || "") && +n >= 1, n);
  const st = await ev(`AUTO.stamp && {stale: AUTO.stamp.stale, t: AUTO.stamp.stale_t, now}`);
  check("the poll stamp carries the oldest card's time", st && st.t && st.t <= st.now && st.now - st.t < 3600, st);
  const tip = await ev(`document.querySelector("#copbtn .cstale")?.title || ""`);
  check("its tooltip names the oldest card's wait", /waiting on you for 5\+ min, the oldest for \d+[mhd]$/.test(tip), tip);
  await ev(`copToggle(true), 1`);
  await until(`document.querySelector("#copautob")`, 5000);
  const m = await until(`document.querySelector("#copautob .cstale")?.textContent`, 8000);
  const want = `${n}·${Math.max(1, Math.floor((st.now - st.t) / 60))}m`;
  check("⚡ badge shows the count and the oldest card's wait", m === want || new RegExp(`^${n}·\\d+m$`).test(m || ""), [m, want]);
  const r = await ev(`(() => { const k = document.querySelector("#copautob .cstale").getBoundingClientRect(), b = document.querySelector("#copautob").getBoundingClientRect();
    return {w: k.width, h: k.height, inside: k.left < b.right && k.right > b.left && k.top < b.bottom && k.bottom > b.top}; })()`);
  check("the badge stays a small pill on the button", r.w <= 44 && r.h <= 16 && r.inside, r);
  await ev(`document.querySelector("#copautob").click(), 1`);
  const line = await until(`(() => { const e = document.querySelector("#copautostale"); return e && e.offsetParent && e.textContent; })()`, 8000);
  check("the ⚡ panel says how long the oldest waited and that idle steering waits on it",
    /waiting on you for 5\+ min, the oldest for \d+m: idle steering leaves their sessions alone until you click, dismiss, or 60 min pass/.test(line || ""), line);
  // the age moves with time on the next redraw (no new request: the page's clock)
  const before = await ev(`document.querySelector("#copautob .cstale").textContent`);
  await ev(`now += 3 * 3600, autoBtn(), 1`);
  const after = await ev(`document.querySelector("#copautob .cstale").textContent`);
  check("…and ages on redraw (3 h later: hours)", /·3h$/.test(after), [before, after]);
  const line2 = await ev(`document.querySelector("#copautostale").textContent`);
  check("past 60 min the panel says steering may wake now", /now \(60 min passed\)/.test(line2), line2);
} catch (e) { check("page run", false, String(e)); }
proc.kill(); try { rmSync(prof, {recursive: true, force: true}); } catch {}
process.exit(good ? 0 : 1);
