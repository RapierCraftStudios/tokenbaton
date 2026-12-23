// "What fills this tab…" at 1440 and 390 px, and tabs nobody edited, against a TEST baton with 16 stand-in sessions.
// Run by tests/tabfill/e2e.sh:   BATON_TEST_TOKEN=.. PT_W=.. PT_CTL=.. PT_CTL_SECRET=.. PT_HOME_DIR=.. node tests/tabfill/page.mjs <base url> <before|off|on>
//   on: tabs with several rules; off: tabs with one rule or none; before: the same as off on an older commit's page, and its
//   screenshots; tests/shelf/same.mjs compares what the two print (OFF: lines)
import {launch, sleep, checker} from "../tray/lib.mjs";
const [base, only] = process.argv.slice(2), {BATON_TEST_TOKEN: TOK, PT_W: WD, PT_CTL: CTL, PT_CTL_SECRET: SECRET, PT_HOME_DIR: HOME_R} = process.env, before = only === "before";
const {check, ok} = checker(), open = [], J = JSON.stringify, same = (a, b) => J(a) === J(b);
const t0 = Date.now(), lap = n => console.log(`${n}: ${Math.round((Date.now() - t0) / 1000)} s`);
const end = code => { open.forEach(B => B.close()); process.exit(code); };
for (const ev of ["uncaughtException", "unhandledRejection"]) process.on(ev, e => { console.log("FAIL  " + (e?.stack || e)); end(1); });
const tilde = p => p.startsWith(HOME_R + "/") ? "~" + p.slice(HOME_R.length) : p, PROJ = tilde(WD + "/proj");
const ctl = async (path, body) => { const r = await fetch(CTL + path, {method: "POST", headers: {"X-Ctl": SECRET}, body: J(body)}); if (!r.ok) throw new Error(path + ": " + await r.text()); return r.text(); };
const fake = (text = "working", dir = "proj") => ctl("/fake", {text, dir});
const ready = B => B.until(`booted && D.sessions.length >= 16 && (!WS_SYNC || wsSynced)`, 40000);
async function device(width, height, mobile, sync = false) {
  const B = await launch(base, TOK, {width, height, mobile, tag: "tabfill"}); open.push(B);
  if (sync) { const {userAgent} = await B.cdp("Browser.getVersion"); await B.cdp("Emulation.setUserAgentOverride", {userAgent: userAgent.replace("Headless", "")}); }
  if (mobile) await B.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await B.cdp("Emulation.setFocusEmulationEnabled", {enabled: true}); await B.goto(); await ready(B); return B;
}
async function click(B, sel, button = "left") {        // a real mouse click; false when it isn't there or something else is on top
  const at = await B.ev(`(() => { const e = document.querySelector(${J(sel)}); if (!e) return null; e.scrollIntoView({block: "center", inline: "nearest"}); const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    return r.width && e.contains(document.elementFromPoint(x, y)) ? {x, y} : null; })()`);
  if (!at) return false;
  await B.cdp("Input.dispatchMouseEvent", {type: "mouseMoved", ...at});
  for (const type of ["mousePressed", "mouseReleased"]) await B.cdp("Input.dispatchMouseEvent", {type, ...at, button, clickCount: 1});
  await sleep(500); return true;
}
const key = async (B, k, vk) => { for (const type of ["keyDown", "keyUp"]) await B.cdp("Input.dispatchKeyEvent", {type, key: k, code: k === " " ? "Space" : k, windowsVirtualKeyCode: vk, text: type === "keyDown" && k === " " ? " " : undefined}); await sleep(300); };
const T = n => `ws.tabs.find(t => t.name === ${J(n)})`, NAMES = l => `${l}.map(id => isPt(id) ? ptTitle(id) : nm(byId(id))).sort()`;
const PINS = n => B => B.ev(NAMES(`${T(n)}.slots.map(s => s.pin)`)), IDS = n => B => B.ev(NAMES(`tabIds(${T(n)})`));
const BAR = `[...document.querySelectorAll("#tabs .tab")].map(e => [e.querySelector(".tn").textContent, e.querySelector(".tc").textContent, e.title.replace(/^Alt\\+Shift\\+\\d/, ""), e.classList.contains("on")].join("|"))`;
const RECTS = `[...document.querySelectorAll("#ws > .panel")].filter(p => p.offsetWidth).map(p => { const r = p.getBoundingClientRect(); return [p.dataset.key.startsWith("%") ? nm(byId(p.dataset.key)) : "page", ...[r.left, r.top, r.width, r.height].map(Math.round)].join(); })`;
const quiet = B => B.ev(`document.querySelector("#notes").textContent = "", document.querySelector("#toast").className = "toast hidden", 1`), snap = async (B, n) => { await quiet(B); await B.shot(n); };
// a session that has just started, as /api/new hands it to the page
const started = async (B, id) => { await B.until(`!!byId(${J(id)})`, 25000); await B.ev(`(pendingNew.push(${J(id)}), poll().then(() => 1))`); await sleep(1500); };
const meta = async (B, id, label, group) => { await B.ev(`api("/api/meta", ${J({id, label, group})}).then(() => poll()).then(() => 1)`);   // and the page has it: its first answer can be from before
  if (!await B.until(`nm(byId(${J(id)})) === ${J(label)} && (byId(${J(id)}).group || "") === ${J(group)}`, 10000)) throw new Error("the page never got the name and group of " + label); };

