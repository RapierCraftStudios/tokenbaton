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
// since the chat labels (2026-12-13) a reply's cards are labels in the chat and items in the Decisions tray. The newest
// reply with labels; one card of it by kind (nth of that kind): its label in the chat (state; the title has the server's
// whole result) and its item in the tray (what it does, Approve, Dismiss)
const MSG = `[...document.querySelectorAll("#coplog .cm.ai")].filter(x => x.querySelector(".clab")).at(-1)`;
const IDX = (k, n) => `(() => { const mi = COP.items.findLastIndex(it => it.k === "ai" && (it.acts || []).length); const L = COP.items[mi].acts.map((c, i) => c.do === ${JSON.stringify(k)} ? i : -1).filter(i => i >= 0); return [mi, L[${n}]]; })()`;
const LAB = (k, n = 0) => `((m) => document.querySelector('#coplog .clab[data-lab="' + m[0] + ":" + m[1] + '"]'))(${IDX(k, n)})`;
const CARD = (k, n = 0) => `((m) => { const x = labItem(m[0], m[1]); return x ? document.querySelector('#copdec .deci[data-id="' + CSS.escape(x.id) + '"]') : null; })(${IDX(k, n)})`;
const text = async (k, n = 0) => (await ev(`${CARD(k, n)}?.innerText || ""`)).replace(/\s+/g, " ");
const ltitle = (k, n = 0) => `(${LAB(k, n)}?.title || "")`;
const APPROVE = (k, n = 0) => `${CARD(k, n)}?.querySelector('[data-dec="approve"], [data-cx="ok"]')`;
const click = sel => ev(`(() => { const b = ${sel}; if (!b) return false; b.click(); return true; })()`);
async function propose(cards, want) {
  const n0 = await ev(`COP.items.length`);
  await ev(`copSend(${JSON.stringify("[sflow:" + b64(cards) + "] propose these")}), 1`);
  return until(`COP.items.length > ${n0} && !COP.busy && !COP.items.at(-1).live && ${MSG}?.querySelectorAll(".clab").length >= ${want} && (DEC.v++, decDraw(), true)`, 30000);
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
  await ev(`copToggle(true), WAIT.open = true, 1`);
  await until(`!!document.getElementById("coplog") && !COP.loading`, 10000);

  // round 1: a new card with everything, an exit card for a clean session
  const newCard = {do: "new", dir: cfg.dir, name: "Fix login", group: "auth", track: "k1", worktree: true, prompt: "fix the login redirect loop"};
  check("round 1: the reply with a new card and an exit card arrived", await propose([newCard, {do: "exit", to: P[0]}], 2));
  await until(`!!${CARD("new")} && !!${CARD("exit")}`, 10000);
  let t = await text("new");
  check("new card: labelled Start session", /Start session/i.test(t), t);
  check("new card: its prompt shown", t.includes(newCard.prompt) || await ev(`${CARD("new")}?.querySelector("textarea.cbody")?.value`) === newCard.prompt, t);   // this page's copy (a text box) or the server's (text)
  check("new card: name line", /name Fix login/.test(t), t);
  check("new card: group line", /group auth/.test(t), t);
  check("new card: worktree line", /new worktree off origin\/main/.test(t), t);
  check("new card: tracker line shows the tracker's title", /tracker Login redirect fix/.test(t), t);
  t = await text("exit");
  check("exit card: labelled End session", /End session/i.test(t), t);
  check("exit card: says when it sends /exit", /sends \/exit once it is idle, its own changes committed and its own commits pushed/.test(t), t);
  check("exit card: has Approve and Dismiss", await ev(`!!${CARD("exit")}?.querySelector('[data-dec="approve"], [data-cx="ok"]') && !!${CARD("exit")}?.querySelector('[data-dec="dismiss"], [data-cx="dismiss"]')`));
  check("the chat shows labels only: 'start → Fix login · waiting', 'exit → … · waiting'", await ev(`/^start → Fix login · waiting$/.test(${ltitle("new")}) && /^exit → .+ · waiting$/.test(${ltitle("exit")}) && !document.querySelector("#coplog .card, #coplog [data-cx]")`), await ev(`[${ltitle("new")}, ${ltitle("exit")}]`));
  await shot("1-cards-proposed");

  await click(APPROVE("new"));
  check("new card: approved in the tray, its label carries the server's 'started in worktree ...' text",
    await until(`/started in worktree fix-login \\(fix-login\\) · on tracker k1/.test(${ltitle("new")})`, 30000), await ev(ltitle("new")));

  await ctl("/dirty/1");                                   // after the card was proposed: it is no longer clean
  await click(APPROVE("exit"));
  check("exit card on a dirty session: its label shows the server's reason",
    await until(`/failed: not ending it: untracked files/.test(${ltitle("exit")})`, 15000), await ev(ltitle("exit")));
  check("exit card: back in the tray with the reason and Try again, and not marked done", await until(`!!${APPROVE("exit")} && /not ending it: untracked files/.test(${CARD("exit")}?.innerText || "") && !/ · (exit sent|sent)/.test(${ltitle("exit")})`, 8000), await text("exit"));
  check("nothing was typed into the dirty session", (await ctl("/typed/1")).trim() === "");
  await shot("2-exit-blocked");
  await ctl("/clean/1");
  await sleep(600); await click(APPROVE("exit"));
  check("after cleaning, approving again: its label reads 'sent /exit'", await until(`/sent \\/exit/.test(${ltitle("exit")})`, 15000), await ev(ltitle("exit")));
  let typed = ""; for (let i = 0; i < 20 && !/^\/exit$/m.test(typed); i++) { typed = await ctl("/typed/1"); await sleep(250); }
  check("the stand-in session was typed /exit, once", typed.trim() === "/exit", typed);

  // round 2: approve all with a new card and two exit cards (one session goes dirty after the proposal)
  const new2 = {do: "new", dir: cfg.dir, name: "Add docs", group: "docs", worktree: true, prompt: "write the docs page"};
  check("round 2: the reply with a new card and two exit cards arrived", await propose([new2, {do: "exit", to: P[1]}, {do: "exit", to: P[2]}], 3));
  await ctl("/dirty/3");
  await ev(`window.__f = []; const of = window.fetch; window.fetch = function (u, o) { try { window.__f.push((typeof u === "string" ? u : u.url) + " " + ((o && o.method) || "GET")); } catch {} return of.apply(this, arguments); }, 1`);
  await until(`!!${CARD("exit", 1)}`, 10000);
  check("round 2: the tray's Approve all covers the three cards", await ev(`/Approve all recommended · 3/.test(document.querySelector('#copdec [data-dec="all"]')?.innerText || "")`), await ev(`document.querySelector('#copdec [data-dec="all"]')?.innerText`));
  await click(`document.querySelector('#copdec [data-dec="all"]')`);
  check("approve-all: the new card's label shows 'started in worktree add-docs (add-docs)'", await until(`/started in worktree add-docs \\(add-docs\\)/.test(${ltitle("new")})`, 30000), await ev(ltitle("new")));
  check("approve-all: the clean session's exit label shows 'sent /exit'", await until(`/sent \\/exit/.test(${ltitle("exit", 0)})`, 30000), await ev(ltitle("exit", 0)));
  check("approve-all: the dirty session's exit label shows the reason", await until(`/not ending it: untracked files/.test(${ltitle("exit", 1)})`, 30000), await ev(ltitle("exit", 1)));
  check("approve-all: the refused card is back in the tray, and counted, once its label says so", await ev(`decLive().filter(x => x.card?.to === ${JSON.stringify(P[2])}).length === 1`), await ev(`[decLive().map(x => [x.id, x.card?.to]), [...DEC.gone.keys()]]`));
  const urls = await ev(`window.__f`), api = urls.filter(u => /\/api\//.test(u));
  check("approve-all went through /api/copilot/batch", api.some(u => /\/api\/copilot\/batch POST/.test(u)), api);
  check("approve-all made no /api/exit and no /api/new request of its own", !api.some(u => /\/api\/(exit|new)\b/.test(u)), api);
  typed = ""; for (let i = 0; i < 20 && !/^\/exit$/m.test(typed); i++) { typed = await ctl("/typed/2"); await sleep(250); }
  check("approve-all: the clean session was typed /exit", typed.trim() === "/exit", typed);
  check("approve-all: the dirty session was typed nothing", (await ctl("/typed/3")).trim() === "");
  await shot("3-approve-all");

  // a dirty session's folder is deleted (a removed worktree): nothing is left there, its card may run and says why
  await ctl("/dirty/5"); await ctl("/gone/5");
  check("folder gone: the reply with its exit card arrived", await propose([{do: "exit", to: P[4]}], 1));
  check("folder gone: the tray's card says 'may exit: folder gone', with Approve", await until(`/may exit: folder gone/.test(${CARD("exit")}?.innerText || "") && !!${APPROVE("exit")}`, 15000), await text("exit"));
  check("folder gone: the card fits its column", await ev(`(() => { const e = ${CARD("exit")}; return !!e && e.scrollWidth <= e.clientWidth + 1; })()`));
  await shot("3b-exit-folder-gone");
  await click(APPROVE("exit"));
  check("folder gone: its label ends as 'sent /exit (folder gone)'", await until(`/sent \\/exit \\(folder gone\\)/.test(${ltitle("exit")})`, 15000), await ev(ltitle("exit")));
  await until(`!D.decisions.items.some(x => x.to === ${JSON.stringify(P[4])})`, 15000);      // the server's tray has let it go: round 3 counts from here

  // round 3: an exit card for a session that can't end when it is proposed (a lasting reason: untracked files). It is
  // blocked at once: the reason on the label and in the tray, no Approve, out of every count; checked on desktop and at 390 px
  await ctl("/dirty/4");
  const n0 = await ev(`decLive().length`);
  check("round 3: the reply with an exit card for a dirty session arrived", await propose([{do: "exit", to: P[3]}], 1));
  check("blocked at proposal: its label reads '… · blocked: untracked files'", await until(`/ · blocked: untracked files/.test(${ltitle("exit")})`, 10000), await ev(ltitle("exit")));
  check("blocked: not among what waits on you, only behind the fold", await until(`!!document.querySelector('#copdec [data-dec="rest"]')`, 15000) && await ev(`!${CARD("exit")}`), await text("exit"));
  await ev(`document.querySelector('#copdec [data-dec="rest"]').click(), 1`);
  check("blocked: the tray shows the card with its reason", await until(`/blocked: untracked files/.test(${CARD("exit")}?.innerText || "")`, 15000), await text("exit"));
  check("blocked: the tray item is the server's (not this page's copy)", await until(`(() => { const m = ${IDX("exit", 0)}; const x = labItem(m[0], m[1]); return !!x && !x.local && x.blocked === "untracked files"; })()`, 15000));
  check("blocked: no Approve on it, Dismiss still there", await ev(`!${APPROVE("exit")} && !!${CARD("exit")}?.querySelector('[data-dec="dismiss"]')`), await text("exit"));
  check("blocked: out of the waiting count", await ev(`decLive().length === ${n0} && (document.querySelector("#decbtn .decn")?.textContent || "") === ${JSON.stringify(n0 ? String(n0) : "")}`),
    await ev(`[decLive().length, document.querySelector("#decbtn .decn")?.textContent]`));
  check("blocked: approve-all doesn't take it", await ev(`!/Approve all recommended · ${n0 + 1}/.test(document.querySelector('#copdec [data-dec="all"]')?.innerText || "")`));
  check("blocked: the tray header says none waiting for it", await ev(`!/\\b${n0 + 1} waiting/.test(document.querySelector("#copdec .dech")?.innerText || "")`), await ev(`document.querySelector("#copdec .dech")?.innerText`));
  const ms = await ev(`(() => { const t0 = performance.now(); DEC.v++; decDraw(); return performance.now() - t0; })()`);
  check("the tray with the blocked card draws in under 100 ms", ms < 100, ms);
  check("blocked: nothing was typed into that session", (await ctl("/typed/4")).trim() === "");
  check("desktop: the blocked card fits its column (no horizontal overflow)", await ev(`(() => { const e = ${CARD("exit")}; return !!e && e.scrollWidth <= e.clientWidth + 1; })()`));
  await ev(`${CARD("exit")}?.scrollIntoView({block: "center"}), 1`); await sleep(200);
  await shot("4-exit-blocked-desktop");
  await cdp("Emulation.setDeviceMetricsOverride", {width: 390, height: 844, deviceScaleFactor: 2, mobile: true});
  await sleep(500);
  await ev(`decSheet(true), DEC.v++, decDraw(), 1`);
  const PH = `[...document.querySelectorAll("#decsheetb .deci.blocked")].find(e => /blocked: untracked files/.test(e.innerText))`;
  check("390 px: the Decisions sheet shows the blocked card with its reason", await until(`!!${PH}`, 8000), await ev(`document.querySelector("#decsheetb")?.innerText?.slice(0, 400)`));
  check("390 px: no Approve on it", await ev(`!${PH}?.querySelector('[data-dec="approve"]')`));
  check("390 px: it fits the screen (no horizontal scroll, the card within 390 px)", await ev(`(() => { const e = ${PH}, r = e.getBoundingClientRect(); return document.documentElement.scrollWidth <= 390 && r.right <= 390 && e.scrollWidth <= e.clientWidth + 1; })()`),
    await ev(`(() => { const e = ${PH}, r = e?.getBoundingClientRect(); return [document.documentElement.scrollWidth, r?.left, r?.right, e?.scrollWidth, e?.clientWidth]; })()`));
  check("390 px: the sheet's title counts only what waits", await ev(`(document.querySelector("#decsheet .dst")?.textContent || "") === "Decisions · ${n0}"`), await ev(`document.querySelector("#decsheet .dst")?.textContent`));
  await ev(`${PH}?.scrollIntoView({block: "center"}), 1`); await sleep(200);
  await shot("5-exit-blocked-390");
  await ev(`decSheet(false), 1`);
  check("390 px: the waiting badge over the chat doesn't count it", await ev(`(() => { const b = document.querySelector("#copbar .cwait b"); return ${n0} ? b?.textContent === "${n0}" : !b; })()`), await ev(`document.querySelector("#copbar")?.innerText`));
} catch (e) { check("page run", false, String(e && e.stack || e)); }
proc.kill(); try { rmSync(prof, {recursive: true, force: true}); } catch {}
process.exit(good ? 0 : 1);
