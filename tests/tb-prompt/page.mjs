// tests/tb-prompt/e2e.sh's browser check, against a TEST baton only (never :7461/:7465/:7471):
//   TB_PANES=%1,%2 TB_CLICK=%1 node tests/tb-prompt/page.mjs <sign-in url>
// Waiting lists the windows on tokenbaton's prompt under "Needs you", each with an Enter and a q button and the prompt's
// question; a click on TB_CLICK's Enter button presses it (the shell side checks what the window did).
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const base = process.argv[2], panes = (process.env.TB_PANES || "").split(",").filter(Boolean), click = process.env.TB_CLICK || "";
if (!base || !panes.length || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's sign-in url and TB_PANES"); process.exit(2); }
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-tbprompt-e2e-")), port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-sandbox", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0, fails = 0; const pend = {};
const cdp = (m, p = {}) => new Promise(res => { const id = ++seq; pend[id] = res; ws.send(JSON.stringify({id, method: m, params: p})); });
const ev = async e => { const r = await cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
const ok = (c, m, info) => { console.log((c ? "PASS " : "FAIL ") + m + (!c && info !== undefined ? "  · " + JSON.stringify(info).slice(0, 400) : "")); if (!c) fails++; };
const until = async (e, ms = 15000) => { for (let t = 0; t < ms; t += 200) { if (await ev(e).catch(() => false)) return true; await sleep(200); } return false; };
const P = JSON.stringify(panes);
const rows = `JSON.stringify(${P}.map(id => { const r = document.querySelector('.wr[data-k="' + id + '"]'); return r && {cls: r.className, keys: [...r.querySelectorAll(".wo")].map(b => b.dataset.wk), su: r.querySelector(".wsu")?.textContent || ""}; }))`;
try {
  let list; for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { pend[j.id](j.result); delete pend[j.id]; } };
  await new Promise(r => ws.onopen = r); await cdp("Page.enable"); await cdp("Runtime.enable");
  await cdp("Emulation.setDeviceMetricsOverride", {width: 1440, height: 900, deviceScaleFactor: 1, mobile: false});
  await cdp("Page.navigate", {url: base.replace(/#.*$/, "") + "#mode=inbox"});
  ok(await until(`typeof D === "object" && Array.isArray(D.sessions) && D.sessions.length > 0`, 20000), "the page loads its sessions");
  const all = `${P}.every(id => { const r = document.querySelector('.wr.ask[data-k="' + id + '"]'); return r && [...r.querySelectorAll(".wo")].map(b => b.dataset.wk).join() === "Enter,q"; })`;
  ok(await until(all, 20000), `Waiting lists ${panes.join(" ")} under Needs you, with Enter and q buttons`, await ev(rows).catch(() => null));
  const su = JSON.parse(await ev(rows))[0]?.su || "";
  ok(/on the next account/.test(su) && /\(q\)\?$/.test(su.trim()), "the row says what Enter and q do", su);
  ok(await ev(`(document.querySelector(".wlh .wlc")?.textContent || "").includes("need")`), "the header counts them as needing you", await ev(`document.querySelector(".wlh .wlc")?.textContent`));
  if (click) {
    await ev(`document.querySelector('.wr[data-k="${click}"] .wo[data-wk="Enter"]').click()`);
    ok(await until(`!(D.sessions || []).some(s => s.id === ${JSON.stringify(click)} && s.state === "ask")`, 20000), `a click on ${click}'s Enter: it leaves Needs you`,
       await ev(rows).catch(() => null));
  }
} catch (e) { ok(false, "page run: " + e.message); }
finally { try { ws?.close(); } catch {} proc.kill("SIGKILL"); await sleep(300); rmSync(prof, {recursive: true, force: true}); }
console.log(fails ? `page: ${fails} failed` : "page: all passed");
process.exit(fails ? 1 : 0);
