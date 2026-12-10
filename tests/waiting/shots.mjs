// screenshots of baton's Waiting view, against a TEST instance only.  node tests/waiting/shots.mjs <sign-in url> <dir> [prefix]
import {spawn} from "node:child_process";
import {existsSync, mkdirSync, mkdtempSync, readdirSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const [base, dir, pre = ""] = process.argv.slice(2);
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("a test instance only"); process.exit(2); }
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1]).map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync);
const prof = mkdtempSync(join(tmpdir(), "baton-wait-shots-")), port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, "--hide-scrollbars", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (m, p = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method: m, params: p})); });
const ev = async e => { const r = await cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.text); return r.result.value; };
mkdirSync(dir, {recursive: true});
try {
  let list; for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { pend[j.id].res(j.result); delete pend[j.id]; } };
  await new Promise(r => ws.onopen = r); await cdp("Page.enable"); await cdp("Runtime.enable");
  for (const [name, w, h, mobile] of [["laptop", 1440, 900, false], ["phone", 390, 844, true], ["phone-all", 390, 1500, true]]) {
    await cdp("Emulation.setDeviceMetricsOverride", {width: w, height: h, deviceScaleFactor: mobile ? 2 : 1, mobile});
    await cdp("Page.navigate", {url: base + (base.includes("?") ? "&" : "?") + "h=" + encodeURIComponent("mode=inbox")});
    for (let i = 0; i < 60; i++) { await sleep(250); if (await ev(`typeof D === "object" && !!D.sessions && D.sessions.length > 0`).catch(() => false)) break; }
    await ev(`(typeof setMode === "function" && ws.mode !== "inbox") ? setMode("inbox") : 0`).catch(() => {});
    await sleep(2500);
    const {data} = await cdp("Page.captureScreenshot", {format: "png"});
    writeFileSync(join(dir, `${pre}${name}.png`), Buffer.from(data, "base64")); console.log("shot", pre + name);
  }
} finally { proc.kill(); await sleep(300); rmSync(prof, {recursive: true, force: true}); }