// "Shop" (the folder ~/…/proj): 8 sessions, 3 of them in the group Release; three more in Servers, elsewhere; the seeded ones besides
const WORK = [["checkout totals", "Shop"], ["search filters", "Shop"], ["pricing copy", "Shop"], ["invoice export", "Shop"], ["signup form", "Shop"], ["release notes", "Release"], ["release CI", "Release"], ["tag 2.4", "Release"]], OPS = [["disk alerts", "Servers"], ["backup job", "Servers"], ["dns move", "Servers"]];
async function setup(B) {
  const all = [...WORK.map(w => [...w, "proj"]), ...OPS.map(w => [...w, "other"])], made = []; for (const [label, , dir] of all) made.push(await fake("Done with " + label + ".", dir));
  const list = made.map((id, i) => ({id, label: all[i][0], group: all[i][1]})); await B.until(`${J(made)}.every(id => byId(id))`, 40000);
  await B.ev(`Promise.all(${J(list)}.map(x => api("/api/meta", x))).then(() => poll()).then(() => 1)`);
  await B.until(`D.sessions.filter(s => s.group === "Release").length === 3 && D.sessions.filter(s => s.group === "Shop").length === 5`, 15000);
}
const layout = B => B.ev(`(() => { COP.open && copToggle(false); const id = n => D.sessions.find(s => nm(s) === n).id;
  addTab({name: "Mine", slots: ["signup form", "disk alerts"].map(id).map(x => ({pin: x, cur: x}))}); addTab({name: "Servers", kind: "group", rule: "Servers"}); addTab({name: "Release", kind: "group", rule: "Release"}); addTab({name: "Shop", kind: "project", rule: ${J(PROJ)}});
  ws.tabs = ws.tabs.filter(t => ["Mine", "Servers", "Release", "Shop"].includes(t.name)); render(true); return 1; })()`).then(() => sleep(1500));
const phoneList = M => M.ev(`({chips: [...document.querySelectorAll("#ptabs .tab")].map(e => e.querySelector(".tn").textContent + " " + e.querySelector(".tc").textContent), rows: [...document.querySelectorAll("#rlist .row[data-id] .t")].map(e => e.textContent).sort(), wide: document.documentElement.scrollWidth})`);
const say = (k, v) => console.log(`OFF:${k}:${Buffer.from(J(v).replaceAll(PROJ, "<proj>")).toString("base64")}`), asked = B => B.requests.filter(r => r.includes("/page/fill.js")).length;

