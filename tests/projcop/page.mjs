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
// its own project tab (owner 2026-12-15): show creates it when missing and moves the view there; a second show only
// switches; its own session opens into it; another project's tab, close and rename are refused by baton
// (the owner's tab beside it, Main, holds the session outside the project: baton drops an empty tab that is on screen
// nowhere after a minute (15569fb), and with Main gone Proj would be the last tab, which can't close)
const mainTab = () => ev(`(() => { let t = tabByName("Main"); if (!t) t = tabById(addTab({name: "Main"})); if (!t.slots.some(sl => sl.pin === ${Q(P2)})) { t.slots = [{pin: ${Q(P2)}, cur: ${Q(P2)}}]; saveWs(); }
  switchTab(t.id); return t.id; })()`);
async function ownTab(pre) {
  const main = await mainTab();
  const norm = r => `String(${r} || "").replace(/\\/+$/, "")`;
  const projTabs = () => ev(`ws.tabs.filter(t => t.kind === "project" && ${norm("t.rule")} === ${Q(RULE)}).map(t => t.id)`);
  await ev(`(() => { for (const t of ws.tabs.filter(t => t.kind === "project" && ${norm("t.rule")} === ${Q(RULE)})) closeTab(t.id); })(), 1`);
  if (await ev(`COP.cur`) !== KEY) { await ev(`copSwitch(${Q(KEY)}), 1`); await until(`COP.cur === ${Q(KEY)} && !COP.loading`, 10000); }
  check(pre + "the Proj copilot is on show", await ev(`COP.cur`) === KEY);
  const start = await ev(`ws.tab`);
  check(pre + "the start tab is Main, not the project's", start === main && await ev(`tabById(${Q(main)}).kind`) === "manual", {start, main});
  check(pre + "no Proj tab before", (await projTabs()).length === 0);
  check(pre + "a project turn with tab cards", await turn([
    {do: "tab", op: "show", kind: "project", rule: RULE, name: "Proj", why: "bring up Proj"},
    {do: "tab", op: "show", kind: "project", rule: RULE.replace(/\/Proj$/, "/other"), why: "other project"},
    {do: "tab", op: "close", tab: "Main", why: "close"},
    {do: "tab", op: "rename", tab: "Main", name: "Mine", why: "rename"},
    {do: "open", id: P1, tab: "Proj", why: "show lanes"}], "bring up the Proj tab"));
  const mi = await ev(`COP.items.findLastIndex(it => (it.acts || []).length)`), acts = await ev(`COP.items[${mi}].acts.map(c => ({op: c.op, inv: c.invalid || "", ptab: c.ptab || ""}))`);
  check(pre + "show of its own tab: a valid card", !acts[0].inv && acts[0].op === "show", acts[0]);
  check(pre + "another project's tab, close, rename: refused", [1, 2, 3].every(i => /outside this project copilot/.test(acts[i].inv)), acts);
  check(pre + "open its own session with a tab: into its project tab", !acts[4].inv && acts[4].ptab === RULE, acts[4]);
  check(pre + "refused cards offer no Approve", await ev(`[1, 2, 3].every(c => !document.querySelector('[data-cx="ok"][data-m="${mi}"][data-c="' + c + '"]'))`));
  // approve as the owner would: the chat shows label rows, the card is approved in the Decisions tray (a phone: its sheet)
  const PH = pre.startsWith("phone"), approve = mkApprove(pre);
  check(pre + "the tray holds the show card tagged Proj, not the refused ones", await until(`(I => I.some(x => x.card?.do === "tab" && x.card?.op === "show" && x.card?.rule === ${Q(RULE)} && x.pcop === ${Q(KEY)})
    && !I.some(x => x.card?.do === "tab" && (x.card?.op !== "show" || x.card?.rule !== ${Q(RULE)})))(D.decisions?.items || [])`, 15000));
  if (!PH) {
    check(pre + "the show card reads as bringing up the project tab", (await ev(`tabCardText(COP.items[${mi}].acts[0])`)).startsWith("bring up the project tab for <b>" + RULE + "</b>"), await ev(`tabCardText(COP.items[${mi}].acts[0])`));
    await ev(`WAIT.open = true, DEC.v++, decDraw(), copWaitSync(), 1`);
    check(pre + "... and its tray row names the tab, with an Approve", await until(`(x => (e => !!e && /Proj/.test(e.querySelector(".decw")?.textContent || "") && !!e.querySelector('[data-dec="approve"]'))(x && document.querySelector('#copdec .deci[data-id="' + x.id + '"]')))((D.decisions?.items || []).find(x => x.card?.cid === ${Q(await ev(`COP.items[${mi}].acts[0].cid`))}))`, 8000));
  }
  await shot(pre.replace(/\W+/g, "") + "-owntab-card");
  check(pre + "approve: tapped", await approve(mi, 0));
  check(pre + "approve: the Proj tab is created and on screen", await until(`(t => !!t && ws.tab === t.id)(ws.tabs.find(t => t.kind === "project" && ${norm("t.rule")} === ${Q(RULE)}))`, 8000));
  check(pre + "... and the card says so", await until(`/tab created/.test(COP.items[${mi}].acts[0].done || "")`, 5000), await ev(`COP.items[${mi}].acts[0]`));
  const pid = (await projTabs())[0];
  await ev(`switchTab(${Q(start)}), 1`);
  check(pre + "approve the open card: its session, in the Proj tab", await approve(mi, 4)
    && await until(`ws.tab === ${Q(pid)} && /in tab/.test(COP.items[${mi}].acts[4].done || "")`, 8000), await ev(`COP.items[${mi}].acts[4]`));
  check(pre + "still exactly one Proj tab", (await projTabs()).length === 1);
  await ev(`switchTab(${Q(start)}), 1`);
  let m3 = -1;
  check(pre + "a second show (by its own tab name, as the live ForgeDock copilot wrote it) only switches", await turn([{do: "tab", op: "switch", tab: "Proj", why: "again"}], "the Proj tab again")
    && (m3 = await ev(`COP.items.findLastIndex(it => (it.acts || []).length)`)) > mi && await approve(m3, 0)
    && await until(`ws.tab === ${Q(pid)} && /switched to tab/.test(COP.items[${mi + 2}].acts[0].done || "")`, 8000)
    && (await projTabs()).length === 1, await ev(`COP.items[COP.items.findLastIndex(it => (it.acts || []).length)].acts`));
  await shot(pre.replace(/\W+/g, "") + "-owntab-done");
  // the main copilot switches the owner's view to any tab by name; the project copilot can't
  const startName = await ev(`ws.tabs.find(t => t.id === ${Q(start)}).name`);
  check(pre + "the project copilot's switch to another tab: refused with the reason on the card", await turn([{do: "tab", op: "switch", tab: startName, why: "x"}], "switch to " + startName)
    && /you can switch only to your own project's tab/.test(await ev(`COP.items[COP.items.findLastIndex(it => (it.acts || []).length)].acts[0].invalid || ""`)), await ev(`COP.items[COP.items.findLastIndex(it => (it.acts || []).length)].acts[0]`));
  await ev(`copSwitch(""), 1`); await until(`COP.cur === "" && !COP.loading`, 10000);
  check(pre + "on Proj's tab before the main copilot's switch", await ev(`ws.tab`) === pid);
  const m2 = await turn([{do: "tab", op: "switch", tab: startName, why: "back"}], "switch to " + startName) && await ev(`COP.items.findLastIndex(it => (it.acts || []).length)`);
  check(pre + "main copilot: switch to " + startName + " is a valid card", m2 && !(await ev(`COP.items[${m2}].acts[0].invalid || ""`)));
  check(pre + "main copilot: approve, and the view is on " + startName, m2 && await approve(m2, 0)
    && await until(`ws.tab === ${Q(start)} && /switched to tab/.test(COP.items[${m2}].acts[0].done || "")`, 25000), await ev(`[ws.tab, COP.items[COP.items.findLastIndex(it => (it.acts || []).length)].acts[0]]`));
  await ev(`copSwitch(${Q(KEY)}), 1`); await until(`COP.cur === ${Q(KEY)} && !COP.loading`, 10000);
}
function mkApprove(pre) {
  const PH = pre.startsWith("phone");
  return async (m, c) => {
    // auto mode may approve it by itself (the classifier learns from the approvals before it): then it runs on its own
    if (await until(`(c => c.aauto === "queued" || c.auto === "queued" || c.auto === "page" || !!c.done)(COP.items[${m}].acts[${c}]) || !!document.querySelector('[data-cx="ok"][data-m="${m}"][data-c="${c}"]') || (D.decisions?.items || []).some(x => x.card?.cid === COP.items[${m}].acts[${c}].cid)`, 15000)
        && await ev(`(c => c.aauto === "queued" || c.auto === "queued" || c.auto === "page" || !!c.done)(COP.items[${m}].acts[${c}])`)) return true;
    const cid = await ev(`COP.items[${m}].acts[${c}].cid`);
    const id = await until(`(D.decisions?.items || []).find(x => x.kind === "approval" && x.card?.cid === ${Q(cid)})?.id || ""`, 15000);
    if (!id) return false;
    // the server's own tray item, not the page's stand-in for it (its button goes when the next poll brings the item: 52d0e35)
    await ev(PH ? `decSheet(true), 1` : `WAIT.open = true, DEC.v++, decDraw(), copWaitSync(), 1`);
    const sel = `${PH ? "#decsheet" : "#copdec"} .deci[data-id="${id}"] [data-dec="approve"]`;
    if (!await until(`!!document.querySelector(${Q(sel)})`, 8000)) return false;
    await sleep(300); await shot(pre.replace(/\W+/g, "") + "-owntab-tray-" + c);
    const r = await tap(sel); await sleep(300); if (PH) await ev(`decSheet(false), 1`); return r;
  };
}
// a card that touches production (owner, 2026-12-28): it never runs by itself, the owner's press on Approve runs it, and one
// that is dismissed stays gone when the page is loaded again
async function production(pre) {
  const PH = pre.startsWith("phone"), box = PH ? "#decsheet" : "#copdec", word = `restart the production API ${PH ? "ph" : "dt"}`;
  const show = () => ev(PH ? `decSheet(true), 1` : `WAIT.open = true, DEC.v++, decDraw(), copWaitSync(), 1`);
  if (await ev(`COP.cur`) !== KEY) { await ev(`copSwitch(${Q(KEY)}), 1`); await until(`COP.cur === ${Q(KEY)} && !COP.loading`, 10000); }
  check(pre + "a project turn with two production cards", await turn([{do: "send", to: P1, text: word, key: "prod-a", why: "production"}, {do: "send", to: P1, text: word + " later", key: "prod-b", why: "production too"}]));
  const find = t => until(`(D.decisions?.items || []).find(x => x.card?.text === ${Q(t)})`, 15000), a = await find(word), b = await find(word + " later");
  check(pre + "both wait for the owner, tagged with the project", a?.pcop === KEY && b?.pcop === KEY, [a, b]);
  const forged = {...a.card, aa: {decision: "approve", rule: "learned", conf: 1}, aauto: "running"};
  check(pre + "the check before an automatic run refuses it, whatever the card claims", /always asks: production/.test((await api("/api/copilot/aa/check", {card: forged})).why), await api("/api/copilot/aa/check", {card: forged}));
  await sleep(14000);                                     // longer than an automatic approval's undo window
  check(pre + "…and it hasn't run by itself", await ev(`(I => [${Q(a.id)}, ${Q(b.id)}].every(i => I.some(x => x.id === i && x.status === "pending")))(D.decisions.items)`), await ev(`D.decisions.items`));
  await show();
  const at = (id, act) => `${box} .deci[data-id="${id}"] [data-dec="${act}"]`;
  check(pre + "Approve is there", await until(`!!document.querySelector(${Q(at(a.id, "approve"))})`, 8000));
  await sleep(300); await shot(pre.replace(/\W+/g, "") + "-production"); await tap(at(a.id, "approve"));
  check(pre + "the owner's press runs it: sent, and out of the tray", await until(`(c => /^sent/.test(c?.done || ""))(COP.items.flatMap(it => it.acts || []).find(c => c.text === ${Q(word)})) && !D.decisions.items.some(x => x.id === ${Q(a.id)})`, 20000), await ev(`COP.items.at(-1).acts`));
  await sleep(700); await tap(at(b.id, "dismiss"));
  check(pre + "Dismiss: the other leaves", await until(`!document.querySelector(${Q(`${box} .deci[data-id="${b.id}"]`)}) && !D.decisions.items.some(x => x.id === ${Q(b.id)})`, 8000));
  await B.goto(); await ev(`copToggle(true), 1`); await until(`Array.isArray(COP.items) && !COP.loading && !!D.decisions`, 20000); await show(); await sleep(1500);
  check(pre + "…and both stay gone when the page is loaded again", await ev(`![${Q(a.id)}, ${Q(b.id)}].some(i => D.decisions.items.some(x => x.id === i) || document.querySelector('${box} .deci[data-id="' + i + '"]'))`), await ev(`D.decisions.items`));
  if (PH) await ev(`decSheet(false), 1`);
}
// group tabs (owner, 2026-12-18: "group sessions by area" never showed on screen): a project copilot labels its sessions
// into groups and makes, then closes, their group tab; a group another project's session carries is refused. Its message
// to the main copilot shows its fate under the reply (on its way, then delivered), never vanishing without a word.
async function groupTabs(pre) {
  const approve = mkApprove(pre), tag = pre.replace(/\W+/g, "");
  if (await ev(`COP.cur`) !== KEY) { await ev(`copSwitch(${Q(KEY)}), 1`); await until(`COP.cur === ${Q(KEY)} && !COP.loading`, 10000); }
  await ev(`(() => { for (const t of ws.tabs.filter(t => t.kind === "group" && /^Proj Area|^Shared/.test(t.rule))) closeTab(t.id); })(), 1`);
  for (const [id, group] of [[P1, "Proj Area"], [P2, "Shared"]]) await api("/api/meta", {id, group});
  await until(`(D.sessions.find(s => s.id === ${Q(P1)}) || {}).group === "Proj Area"`, 10000);
  check(pre + "group turn: a group tab of its own, a shared group, a message to main", await turn([
    {do: "tab", op: "create", kind: "group", rule: "Proj Area", name: "Area", why: "area tab"},
    {do: "tab", op: "create", kind: "group", rule: "Shared", why: "not ours"},
    {do: "copilot", op: "message", to: "main", text: `e2e ${tag}: made the Area tab`}], "group my sessions by area"));
  const mi = await ev(`COP.items.findLastIndex(it => (it.acts || []).length)`), acts = await ev(`COP.items[${mi}].acts.map(c => ({op: c.op, kind: c.kind, inv: c.invalid || ""}))`);
  check(pre + "a group tab holding only its sessions: a valid card", acts[0] && !acts[0].inv && acts[0].kind === "group", acts);
  check(pre + "a group another project's session carries: refused, naming it", acts[1] && /outside this project copilot/.test(acts[1].inv) && acts[1].inv.includes(P2), acts);
  const msg = () => ev(`(e => e ? {t: e.textContent, r: e.getBoundingClientRect().right, w: innerWidth, bad: e.classList.contains("bad")} : null)([...document.querySelectorAll("#coplog .cmsg")].pop())`);
  let M = await until(`!!document.querySelector("#coplog .cmsg") && 1`, 8000) && await msg();
  check(pre + "the message shows under the reply, addressed to the main copilot", M && /message to the main copilot/.test(M.t) && !M.bad, M);
  check(pre + "the message line fits the width", M && M.r <= M.w + 1, M);
  check(pre + "approve the group tab card", await approve(mi, 0));
  check(pre + "the Area group tab exists and holds lanes, not other", await until(`(t => !!t && tabIds(t).includes(${Q(P1)}) && !tabIds(t).includes(${Q(P2)}))(ws.tabs.find(t => t.kind === "group" && t.rule === "Proj Area"))`, 10000));
  M = await until(`/delivered/.test([...document.querySelectorAll("#coplog .cmsg")].pop()?.textContent || "") && 1`, 40000, 500) && await msg();
  check(pre + "the message line turns to delivered once the main copilot's turn read it", M && /delivered \d\d:\d\d/.test(M.t), M || await msg());
  await sleep(300); await shot(tag + "-grouptab");
  // an open card naming a tab (2026-12-18: three Website pages landed in the AlterLab project tab): the named group tab
  // of its own sessions wins; a group another project's session carries, or a tab it has no right to, is refused
  const main = await mainTab();
  check(pre + "open turn: a page into its group tab, one into a shared group, one into the start tab", await turn([
    {do: "open", kind: "web", target: "https://example.com/e2e-area", title: "Area page", tab: "Area", why: "into Area"},
    {do: "open", kind: "web", target: "https://example.com/e2e-shared", title: "Shared page", tab: "Shared", why: "not ours"},
    {do: "open", kind: "web", target: "https://example.com/e2e-main", title: "Main page", tab: await ev(`tabById(${Q(main)}).name`), why: "not ours"}], "open the area page in Area"));
  const mo = await ev(`COP.items.findLastIndex(it => (it.acts || []).length)`), oa = await ev(`COP.items[${mo}].acts.map(c => ({inv: c.invalid || "", ptab: c.ptab || "", ptabk: c.ptabk || ""}))`);
  check(pre + "the page for its own group tab: valid, resolved to that group tab", oa[0] && !oa[0].inv && oa[0].ptab === "Proj Area" && oa[0].ptabk === "group", oa);
  check(pre + "the page for a shared group's tab: refused with the reason on the card, naming the session", oa[1] && /^outside this project copilot: tab Shared: /.test(oa[1].inv) && oa[1].inv.includes(P2) && !oa[1].ptab, oa);
  check(pre + "the page for a tab it has no right to: refused, not redirected", oa[2] && /^outside this project copilot: tab /.test(oa[2].inv) && !oa[2].ptab, oa);
  const where = () => ev(`ws.tabs.filter(t => t.slots.some(sl => isPt(sl.pin) && ws.panels[sl.pin]?.title === "Area page")).map(t => t.kind + ":" + (t.rule || t.name))`);
  check(pre + "approve the page card: the tile lands in the Area group tab, on screen", await approve(mo, 0)
    && await until(`(t => !!t && ws.tab === t.id && t.slots.some(sl => isPt(sl.pin) && ws.panels[sl.pin]?.title === "Area page"))(ws.tabs.find(t => t.kind === "group" && t.rule === "Proj Area"))`, 10000), await where());
  check(pre + "... in no other tab (not the project tab)", JSON.stringify(await where()) === JSON.stringify(["group:Proj Area"]), await where());
  check(pre + "... and the card says Area", await until(`/in tab Area/.test(COP.items[${mo}].acts[0].done || "")`, 5000), await ev(`COP.items[${mo}].acts[0]`));
  check(pre + "the refused cards never ran", !(await ev(`ws.tabs.some(t => t.slots.some(sl => isPt(sl.pin) && /Shared page|Main page/.test(ws.panels[sl.pin]?.title || "")))`)));
  await sleep(400); await shot(tag + "-grouptab-page");
  await ev(`(webSheet(null), (t => { t.slots = t.slots.filter(sl => !isPt(sl.pin)); saveWs(); render(true); })(ws.tabs.find(t => t.kind === "group" && t.rule === "Proj Area"))), 1`);
  check(pre + "a close card for that group tab", await turn([{do: "tab", op: "close", tab: "Area", why: "done"}], "close the Area tab"));
  const mc = await ev(`COP.items.findLastIndex(it => (it.acts || []).length)`);
  check(pre + "close of its own group tab: valid", !(await ev(`COP.items[${mc}].acts[0].invalid || ""`)), await ev(`COP.items[${mc}].acts[0]`));
  check(pre + "approve: the tab is gone", await approve(mc, 0) && await until(`!ws.tabs.some(t => t.kind === "group" && t.rule === "Proj Area")`, 10000));
  for (const id of [P1, P2]) await api("/api/meta", {id, group: ""});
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
  // followed by the injected event itself (its time on the server's clock): the sessions' own start may have queued
  // events before the project copilot was open, and those are the main copilot's
  const t0 = (await api("/api/events")).now;
  await api("/api/copilot/auto/inject", {id: P1, from: "busy", to: "idle"});
  const w = await until(`api("/api/copilot/auto").then(j => j.wakes.find(w => (w.events || []).some(e => e.id === ${Q(P1)} && e.t >= ${t0})) || null)`, 30000, 500);
  check(pre + "the wake went to the project copilot", w && w.cop === KEY, w && {cop: w.cop || "main", lines: w.lines, events: w.events});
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
  await ownTab(pre);
  await groupTabs(pre);
  await production(pre);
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
  await ownTab(pre);
  await ev(`copToggle(true), 1`);
  await groupTabs(pre);
  await production(pre);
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
