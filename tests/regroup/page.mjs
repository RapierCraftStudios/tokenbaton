// A session dropped on a group's tab, with real mouse drags at 1440 px, a second window, and a phone at 390 px, against a TEST
// baton with 16 stand-in sessions.
// Run by tests/regroup/e2e.sh:   BATON_TEST_TOKEN=.. PT_W=.. PT_CTL=.. PT_CTL_SECRET=.. PT_HOME_DIR=.. node tests/regroup/page.mjs <base url> <before|on>
//   on: this page; before: an older commit's page, which refuses the drop: its screenshots, and its answers for the drops that must not change
import {launch, sleep, checker} from "../tray/lib.mjs";
const [base, only] = process.argv.slice(2), {BATON_TEST_TOKEN: TOK, PT_W: WD, PT_CTL: CTL, PT_CTL_SECRET: SECRET, PT_HOME_DIR: HOME_R} = process.env, before = only === "before";
const {check, ok} = checker(), open = [], J = JSON.stringify, same = (a, b) => J(a) === J(b);
const end = code => { open.forEach(B => B.close()); process.exit(code); };
for (const ev of ["uncaughtException", "unhandledRejection"]) process.on(ev, e => { console.log("FAIL  " + (e?.stack || e)); end(1); });
const tilde = p => p.startsWith(HOME_R + "/") ? "~" + p.slice(HOME_R.length) : p, PROJ = tilde(WD + "/proj");
const fake = async (text, dir) => { const r = await fetch(CTL + "/fake", {method: "POST", headers: {"X-Ctl": SECRET}, body: J({text, dir})}); if (!r.ok) throw new Error(await r.text()); return r.text(); };
async function device(width, height, mobile) {          // keeps the shared layout, as a real browser does
  const B = await launch(base, TOK, {width, height, mobile, tag: "regroup"}); open.push(B);
  const {userAgent} = await B.cdp("Browser.getVersion"); await B.cdp("Emulation.setUserAgentOverride", {userAgent: userAgent.replace("Headless", "")});
  if (mobile) await B.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await B.cdp("Emulation.setFocusEmulationEnabled", {enabled: true}); await B.goto(); await B.until(`booted && D.sessions.length >= 16 && (!WS_SYNC || wsSynced)`, 40000);
  await B.ev(`COP.open && copToggle(false), 1`); return B;
}
const T = n => `ws.tabs.find(t => t.name === ${J(n)})`, ID = n => `D.sessions.find(s => nm(s) === ${J(n)}).id`;
const PINS = n => `${T(n)}.slots.map(s => isPt(s.pin) ? "page" : nm(byId(s.pin)))`, IN = n => `tabIds(${T(n)}).filter(id => !isPt(id)).map(id => nm(byId(id))).sort()`, GROUP = n => `byId(${ID(n)}).group || ""`;
const COUNT = n => `+document.querySelector('#tabs .tab[data-tab="' + ${T(n)}.id + '"] .tc').textContent`;
const TOAST = `(() => { const t = document.querySelector("#toast"); return t.classList.contains("hidden") ? null : {say: t.firstChild?.textContent || "", undo: !!t.querySelector("button.undo"), err: t.classList.contains("err")}; })()`;
const RECTS = `[...document.querySelectorAll("#ws > .panel")].filter(p => p.offsetWidth).map(p => { const r = p.getBoundingClientRect(); return [p.dataset.key, ...[r.left, r.top, r.width, r.height].map(Math.round)].join(); }).sort()`;
const FONTS = `[...document.querySelectorAll("#ws > .panel.tile")].map(p => p.dataset.key + " " + p.querySelector(".scrwrap").style.fontSize).sort()`;
const at = (B, expr) => B.ev(`(() => { const e = ${expr}; if (!e) return null; e.scrollIntoView({block: "nearest", inline: "nearest"}); const r = e.getBoundingClientRect(); return {x: Math.round(r.left + Math.min(60, r.width / 2)), y: Math.round(r.top + r.height / 2)}; })()`);
const HEAD = n => `document.querySelector('#ws .panel[data-key="' + ${ID(n)} + '"] .ph')`, ROW = n => `document.querySelector('#rlist .row[data-id="' + ${ID(n)} + '"]')`, TAB = n => `document.querySelector('#tabs .tab[data-tab="' + ${T(n)}.id + '"]')`;
// a real drag: press, move until the browser starts it, over the tab, let go
async function drag(B, from, to, over) {
  await B.cdp("Input.setInterceptDrags", {enabled: true}); let data = null; B.onEvent(j => { if (j.method === "Input.dragIntercepted") data ??= j.params.data; });
  const a = await at(B, from), b = await at(B, to); if (!a || !b) return false; const mouse = (type, p) => B.cdp("Input.dispatchMouseEvent", {type, ...p, button: "left", buttons: type === "mouseReleased" ? 0 : 1, clickCount: 1});
  await mouse("mousePressed", a); for (let i = 1; i <= 4 && !data; i++) { await mouse("mouseMoved", {x: a.x + 6 * i, y: a.y + 2 * i}); await sleep(60); }
  for (let i = 0; i < 20 && !data; i++) await sleep(50); if (!data) return false;
  for (const type of ["dragEnter", "dragOver"]) await B.cdp("Input.dispatchDragEvent", {type, ...b, data}); await sleep(150); if (over) await over();
  await B.cdp("Input.dispatchDragEvent", {type: "drop", ...b, data}); await mouse("mouseReleased", b); await B.cdp("Input.setInterceptDrags", {enabled: false}); return true;
}
const undo = async B => { const p = await at(B, `document.querySelector("#toast button.undo")`); if (!p) return false; for (const type of ["mousePressed", "mouseReleased"]) await B.cdp("Input.dispatchMouseEvent", {type, ...p, button: "left", clickCount: 1}); return true; };
const clean = B => B.ev(`document.querySelector("#notes").textContent = "", 1`), lit = B => B.ev(`[...document.querySelectorAll("#tabs .tab.drop .tn")].map(e => e.textContent)`);

