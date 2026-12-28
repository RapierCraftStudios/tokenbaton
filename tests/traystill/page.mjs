// The Decisions tray stays still (owner, 2026-12-28: "Token baton approval thing is twitching a lot"), in a real browser against a
// TEST instance only. Cards, questions and approvals arrive as on that morning; every change to the tray's nodes, its height in
// every frame, and the browser's own layout-shift entries are recorded.
//   CFG='{"I":[..3 panes],"ask":pane}' BATON_TEST_TOKEN=.. node tests/traystill/page.mjs http://<host>:<test port> <desktop|phone>
// Started by tests/traystill/e2e.sh. The raw trace goes out as one TRACE: line per part. MEASURE=1: numbers only, no checks.
import {launch, checker, sleep, b64} from "../tray/lib.mjs";
const [base, kind] = process.argv.slice(2), phone = kind === "phone", cfg = JSON.parse(process.env.CFG || "{}"), TOK = process.env.BATON_TEST_TOKEN || "";
const {check, ok} = checker(), Q = JSON.stringify, MEASURE = process.env.MEASURE === "1";
const b = await launch(base, TOK, {width: phone ? 390 : 1440, height: phone ? 844 : 900, mobile: phone, tag: "traystill"});
const {ev, until} = b, BOX = phone ? "#decsheetb" : "#copdec";
// what the tray does, from inside the page
const WATCH = `(() => {
  const box = document.querySelector(${Q(BOX)}), T = window.__tray = {part: "", log: [], shifts: [], frames: []};
  const plain = e => { const c = e.cloneNode(true); c.querySelectorAll(".cage,[data-due]").forEach(x => x.textContent = ""); return c.outerHTML; };
  const items = n => n.nodeType !== 1 ? [] : [...(n.matches(".deci") ? [n] : []), ...n.querySelectorAll(".deci")];
  const known = new Map(); const learn = () => { known.clear(); box.querySelectorAll(".deci").forEach(e => known.set(e.dataset.id, plain(e))); }; learn();
  new MutationObserver(ms => {
    if (!ms.some(m => [...m.addedNodes, ...m.removedNodes].some(n => n.nodeType === 1))) return;      // an age that moved on: text
    const add = new Set(), del = new Set(); let whole = 0;
    for (const m of ms) { m.addedNodes.forEach(n => items(n).forEach(e => add.add(e))); m.removedNodes.forEach(n => items(n).forEach(e => del.add(e)));
      if (m.target === box && m.removedNodes.length && [...m.removedNodes].some(n => n.matches?.(".dech")) && [...m.removedNodes].some(n => n.matches?.(".decg,[data-prod]"))) whole++; }
    const ids = [...add].filter(e => e.isConnected).map(e => e.dataset.id), gone = new Set([...del].map(e => e.dataset.id));
    const again = ids.filter(i => gone.has(i)), same = again.filter(i => { const e = [...add].find(e => e.isConnected && e.dataset.id === i); return known.get(i) === plain(e); });
    const prod = ms.some(m => [...m.removedNodes].some(n => n.nodeType === 1 && (n.matches("[data-prod]") || n.querySelector("[data-prod]") || n.matches(".pra"))));
    T.log.push({part: T.part, t: Math.round(performance.now()), whole, added: ids.filter(i => !gone.has(i)), left: [...gone].filter(i => !ids.includes(i)), again: again.length, same: same.length, prod, ids: again});
    learn();
  }).observe(box, {childList: true, subtree: true});
  new PerformanceObserver(l => { for (const e of l.getEntries()) { const src = e.sources.map(s => s.node).filter(n => n && (n.nodeType === 1 ? n : n.parentElement)?.closest?.("#copwait,#copdec,#decsheet,#copbar"));
    if (src.length) T.shifts.push({part: T.part, t: Math.round(e.startTime), v: e.value, input: e.hadRecentInput, on: src.map(n => (n.className || n.nodeName) + "").slice(0, 4)}); } }).observe({type: "layout-shift", buffered: false});
  let last = ""; const head = () => ${phone ? `document.querySelector("#decsheet .dst")?.textContent` : `document.querySelector("#copwait .cwbar")?.innerText`} || "";
  const frame = () => { const ds = [...box.querySelectorAll(".deci")], h = Math.round([...box.children].reduce((a, e) => a + e.getBoundingClientRect().height, 0)), p = Math.round(box.querySelector("[data-prod]")?.getBoundingClientRect().height ?? -1);
    const f = {part: T.part, h, p, n: ds.length, head: head().replace(/\\s+/g, " "), top: Math.round((box.closest(".cwq") || box).scrollTop)}, k = JSON.stringify(f);
    if (k !== last) { last = k; T.frames.push({t: Math.round(performance.now()), ...f}); } requestAnimationFrame(frame); }; frame();
  return 1; })()`;
