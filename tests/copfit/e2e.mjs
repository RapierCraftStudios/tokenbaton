// The copilot panel fits any width, in a real browser against a TEST baton started with TOKENBATON_COP_FAKE=tests/stream/fake-claude.py
// (never the real one).   node tests/copfit/e2e.mjs <sign-in url> [shots dir]
// A reply with a 5-column table, a long URL, a long word, a code block and a send card (the fake's [fake:wide]), the
// same with an ask card of long options ([fake:wideask]; since the chat labels of 2026-12-13 the reply shows its text
// whole and a label per card, and the ask with its long options is in the Decisions tray, opened to measure), and the
// tracker strip (a tracker the reply itself starts). At panel widths 320, 420 and 700 px, and on a
// 390 px phone: nothing in the panel is wider than the panel; tables stay tables at every width (copilot mode, 2026-12-13:
// a table as a stack of cards read as more cards) and scroll sideways in their own box when wide
// below 520 px of panel width; code blocks scroll inside themselves.
import {spawn} from "node:child_process";
import {existsSync, mkdirSync, mkdtempSync, readdirSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const [base, shots] = process.argv.slice(2);
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("a test instance only"); process.exit(2); }
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1]).map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync);
const prof = mkdtempSync(join(tmpdir(), "baton-copfit-")), port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, "--hide-scrollbars", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0, fails = 0, keep; const pend = {};
const cdp = (m, p = {}) => new Promise(res => { const id = ++seq; pend[id] = res; ws.send(JSON.stringify({id, method: m, params: p})); });
const ev = async e => { const r = await Promise.race([cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}), sleep(20000).then(() => { throw new Error("the page did not answer in 20 s: " + e.slice(0, 80)); })]); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
const ok = (c, m) => { console.log((c ? "ok   " : "FAIL ") + m); if (!c) fails++; };
const until = async (e, ms = 10000) => { for (let t = 0; t < ms; t += 200) { if (await ev(e).catch(() => false)) return true; await sleep(200); } return false; };
const shot = async n => { if (!shots) return; mkdirSync(shots, {recursive: true}); const {data} = await cdp("Page.captureScreenshot", {format: "png"}); writeFileSync(join(shots, n + ".png"), Buffer.from(data, "base64")); };
// everything in the panel inside the panel's box, except what sits in a box that scrolls sideways (a table or code block)
const LAST = `[...document.querySelectorAll("#coplog .cm.ai")].filter(x => x.textContent.includes("alterlab-api") && !x.querySelector('.clab[title^="ask:"]')).at(-1)`;   // the [fake:wide] reply: its text open
const ASK = `[...document.querySelectorAll("#coplog .cm.ai")].filter(x => [...x.querySelectorAll('.clab[title^="ask:"]')].some(l => /deploy window/i.test(l.title))).at(-1)`;
const MEASURE = `(() => {
  document.querySelectorAll("#coplog details.cfyi").forEach(d => d.open = true);
  const cop = document.getElementById("cop"), R = cop.getBoundingClientRect(), bad = [];
  for (const el of cop.querySelectorAll("*")) {
    if (el.closest(".mdt") && el !== el.closest(".mdt") || el.closest("pre") && el.tagName !== "PRE" || el.closest(".hidden") || el.id === "copgrip") continue;   // the resize grip straddles the edge on purpose
    const r = el.getBoundingClientRect(); if (!r.width && !r.height) continue;
    if (r.right > R.right + 1 || r.left < R.left - 1) bad.push(el.tagName.toLowerCase() + "." + [...el.classList].join(".") + " " + Math.round(r.left - R.left) + "→" + Math.round(r.right - R.left) + " of " + Math.round(R.width) + " " + JSON.stringify((el.textContent || "").slice(0, 40)));
  }
  const log = document.getElementById("coplog"), last = ${LAST}, t = last?.querySelector(".mdt"), pre = last?.querySelector("pre");
  return {w: Math.round(R.width), bad: bad.slice(0, 6), nbad: bad.length, copOver: cop.scrollWidth - cop.clientWidth, logOver: log.scrollWidth - log.clientWidth,
    stacked: t ? getComputedStyle(t.querySelector("tr")).display === "block" && getComputedStyle(t.querySelector("thead")).display === "none" : null,
    tableScrolls: t ? getComputedStyle(t).overflowX : null, tableWider: t ? t.scrollWidth > t.clientWidth : null,
    labels: t ? [...t.querySelectorAll("tbody tr:nth-child(3) .mdth")].map(x => getComputedStyle(x).display !== "none" ? x.textContent : "").filter(Boolean) : [],
    preScrolls: pre ? getComputedStyle(pre).overflowX === "auto" && pre.scrollWidth > pre.clientWidth : null,
    cards: (last ? last.querySelectorAll(".clab").length : 0) + (${ASK} ? ${ASK}.querySelectorAll(".clab").length : 0), fyiTable: !!${ASK}?.querySelector(".ctext .mdt"), track: !!document.querySelector("#coptrack *"),
    trayAsk: !!document.querySelector("#copdec .dq, #copdec .deci[data-kind=question]")};
})()`;
try {
  let list; for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { pend[j.id](j.result); delete pend[j.id]; }
    if (j.method === "Page.javascriptDialogOpening") cdp("Page.handleJavaScriptDialog", {accept: true});
    if (j.method === "Inspector.targetCrashed" || j.method === "Inspector.detached") { console.log("FAIL the page went away: " + j.method + " " + JSON.stringify(j.params || {})); fails++; } };
  ws.onclose = () => console.log("(devtools connection closed)");
  keep = setInterval(() => {}, 1000);      // an open devtools socket does not keep node alive: a hung page must still time out
  await new Promise(r => ws.onopen = r); await cdp("Page.enable"); await cdp("Runtime.enable"); await cdp("Inspector.enable");
  await cdp("Emulation.setDeviceMetricsOverride", {width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false});
  await cdp("Page.navigate", {url: base});
  await until(`typeof D === "object" && !!D.sessions`, 15000);
  await ev(`api("/api/topic", {op: "old", on: true}).then(() => poll()), 1`); await until(`oldV()`);     // hidden unless asked for
  await ev(`copToggle(true), 1`);
  await until(`!!document.getElementById("coplog") && !COP.loading`);      // its history loads first, and would replace a message sent meanwhile
  const n0 = await ev(`(COP.items || []).length`);
  await ev(`copSend("[fake:wideask] and which window?"), 1`);
  ok(await until(`COP.items.length > ${n0} && !COP.items.at(-1).live && !COP.busy && !!${ASK}`, 60000), "the reply with an ask card arrived (a label in the chat)");
  await ev(`copSend("[fake:wide] where does the release stand?"), 1`);
  ok(await until(`COP.items.length > ${n0} + 2 && !COP.items.at(-1).live && !COP.busy && !!${LAST}`, 60000), "the wide reply arrived");
  if (fails) console.log("  state: " + JSON.stringify(await ev(`({n0: ${n0}, n: COP.items.length, busy: COP.busy, last: COP.items.slice(-2).map(i => ({k: i.k, live: i.live, err: i.err, t: (i.t || "").slice(0, 60)})), toast: document.getElementById("toast")?.textContent})`)));
  ok(await ev(`!!${LAST}.querySelector(".mdt")`), "…and its table is a table");
  ok(await ev(`${LAST}.querySelectorAll(".mdt tbody tr").length === 5 && ${LAST}.querySelectorAll(".mdt thead th").length === 5`), "5 columns × 5 rows");
  ok(await ev(`!${LAST}.textContent.includes("|---|")`), "no raw markdown table left");
  await ev(`${LAST}.querySelector(".ctext")?.scrollIntoView({block: "start"}), 1`);
  await ev(`WAIT.stat = true, statDraw(), copWaitSync(), WAIT.open = true, DEC.v++, decDraw(), 1`);   // the tracker strip lives behind the status line, the ask in the tray: open both
  for (const w of [320, 420, 700]) {
    await ev(`COP.w = ${w}; document.documentElement.style.setProperty("--copw", "${w}px"), 1`); await sleep(400);
    const m = await ev(MEASURE);
    ok(m.w === w, `${w}px: the panel is ${m.w}px`);
    ok(m.nbad === 0 && m.copOver <= 0 && m.logOver <= 0, `${w}px: nothing overflows the panel (${m.nbad} elements out, panel +${m.copOver}, log +${m.logOver})` + (m.bad.length ? "\n       " + m.bad.join("\n       ") : ""));
    ok(!m.stacked && m.tableScrolls === "auto", `${w}px: a real table in a box that scrolls sideways (wider than the box: ${m.tableWider})`);
    ok(m.preScrolls, `${w}px: the code block scrolls inside itself`);
    ok(m.cards >= 2 && m.track && m.fyiTable && m.trayAsk, `${w}px: the ask and send labels, the tray's ask, the tracker strip and the ask reply's table are all measured (labels ${m.cards}, tray ask ${m.trayAsk}, tracker ${m.track}, table ${m.fyiTable})`);
    if (shots) {        // the pictures: the reply itself, without the strips above the log (they were measured above)
      await ev(`document.head.insertAdjacentHTML("beforeend", '<style id="shotcss">#copqs,#coptrack{display:none!important}</style>'), ${LAST}.querySelector(".ctext").scrollIntoView({block: "start"}), 1`);
      await shot(`panel-${w}`);
      await ev(`${LAST}.querySelector("pre").scrollIntoView({block: "start"}), 1`); await shot(`panel-${w}-code`);
      await ev(`${ASK}.querySelector(".clabs").scrollIntoView({block: "start"}), 1`); await shot(`panel-${w}-ask`);
      await ev(`document.getElementById("shotcss").remove(), 1`);
    }
  }
  // a tall, narrow window: the phone, where the panel is the whole screen
  await cdp("Emulation.setDeviceMetricsOverride", {width: 390, height: 844, deviceScaleFactor: 2, mobile: true}); await sleep(600);
  const m = await ev(MEASURE);
  ok(m.nbad === 0 && m.copOver <= 0 && m.logOver <= 0 && !m.stacked, `phone 390×844: nothing overflows (${m.nbad} out), the table a table` + (m.bad.length ? "\n       " + m.bad.join("\n       ") : ""));
  ok(await ev(`document.documentElement.scrollWidth <= innerWidth`), "phone: the page itself is not wider than the screen");
  await shot("phone");
} catch (e) { console.log("FAIL " + e.message); fails++; }
finally { clearInterval(keep); proc.kill(); await sleep(800); try { rmSync(prof, {recursive: true, force: true, maxRetries: 5}); } catch (e) {} }
console.log(fails ? `${fails} FAILED` : "all passed");
process.exit(fails ? 1 : 0);