const WORK = [["checkout totals", "Shop", "proj"], ["search filters", "Shop", "proj"], ["invoice export", "Shop", "proj"], ["signup form", "Shop", "proj"], ["release notes", "Release", "other"], ["release CI", "Release", "other"], ["loose ends", "", "other"]];
const A = await device(1440, 900, false), made = [];
for (const [label, , dir] of WORK) { made.push(await fake("Done with " + label + ".", dir)); await sleep(30); }
await A.until(`${J(made)}.every(id => byId(id))`, 40000);
await A.ev(`Promise.all(${J(made.map((id, i) => ({id, label: WORK[i][0], group: WORK[i][1]})))}.map(x => api("/api/meta", x))).then(() => poll()).then(() => 1)`);
await A.until(`${J(made.map((id, i) => [id, WORK[i][0], WORK[i][1]]))}.every(([id, n, g]) => nm(byId(id)) === n && (byId(id).group || "") === g)`, 15000);
await A.ev(`(() => { const web = {kind: "web", target: "/r/x/", title: "Notes", v: 1, seen: 1}; (ws.panels ||= {})["@web:notes"] = web;
  addTab({name: "Shop", kind: "group", rule: "Shop"}); addTab({name: "Folder", kind: "project", rule: ${J(PROJ)}}); addTab({name: "Mine", slots: [${ID("loose ends")}, ${ID("signup form")}].map(x => ({pin: x, cur: x}))}); addTab({name: "Release", kind: "group", rule: "Release"});
  addTab({name: "Plain", slots: [{pin: "@web:notes", cur: "@web:notes"}]}); ws.tabs = ws.tabs.filter(t => ["Shop", "Folder", "Mine", "Release", "Plain"].includes(t.name)); switchTab(${T("Shop")}.id); render(true); return 1; })()`);
await sleep(1800);

// what must stay as it was, on both pages: a folder's tab and a page still refuse, a tab of your own takes the tile
const REFUSED = "That tab fills itself from its rule; drop into a plain tab", shop0 = await A.ev(PINS("Shop"));
check("dropped on a folder's tab: refused as before, nothing changed", await drag(A, HEAD("checkout totals"), TAB("Folder")) && same(await A.until(TOAST, 3000), {say: REFUSED, undo: false, err: true}) && await A.ev(GROUP("checkout totals")) === "Shop" && same(await A.ev(PINS("Shop")), shop0), await A.ev(TOAST));
await A.ev(`switchTab(${T("Plain")}.id), 1`); await sleep(600);
check("a page dropped on a group's tab: refused as before", await drag(A, `document.querySelector('#ws .panel[data-key="@web:notes"] .ph')`, TAB("Release")) && (await A.until(TOAST, 3000))?.say === REFUSED && same(await A.ev(PINS("Plain")), ["page"]), await A.ev(TOAST));
await A.ev(`switchTab(${T("Mine")}.id), 1`); await sleep(600);
check("a session dropped on a tab of your own: it moves there, its group stays", await drag(A, HEAD("signup form"), TAB("Plain")) && await A.until(`${PINS("Plain")}.includes("signup form") && !${PINS("Mine")}.includes("signup form")`, 3000) && await A.ev(GROUP("signup form")) === "Shop" && (await A.ev(TOAST)).say === "Moved to Plain", await A.ev(TOAST));
await A.ev(`switchTab(${T("Shop")}.id), 1`); await sleep(2600); await clean(A);