// ── tabs nobody edited: the older page must give the same answers ──
async function off() {
  const A = await device(1440, 900, false); await setup(A); await layout(A); const r = {};
  const tabs = async () => ({bar: await A.ev(BAR), shop: await IDS("Shop")(A), release: await IDS("Release")(A), servers: await IDS("Servers")(A), mine: await IDS("Mine")(A), on: await A.ev(NAMES("curTab().slots.map(s => s.pin)"))});
  r.start = await tabs(); r.tiles = (await A.ev(RECTS)).map(x => x.split(",").slice(-4).join()).sort();          // where they are; the order of sessions started in one second is chance
   if (before) await snap(A, "before-desktop-1440");
  await A.ev(`tabList(false), 1`); await sleep(300); r.list = await A.ev(`[...document.querySelectorAll("#ov .tlist button")].map(e => e.textContent)`); await key(A, "Escape", 27);
  if (before) { await click(A, `#tabs .tab[data-tab="${await A.ev(`${T("Shop")}.id`)}"]`, "right"); await snap(A, "before-desktop-1440-menu"); await key(A, "Escape", 27); }
  const a = await fake("New work."); await A.until(`!!byId("${a}")`, 25000); await meta(A, a, "new in release", "Release"); await A.ev(`switchTab(${T("Release")}.id), 1`); await sleep(600); await started(A, a); r.new1 = [await A.ev(`curTab().name`), await tabs()];
  await A.ev(`switchTab(${T("Mine")}.id), 1`); const b = await fake("New work."); await A.until(`!!byId("${b}")`, 25000); await meta(A, b, "new in release 2", "Release"); await started(A, b); r.new2 = [await A.ev(`curTab().name`), await tabs()];
  await A.ev(`switchTab(${T("Mine")}.id), 1`); const c = await fake("New work.", "other"); await A.until(`!!byId("${c}")`, 25000); await meta(A, c, "new elsewhere", ""); await started(A, c); r.new3 = [await A.ev(`curTab().name`), await tabs()];
  const d = await fake(`The page is ready.\n\nBATON: ARTIFACT: ${WD}/reports/notes/ | Release notes page`); await A.until(`Object.values(ws.panels || {}).some(p => p.title === "Release notes page")`, 30000); r.page = await tabs(); await meta(A, d, "page maker", "Shop");
  await A.ev(`switchTab(${T("Shop")}.id), untile(W().slots.findIndex(s => !isPt(s.pin) && nm(byId(s.pin)) === "tag 2.4")), 1`); await sleep(500); r.closedTile = [await PINS("Shop")(A), await A.ev(`${T("Shop")}.hidden.length`)];
  r.ruleTab = await A.ev(`[ruleTab("project", ${J(PROJ + "/")}).t.name, ruleTab("group", "Servers").made, ruleTab("group", "Release").t.name]`);
  r.copilot = await A.ev(`(() => { let out; const f = window.fetch; window.fetch = (u, o) => (String(u) === "/api/copilot" && (out = JSON.parse(o.body).tabs), f(u, o)); return 1; })()`);
  say("desktop", r);
  check("tabs with one rule: the steps did what they should", r.start.shop.length === 8 && r.start.release.length === 3 && r.new1[1].release.length === 4 && r.new1[1].shop.length === 9 && r.page.release.length === 5 && r.closedTile[1] === 1, [r.start.shop.length, r.start.release.length, r.new1[0], r.new1[1].release.length, r.new1[1].shop.length, r.page.release.length, r.closedTile]);
  const M = await device(390, 844, true), p = {}; await layout(M); await M.ev(`setMode("term"), 1`);
  for (const n of ["Shop", "Release", "Mine"]) { await M.ev(`mTabSet(${T(n)}.id), 1`); await sleep(600); p[n] = await phoneList(M); if (before && n === "Shop") await snap(M, "before-phone-390"); }
  say("phone", p); check("@390: they list their sessions, and the chip counts them", p.Release.rows.length === 5 && p.Shop.chips.some(c => c === "Shop " + p.Shop.rows.length), p);
  if (!before) check("…and the dialog's code was never asked for", asked(A) === 0 && asked(M) === 0);
}

