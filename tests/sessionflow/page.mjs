// the copilot panel's session-flow cards in a real browser, against a TEST instance only (never :7461/:7465 or live).
//   CFG='{"dir":..,"p":[%1,%2,%3,%4],"ctl":"http://host:port"}' node tests/sessionflow/page.mjs http://<host>:<test port>
// Started by tests/sessionflow/page.sh, which runs the instance with a stand-in copilot (tests/sessionflow/fake-cop.py:
// answers [sflow:<base64 cards>] with those cards), four idle stand-in sessions in clean git clones (p[0..3]) and a
// small control server (ctl) that makes a clone dirty or clean and reports what a session was typed.
// Checks: a "new" card shows name, group, worktree and tracker lines and Approve shows the server's "started in worktree
// ..."; an "exit" card on a dirty session shows the server's reason and types nothing, "Try again" once clean says
// "sent /exit"; Approve all with exit cards goes through /api/copilot/batch (no /api/exit, no /api/new); an exit card
// proposed for a session that can't end shows "✕ can't end it now: ...". SHOT=1 prints screenshots as SHOTB64:<name>:<base64 chunk> lines.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const base = process.argv[2], cfg = JSON.parse(process.env.CFG || "{}"), P = cfg.p || [];
if (!base || P.length < 4 || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address and CFG, never the real baton"); process.exit(2); }
const token = process.env.BATON_TEST_TOKEN || "";
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-sflow-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", "--no-sandbox", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1400,2200", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise(res => { const id = ++seq; pend[id] = res; ws.send(JSON.stringify({id, method, params})); });
const ev = async e => { const r = await cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(e, ms) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(e).catch(() => null); if (v) return v; await sleep(150); } return null; }
let good = true;
const check = (name, cond, info) => { if (!cond) good = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 500) : ""}`); };
const ctl = async path => (await fetch(cfg.ctl + path)).text();
const shot = async name => { if (!process.env.SHOT) return; const {data} = await cdp("Page.captureScreenshot", {format: "png"}); for (let i = 0; i < data.length; i += 4000) console.log(`SHOTB64:${name}:${data.slice(i, i + 4000)}`); };   // short lines: a relay may cut long ones
const b64 = o => Buffer.from(JSON.stringify(o)).toString("base64");
// the newest copilot reply that carries cards; one card of it by kind (nth of that kind)
const MSG = `[...document.querySelectorAll("#coplog .cm.ai")].filter(x => x.querySelector(".card")).at(-1)`;
const CARD = (k, n = 0) => `${MSG}?.querySelectorAll(".card.k-${k}")[${n}]`;
const text = async (k, n = 0) => (await ev(`${CARD(k, n)}?.innerText || ""`)).replace(/\s+/g, " ");
const click = sel => ev(`(() => { const b = ${sel}; if (!b) return false; b.click(); return true; })()`);
async function propose(cards, want) {
  const n0 = await ev(`COP.items.length`);
  await ev(`copSend(${JSON.stringify("[sflow:" + b64(cards) + "] propose these")}), 1`);
  return until(`COP.items.length > ${n0} && !COP.busy && !COP.items.at(-1).live && ${MSG}?.querySelectorAll(".card").length >= ${want}`, 30000);
}
try {
  let list; for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { pend[j.id](j.result); delete pend[j.id]; } };
  await new Promise(r => ws.onopen = r); await cdp("Page.enable"); await cdp("Runtime.enable");
  await cdp("Emulation.setDeviceMetricsOverride", {width: 1400, height: 2200, deviceScaleFactor: 1, mobile: false});
  await cdp("Page.navigate", {url: base.replace(/\/$/, "") + "/" + (token ? "?t=" + token : "")});
  await until(`typeof D === "object" && !!D.sessions`, 20000);
  await until(`D.sessions.some(s => s.id === ${JSON.stringify(P[0])})`, 20000);
  await ev(`copToggle(true), 1`);
  await until(`!!document.getElementById("coplog") && !COP.loading`, 10000);

  // round 1: a new card with everything, an exit card for a clean session
  const newCard = {do: "new", dir: cfg.dir, name: "Fix login", group: "auth", track: "k1", worktree: true, prompt: "fix the login redirect loop"};
  check("round 1: the reply with a new card and an exit card arrived", await propose([newCard, {do: "exit", to: P[0]}], 2));
  let t = await text("new");
  check("new card: labelled Start session", /Start session/i.test(t), t);
  check("new card: prompt in its box", await ev(`${CARD("new")}?.querySelector("textarea.cbody")?.value`) === newCard.prompt);
  check("new card: name line", /name Fix login/.test(t), t);
  check("new card: group line", /group auth/.test(t), t);
  check("new card: worktree line", /⎇ new worktree off origin\/main/.test(t), t);
  check("new card: tracker line shows the tracker's title", /tracker Login redirect fix/.test(t), t);
  t = await text("exit");
  check("exit card: labelled End session", /End session/i.test(t), t);
  check("exit card: says when it sends /exit", /sends \/exit once it is idle, its worktree clean and every commit pushed/.test(t), t);
  check("exit card: has Approve and Dismiss", await ev(`!!${CARD("exit")}?.querySelector('[data-cx="ok"]') && !!${CARD("exit")}?.querySelector('[data-cx="dismiss"]')`));
  await shot("1-cards-proposed");

  await click(`${CARD("new")}?.querySelector('[data-cx="ok"]')`);
  check("new card: Approve shows the server's 'started in worktree ...' text",
    await until(`/started in worktree fix-login \\(fix-login\\) · on tracker k1/.test(${CARD("new")}?.querySelector(".cst.ok")?.innerText || "")`, 30000), await text("new"));

  await ctl("/dirty/1");                                   // after the card was proposed: it is no longer clean
  await click(`${CARD("exit")}?.querySelector('[data-cx="ok"]')`);
  check("exit card on a dirty session: Approve shows the server's reason",
    await until(`/not ending it: untracked files/.test(${CARD("exit")}?.querySelector(".cst.bad")?.innerText || "")`, 15000), await text("exit"));
  check("exit card: it offers Try again, and isn't marked done", await ev(`/Try again/.test(${CARD("exit")}?.querySelector('[data-cx="ok"]')?.innerText || "") && !${CARD("exit")}?.querySelector(".cst.ok")`), await text("exit"));
  check("nothing was typed into the dirty session", (await ctl("/typed/1")).trim() === "");
  await shot("2-exit-blocked");
  await ctl("/clean/1");
  await click(`${CARD("exit")}?.querySelector('[data-cx="ok"]')`);
  check("after cleaning, Try again shows 'sent /exit'", await until(`/sent \\/exit/.test(${CARD("exit")}?.querySelector(".cst.ok")?.innerText || "")`, 15000), await text("exit"));
  let typed = ""; for (let i = 0; i < 20 && !/^\/exit$/m.test(typed); i++) { typed = await ctl("/typed/1"); await sleep(250); }
  check("the stand-in session was typed /exit, once", typed.trim() === "/exit", typed);

  // round 2: approve all with a new card and two exit cards (one session goes dirty after the proposal)
  const new2 = {do: "new", dir: cfg.dir, name: "Add docs", group: "docs", worktree: true, prompt: "write the docs page"};
  check("round 2: the reply with a new card and two exit cards arrived", await propose([new2, {do: "exit", to: P[1]}, {do: "exit", to: P[2]}], 3));
  await ctl("/dirty/3");
  await ev(`window.__f = []; const of = window.fetch; window.fetch = function (u, o) { try { window.__f.push((typeof u === "string" ? u : u.url) + " " + ((o && o.method) || "GET")); } catch {} return of.apply(this, arguments); }, 1`);
  check("round 2: an Approve all button covers the three cards", await ev(`/Approve all 3/.test(${MSG}?.querySelector('[data-all="ok"]')?.innerText || "")`));
  await click(`${MSG}?.querySelector('[data-all="ok"]')`);
  check("approve-all: the new card shows 'started in worktree add-docs (add-docs)'", await until(`/started in worktree add-docs \\(add-docs\\)/.test(${CARD("new")}?.querySelector(".cst.ok")?.innerText || "")`, 30000), await text("new"));
  check("approve-all: the clean session's exit card shows 'sent /exit'", await until(`/sent \\/exit/.test(${CARD("exit", 0)}?.querySelector(".cst.ok")?.innerText || "")`, 30000), await text("exit", 0));
  check("approve-all: the dirty session's exit card shows the reason", await until(`/not ending it: untracked files/.test(${CARD("exit", 1)}?.querySelector(".cst.bad")?.innerText || "")`, 30000), await text("exit", 1));
  const urls = await ev(`window.__f`), api = urls.filter(u => /\/api\//.test(u));
  check("approve-all went through /api/copilot/batch", api.some(u => /\/api\/copilot\/batch POST/.test(u)), api);
  check("approve-all made no /api/exit and no /api/new request of its own", !api.some(u => /\/api\/(exit|new)\b/.test(u)), api);
  typed = ""; for (let i = 0; i < 20 && !/^\/exit$/m.test(typed); i++) { typed = await ctl("/typed/2"); await sleep(250); }
  check("approve-all: the clean session was typed /exit", typed.trim() === "/exit", typed);
  check("approve-all: the dirty session was typed nothing", (await ctl("/typed/3")).trim() === "");
  await shot("3-approve-all");

  // round 3: an exit card for a session that can't end when it is proposed
  await ctl("/dirty/4");
  check("round 3: the reply with an exit card for a dirty session arrived", await propose([{do: "exit", to: P[3]}], 1));
  t = await text("exit");
  check("blocked at proposal: shown as '✕ can't end it now: untracked files'", /✕ can't end it now: untracked files/.test(t), t);
  check("blocked at proposal: no Approve button", await ev(`!${CARD("exit")}?.querySelector('[data-cx="ok"]')`));
  await shot("4-exit-invalid");
} catch (e) { check("page run", false, String(e && e.stack || e)); }
proc.kill(); try { rmSync(prof, {recursive: true, force: true}); } catch {}
process.exit(good ? 0 : 1);
