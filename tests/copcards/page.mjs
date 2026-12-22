// Copilot chat labels in a real browser, against a TEST instance only (tests/copcards/e2e.sh starts it on :7462).
//   CFG='{"p":[pane1,pane2]}' BATON_TEST_TOKEN=.. node tests/copcards/page.mjs http://<host>:<test port>
// Desktop 1440, then phone 390 (touch): a turn's cards are labels in the chat and items in the tray only; a label's text,
// one line, title; tap and Enter open the tray on the item (outlined, focused), Escape comes back; approve, answer and
// dismiss in the tray change the labels in place without changing any height; a new turn shifts nothing above it.
import {launch, checker, sleep, b64} from "../tray/lib.mjs";
const base = process.argv[2], cfg = JSON.parse(process.env.CFG || "{}"), [P1, P2] = cfg.p || [];
const {check, ok} = checker();
const B = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 1440, height: 900, tag: "copcards"});
const {ev, until, shot, cdp} = B, Q = JSON.stringify;
await cdp("Page.addScriptToEvaluateOnNewDocument", {source: `window.__errs = []; addEventListener("error", e => __errs.push(String(e.message)));
  window.__cls = 0; try { new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__cls += e.value; }).observe({type: "layout-shift", buffered: true}); } catch (e) {}`});
