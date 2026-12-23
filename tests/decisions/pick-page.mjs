// a question's option pick in a real browser, against a TEST instance only (never :7461/:7465 or live).
//   BATON_TEST_TOKEN=<token> node tests/decisions/pick-page.mjs http://<host>:<test port> <session pane id>
// Started by tests/decisions/pick-e2e.sh: the instance answers /api/copilot/question 2 s late (TOKENBATON_TEST_QDELAY),
// and seeded open questions to a stand-in session; the shell checks what that session's pane received. Here the page
// is driven the way the owner does: real mouse clicks (CDP), real /api calls; only copSend (a real copilot turn) is
// replaced by a recorder.
//   q1 from its record (no reply on the page carries it: copilot mode shows it in "Waiting on you" only), triple-clicked
//      while the copilot is busy: it leaves the queue within 50 ms, one card run on the server, exactly one ANSWER; a
//      reload keeps it answered
//   q2 from its record: own words that name an option ("Round them…") ask 'Run "Round them"?' in place and send nothing
//      yet (since b937980, 2026-12-16); 'Just send my text' runs no card, and the copilot is told so
//   q3 in a 30-minute-old reply on the page, double-clicked: its card runs once (in-page), one ANSWER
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
const evT = (expr, ms = 3000) => Promise.race([ev(expr), sleep(ms).then(() => null)]);   // a page mid-navigation may never answer
async function until(expr, ms, every = 100) { const end = Date.now() + ms; while (Date.now() < end) { const v = await evT(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 400) : ""}`); };
const optSel = (box, label) => box.includes(".deci") ? `[...document.querySelectorAll(${JSON.stringify(box + ' [data-dec="answer"]')})].find(b => b.querySelector(".dbl").firstChild.textContent.trim() === ${JSON.stringify(label)})`
  : `[...document.querySelectorAll(${JSON.stringify(box + " [data-qo]")})].find(b => b.querySelector(".dqbl").firstChild.textContent.trim() === ${JSON.stringify(label)})`;
// n real mouse clicks on an option, `gap` ms apart (what a double/triple click or an impatient owner does)
async function clicks(box, label, n, gap) {
  const r = await ev(`(() => { const b = ${optSel(box, label)}; if (!b) return null; b.scrollIntoView({block: "center"}); const x = b.getBoundingClientRect(); return {x: x.x + x.width / 2, y: x.y + x.height / 2}; })()`);
  if (!r) return false;
  for (let i = 1; i <= n; i++) {
    await cdp("Input.dispatchMouseEvent", {type: "mousePressed", x: r.x, y: r.y, button: "left", clickCount: i});
    await cdp("Input.dispatchMouseEvent", {type: "mouseReleased", x: r.x, y: r.y, button: "left", clickCount: i});
    if (i < n) await sleep(gap);
  }
  return true;
}
// click-to-feedback: the click (capture phase, before baton's handler) to the selected, locked, "sending…" state in
// the DOM, and to the first frame painted after it
const PROBE = `(() => { window.__fb = [];
  document.addEventListener("click", e => { const b = e.target.closest('[data-qo], .deci [data-dec="answer"]'); if (!b) return;
    const d = b.closest(".deci"), r = {t0: performance.now(), qid: d ? null : b.closest(".dq").dataset.qid, id: d?.dataset.id}; __fb.push(r);
    requestAnimationFrame(() => { r.frame = performance.now() - r.t0; }); }, true);
  window.addEventListener("click", e => { const r = __fb[__fb.length - 1]; if (!r || r.dom !== undefined) return;   // after baton's handlers
    if (r.id) { if (!document.querySelector('#copdec .deci[data-id="' + r.id + '"]')) r.dom = performance.now() - r.t0; return; }   // the queue: it leaves
    const q = document.querySelector('.dq[data-qid="' + r.qid + '"]');
    if (q && q.classList.contains("locked") && q.querySelector(".dqb.sel") && /sending/.test(q.textContent)) r.dom = performance.now() - r.t0; });
  return 1; })()`;
const ans = q => ev(`__msgs.reduce((n, m) => n + m.split("ANSWER [${q}]").length - 1, 0) + COP.queue.filter(x => x.tag === "answer ${q}").length`);
const setup = async () => {
  await until(`typeof D === "object" && typeof COP === "object" && !!D.sessions && D.sessions.some(s => s.id === ${JSON.stringify(T)})`, 60000, 300);
  await ev(`window.__msgs = []; window.copSend = m => { __msgs.push(m); }; WAIT.open = true; COP.open || copToggle(true); DEC.v++; decDraw(); 1`);
  await until(`Array.isArray(COP.items) && !COP.loading`, 10000);
  await ev(`copQsLoad()`); await ev(PROBE);
};

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise(r => ws.addEventListener("open", r));
  ws.addEventListener("message", m => { const j = JSON.parse(m.data);
    if (j.method === "Page.javascriptDialogOpening") cdp("Page.handleJavaScriptDialog", {accept: true});   // "leave site?" on reload
    if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej(new Error(j.error.message)) : pend[j.id].res(j.result)); delete pend[j.id]; } });
  await cdp("Page.enable"); await cdp("Runtime.enable");
  const url = base.replace(/\/$/, "") + "/" + (token ? "?t=" + token : "");
  await cdp("Page.navigate", {url}); await setup();

  // q1: from its record, the copilot busy, triple-clicked under a 2 s server delay
  const qid = q => `decItems().find(x => x.kind === "question" && x.q === "${q}")?.id`;
  await until(`!!${qid("q1")} && !!${qid("q2")}`, 10000);
  const B1 = `#copdec .deci[data-id="${await ev(qid("q1"))}"]`;
  await until(`!!document.querySelector('${B1} [data-dec="answer"]')`, 10000);
  check("q1 is shown from its record in 'Waiting on you', and nowhere else", await ev(`!document.querySelector('#coplog .dq[data-qid="q1"]') && !document.getElementById("copqs")`));
  await ev(`COP.busy = true; 1`);
  const t0 = Date.now();
  check("q1: triple-clicked 'About 18'", await clicks(B1, "About 18", 3, 60));
  await sleep(80);
  const fb = await ev(`__fb.slice()`);
  check("q1: it leaves the queue within 50 ms of the click", fb.length >= 1 && fb[0].dom !== undefined && fb[0].dom < 50, fb);
  check("q1: and painted within 50 ms", fb[0]?.frame !== undefined && fb[0].frame < 50, fb);
  console.log(`   click-to-feedback: DOM ${fb[0]?.dom?.toFixed(1)} ms, first frame ${fb[0]?.frame?.toFixed(1)} ms`);
  await sleep(1000);
  check("q1: still gone a second later (the server is slow), the count dropped", await ev(`!document.querySelector('${B1}') && !decItems().some(x => x.q === "q1")`));
  check("q1: nothing left to click a second time", !(await clicks(B1, "Around twenty", 2, 50)));   // the owner, impatient, tries another option
  await until(`COP.qst["q1@" + COP.qs.concat(Object.values(COP.qst).map(S => S.rec)).find(q => q?.id === "q1")?.t]?.st === "done"`, 8000);
  console.log(`   answer confirmed ${Date.now() - t0} ms after the click`);
  await sleep(2500);                                    // anything the extra clicks might have sent would be in by now
  check("q1: exactly one ANSWER (queued while the copilot is busy), however many clicks", await ans("q1") === 1, await ev(`[__msgs, COP.queue]`));
  await ev(`COP.busy = false; copFlush(); 1`);
  const m1 = await ev(`__msgs.find(m => m.startsWith("ANSWER [q1]")) || ""`);
  check("q1: the copilot gets it once and hears its card ran", await ans("q1") === 1 && /^ANSWER \[q1\] Say '~18' or 'around twenty' sessions\?: About 18 \(I approved the card for it\)$/.test(m1), m1);

  // q2: from its record, an answer in the owner's own words
  const B2 = `#copdec .deci[data-id="${await ev(qid("q2"))}"]`;
  await ev(`(() => { document.querySelector('${B2} [data-dec-txt]').value = "Round them to hundreds"; const b = document.querySelector('${B2} [data-dec="send"]'); b.click(); b.click(); return 1; })()`);
  check("q2: words that name an option ask first, in place, however many clicks", await ev(`document.querySelectorAll('${B2} .aqc').length === 1 && document.querySelector('${B2} .aqcq').textContent === "Run “Round them”?" && !document.querySelector('${B2} [data-dec="send"]')`),
    await ev(`document.querySelector('${B2}')?.innerText`));
  await sleep(1500);                                    // past the double-tap guard, and time for anything wrongly sent to show
  check("q2: nothing is sent until that is answered", await ans("q2") === 0 && await ev(`!!document.querySelector('${B2}') && !Object.keys(COP.qst).some(k => k.startsWith("q2@"))`), await ev(`[__msgs, Object.keys(COP.qst)]`));
  await ev(`(() => { const b = document.querySelector('${B2} [data-aqc="text"]'); b.click(); b.click(); return 1; })()`);
  check("q2: 'Just send my text': it leaves the queue at once, the second click finds nothing", await ev(`!document.querySelector('${B2}')`));
  const m2 = await until(`__msgs.find(m => m.startsWith("ANSWER [q2]")) || ""`, 8000);
  check("q2: own words tell the copilot plainly that nothing was sent", /^ANSWER \[q2\] Show the PR counts\?: Round them to hundreds \(my own words, not one of the options: none of the option cards ran, nothing was sent to the session\)$/.test(m2), m2);
  await sleep(1500);
  check("q2: exactly one ANSWER", await ans("q2") === 1, await ev(`__msgs`));

  // q3: in a reply on this page written 30 minutes ago, double-clicked in the tray (its options live there since the chat
  // labels, 2026-12-13): the reply's own card runs in the page, once, and the reply's label reads the answer
  await ev(`(() => { const at = Date.now() / 1000 - 1800;
    COP.items.push({k: "you", t: "ep001 review"}, {k: "ai", at, doneAt: (at + 60) * 1000, t: "One decision.", acts: [
      {do: "ask", q: "q3", title: "Keep the failing-check admission?", options: ["Go", "Cut it"], to: ${JSON.stringify(T)}, why: ""},
      {do: "send", to: ${JSON.stringify(T)}, q: "q3", for: "Go", text: "PICK-E2E q3 keep the admission", state: "idle", why: ""},
      {do: "send", to: ${JSON.stringify(T)}, q: "q3", for: "Cut it", text: "PICK-E2E q3 cut the admission", state: "idle", why: ""}]});
    copDraw(); return 1; })()`);
  await ev(`DEC.v++, decDraw(), 1`);
  const B3 = `#copdec .deci[data-id="${await until(`decItems().find(x => x.kind === "question" && x.q === "q3")?.id`, 5000)}"]`;
  await until(`!!document.querySelector('${B3} [data-dec="answer"]')`, 5000);
  check("q3: the chat shows a label, no ask and no option card", await ev(`!document.querySelector('#coplog .dq, #coplog [data-cx]') && /^ask: Keep the failing-check admission\\? · open$/.test(document.querySelector('#coplog .clab[title^="ask: Keep"]')?.title || "")`),
    await ev(`({dq: document.querySelectorAll('#coplog .dq, #coplog [data-cx]').length, labels: [...document.querySelectorAll('#coplog .clab')].map(e => e.title)})`));
  check("q3: double-clicked 'Go'", await clicks(B3, "Go", 2, 40));
  await sleep(60);
  const fb3 = await ev(`__fb.filter(r => r.id === ${JSON.stringify(B3.match(/data-id="([^"]+)"/)[1])})`);
  check("q3: feedback within 50 ms in a reply too", fb3[0]?.dom !== undefined && fb3[0].dom < 50, fb3);
  const m3 = await until(`__msgs.find(m => m.startsWith("ANSWER [q3]")) || ""`, 8000);
  await sleep(1500);
  check("q3: one ANSWER, and it says the card ran", await ans("q3") === 1 && /: Go \(I approved the card for it\)$/.test(m3), [m3, await ans("q3")]);
  check("q3: the picked card reads sent, the other is dropped", await ev(`(() => { const a = COP.items[COP.items.length - 1].acts; return a[1].done === "sent" && a[2].dismissed && !a[2].done; })()`));
  check("q3: the reply's label reads the answer", await until(`/· answered: Go$/.test(document.querySelector('#coplog .clab[title^="ask: Keep"]')?.title || "")`, 3000).catch(() => false));

  // q5-q7: options without a card on this page (audit 2026-12-22, item 8)
  const pickIn = async (q, label) => { const id = await until(`decItems().find(x => x.kind === "question" && x.q === "${q}")?.id`, 5000), B = `#copdec .deci[data-id="${id}"]`;
    await until(`!!document.querySelector('${B} [data-dec="answer"]')`, 5000); await sleep(400); await clicks(B, label, 1, 0);
    return until(`__msgs.find(m => m.startsWith("ANSWER [${q}]")) || ""`, 8000); };
  const m5 = await pickIn("q5", "Later");
  check("q5: 'Later' reads as noted, not as a failure", m5 === "ANSWER [q5] Restart tonight?: Later (noted: no action needed)", m5);
  const m6 = await pickIn("q6", "Slow it down");
  check("q6: an option the copilot carries out itself says so", m6 === "ANSWER [q6] Slow the loop down?: Slow it down (noted; the copilot takes it from here)", m6);
  await ev(`(() => { COP.items.push({k: "you", t: "ship?"}, {k: "ai", at: Date.now() / 1000 - 900, doneAt: Date.now() - 800000, t: "One more.", acts: [
      {do: "ask", q: "q7", title: "Ship the page?", options: ["Ship it", "Hold"], to: ${JSON.stringify(T)}, why: ""},
      {do: "send", to: ${JSON.stringify(T)}, q: "q7", for: "Ship it", text: "PICK-E2E q7 stale", state: "idle", why: ""}]}); copDraw(); DEC.v++; decDraw(); return 1; })()`);
  const m7 = await pickIn("q7", "Ship it today");
  check("q7: renamed in the tray: its card runs from the record, and the note says so", m7 === "ANSWER [q7] Ship the page?: Ship it today (I approved the card for it)", m7);
  check("q7: the reply's own copy of the card doesn't stay open", await ev(`(() => { const c = COP.items[COP.items.length - 1].acts[1]; return !!(c.done || c.dismissed); })()`));
  check("no answer says 'nothing was sent' for a picked option", await ev(`!__msgs.some(m => /no card was tied/.test(m))`));
  console.log("FB " + JSON.stringify(await ev(`__fb`)));

  // after a reload: q1 isn't offered again; a reply carrying it (as a reloaded or automatic turn) shows it answered
  await cdp("Page.reload"); await sleep(2500); await setup(); await sleep(800);
  check("reload: q1 is no longer offered from its record", await ev(`!decItems().some(x => x.q === "q1") && !document.querySelector('#coplog .dq[data-qid="q1"]')`));
  await ev(`COP.items.push({k: "ai", t: "earlier", acts: [{do: "ask", q: "q1", title: "Say '~18' or 'around twenty' sessions?", options: ["Around twenty", "About 18"], to: ${JSON.stringify(T)}}]}); copDraw(); 1`);
  check("reload: a reply carrying q1 shows it answered with the first answer (its label), offered nowhere", await until(`(l => !!l && l.title === "ask: Say '~18' or 'around twenty' sessions? · answered: About 18")(document.querySelector('#coplog .clab[title^="ask: Say"]')) && !decItems().some(x => x.q === "q1")`, 5000).catch(() => false),
    await ev(`document.querySelector('#coplog .clab[title^="ask: Say"]')?.title`));
} catch (e) { ok = false; console.log("FAIL  " + e.message); }
finally { try { ws?.close(); } catch (e) {} proc.kill(); await sleep(300); rmSync(prof, {recursive: true, force: true, maxRetries: 10, retryDelay: 200}); }
console.log(ok ? "\npage: all passed" : "\npage: FAILED"); process.exit(ok ? 0 : 1);