if (before) {
  await A.shot("before-desktop-1440"); check("before: a group's tab refuses it", await drag(A, HEAD("search filters"), TAB("Release")) && (await A.until(TOAST, 3000))?.say === REFUSED && await A.ev(GROUP("search filters")) === "Shop"); await sleep(200); await A.shot("before-desktop-1440-drop");
  const M = await device(390, 844, true); await M.until(`!!${T("Release")}`, 15000); await M.ev(`setMode("term"), mTabSet(${T("Release")}.id), 1`); await sleep(900); await clean(M); await M.shot("before-phone-390");
  console.log(ok() ? "\npage: all passed" : "\npage: failed"); end(ok() ? 0 : 1);
}

// the drop
const [B, M] = await Promise.all([device(1440, 900, false), device(390, 844, true)]); await Promise.all([B, M].map(X => X.until(`!!${T("Release")} && !!${T("Shop")}`, 15000)));
const LIST = `({chip: [...document.querySelectorAll("#ptabs .tab.on")].map(e => e.querySelector(".tn").textContent + " " + e.querySelector(".tc").textContent)[0], rows: [...document.querySelectorAll("#rlist .row[data-id] .t")].map(e => e.textContent).sort(), wide: document.documentElement.scrollWidth})`;
await M.ev(`setMode("term"), mTabSet(${T("Release")}.id), 1`); await sleep(700); const m0 = await M.ev(LIST), rects0 = await A.ev(RECTS), fonts0 = await A.ev(FONTS), counts0 = [await A.ev(COUNT("Shop")), await A.ev(COUNT("Release"))];
let over = null; const t0 = Date.now();
check("a tile is dragged by its bar onto the Release tab", await drag(A, HEAD("search filters"), TAB("Release"), async () => { over = await lit(A); await A.shot("after-desktop-1440-over"); }) && same(over, ["Release"]), over);
const said = await A.until(`(t => t?.undo && t)(${TOAST})`, 5000);
check("the message says the new group, with Undo", same(said, {say: "search filters is now in group Release", undo: true, err: false}), [said, await A.ev(TOAST)]);
await clean(A); await sleep(200); await A.shot("after-desktop-1440-drop");
check("the session is in the group Release: out of the Shop tab, in the Release tab, and both counts say so", await A.ev(GROUP("search filters")) === "Release" && !(await A.ev(PINS("Shop"))).includes("search filters") && (await A.ev(IN("Release"))).includes("search filters") && same([await A.ev(COUNT("Shop")), await A.ev(COUNT("Release"))], [counts0[0] - 1, counts0[1] + 1]), [counts0, await A.ev(IN("Release"))]);
check("the view stays on Shop, and the folder's tab still has the session", await A.ev(`curTab().name`) === "Shop" && (await A.ev(IN("Folder"))).includes("search filters"));
check("a second window has it too", !!await B.until(`${GROUP("search filters")} === "Release" && ${IN("Release")}.includes("search filters") && !${IN("Shop")}.includes("search filters")`, 8000));
check("@390: the new group shows in the list", !!await M.until(`${LIST}.rows.includes("search filters")`, 8000)); const m1 = await M.ev(LIST);
check("@390: …one row and one on the chip more, nothing wider than the screen", m1.rows.length === m0.rows.length + 1 && m1.chip === "Release " + m1.rows.length && m1.wide <= 390, [m0, m1]); await clean(M); await M.shot("after-phone-390");
check("the message fits, and Undo is a target you can hit", await A.ev(`(() => { const t = document.querySelector("#toast").getBoundingClientRect(), b = document.querySelector("#toast .undo").getBoundingClientRect(); return t.left >= 0 && t.right <= innerWidth && b.height >= 24 && b.width >= 40; })()`), await A.ev(`document.querySelector("#toast .undo")?.getBoundingClientRect().toJSON()`));

