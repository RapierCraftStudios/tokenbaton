// shared by page.mjs and shots.mjs: headless Chromium over CDP (no playwright), test instance only.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

export const sleep = ms => new Promise(r => setTimeout(r, ms));
export async function launch(base, token, {width = 1440, height = 900, mobile = false, tag = "tray"} = {}) {
  if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton"); process.exit(2); }
  const pw = `${process.env.HOME}/.cache/ms-playwright`;
  const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
    .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
  const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), `baton-${tag}-`));
  const port = 9300 + Math.floor(Math.random() * 600);
  const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", "--no-sandbox", `--user-data-dir=${prof}`,
    `--remote-debugging-port=${port}`, `--window-size=${width},${height}`, "about:blank"], {stdio: "ignore"});
  let page;                                              // the port may answer a moment before the first page is there
  for (let i = 0; i < 60 && !page; i++) { await sleep(250); page = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).then(l => l.find(t => t.type === "page")).catch(() => null); }
  if (!page) throw new Error("the browser had no page after 15 s");
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let seq = 0; const pend = {}, handlers = [];
  await new Promise(r => ws.addEventListener("open", r));
  ws.addEventListener("message", m => { const j = JSON.parse(m.data);
    if (j.method === "Page.javascriptDialogOpening") cdp("Page.handleJavaScriptDialog", {accept: true});
    if (j.method) handlers.forEach(h => h(j));
    if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej(new Error(j.error.message)) : pend[j.id].res(j.result)); delete pend[j.id]; } });
  // a browser that never answers a call fails the suite with that call's name, instead of holding it to the time limit
  const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq, t = setTimeout(() => { delete pend[id]; rej(new Error(`no answer in 90 s: ${method} ${JSON.stringify(params).slice(0, 200)}`)); }, 90000);
    pend[id] = {res: v => { clearTimeout(t); res(v); }, rej: e => { clearTimeout(t); rej(e); }}; ws.send(JSON.stringify({id, method, params})); });
  const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
  const until = async (expr, ms = 10000, every = 100) => { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } return null; };
  const viewport = (w, h, m) => cdp("Emulation.setDeviceMetricsOverride", {width: w, height: h, deviceScaleFactor: 1, mobile: m});
  await cdp("Page.enable"); await cdp("Runtime.enable"); await cdp("Network.enable");
  await viewport(width, height, mobile);
  const goto = async () => { await cdp("Page.navigate", {url: base.replace(/\/$/, "") + "/" + (token ? "?t=" + token : "")});
    await until(`typeof D === "object" && typeof COP === "object" && !!D.sessions`, 30000, 200); };
  const requests = [];                                   // every request the page makes: "METHOD path"
  handlers.push(j => { if (j.method === "Network.requestWillBeSent") requests.push(`${j.params.request.method} ${new URL(j.params.request.url).pathname}`); });
  // screenshots go back as SHOTB64:<name>:<chunk> lines (short lines: a relay may cut long ones); the shell side decodes them
  const shot = async name => { const {data} = await cdp("Page.captureScreenshot", {format: "png"}); for (let i = 0; i < data.length; i += 4000) console.log(`SHOTB64:${name}:${data.slice(i, i + 4000)}`); };
  // a second window of the same browser (its own page, the same storage): {ev, until, goto}
  const tab = async () => {
    const {targetId} = await cdp("Target.createTarget", {url: "about:blank", newWindow: true});
    const w = new WebSocket(`ws://127.0.0.1:${port}/devtools/page/${targetId}`), wait = {}; let n = 0;
    await new Promise(r => w.addEventListener("open", r));
    w.addEventListener("message", m => { const j = JSON.parse(m.data); if (j.id && wait[j.id]) { wait[j.id](j); delete wait[j.id]; } });
    const call = (method, params = {}) => new Promise((res, rej) => { const id = ++n; wait[id] = j => j.error ? rej(new Error(j.error.message)) : res(j.result); w.send(JSON.stringify({id, method, params})); });
    const ev2 = async expression => { const r = await call("Runtime.evaluate", {expression, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
    const until2 = async (expr, ms = 10000, every = 100) => { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev2(expr).catch(() => null); if (v) return v; await sleep(every); } return null; };
    await call("Page.enable"); await call("Runtime.enable");
    await call("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor: 1, mobile});
    return {ev: ev2, until: until2, goto: async () => { await call("Page.navigate", {url: base.replace(/\/$/, "") + "/" + (token ? "?t=" + token : "")}); await until2(`typeof D === "object" && typeof COP === "object" && !!D.sessions`, 30000, 200); }};
  };
  const close = () => { try { proc.kill(); rmSync(prof, {recursive: true, force: true}); } catch {} };
  return {cdp, ev, until, viewport, goto, requests, shot, tab, close, onEvent: h => handlers.push(h)};
}
export function checker() {
  let good = true;
  const check = (name, cond, info) => { if (!cond) good = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 500) : ""}`); return !!cond; };
  return {check, ok: () => good};
}
export const b64 = o => Buffer.from(JSON.stringify(o)).toString("base64");
// decode SHOTB64 lines of a log into <dir>/<prefix>-<name>.png
export const DECODE = `import base64, re, sys
d = {}
for l in open(sys.argv[1], errors="replace"):
    m = re.match(r"SHOTB64:([\\w-]+):([A-Za-z0-9+/=]+)", l.strip())
    if m: d[m[1]] = d.get(m[1], "") + m[2]
for k, v in d.items(): open(f"{sys.argv[2]}/{sys.argv[3]}-{k}.png", "wb").write(base64.b64decode(v))
`;
