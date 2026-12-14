// Per-project copilots in a real browser, against a TEST instance only (tests/projcop/e2e.sh starts it on :7463).
//   CFG='{"p":[lanes,other],"rule":"~/…/Proj"}' BATON_TEST_TOKEN=.. node tests/projcop/page.mjs http://<host>:<test port>
// Desktop 1440, then phone 390 (touch): open a project copilot, the switcher (Main + project, unread and needs-you
// badges), the one-off memory move behind the owner's click, a project turn whose cards land in the tray tagged with the
// project (a card for a session outside it refused), a wake routed to the project copilot and not to main, history kept
// apart per copilot; at 390 nothing above the conversation: the title is the switch (others' badges) and opens a sheet.
import {launch, checker, sleep, b64} from "../tray/lib.mjs";
const base = process.argv[2], cfg = JSON.parse(process.env.CFG || "{}"), [P1, P2] = cfg.p || [], RULE = cfg.rule;
const {check, ok} = checker();
const B = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 1440, height: 900, tag: "projcop"});
const {ev, until, shot, cdp} = B, Q = JSON.stringify;
await cdp("Page.addScriptToEvaluateOnNewDocument", {source: `window.__errs = []; addEventListener("error", e => __errs.push(String(e.message)));`});
const api = (path, body) => ev(`api(${Q(path)}${body ? ", " + Q(body) : ""})`);
const tap = async sel => { const r = await ev(`(() => { const e = document.querySelector(${Q(sel)}); if (!e) return null; e.scrollIntoView({block: "nearest", inline: "nearest"}); const b = e.getBoundingClientRect(); return {x: b.left + b.width / 2, y: b.top + b.height / 2}; })()`);
  if (!r) return false; for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", {type, x: r.x, y: r.y, button: "left", clickCount: 1}); return true; };
const chips = () => ev(`[...document.querySelectorAll("#copsw .csw")].map(e => ({k: e.dataset.csw ?? "+", t: e.textContent, sel: e.getAttribute("aria-selected"), n: e.querySelector(".cswn")?.textContent || "", u: !!e.querySelector(".cswu"), H: e.offsetHeight, r: e.getBoundingClientRect().right, l: e.getBoundingClientRect().left}))`);
let KEY = "";

async function turn(cards, text = "do it") {
  const n0 = await ev(`COP.items.length`);
  await ev(`copSend(${Q(`${text} [sflow:${b64(cards)}]`)}), 1`);
  return until(`COP.items.length >= ${n0 + 2} && !COP.busy`, 30000, 100);
}
async function desktop() {
  const pre = "desktop: ";
  await B.goto();
  await ev(`localStorage.setItem("baton.waitopen", "false"), WAIT.open = false, copToggle(true), 1`);
  await until(`Array.isArray(COP.items) && !COP.loading && !!document.querySelector("#copsw")`, 20000);
  let C = await chips();
  check(pre + "no project copilot yet: no switcher row (the chat as before)", await ev(`document.querySelector("#copsw").classList.contains("hidden")`), C);
  check(pre + "the ··· menu offers project copilots", await ev(`!!document.querySelector("#copprojb")`));
  await shot("desktop-switcher-before");
  // main memories: one specific to the project (its folder's name starts it), one owner-wide
  await api("/api/copilot/memory", {name: "proj-release-day", type: "project", description: "Proj releases on Tuesdays", text: "Proj releases on Tuesdays."});
  await api("/api/copilot/memory", {name: "owner-small-prs", type: "feedback", description: "small PRs everywhere", text: "Small PRs.\nWhy: review.\nHow to apply: always."});
  await ev(`copOpenProject(${Q(RULE)}, "Proj"), 1`);
  KEY = await until(`COP.cur && (D.copilots || []).some(c => c.key === COP.cur) && COP.items && !COP.loading ? COP.cur : ""`, 15000);
  check(pre + "opening a project copilot switches the panel to it", !!KEY && await ev(`document.querySelector("#copttl").textContent`) === "Copilot · Proj");
  C = await chips();
  check(pre + "the switcher: Main, Proj (selected), + project", C.map(c => c.t).join("|").startsWith("Main|Proj") && C[1].sel === "true", C);
  // the one-off memory move: offered, nothing moved until the click
  check(pre + "the move offer lists the project's main memory, not the owner-wide one",
    await until(`(e => e && /proj-release-day/.test(e.textContent) && !/owner-small-prs/.test(e.textContent))(document.querySelector("#copmig"))`, 10000));
  const mainMem0 = await api("/api/copilot/memory");
  check(pre + "nothing moved before the owner approved", mainMem0.memories.some(m => m.name === "proj-release-day"));
  await shot("desktop-migrate");
  await ev(`document.querySelector('#copmig [data-mig="move"]').click(), 1`);
  check(pre + "Move: the offer goes away", await until(`!document.querySelector("#copmig")`, 10000));
  const pm = await api(`/api/copilot/memory?cop=${KEY}`), mm = await api("/api/copilot/memory");
  check(pre + "the memory is now the project copilot's, gone from main", pm.memories.some(m => m.name === "proj-release-day") && !mm.memories.some(m => m.name === "proj-release-day"), {pm: pm.memories.map(m => m.name), mm: mm.memories.map(m => m.name)});
  check(pre + "the project copilot sees main's owner-wide memory read-only", (pm.shared || []).some(m => m.name === "owner-small-prs"));
  // a project turn: a card for its own session lands in the tray tagged Proj; one for a session outside it is refused
  check(pre + "a project turn with two cards", await turn([{do: "send", to: P1, text: "e2e proj one", why: "inside"}, {do: "send", to: P2, text: "e2e proj two", why: "outside"}]));
  const acts = await ev(`COP.items[COP.items.length - 1].acts.map(c => ({to: c.to, inv: c.invalid || "", pcop: c.pcop}))`);
  check(pre + "the card for the outside session is refused by baton", /outside this project copilot/.test(acts[1]?.inv) && !acts[0]?.inv, acts);
  const item = await until(`(D.decisions?.items || []).find(x => x.kind === "approval" && x.card?.text === "e2e proj one")`, 15000);
  check(pre + "its card waits in the owner's tray, tagged with the project", item && item.pcop === KEY);
  check(pre + "the refused card never reaches the tray", !(await ev(`(D.decisions?.items || []).some(x => x.card?.text === "e2e proj two")`)));
  await ev(`WAIT.open = true, DEC.v++, decDraw(), 1`);
  check(pre + "the tray item shows the project tag", await until(`[...document.querySelectorAll("#copdec .deci")].some(e => /e2e proj one/.test(e.textContent) && e.querySelector(".decproj")?.textContent === "Proj")`, 8000));
  C = await chips();
  check(pre + "Proj's needs-you count counts it; Main's doesn't", +C[1].n >= 1 && !C[0].n, C);
  await shot("desktop-project-tray");
  await ev(`[...document.querySelectorAll("#copdec .deci")].find(e => /e2e proj one/.test(e.textContent)).querySelector('[data-dec="approve"]').click(), 1`);
  check(pre + "approve in the tray: it ran", await until(`!(D.decisions?.items || []).some(x => x.card?.text === "e2e proj one")`, 15000));
  // history apart: main's chat holds none of it
  await ev(`copSwitch(""), 1`);
  await until(`COP.cur === "" && COP.items && !COP.loading`, 10000);
  check(pre + "Main's chat holds nothing of the project turn", !(await ev(`COP.items.some(it => /e2e proj/.test(it.t || ""))`)));
  // a wake: the project session finishes a turn; the update goes to the project copilot, not to main
  await api("/api/copilot/auto/settings", {scale: 0.02, quiet_from: "", quiet_to: "", wake: true, paused: false});
  await api("/api/copilot/auto/inject", {id: P1, from: "busy", to: "idle"});
  const w = await until(`api("/api/copilot/auto").then(j => j.wakes.find(w => (w.lines || []).some(l => l.includes(${Q(P1)}))) || null)`, 30000, 500);
  check(pre + "the wake went to the project copilot", w && w.cop === KEY, w && {cop: w.cop, lines: w.lines});
  check(pre + "Proj's chip shows it unread while Main is on screen", await until(`(c => c && !!c.querySelector(".cswu"))(document.querySelector('#copsw [data-csw="${KEY}"]'))`, 10000));
  await shot("desktop-main-unread");
  await ev(`copSwitch(${Q(KEY)}), 1`);
  await until(`COP.cur === ${Q(KEY)} && !COP.loading`, 10000);
  check(pre + "reading it clears the unread dot", await until(`!document.querySelector('#copsw [data-csw="${KEY}"] .cswu')`, 5000));
  // (the stand-in copilot keeps no transcript, so a reload's history is empty: the live path is what shows here)
  await api("/api/copilot/auto/inject", {id: P1, from: "busy", to: "idle"});
  check(pre + "a wake while Proj is on screen streams into Proj's chat", await until(`COP.items.some(it => it.k === "wake" && (it.lines || []).some(l => l.includes(${Q(P1)})))`, 30000, 300));
  check(pre + "... and main's history never gets it", !(await api("/api/copilot/history")).items.some(it => it.k === "wake"));
  await shot("desktop-project");
  check(pre + "no page errors", (await ev(`window.__errs`)).length === 0, await ev(`window.__errs`));
}
async function phone() {
  const pre = "phone: ";
  await B.viewport(390, 844, true);
  await cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await B.goto();
  await ev(`copToggle(true), 1`);
  await until(`Array.isArray(COP.items) && !COP.loading && !!document.querySelector("#copsw .csw")`, 20000);
  check(pre + "the project copilot is still the one on show after a reload", await ev(`COP.cur`) === KEY);
  check(pre + "no switcher row on a phone: the conversation starts right under the header", await ev(`document.querySelector("#copsw").classList.contains("hidden")
    && Math.abs(document.querySelector("#coplog").getBoundingClientRect().top - document.querySelector(".coph").getBoundingClientRect().bottom) <= 1`));
  check(pre + "the title says which copilot and is the switch (a chevron)", await ev(`(t => t.textContent.startsWith("Copilot · Proj") && !!t.querySelector(".cic") && t.getBoundingClientRect().right <= document.querySelector("#copautob").getBoundingClientRect().left)(document.querySelector("#copttl"))`));
  await tap("#copttl");
  check(pre + "tap the title: the copilots sheet, 44 px rows", await until(`(r => r.length >= 2 && r.every(e => e.offsetHeight >= 44))([...document.querySelectorAll(".copswm .cswr")])`, 5000));
  await sleep(500); await shot("phone-switch-sheet");
  await tap(`.copswm [data-csw=""]`);
  check(pre + "pick Main: the main copilot", await until(`COP.cur === "" && !COP.loading && document.querySelector("#copttl").textContent.startsWith("Copilot") && !/Proj/.test(document.querySelector("#copttl").textContent)`, 10000));
  await tap("#copttl"); await until(`!!document.querySelector(".copswm")`, 5000);
  await tap(`.copswm [data-csw="${KEY}"]`);
  check(pre + "pick Proj: back to the project copilot", await until(`COP.cur === ${Q(KEY)} && !COP.loading`, 10000));
  check(pre + "a phone turn", await turn([{do: "send", to: P1, text: "e2e proj ph", why: "phone"}]));
  check(pre + "the tray sheet shows it tagged Proj", await until(`(D.decisions?.items || []).some(x => x.card?.text === "e2e proj ph" && x.pcop === ${Q(KEY)})`, 15000)
    && (await ev(`decSheet(true), 1`), await until(`[...document.querySelectorAll("#decsheet .deci")].some(e => /e2e proj ph/.test(e.textContent) && e.querySelector(".decproj")?.textContent === "Proj")`, 8000)));
  await shot("phone-tray");
  await ev(`[...document.querySelectorAll("#decsheet .deci")].find(e => /e2e proj ph/.test(e.textContent)).querySelector('[data-dec="dismiss"]').click(), 1`);
  await ev(`decSheet(false), 1`);
  await sleep(400);
  await shot("phone-project");
  await ev(`copSwitch(""), 1`); await until(`COP.cur === "" && !COP.loading`, 10000);
  await api("/api/copilot/auto/inject", {id: P1, from: "busy", to: "idle"});
  check(pre + "on Main, the title shows that another copilot has news", await until(`!!document.querySelector("#copttl .cswu")`, 30000, 300));
  await shot("phone-main-badge");
  await ev(`copSwitch(${Q(KEY)}), 1`); await until(`COP.cur === ${Q(KEY)} && !COP.loading`, 10000);
  await tap("#copttl"); await until(`!!document.querySelector(".copswm")`, 5000);
  await tap(`.copswm [data-cswadd]`);
  check(pre + "+ Project copilot opens the picker (and closing this one)", await until(`/Project copilot/.test(document.querySelector(".ov, .overlay, #ov")?.textContent || document.body.textContent) && !!document.querySelector("[data-oclose]")`, 5000));
  await shot("phone-picker");
  // every project folder is offered, a closed one (no session, no tab) too; a filter box; a typed path
  const CL = cfg.closed, rows = () => ev(`[...document.querySelectorAll("#cpkl [data-op]")].map(b => ({r: b.dataset.op, typed: b.dataset.typed !== undefined, H: b.offsetHeight}))`);
  await until(`[...document.querySelectorAll("#cpkl [data-op]")].some(b => b.dataset.op === ${Q(CL)})`, 8000);
  let R = await rows();
  check(pre + "the picker lists a project folder with no sessions", R.some(x => x.r === CL), R);
  check(pre + "... not the open one, its -wt folder or hidden folders", !R.some(x => x.r === RULE || /(-wt|\/\.hidden)$/.test(x.r)), R);
  check(pre + "picker rows are 44 px for a thumb, one line each", R.every(x => x.H >= 44 && x.H < 56), R);
  check(pre + "a filter box, the keyboard not forced up on a phone", await ev(`!!document.querySelector("#cpkq") && document.activeElement !== document.querySelector("#cpkq")`));
  await ev(`(i => { i.value = "~/Projects/somewhere/else"; i.dispatchEvent(new Event("input")); })(document.querySelector("#cpkq")), 1`);
  R = await rows();
  check(pre + "a typed path the list doesn't show is offered", R.length === 1 && R[0].typed && R[0].r === "~/Projects/somewhere/else", R);
  await ev(`(i => { i.value = "clos"; i.dispatchEvent(new Event("input")); })(document.querySelector("#cpkq")), 1`);
  R = await rows();
  check(pre + "filtering leaves only the matching folder", R.length === 1 && R[0].r === CL && !R[0].typed, R);
  await shot("phone-picker-filter");
  await tap(`#cpkl [data-op="${CL}"]`);
  const K2 = await until(`COP.cur && COP.cur !== ${Q(KEY)} && (D.copilots || []).some(c => c.key === COP.cur && c.rule === ${Q(CL)}) && COP.items && !COP.loading ? COP.cur : ""`, 15000);
  check(pre + "tap it: its copilot opens and is on show", !!K2 && /Closed/.test(await ev(`document.querySelector("#copttl").textContent`)));
  check(pre + "... starting clean: an empty chat", K2 && (await ev(`COP.items.length`)) === 0);
  const m2 = K2 ? await api(`/api/copilot/memory?cop=${K2}`) : {};
  check(pre + "... its memory is there (empty, main's shared rules readable)", Array.isArray(m2.memories) && m2.memories.length === 0 && (m2.shared || []).some(m => m.name === "owner-small-prs"), m2);
  await shot("phone-closed-copilot");
  if (K2) await api("/api/copilot/project", {op: "close", key: K2});
  check(pre + "no page errors", (await ev(`window.__errs`)).length === 0, await ev(`window.__errs`));
}
try {
  if (!P1 || !P2 || !RULE) throw new Error("CFG needs two panes and the project rule");
  await desktop();
  await phone();
} catch (e) { check("ran without an exception", false, String(e.stack || e)); }
B.close();
process.exit(ok() ? 0 : 1);
