// two pages approve one tray card at the same moment, in a real browser, against a TEST instance only.
//   BATON_TEST_TOKEN=<token> node tests/card-once/page.mjs http://<host>:<test port> <tray item id>
// Both pages open the copilot panel, find the item's Approve, and click it in the same instant; both must settle with
// the item gone (one ran it, the other got its result). tests/card-once/e2e.py counts the sessions it started.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const [base, item] = process.argv.slice(2);
if (!base || !item || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address and a tray item id, never the real baton"); process.exit(2); }
const token = process.env.BATON_TEST_TOKEN || "";
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-once-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn("nice", ["-n19", chrome, "--headless=new", "--no-first-run", "--no-default-browser-check", "--no-sandbox", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1400,1000", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let good = true;
const check = (name, cond, info) => { if (!cond) good = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 300) : ""}`); };

async function page(url) {         // one tab with its own CDP connection
  const t = await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, {method: "PUT"}).then(r => r.json());
  const ws = new WebSocket(t.webSocketDebuggerUrl); let seq = 0; const pend = {};
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { pend[j.id](j.result); delete pend[j.id]; } };
  await new Promise(r => ws.onopen = r);
  const cdp = (method, params = {}) => new Promise(res => { const id = ++seq; pend[id] = res; ws.send(JSON.stringify({id, method, params})); });
  const ev = async e => { const r = await cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
  const until = async (e, ms) => { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(e).catch(() => null); if (v) return v; await sleep(200); } return null; };
  await cdp("Page.enable"); await cdp("Runtime.enable");
  await cdp("Page.navigate", {url});
  return {ev, until, close: () => ws.close()};
}

try {
  for (let i = 0; i < 40; i++) { await sleep(250); if (await fetch(`http://127.0.0.1:${port}/json/version`).then(r => r.ok).catch(() => false)) break; }
  const url = base.replace(/\/$/, "") + "/" + (token ? "?t=" + token : "");
  const [A, B] = await Promise.all([page(url), page(url)]);
  const btn = `document.querySelector('#copdec .deci[data-id=${JSON.stringify(item)}] [data-dec="approve"]')`;
  for (const [n, p] of [["A", A], ["B", B]]) {
    await p.until(`typeof copToggle === "function" && typeof DEC === "object"`, 20000);
    await p.ev(`WAIT.open = true, COP.open || copToggle(true), DEC.v++, decDraw(), 1`);
    check(`page ${n}: the tray shows the card's Approve`, !!(await p.until(`!!${btn}`, 20000)));
  }
  // what each page asks the server and what it answers (printed when a check fails)
  const spy = `window.CALLS = []; if (!window.__f) { window.__f = fetch; window.fetch = async (u, o) => { const r = await __f(u, o);
    if (/\\/api\\/(copilot\\/batch|new|send|key|exit)/.test(u)) { const t = await r.clone().text().catch(() => "?"); CALLS.push([String(u).replace(/.*\\/api\\//, ""), o?.body?.slice(0, 300), r.status, t.slice(0, 300)]); }
    return r; }; } 1`;
  await A.ev(spy); await B.ev(spy);
  // the same instant in both pages: each evaluates its click without waiting for the other
  await Promise.all([A.ev(`${btn}?.click(), 1`), B.ev(`${btn}?.click(), 1`)]);
  for (const [n, p] of [["A", A], ["B", B]]) {
    const gone = await p.until(`!${btn}`, 30000);
    check(`page ${n}: the item leaves its tray`, !!gone);
    const err = await p.ev(`[...document.querySelectorAll(".toast")].map(t => t.textContent).join(" | ")`).catch(() => "");
    check(`page ${n}: no error toast`, !/didn't go through|error|failed/i.test(err || ""), err);
    const calls = await p.until(`CALLS.length && CALLS.every(c => c[3] !== "?") && CALLS`, 30000);
    check(`page ${n}: its approve reached the server and was answered`, !!calls && calls.every(c => c[2] === 200), calls);
    console.log(`   page ${n}: ${JSON.stringify(calls).slice(0, 600)}`);
  }
  A.close(); B.close();
} catch (e) { check("page run", false, String(e)); }
proc.kill(); await sleep(300); try { rmSync(prof, {recursive: true, force: true}); } catch {}
process.exit(good ? 0 : 1);