// Undo
check("Undo is there long enough", Date.now() - t0 < 9000 && await undo(A), Date.now() - t0);
check("Undo gives back the old group, and says so", !!await A.until(`${GROUP("search filters")} === "Shop"`, 5000) && (await A.until(`(t => /back in group Shop/.test(t?.say) && t)(${TOAST})`, 3000))?.undo === false, await A.ev(TOAST));
await sleep(900); await clean(A); await A.shot("after-desktop-1440-undo"); await sleep(3000);
check("…the text is its full size again", same(await A.ev(FONTS), fonts0), [fonts0, await A.ev(FONTS)]);
check("…every tile is where it was, to the pixel", same(await A.ev(RECTS), rects0) && same(await A.ev(PINS("Shop")), shop0) && same([await A.ev(COUNT("Shop")), await A.ev(COUNT("Release"))], counts0), [rects0, await A.ev(RECTS)]);
check("…in the second window and on the phone too", !!await B.until(`${GROUP("search filters")} === "Shop" && ${IN("Shop")}.includes("search filters")`, 8000) && !!await M.until(`!${LIST}.rows.includes("search filters")`, 8000) && same(await M.ev(LIST), m0), await M.ev(LIST));
const order = X => X.ev(PINS("Shop")); let kept = 0; await B.ev(`switchTab(${T("Shop")}.id), 1`);
for (let i = 0; i < 5; i++) { await drag(A, HEAD("search filters"), TAB("Release")); await A.until(`${TOAST}?.undo`, 5000); await sleep(i * 400); await undo(A); await A.until(`/back in group Shop/.test(${TOAST}?.say)`, 3000); const there = `JSON.stringify(${PINS("Shop")}) === ${J(J(shop0))}`; let good = 0;
  for (const t = Date.now(); Date.now() - t < 12000 && good < 15; await sleep(100)) good = await A.ev(there) && await B.ev(there) ? good + 1 : 0;   // the shared layout takes a few seconds to go round
  if (good) kept++; else console.log("order: " + J([shop0, await order(A), await order(B)])); }
check("five times over, with that tab on screen in both windows: the tile comes back to its place in both", kept === 5, kept);

// from the list, and a session that had no group
check("a session without a group, from the list at the side", await drag(A, ROW("loose ends"), TAB("Release")) && !!await A.until(`${GROUP("loose ends")} === "Release" && ${TOAST}?.undo`, 5000) && await undo(A) && !!await A.until(`${GROUP("loose ends")} === ""`, 5000) && !!await A.until(`/has no group, as before/.test(${TOAST}?.say)`, 3000), await A.ev(TOAST));
check("dropped where it already is: nothing changes, and it says so", await drag(A, HEAD("invoice export"), TAB("Shop")) && !!await A.until(`${TOAST}?.say === "invoice export is already in Shop"`, 3000) && same(await A.ev(PINS("Shop")), shop0), await A.ev(TOAST));
// from a tab of your own the tile stays: only the group changes
await A.ev(`switchTab(${T("Mine")}.id), 1`); await sleep(600); check("from a tab of your own: the group changes, the tile stays there", await drag(A, HEAD("loose ends"), TAB("Shop")) && !!await A.until(`${GROUP("loose ends")} === "Shop"`, 5000) && (await A.ev(PINS("Mine"))).includes("loose ends"), await A.ev(TOAST));
await A.until(`${TOAST}?.undo`, 3000); await A.ev(`api("/api/meta", {id: ${ID("loose ends")}, group: "Release"}).then(() => poll()).then(() => 1)`);
check("Undo after someone changed the group again: left alone, and it says why", await undo(A) && !!await A.until(`/^Not undone/.test(${TOAST}?.say)`, 3000) && await A.ev(GROUP("loose ends")) === "Release", await A.ev(TOAST));
await A.ev(`wsFlush(), 1`); await A.goto(); await A.until(`booted && D.sessions.length >= 16 && wsSynced`, 40000);
check("a reload keeps it", await A.ev(GROUP("loose ends")) === "Release" && (await A.ev(IN("Release"))).includes("loose ends"));
console.log(ok() ? "\npage: all passed" : "\npage: failed"); end(ok() ? 0 : 1);
