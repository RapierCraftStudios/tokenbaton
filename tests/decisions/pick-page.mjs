// a question's option pick in a real browser, against a TEST instance only (never :7461/:7465 or live).
//   BATON_TEST_TOKEN=<token> node tests/decisions/pick-page.mjs http://<host>:<test port> <session pane id>
// Started by tests/decisions/pick-e2e.sh, which seeded three open questions to a stand-in session and checks what
// that session's pane received. The page here does it the way the owner does: real clicks, real /api calls; only
// copSend/copQueue (a real copilot turn) are replaced by a recorder.
//   q1 shown from its record (as after a reload): picking "About 18" runs that option's card on the server
//   q2 shown from its record: an answer in the owner's own words runs no card, and the copilot is told so
//   q3 in a 30-minute-old reply on the page: picking "Go" still runs its card (the pick is the approval)
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2], T = process.argv[3];
if (!base || !T || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address and pane, never the real baton"); process.exit(2); }
const token = process.env.BATON_TEST_TOKEN || "";
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-pick-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", "--no-sandbox", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1400,1000", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params})); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 200) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 400) : ""}`); };
const pick = (sel, label) => ev(`(() => { const b = [...document.querySelectorAll(${JSON.stringify(sel + " [data-qo]")})].find(b => b.querySelector(".dqbl").firstChild.textContent.trim() === ${JSON.stringify(label)}); if (!b) return false; b.click(); return true; })()`);
const msg = q => until(`(__msgs.find(m => m.startsWith("ANSWER [${q}]")) || "")`, 15000);

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise(r => ws.addEventListener("open", r));
  ws.addEventListener("message", m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej(new Error(j.error.message)) : pend[j.id].res(j.result)); delete pend[j.id]; } });
  await cdp("Page.enable"); await cdp("Runtime.enable");
  await cdp("Page.navigate", {url: base.replace(/\/$/, "") + "/" + (token ? "?t=" + token : "")});
  await until(`typeof D === "object" && typeof COP === "object" && !!D.sessions && D.sessions.some(s => s.id === ${JSON.stringify(T)})`, 30000, 300);
  await ev(`window.__msgs = []; window.copSend = m => { __msgs.push(m); }; window.copQueue = m => { __msgs.push(m); }; COP.open || copToggle(true); 1`);
  await until(`Array.isArray(COP.items) && !COP.loading`, 10000);
  await ev(`copQsLoad()`);

  // q1, shown from its record: a pick runs its card on the server
  await until(`!!document.querySelector('#copqs .dq[data-qid="q1"] [data-qo]')`, 10000);
  check("q1 is shown from its record (Pending questions)", await ev(`+document.querySelector('#copqs .dq[data-qid="q1"]').dataset.m === -1`));
  check("q1: clicked 'About 18'", await pick('#copqs .dq[data-qid="q1"]', "About 18"));
  const m1 = await msg("q1");
  check("q1: the copilot hears the pick and that its card ran", /^ANSWER \[q1\] Say '~18' or 'around twenty' sessions\?: About 18 \(I approved the card for it\)$/.test(m1), m1);

  // q2, shown from its record: an answer in the owner's own words runs nothing
  await until(`!!document.querySelector('#copqs .dq[data-qid="q2"] [data-qtxt]')`, 10000);
  await ev(`(() => { document.querySelector('#copqs .dq[data-qid="q2"] [data-qtxt]').value = "Round them to hundreds"; document.querySelector('#copqs .dq[data-qid="q2"] [data-qsend]').click(); return 1; })()`);
  const m2 = await msg("q2");
  check("q2: own words tell the copilot plainly that nothing was sent", /^ANSWER \[q2\] Show the PR counts\?: Round them to hundreds \(my own words, not one of the options: none of the option cards ran, nothing was sent to the session\)$/.test(m2), m2);

  // q3, in a reply on this page written 30 minutes ago: the pick still runs its card (in-page, not twice)
  await ev(`(() => { const at = Date.now() / 1000 - 1800;
    COP.items.push({k: "you", t: "ep001 review"}, {k: "ai", at, doneAt: (at + 60) * 1000, t: "One decision.", acts: [
      {do: "ask", q: "q3", title: "Keep the failing-check admission?", options: ["Go", "Cut it"], to: ${JSON.stringify(T)}, why: ""},
      {do: "send", to: ${JSON.stringify(T)}, q: "q3", for: "Go", text: "PICK-E2E q3 keep the admission", state: "idle", why: ""},
      {do: "send", to: ${JSON.stringify(T)}, q: "q3", for: "Cut it", text: "PICK-E2E q3 cut the admission", state: "idle", why: ""}]});
    copDraw(); return 1; })()`);
  await until(`!!document.querySelector('#cop .dq[data-qid="q3"][data-m]:not([data-m="-1"]) [data-qo]')`, 5000);
  check("q3: its old reply's option card is marked outdated-free (no Approve of its own)", await ev(`!document.querySelector('.dq[data-qid="q3"] [data-cx="ok"]')`));
  check("q3: clicked 'Go'", await pick('#cop .dq[data-qid="q3"]:not([data-m="-1"])', "Go"));
  const m3 = await msg("q3");
  check("q3: the copilot hears the pick and that its card ran", /: Go \(I approved the card for it\)$/.test(m3), m3);
  check("q3: the picked card reads sent, the other is dropped", await ev(`(() => { const a = COP.items[COP.items.length - 1].acts; return a[1].done === "sent" && a[2].dismissed && !a[2].done; })()`));
  console.log("MSGS " + JSON.stringify(await ev(`__msgs`)));
} catch (e) { ok = false; console.log("FAIL  " + e.message); }
finally { try { ws?.close(); } catch (e) {} proc.kill(); await sleep(300); rmSync(prof, {recursive: true, force: true, maxRetries: 10, retryDelay: 200}); }
console.log(ok ? "\npage: all passed" : "\npage: FAILED"); process.exit(ok ? 0 : 1);
