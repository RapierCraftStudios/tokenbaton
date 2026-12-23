// The Waiting list, in a real browser against a TEST baton seeded by tests/waiting/seed.py (never the real one).
//   node tests/waiting/e2e.mjs <sign-in url> [shots dir]
// laptop 1440×900: groups in order, every waiting row on screen without scrolling, summaries, option buttons press
// their key, a row opens on click and keeps its typed reply across polls, a reply reaches the session, filter, j/k,
// archive (then undone), open goes to the terminal; phone 360×740 and 390×844: nothing overflows, every row's buttons are on screen.
import {spawn} from "node:child_process";
import {existsSync, mkdirSync, mkdtempSync, readdirSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const [base, shots] = process.argv.slice(2);
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("a test instance only"); process.exit(2); }
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1]).map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync);
const prof = mkdtempSync(join(tmpdir(), "baton-wait-e2e-")), port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, "--hide-scrollbars", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0, fails = 0; const pend = {};
const cdp = (m, p = {}) => new Promise(res => { const id = ++seq; pend[id] = res; ws.send(JSON.stringify({id, method: m, params: p})); });
const ev = async e => { const r = await cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
const ok = (c, m) => { console.log((c ? "ok   " : "FAIL ") + m); if (!c) fails++; };
const until = async (e, ms = 8000) => { for (let t = 0; t < ms; t += 200) { if (await ev(e).catch(() => false)) return true; await sleep(200); } return false; };
const shot = async n => { if (!shots) return; mkdirSync(shots, {recursive: true}); const {data} = await cdp("Page.captureScreenshot", {format: "png"}); writeFileSync(join(shots, n + ".png"), Buffer.from(data, "base64")); };
const key = (k, code) => cdp("Input.dispatchKeyEvent", {type: "keyDown", key: k, code, windowsVirtualKeyCode: k === "Enter" ? 13 : k === "Escape" ? 27 : k.toUpperCase().charCodeAt(0), text: k.length === 1 ? k : k === "Enter" ? "\r" : undefined}).then(() => cdp("Input.dispatchKeyEvent", {type: "keyUp", key: k, code}));
const row = name => `[...document.querySelectorAll(".wll > .wr")].find(r => r.querySelector(".wn b").textContent === ${JSON.stringify(name)})`;
async function load(w, h, mobile) {
  await cdp("Emulation.setDeviceMetricsOverride", {width: w, height: h, deviceScaleFactor: 1, mobile});
  await cdp("Page.navigate", {url: base + (base.includes("?") ? "&" : "?") + "h=" + encodeURIComponent("mode=inbox")});
  await until(`typeof D === "object" && D.sessions && D.sessions.length >= 12`, 15000);
  await ev(`ws.mode !== "inbox" && setMode("inbox"), localStorage.removeItem("baton.drafts"), 1`);
  await until(`document.querySelectorAll(".wll > .wr").length >= 10`);
  // the rows are drawn before their sessions' screen texts are here (NOPARAS), and a summary is made from that text
  const t0 = Date.now(), all = await until(`[...document.querySelectorAll(".wll > .wr.ask, .wll > .wr.idle")].every(r => r.querySelector(".wsu").textContent.trim())`, 20000);
  if (!all || Date.now() - t0 > 1000) console.log(`  (screen texts ${all ? "here" : "NOT all here"} ${Date.now() - t0} ms after the rows)`);
  await sleep(300);                                        // drawn with the next frame
  // record what the page asks the server to do
  await ev(`window.CALLS = []; if (!window.__f) { window.__f = fetch; window.fetch = (u, o) => { if (/\\/api\\/(key|send|archive)/.test(u)) CALLS.push([String(u).replace(/.*\\/api\\//, ""), JSON.parse(o?.body || "{}")]); return __f(u, o); }; } 1`);
}
try {
  let list; for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { pend[j.id](j.result); delete pend[j.id]; }
    if (j.method === "Page.javascriptDialogOpening") { console.log("  (dialog: " + j.params.type + " " + j.params.message.slice(0, 60) + ")"); cdp("Page.handleJavaScriptDialog", {accept: true}); } };
  await new Promise(r => ws.onopen = r); await cdp("Page.enable"); await cdp("Runtime.enable");

  // ── laptop ──
  await load(1440, 900, false);
  const L = await ev(`(() => { const ws = document.getElementById("ws");
    return {groups: [...document.querySelectorAll(".wll > .wgh")].map(g => g.className.split(" ")[1]),
      states: [...document.querySelectorAll(".wll > .wr")].map(r => r.className.split(" ")[1]),
      waiting: [...document.querySelectorAll(".wll > .wr.ask, .wll > .wr.idle")].map(r => r.getBoundingClientRect().bottom <= ws.getBoundingClientRect().bottom),
      rail: getComputedStyle(document.querySelector(".rail")).display, panels: ws.querySelectorAll(".panel").length,
      rowH: Math.max(...[...document.querySelectorAll(".wll > .wr")].map(r => r.offsetHeight))}; })()`);
  ok(L.groups.join() === "ask,idle,busy", "groups: needs you, your move, working (" + L.groups + ")");
  ok(L.states.join() === "ask,ask,ask,ask,idle,idle,idle,idle,idle,idle", "4 needs-you rows then 6 your-move rows; working folded");
  ok(L.waiting.length === 10 && L.waiting.every(Boolean), "all 10 waiting rows on screen at 1440×900 without scrolling");
  ok(L.rowH <= 44, `one line per row (tallest ${L.rowH}px)`);
  ok(L.rail === "none" && L.panels === 0, "no duplicate rail and no tiles in the list");
  const sum = async n => ev(`${row(n)}?.querySelector(".wsu").textContent`);
  ok(await sum("Release PR #44037") === "Bash command: gh pr merge 44037 --squash --delete-branch", "a permission prompt's summary is its command" + ` · ${await sum("Release PR #44037")}`);
  ok(await sum("Agent-ready launch ad") === "Which concept should I script?", "a question's summary is the question" + ` · ${await sum("Agent-ready launch ad")}`);
  ok(await sum("ForgeDock batch drain") === "#6898 is blocked on the macOS runner: should I retry it or skip it in this batch?", "a your-move summary is Claude's last question" + ` · ${await sum("ForgeDock batch drain")}`);
  ok(await sum("Usage ledger") === "The daily ledger is in. Lifetime totals now survive deleted transcripts.", "…or else its last message" + ` · ${await sum("Usage ledger")}`);
  ok(!(await sum("Release PR #44037")).includes("✎"), "the highlighted ❯ option is not shown as a draft");
  const opts = await ev(`[...${row("Agent-ready launch ad")}.querySelectorAll("[data-wk]")].map(b => b.dataset.wk + ":" + b.title)`);
  ok(opts.join("|") === "1:Press 1: A + B's shot|2:Press 2: A|3:Press 3: B|4:Press 4: C", "the on-screen options are buttons: " + opts.length);
  ok(await ev(`${row("Copilot tracking panel")}.querySelectorAll("[data-wk]").length === 0 && ${row("Copilot tracking panel")}.querySelectorAll("[data-wx]").length === 3`), "your-move rows: reply, open, archive, no options");
  await shot("laptop");
  // an option button presses its key and opens nothing
  await ev(`${row("Legion C: cleanup")}.querySelector('[data-wk="2"]').click(), 1`);
  await until(`CALLS.length > 0`);
  const c1 = await ev(`CALLS[0]`), legion = await ev(`${row("Legion C: cleanup")}.dataset.k`);
  ok(c1 && c1[0] === "key" && c1[1].key === "2" && c1[1].id === legion, "option 2 presses 2 in that session: " + JSON.stringify(c1));
  ok(await ev(`!${row("Legion C: cleanup")}.classList.contains("open")`), "pressing an option does not open the row");
  // a row opens on click, shows the conversation, and keeps what you type across polls
  await ev(`${row("ForgeDock batch drain")}.querySelector(".wsu").click(), 1`);
  ok(await until(`${row("ForgeDock batch drain")}.querySelector(".wx .wpp")?.textContent.includes("Six of the eight issues are merged")`), "clicking a row opens it with the end of the conversation");
  ok(await ev(`document.querySelectorAll(".wr.open").length === 1`), "only the clicked row opens");
  await ev(`(() => { const t = ${row("ForgeDock batch drain")}.querySelector("textarea"); t.focus(); t.value = "half-typed"; t.dispatchEvent(new Event("input", {bubbles: true})); })(), 1`);
  await sleep(6000);     // two polls
  ok(await ev(`(() => { const t = ${row("ForgeDock batch drain")}.querySelector("textarea"); return t.value === "half-typed" && document.activeElement === t; })()`), "a typed reply and its focus survive polls");
  await shot("laptop-open");
  await key("Escape", "Escape"); await key("Escape", "Escape");
  ok(await ev(`!${row("ForgeDock batch drain")}.classList.contains("open")`), "Esc clears the box, a second Esc closes the row");
  // reply: the reply button opens the row focused; Enter sends; it reaches the session
  await ev(`${row("Usage ledger")}.querySelector('[data-wx="reply"]').click(), 1`);
  ok(await ev(`document.activeElement === ${row("Usage ledger")}.querySelector("textarea")`), "reply opens the row with the box focused");
  await ev(`document.activeElement.value = "wl-e2e-reply-7"`);
  await key("Enter", "Enter");
  ok(await until(`!document.querySelector(".wr.open")`, 15000), "once sent, the row closes");
  const usage = await ev(`${row("Usage ledger")}?.dataset.k || CALLS.find(c => c[0] === "send")?.[1].id`);
  ok(await until(`CALLS.some(c => c[0] === "send" && c[1].text === "wl-e2e-reply-7")`), "Enter sends the reply");
  ok(await until(`fetch("/api/sessions", {headers: {"X-Board": "1"}}).then(r => r.json()).then(j => JSON.stringify(j.sessions.find(s => s.id === ${JSON.stringify(usage)})?.paras || []).includes("GOT wl-e2e-reply-7"))`, 10000), "the reply reached the session");
  // filter
  await key("/", "Slash");
  ok(await ev(`document.activeElement.id === "wlq"`), "/ focuses the list's filter");
  await ev(`(() => { const q = document.getElementById("wlq"); q.value = "infra"; q.dispatchEvent(new Event("input", {bubbles: true})); })(), 1`);
  ok(await ev(`[...document.querySelectorAll(".wll > .wr")].map(r => r.querySelector(".wn b").textContent).join("|") === "Legion C: cleanup|Marcode2 CI runners"`), "the filter matches the group");
  await key("Escape", "Escape");
  ok(await ev(`document.querySelectorAll(".wll > .wr").length >= 9 && document.activeElement.id !== "wlq"`), "Esc clears the filter");
  // j/k and Enter
  await ev(`document.activeElement.blur(), 1`);
  await key("j", "KeyJ"); await key("j", "KeyJ"); await key("k", "KeyK"); await key("Enter", "Enter");
  const first = await ev(`document.querySelectorAll(".wll > .wr")[0].dataset.k`);
  ok(await ev(`document.querySelector(".wr.sel")?.dataset.k === ${JSON.stringify(first)} && document.querySelector(".wr.sel").classList.contains("open")`), "j j k picks the first row and Enter opens it");
  await key("Enter", "Enter");
  // the working group folds
  await ev(`document.querySelector(".wgh.busy").click(), 1`);
  ok(await until(`document.querySelectorAll(".wll > .wr.busy").length === 2`), "Working unfolds on click");
  await ev(`document.querySelector(".wgh.busy").click(), 1`);
  // archive, then bring it back
  const hh = await ev(`${row("householdiq hotfix 2.4.1")}.dataset.k`);
  await ev(`${row("householdiq hotfix 2.4.1")}.querySelector('[data-wx="arch"]').click(), 1`);
  ok(await until(`!${row("householdiq hotfix 2.4.1")}`, 400), "archive takes the row out of the list at once");
  await sleep(11000);
  ok(await ev(`!${row("householdiq hotfix 2.4.1")}`), "…and it stays out once the sessions list has caught up");
  await ev(`api("/api/archive", {id: ${JSON.stringify(hh)}, on: false}).then(() => poll())`);
  ok(await until(`!!${row("householdiq hotfix 2.4.1")}`), "unarchived, it is back");
  // the copilot opens beside the list, not under it
  await ev(`copToggle(true), 1`); await sleep(400);
  const CP = await ev(`(() => { const l = document.getElementById("ws").getBoundingClientRect(), c = document.getElementById("cop").getBoundingClientRect(); return {lr: l.right, cl: c.left, ct: c.top, lt: l.top, cw: c.width}; })()`);
  ok(CP.cw > 200 && CP.cl >= CP.lr - 1 && Math.abs(CP.ct - CP.lt) < 2, "the copilot opens beside the list: " + JSON.stringify(CP));
  await ev(`copToggle(false), 1`);
  // open goes to the session's terminal
  await ev(`${row("Copilot tracking panel")}.querySelector('[data-wx="open"]').click(), 1`);
  ok(await until(`ws.mode === "term" && !document.getElementById("ws").classList.contains("wl")`), "open goes to the session's terminal");
  ok(await until(`!!document.querySelector('#ws .panel[data-key="' + ${JSON.stringify(await ev(`D.sessions.find(s => s.label === "Copilot tracking panel").id`))} + '"]')`), "…with that session's tile");
  await ev(`setMode("inbox"), 1`);
  ok(await until(`document.querySelectorAll(".wll > .wr").length >= 10 && document.getElementById("ws").classList.contains("wl")`), "back to the list from the terminals");

  // ── phone: a small one and the owner's ──
  for (const [w, h] of [[360, 740], [390, 844]]) {
  await load(w, h, true);
  const P = await ev(`(() => { const W = innerWidth, rows = [...document.querySelectorAll(".wll > .wr")];
    return {over: document.documentElement.scrollWidth - W, rows: rows.length,
      cut: rows.flatMap(r => [...r.querySelectorAll(".wi")].filter(b => { const x = b.getBoundingClientRect(); return x.right > W + 0.5 || x.left < 0; }).map(() => r.querySelector(".wn b").textContent)),
      small: [...document.querySelectorAll(".wo,.wi")].filter(b => b.getBoundingClientRect().height < 32).length,
      onScreen: rows.filter(r => r.classList.contains("ask") && r.getBoundingClientRect().bottom <= innerHeight).length,
      rail: getComputedStyle(document.querySelector(".rail")).display}; })()`);
  ok(P.over <= 0, `@${w}: nothing wider than the screen (${P.over}px over)`);
  ok(P.cut.length === 0, `@${w}: every row's reply/open/archive buttons are on screen` + (P.cut.length ? " — cut: " + P.cut : ""));
  ok(P.small === 0, `@${w}: buttons are at least 32px tall`);
  ok(P.onScreen >= 3, `@${w}: ${P.onScreen} needs-you rows on the first screen`);
  await shot(`phone-${w}`);
  await ev(`${row("Agent-ready launch ad")}.querySelector('[data-wx="open"]').click(), 1`);
  ok(await until(`mobId && document.querySelector("#ws .panel.mob") && getComputedStyle(document.getElementById("ws")).position === "fixed"`), `@${w}: open shows the chat view`);
  await shot(`phone-open-${w}`);
  await ev(`history.back(), 1`);
  ok(await until(`!mobId && document.querySelectorAll(".wll > .wr").length >= 10`), `@${w}: back returns to the list`);
  await shot(`phone-back-${w}`);
  }
} catch (e) { console.log("FAIL " + e.message); fails++; }
finally { proc.kill(); await sleep(800); try { rmSync(prof, {recursive: true, force: true, maxRetries: 5}); } catch (e) {} }
console.log(fails ? `${fails} FAILED` : "all passed");
process.exit(fails ? 1 : 0);