const key = async (k, code = k) => { for (const type of ["keyDown", "keyUp"]) await cdp("Input.dispatchKeyEvent", {type, key: k, code, windowsVirtualKeyCode: {Enter: 13, Escape: 27, Tab: 9}[k] || 0, ...(type === "keyDown" && k === "Enter" ? {text: "\r"} : {})}); };
const tap = async sel => { const r = await ev(`(() => { const e = document.querySelector(${Q(sel)}); if (!e) return null; e.scrollIntoView({block: "nearest"}); const b = e.getBoundingClientRect(); return {x: b.left + b.width / 2, y: b.top + b.height / 2}; })()`);
  if (!r) return false; for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", {type, x: r.x, y: r.y, button: "left", clickCount: 1}); return true; };
let MI = 0;                 // the turn's reply: its labels are data-lab="<MI>:<ci>" (answers add turns after it)
const LB = ci => `#coplog .clab[data-lab="${MI}:${ci}"]`;
const labs = () => ev(`[...document.querySelectorAll('#coplog .clab[data-lab^="${MI}:"]')].map(e => ({k: e.dataset.lab, h: e.querySelector(".clh").textContent, s: e.querySelector(".cls").textContent, cls: e.className, title: e.title, H: e.offsetHeight, one: e.scrollHeight <= e.offsetHeight + 1}))`);
const ACTIONABLE = "#coplog .card, #coplog .dq, #coplog [data-cx], #coplog [data-qo], #coplog [data-all], #coplog textarea, #coplog .dqb";

async function turn(tag, q) {
  const cards = [{do: "send", to: P1, text: `e2e ${tag} one`, why: `${tag} first`}, {do: "send", to: P2, text: `e2e ${tag} two`, why: `${tag} second`},
    {do: "ask", id: q, title: `Free the disk ${tag}?`, options: ["Yes", "No"], to: P1}, {do: "remember", name: `e2e-note-${tag}`, type: "user", text: "cards e2e"}];
  const n0 = await ev(`COP.items.length`);
  await ev(`copSend(${Q(`do it [sflow:${b64(cards)}]`)}), 1`);
  const r = await until(`COP.items.length >= ${n0 + 2} && !COP.busy && document.querySelectorAll("#coplog > :last-child .clab").length === 3`, 30000, 100);
  MI = await ev(`COP.items.length - 1`); return r;
}
async function run(dev, phone) {
  const pre = dev + ": ";
  await B.viewport(phone ? 390 : 1440, phone ? 844 : 900, phone);
  await cdp("Emulation.setTouchEmulationEnabled", phone ? {enabled: true, maxTouchPoints: 5} : {enabled: false});
  await B.goto();
  await ev(`localStorage.setItem("baton.waitopen", "false"), WAIT.open = false, copToggle(true), 1`);
  await until(`Array.isArray(COP.items) && !COP.loading && !!document.querySelector("#coplog")`, 20000);
  const tag = phone ? "ph" : "dk", q = phone ? "q92" : "q91";
  check(pre + "a turn with two sends and a question gives three labels", await turn(tag, q));
  // 1. the chat holds nothing actionable; one label per item, one line, readable text, full title
  check(pre + "nothing actionable in the chat body (cards, asks, buttons, text boxes)", await ev(`document.querySelectorAll(${Q(ACTIONABLE)}).length`) === 0, await ev(`[...document.querySelectorAll(${Q(ACTIONABLE)})].map(e => e.className)`));
  let L = await labs();
  check(pre + "label 1: 'send → lanes · waiting'", L[0]?.h === "send → lanes" && L[0]?.s === "waiting", L[0]);
  check(pre + "label 2: 'send → header · waiting'", L[1]?.h === "send → header" && L[1]?.s === "waiting", L[1]);
  check(pre + `label 3: 'ask: Free the disk ${tag}? · open'`, L[2]?.h === `ask: Free the disk ${tag}?` && L[2]?.s === "open", L[2]);
  check(pre + "every label one line, its title the full text", L.every(l => l.one && l.title === `${l.h} · ${l.s}`), L);
  check(pre + `label height ${phone ? 44 : 26} px`, L.every(l => l.H === (phone ? 44 : 26)), L.map(l => l.H));
  check(pre + "the memory note is one muted line, not a label", await ev(`(e => !!e && /e2e-note-${tag}/.test(e.textContent) && e.offsetHeight < 30)(document.querySelector("#coplog").children[${MI}].querySelector(".cnotes"))`));
  check(pre + "a long label ends in an ellipsis on one line", await ev(`(() => { const e = document.querySelector(${Q(LB(0) + " .clh")}); const w = e.style.width; e.textContent += " ".padEnd(400, "x"); const r = getComputedStyle(e).textOverflow === "ellipsis" && e.scrollWidth > e.clientWidth && e.closest(".clab").offsetHeight === ${phone ? 44 : 26}; e.textContent = e.textContent.trimEnd().replace(/ x+$/, ""); return r; })()`));
  // 2. the server's tray holds them; the tray shows each once and the chat none
  check(pre + "the server tray holds both sends and the question", await until(`(d => d && d.items.filter(x => x.kind === "approval" && /e2e ${tag}/.test(x.card?.text || "")).length === 2 && d.items.some(x => x.kind === "question" && x.q === ${Q(q)}))(D.decisions)`, 15000, 100));
  check(pre + "no local copy once the server holds them (no duplicate)", await until(`!decItems().some(x => x.local)`, 5000, 100));
  const shots0 = (await labs()).map(l => l.H);
  const reply0 = await ev(`document.querySelector("#coplog").children[${MI}].offsetHeight`);
  await shot(`${dev}-labels`);
  // 3. tap a label → the tray, scrolled to the item, outlined and focused; Escape → back to the label
  const sheet = phone ? "#decsheetb" : "#copdec";
  await (phone ? tap(LB(0)) : ev(`document.querySelector(${Q(LB(0))}).click(), 1`));
  const jumped = await until(`(() => { const a = document.activeElement; return a && a.matches(".deci") && a.closest(${Q(sheet)}) && a.classList.contains("labhl") && /e2e ${tag} one/.test(a.textContent) ? a.dataset.id : null; })()`, 5000, 50);
  check(pre + `tap on 'send → lanes' opens the ${phone ? "Decisions sheet" : "tray"} on that item, outlined and focused`, !!jumped);
  if (phone) check(pre + "the Decisions sheet is open", await ev(`!!document.querySelector("#decsheet:not(.hidden)")`));
  check(pre + "the item is in view inside its scroller", await ev(`(() => { const a = document.activeElement, r = a.getBoundingClientRect(); let p = a.parentElement; while (p && !(p.scrollHeight > p.clientHeight && /auto|scroll/.test(getComputedStyle(p).overflowY))) p = p.parentElement; const c = (p || document.documentElement).getBoundingClientRect(); return r.top >= c.top - 1 && r.top < c.bottom - 20 && r.top >= 0 && r.top < innerHeight - 20; })()`));
  await shot(`${dev}-jump`);
  check(pre + "the outline is brief (gone after ~1.6 s)", await until(`!document.querySelector(".deci.labhl")`, 3000, 100));
  await key("Escape");
  check(pre + "Escape returns focus to the label" + (phone ? " and closes the sheet" : ""), await until(`(a => a && a.matches(${Q(LB(0))}))(document.activeElement)${phone ? ` && document.querySelector("#decsheet").classList.contains("hidden")` : ""}`, 3000, 50));
  // keyboard: Enter on a focused label does the same
  await ev(`document.querySelector(${Q(LB(1))}).focus(), 1`); await key("Enter");
  check(pre + "Enter on 'send → header' opens the tray on it", await until(`(a => a && a.matches(".deci") && /e2e ${tag} two/.test(a.textContent))(document.activeElement)`, 5000, 50));
  await key("Escape");
  check(pre + "Escape back to that label", await until(`(a => a && a.matches(${Q(LB(1))}))(document.activeElement)`, 3000, 50));
  // 4. state changes in the tray show on the labels, in place, with no height change
  if (!phone) { await ev(`WAIT.open = true, DEC.v++, decDraw(), 1`); await sleep(200); }
  else await ev(`decSheet(true), 1`);
  const item = re => `[...document.querySelectorAll("${sheet} .deci")].find(e => ${re}.test(e.textContent))`;
  await ev(`(${item(`/e2e ${tag} one/`)}).querySelector('[data-dec="approve"]').click(), 1`);
  check(pre + "approve 'send → lanes' in the tray: its label reads 'sent', muted", await until(`(e => e && e.querySelector(".cls").textContent === "sent" && e.classList.contains("done"))(document.querySelector(${Q(LB(0))}))`, 15000, 50), (await labs())[0]);
  await sleep(600);
  await ev(`(${item(`/Free the disk ${tag}/`)}).querySelector('[data-dec="answer"][data-o="1"]').click(), 1`);
  check(pre + "answer the question in the tray: 'answered: No', muted", await until(`(e => e && e.querySelector(".cls").textContent === "answered: No" && e.classList.contains("done"))(document.querySelector(${Q(LB(2))}))`, 15000, 50), (await labs())[2]);
  await sleep(600);
  await ev(`(${item(`/e2e ${tag} two/`)}).querySelector('[data-dec="dismiss"]').click(), 1`);
  check(pre + "dismiss 'send → header' in the tray: 'dismissed', muted", await until(`(e => e && e.querySelector(".cls").textContent === "dismissed" && e.classList.contains("done"))(document.querySelector(${Q(LB(1))}))`, 15000, 50), (await labs())[1]);
  check(pre + "a dismissed card never comes back as a local tray item", (await sleep(2500), await ev(`!decItems().some(x => x.local)`)));
  if (phone) await ev(`decSheet(false), 1`);
  L = await labs();
  check(pre + "label heights unchanged through the state changes", JSON.stringify(L.map(l => l.H)) === JSON.stringify(shots0), {before: shots0, after: L.map(l => l.H)});
  check(pre + "the reply's height unchanged", await ev(`document.querySelector("#coplog").children[${MI}].offsetHeight`) === reply0);
  await shot(`${dev}-handled`);
  // 5. a new turn: nothing above it moves
  await until(`!COP.busy && !!COP.items.at(-1)?.activity`, 20000, 50);      // the answer's own turn is over: its reply has its last line
  const pos = i => ev(`(() => { const l = document.querySelector("#coplog"), n = l.children[${i}]; return {h: n.offsetHeight, top: Math.round(n.getBoundingClientRect().top - l.getBoundingClientRect().top + l.scrollTop)}; })()`);   // inside the log: a bar above the log moving it is not the chat shifting
  const last = await ev(`COP.items.length - 1`), prev = await pos(last), hs = () => ev(`[...document.querySelector("#coplog").children].map(n => n.offsetHeight)`), hs0 = await hs();
  await ev(`window.__cls = 0, 1`);
  const n0 = await ev(`COP.items.length`);
  await ev(`copSend("anything else? [text:${Buffer.from("Nothing else right now.").toString("base64")}]"), 1`);
  await until(`COP.items.length >= ${n0 + 2} && !COP.busy`, 20000, 100); await sleep(500);
  const after = await pos(last);
  const hs1 = await hs();
  check(pre + "new turn: the reply above keeps its height and place", after.h === prev.h && after.top === prev.top, {prev, after, grew: hs0.map((h, i) => h !== hs1[i] ? [i, h, hs1[i], ` ${i}`] : null).filter(Boolean),
    html: await ev(`[...document.querySelector("#coplog").children].slice(0, ${last}).map((n, i) => i + ":" + n.className).join(" ")`)});
  const cls = await ev(`window.__cls`);
  console.log(`   ${dev}: layout shift during the new turn ${cls.toFixed(4)}`);
  check(pre + "new turn: layout shift under 0.01", cls < 0.01, cls);
  check(pre + "no page errors", (await ev(`window.__errs`)).length === 0, await ev(`window.__errs`));
}
// just after a restart: the kept conversation shows at once, then its cards' outcomes fill in; the conversation stays
async function kept() {
  await ev(`(() => { const real = api, act = o => ({id: "h1", t: 1, sections: [], reads: [], tools: [], watches: [], mem: [], cards: [{do: "send", to: "%1", what: "x"}], outcomes: [o]});
    window.__calls = []; window.__go = null; window.__real = real;
    const items = o => [{k: "you", t: "kept question"}, {k: "ai", t: "kept answer", activity: act(o)}];
    api = async (p, ...r) => { if (!p.startsWith("/api/copilot/history")) return real(p, ...r); __calls.push(p);
      if (!p.includes("full=1")) return {partial: true, items: items("open")};
      await new Promise(f => window.__go = f); return {items: items("approved")}; };
    copLoad(); return 1; })()`);
  const out = () => ev(`COP.items.map(i => [i.t, i.activity?.outcomes?.[0] || ""])`);
  check("kept: the conversation shows while the full answer is still being made", await until(`!COP.loading && !!window.__go && /kept answer/.test(document.querySelector("#coplog").textContent)`, 8000, 50), await out());
  check("kept: with the outcomes as they were", (await out())[1][1] === "open", await out());
  await ev(`COP.items.push({k: "you", t: "typed meanwhile", acts: []}), __go(), 1`);
  check("kept: then the outcomes fill in", await until(`COP.items[1]?.activity?.outcomes[0] === "approved"`, 5000, 50), await out());
  check("kept: and what was said meanwhile stays", (await out()).map(x => x[0]).join() === "kept question,kept answer,typed meanwhile", await out());
  check("kept: two calls in all", (await ev(`__calls`)).length === 2, await ev(`__calls`));
  await ev(`api = __real, 1`);
}
try {
  if (!P1 || !P2) throw new Error("CFG needs two panes");
  await run("desktop", false);
  await run("phone", true);
  await kept();
} catch (e) { check("ran without an exception", false, String(e.stack || e)); }
B.close();
process.exit(ok() ? 0 : 1);