// ── several rules ──
async function on() {
  const A = await device(1440, 900, false, true); await setup(A); await layout(A);
  check("this browser keeps the shared layout, as a real one does", await A.ev(`WS_SYNC && wsSynced`));
  const openFill = async n => await click(A, `#tabs .tab[data-tab="${await A.ev(`${T(n)}.id`)}"]`, "right") && await click(A, `#ov [data-tc="fill"]`) && !!await A.until(`!!document.querySelector(".dlg.fill")`, 5000);
  const box = (kind, label) => `.dlg.fill input[aria-label="${kind} ${label}"]`, short = PROJ.replace(/^~\/Projects\//, "");
  const TICKED = `[...document.querySelectorAll(".dlg.fill input:checked")].map(e => e.getAttribute("aria-label"))`, SAYS = `document.querySelector(".dlg.fill footer p").textContent`, save = () => click(A, ".dlg.fill [data-ok]");
  const state0 = await A.ev(`JSON.stringify(ws.tabs)`), bar0 = await A.ev(BAR);

  lap("16 + 11 sessions and their tabs"); // each tab opens with what fills it
  for (const [n, want] of [["Shop", ["Include " + short]], ["Release", ["Include Release"]], ["Mine", ["Pin disk alerts", "Pin signup form"]]]) {
    check(`${n}: the dialog opens with what fills it ticked`, await openFill(n) && same((await A.ev(TICKED)).sort(), want), await A.ev(TICKED));
    if (n === "Shop") { check("…its code came once", asked(A) === 1); check("…and says what that is", (await A.ev(SAYS)).startsWith(`8 sessions now, from ${short}`), await A.ev(SAYS)); }
    await save();
  }
  check("saved as it was: no tab changed", await A.ev(`JSON.stringify(ws.tabs)`) === state0 && same(await A.ev(BAR), bar0));
  await openFill("Shop"); await click(A, box("Leave out", "Release")); await key(A, "Escape", 27); check("Esc leaves it as it was", await A.ev(`!document.querySelector(".dlg.fill")`) && await A.ev(`JSON.stringify(ws.tabs)`) === state0);

  // Shop without Release
  await openFill("Shop"); await click(A, box("Leave out", "Release")); check("Leave out Release: the line says what is left", /^5 sessions now, from .* without Release\./.test(await A.ev(SAYS)), await A.ev(SAYS));
  await click(A, box("Include", "Release")); check("include and leave out are never both ticked", !(await A.ev(TICKED)).includes("Leave out Release")); await click(A, box("Leave out", "Release"));
  await snap(A, "after-desktop-1440-dialog");
  check("no text in it is cut off sideways, and it has no page of its own to scroll", await A.ev(`(() => { const d = document.querySelector(".dlg.fill"), r = d.getBoundingClientRect(); return d.scrollWidth <= d.clientWidth && r.bottom <= innerHeight && r.right <= innerWidth; })()`));
  await save(); const shop = WORK.filter(w => w[1] === "Shop").map(w => w[0]).sort(), rel = WORK.filter(w => w[1] === "Release").map(w => w[0]).sort();
  check("the Shop tab shows no Release session, in its tiles and in its count", same(await PINS("Shop")(A), shop) && (await A.ev(RECTS)).length === 5 && (await A.ev(BAR)).some(b => /^Shop\|5\|/.test(b)), await A.ev(BAR));
  check("the other tabs are as they were", same((await A.ev(BAR)).slice(0, 3), bar0.slice(0, 3)) && same(await PINS("Release")(A), rel)); await snap(A, "after-desktop-1440");

  // a new Release session, with the Shop tab on screen
  const n1 = await fake("New work."); await A.until(`!!byId("${n1}")`, 25000); await meta(A, n1, "hotfix 2.4.1", "Release"); await started(A, n1);
  check("a new Release session lands only in Release, and the view goes there", await A.ev(`curTab().name`) === "Release" && same(await A.ev(`ws.tabs.filter(t => tabIds(t).includes("${n1}")).map(t => t.name)`), ["Release"]), await A.ev(BAR));
  await A.ev(`switchTab(${T("Shop")}.id), 1`); await sleep(2500); check("…still, with Shop on screen again", !(await PINS("Shop")(A)).includes("hotfix 2.4.1") && (await A.ev(RECTS)).length === 5);
  await A.ev(`switchTab(${T("Mine")}.id), 1`); const n2 = await fake("New work."); await A.until(`!!byId("${n2}")`, 25000); await meta(A, n2, "cart badge", "Shop"); await started(A, n2);
  check("a new session of the folder outside Release goes to Shop", await A.ev(`curTab().name`) === "Shop" && (await PINS("Shop")(A)).includes("cart badge"), await A.ev(BAR));
  // a page a Release session announces
  const n3 = await fake("Working."); await A.until(`!!byId("${n3}")`, 25000); await meta(A, n3, "changelog", "Release");
  const n4 = await fake(`Ready.\n\nBATON: ARTIFACT: ${WD}/reports/notes/ | Shop report`); await A.until(`Object.values(ws.panels || {}).some(p => p.title === "Shop report")`, 30000);
  check("a page of a session that is in no group yet: the folder's tab", (await PINS("Shop")(A)).includes("Shop report"), await PINS("Shop")(A)); await meta(A, n4, "report maker", "Shop");
  check("where a Release session's page would go: Release", await A.ev(`artHome(ws.tabs, {title: "x"}, byId("${n3}")).tab.name`) === "Release");

  // a session that changes its group moves over by itself
  await meta(A, n2, "cart badge", "Release"); await sleep(1500); check("a session put in Release leaves Shop by itself", !(await PINS("Shop")(A)).includes("cart badge") && (await IDS("Release")(A)).includes("cart badge"));
  // pinning one that is left out; two groups together
  await openFill("Shop"); await A.ev(`(() => { const q = document.querySelector(".dlg.fill .q"); q.value = "tag 2"; q.dispatchEvent(new Event("input", {bubbles: true})); return 1; })()`); await sleep(200);
  check("the filter leaves the rows that match", same(await A.ev(`[...document.querySelectorAll(".dlg.fill .fr[data-f]")].filter(e => e.offsetHeight).map(e => e.querySelector(".fn").textContent)`), ["tag 2.4"]));
  await click(A, box("Pin", "tag 2.4")); await save(); check("a pinned session shows though its group is left out", (await PINS("Shop")(A)).includes("tag 2.4"));
  await openFill("Release"); await A.ev(`document.querySelector(${J(box("Include", "Servers"))}).focus(), 1`); await key(A, " ", 32); await save(); await A.ev(`switchTab(${T("Release")}.id), 1`); await sleep(800);
  check("two groups in one tab, ticked from the keyboard", same((await IDS("Release")(A)).filter(n => !/^(hotfix|cart|changelog)/.test(n)), [...rel, ...OPS.map(o => o[0])].sort()), await IDS("Release")(A));
  check("the tab says so when you point at it", (await A.ev(BAR)).some(b => b.includes("fills itself: group Release + group Servers")), await A.ev(BAR)); await snap(A, "after-desktop-1440-two");
  await openFill("Mine"); await click(A, box("Include", "Servers")); await save(); check("a tab of your own takes a group in, and keeps its sessions", same(await IDS("Mine")(A), ["backup job", "disk alerts", "dns move", "signup form"]) && await A.ev(`${T("Mine")}.kind`) === "rules", await IDS("Mine")(A));
  // what copilots are told, and where their cards go
  const fillNow = await A.ev(`(() => { const c = {proj: ${J(PROJ)}, ptab: ${J(PROJ)}, ptabk: "project", ptabn: "Shop"}, id = n => D.sessions.find(s => nm(s) === n).id, no = f => { try { f(); return ""; } catch (e) { return e.message; } };
    return {tab: pcopOpenTab({...c, to: id("search filters")}).name, out: no(() => pcopOpenTab({...c, to: id("release CI")})), made: ruleTab("project", ${J(PROJ)}, "", ${J(PROJ)}).made, foreign: no(() => pcopTabCheck(${J(PROJ)}, ${T("Release")})), n: ws.tabs.length}; })()`);
  check("a project copilot's cards: its folder's tab is still Shop; not for a session it leaves out; no other tab with foreign sessions", fillNow.tab === "Shop" && /leaves that session out/.test(fillNow.out) && fillNow.made === false && /outside/.test(fillNow.foreign) && fillNow.n === 4, fillNow);

  lap("the desktop part"); // kept, and the same on a phone
  const counts = await A.ev(`Object.fromEntries(ws.tabs.map(t => [t.name, +document.querySelector('#tabs .tab[data-tab="' + t.id + '"] .tc').textContent]))`), lists = {}; for (const n of ["Shop", "Release", "Mine", "Servers"]) lists[n] = await A.ev(NAMES(`tabIds(${T(n)}).filter(id => !isPt(id))`));
  await sleep(1500); await A.ev(`wsFlush(), 1`); await A.goto(); await ready(A); await sleep(1500);
  check("a reload keeps it", same(await A.ev(`Object.fromEntries(ws.tabs.map(t => [t.name, +document.querySelector('#tabs .tab[data-tab="' + t.id + '"] .tc').textContent]))`), counts), counts);
  const M = await device(390, 844, true, true); await M.until(`!!${T("Shop")}?.fill`, 15000); await M.ev(`COP.open && copToggle(false), setMode("term"), 1`);
  for (const n of ["Release", "Mine", "Servers", "Shop"]) { await M.ev(`mTabSet(${T(n)}.id), 1`); await sleep(700); const m = await phoneList(M);
    check(`@390 ${n}: the chip and the rows match the desktop (${counts[n]})`, m.chips.includes(`${n} ${counts[n]}`) && same(m.rows, lists[n]) && m.wide <= 390, [m, counts, lists[n]]); }
  await snap(M, "after-phone-390"); check("@390: no Release session among Shop's but the pinned one", same((await phoneList(M)).rows.filter(n => rel.includes(n) || /hotfix|cart|changelog/.test(n)), ["tag 2.4"])); check("@390: the dialog's code isn't asked for", asked(M) === 0);

  lap("the phone part"); // the dialog at 390 px wide (a narrow window), and back to one rule
  await A.viewport(1440, 900, false); await openFill("Shop"); await click(A, box("Leave out", "Release")); await click(A, box("Pin", "tag 2.4")); await save();
  check("unticked again: the plain project tab it was", same(await A.ev(`(({kind, rule}) => ({kind, rule, fill: "fill" in ${T("Shop")}}))(${T("Shop")})`), {kind: "project", rule: PROJ, fill: false}) && rel.every((r => n => r.includes(n))(await IDS("Shop")(A))), await IDS("Shop")(A));
  await A.ev(`switchTab(${T("Shop")}.id), 1`); await openFill("Shop"); await A.viewport(390, 844, false); await sleep(500);
  check("the dialog fits a 390 px window", await A.ev(`(() => { const d = document.querySelector(".dlg.fill"), r = d.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && d.scrollWidth <= d.clientWidth && [...d.querySelectorAll("label")].every(l => l.getBoundingClientRect().right <= r.right); })()`)); await snap(A, "after-window-390-dialog");
}
await (only === "on" ? on() : off());
console.log(ok() ? "\npage: all passed" : "\npage: failed"); end(ok() ? 0 : 1);