const part = async (name, f, settle) => { await ev(`__tray.part = ${Q(name)}, 1`); await f(); await sleep(settle); };
const post = (path, body) => fetch(base + path, {method: "POST", headers: {"Content-Type": "application/json", "X-Board": "1", Cookie: `bt=${TOK}`, Origin: base}, body: JSON.stringify(body)}).then(r => r.text());
const say = (cards, text) => (text ? `[text:${Buffer.from(text).toString("base64")}] ` : "") + (cards.length ? `[sflow:${b64(cards)}] ` : "") + "go on";
const [I1, I2, I3] = cfg.I;
const sum = (T, p) => { const L = T.log.filter(x => x.part === p), S = T.shifts.filter(x => x.part === p), F = T.frames.filter(x => x.part === p);
  // a jump: the height changes and is back within 1.5 s
  let jumps = 0; for (let i = 1; i < F.length - 1; i++) if (Math.abs(F[i].h - F[i - 1].h) > 2) { const k = F.findIndex((f, j) => j > i && f.t - F[i].t < 1500 && Math.abs(f.h - F[i - 1].h) <= 2); if (k > 0) { jumps++; i = k; } }
  return {part: p, draws: L.length, whole: L.filter(x => x.whole).length, again: L.reduce((a, x) => a + x.again, 0), same: L.reduce((a, x) => a + x.same, 0), prod: L.filter(x => x.prod).length, prodEmptyFrames: F.filter(f => f.p === 0).length,
    jumps, cls: +S.reduce((a, x) => a + x.v, 0).toFixed(4), clsNoInput: +S.filter(x => !x.input).reduce((a, x) => a + x.v, 0).toFixed(4), heads: F.map(f => f.head).filter((h, i, A) => h !== A[i - 1]).length - 1}; };
try {
  await b.goto();
  await until(`booted && !document.getElementById("live").classList.contains("off")`, 30000);
  await ev(`localStorage.setItem("baton.waitopen", "true"), WAIT.open = true, COP.open || copToggle(true), ${phone} && decSheet(true), 1`);
  await until(`!!COP.items && !COP.loading && document.querySelectorAll(${Q(BOX + " .deci")}).length >= 8`, 30000);
  if (cfg.prod) await until(`!!document.querySelector(${Q(BOX + " .pra[data-run]")})`, 40000);
  await sleep(4000);
  await ev(WATCH);

  await part("quiet", async () => {}, 20000);
  // the copilot, from elsewhere: a plain reply, then replies with cards and a question
  await part("elsewhere", async () => {
    await post("/api/copilot", {msg: say([], "Two lanes are done.")}); await sleep(1500);
    await post("/api/copilot", {msg: say([{do: "send", to: I2, text: "check the invoice totals", why: "the import ended"}])}); await sleep(1500);
    await post("/api/copilot", {msg: say([{do: "ask", title: "Ship the rate card today?", options: ["Yes", "Tomorrow"], recommend: "Yes"}])}); await sleep(1500);
  }, 6000);
  // the copilot, on this page
  await part("chat", async () => {
    for (const c of [[{do: "send", to: I3, text: "post the summary to the tracker", why: "the lane ended"}, {do: "draft", to: I1, text: "hold the deploy until the canary is green", why: "a deploy is near"}], [{do: "label", to: I3, label: "Changelog", group: "tray", why: "easier to find"}], []]) {
      await ev(`copSend(${Q(say(c, c.length ? "" : "Nothing else needs you."))}), 1`); await until(`!COP.busy`, 20000); await sleep(3000); }
  }, 6000);
  // nothing new, but the chat redraws (a chip's status, auto mode's numbers, a poll of the questions)
  await part("redraws", async () => { for (let i = 0; i < 10; i++) { await ev(`copDraw(), 1`); await sleep(300); } }, 1000);
  // a card's status line comes and goes (a session turns busy and idle again)
  await part("status", async () => { for (let i = 0; i < 6; i++) {
    await ev(`(() => { const d = structuredClone(D.decisions), x = d.items.find(x => x.kind === "approval" && !x.retired); if (${i % 2 === 0}) x.waits = "not yet: its session is working on something else right now"; else delete x.waits; D = {...D, decisions: d}; decDraw(); return 1; })()`); await sleep(400); } }, 1000);
  // five approved, one after another
  await part("approve", async () => {
    for (let i = 0; i < 5; i++) { await ev(`(() => { const e = document.querySelector(${Q(BOX + ' .deci[data-kind="approval"] [data-dec="approve"]')}); if (e) e.click(); return !!e; })()`); await sleep(1200); }
  }, 8000);

  const T = await ev(`__tray`), S = ["quiet", "elsewhere", "chat", "redraws", "status", "approve"].map(p => sum(T, p));
  for (const p of S) console.log(`SUM ${kind} ${Q(p)}`);
  for (const k of ["log", "shifts", "frames"]) for (let i = 0; i < T[k].length; i += 12) console.log(`TRACE:${k}:${Q(T[k].slice(i, i + 12))}`);
  if (!MEASURE) {
    const by = Object.fromEntries(S.map(x => [x.part, x]));
    check("nothing changed for 20 s: no card is drawn again", by.quiet.again === 0 && by.quiet.whole === 0, by.quiet);
    check("the chat redraws ten times: the tray isn't touched", by.redraws.draws === 0, by.redraws);
    check("a card proposed here comes once, as the server has it: this page's own copy isn't shown first and swapped", !T.log.some(x => x.part === "chat" && x.added.some(i => i.startsWith("l:"))), T.log.filter(x => x.part === "chat"));
    const hs = T.frames.filter(f => f.part === "status").map(f => f.h);
    check("a status line that comes and goes: its card grows once, nothing moves back up", by.status.again > 0 && hs.every((h, i) => !i || h >= hs[i - 1]), hs);
    for (const x of S) {
      check(`${x.part}: no card is drawn again with the same content`, x.same === 0, x);
      check(`${x.part}: the tray is never emptied and filled again`, x.whole === 0, x);
      check(`${x.part}: the production card stays where it is`, x.prod === 0 && x.prodEmptyFrames === 0, x);
      check(`${x.part}: the height never jumps away and back`, x.jumps === 0, T.frames.filter(f => f.part === x.part).slice(0, 12));
    }
  }
} catch (e) { check("the run", false, String(e.stack || e)); }
finally { b.close(); }
process.exit(ok() ? 0 : 1);
