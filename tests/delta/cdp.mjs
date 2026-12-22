// a headless Chromium page over CDP, for tests/delta/*.mjs
import {spawn} from "node:child_process"; import {existsSync, mkdtempSync, readdirSync, rmSync, writeFileSync} from "node:fs"; import {tmpdir} from "node:os"; import {join} from "node:path";
export const sleep = ms => new Promise(r => setTimeout(r, ms));
export async function browser() {
  const pw = `${process.env.HOME}/.cache/ms-playwright`;
  const chrome = process.env.CHROME || readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1]).map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync);
  const prof = mkdtempSync(join(tmpdir(), "baton-delta-")), port = 9300 + Math.floor(Math.random() * 600);
  const proc = spawn(chrome, ["--headless=new", "--no-first-run", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, "--hide-scrollbars", "about:blank"], {stdio: "ignore"});
  const list = async m => (await fetch(`http://127.0.0.1:${port}/json${m || ""}`, m ? {method: "PUT"} : {})).json();
  for (let i = 0; ; i++) { try { await list(); break; } catch (e) { if (i > 100) throw e; await sleep(100); } }
  const page = async (w, h, init = "") => {
    const t = await list("/new?about:blank"), ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
    let seq = 0; const pend = {}, on = [], P = {errs: [], id: t.id};
    P.cdp = (method, params = {}) => new Promise(res => { const id = ++seq; pend[id] = res; ws.send(JSON.stringify({id, method, params})); });
    ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id) { pend[m.id]?.(m.result || m); delete pend[m.id]; } else on.forEach(f => f(m.method, m.params)); };
    P.on = f => on.push(f);
    P.on((m, p) => { if (m === "Runtime.exceptionThrown") P.errs.push(p.exceptionDetails.exception?.description || p.exceptionDetails.text);
      if (m === "Runtime.consoleAPICalled" && p.type === "warning" && /sessions|snapshot/.test(p.args[0]?.value)) P.errs.push(p.args.map(a => a.value || a.description).join(" ")); });
    P.ev = async x => { const r = await P.cdp("Runtime.evaluate", {expression: x, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error((r.exceptionDetails.exception?.description || r.exceptionDetails.text) + "\n in: " + x.slice(0, 200)); return r.result?.value; };
    P.until = async (x, ms = 10000) => { for (const t0 = Date.now(); Date.now() - t0 < ms; await sleep(100)) if (await P.ev(x).catch(() => false)) return true; return false; };
    P.shot = async f => writeFileSync(f, Buffer.from((await P.cdp("Page.captureScreenshot", {format: "png"})).data, "base64"));
    await P.cdp("Page.enable"); await P.cdp("Runtime.enable"); await P.cdp("Network.enable");
    await P.cdp("Emulation.setDeviceMetricsOverride", {width: w, height: h, deviceScaleFactor: 1, mobile: w < 700}); if (w < 700) await P.cdp("Emulation.setTouchEmulationEnabled", {enabled: true});
    if (init) await P.cdp("Page.addScriptToEvaluateOnNewDocument", {source: init});
    P.close = () => { ws.close(); return fetch(`http://127.0.0.1:${port}/json/close/${t.id}`).catch(() => {}); };
    return P;
  };
  return {page, close: async () => { const gone = new Promise(r => proc.once("exit", r)); proc.kill(); await Promise.race([gone, sleep(10000)]);
    for (let i = 0; i < 20; i++) { try { rmSync(prof, {recursive: true, force: true}); break; } catch (e) { await sleep(250); } }      // its helpers write a moment longer
  }};
}
