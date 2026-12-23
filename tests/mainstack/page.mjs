// The opt-in "Main + list" layout at 1440 and 390 px, setting off and on, against a TEST baton seeded with 16 stand-in sessions
// (tests/perf/seed.py). Run by tests/mainstack/e2e.sh:   BATON_TEST_TOKEN=.. node tests/mainstack/page.mjs <base url> [before]
//   before: the page of an older commit: its screenshots, and what it does (OFF: lines), which e2e.sh compares with this page's
import {createHash} from "node:crypto";
import {launch, sleep, checker} from "../tray/lib.mjs";
const [base, only] = process.argv.slice(2), TOK = process.env.BATON_TEST_TOKEN, before = only === "before";
const {check, ok} = checker(), open = [];
const end = code => { open.forEach(B => B.close()); process.exit(code); };
process.on("uncaughtException", e => { console.log("FAIL  " + (e?.stack || e)); end(1); });
process.on("unhandledRejection", e => { console.log("FAIL  " + (e?.stack || e)); end(1); });
const NAMES = ["launch kit plan", "pricing page copy", "release CI green", "dashboard density audit", "usage nudge audit", "ticket prodtest", "main PC test stack",
  "redesign: thin pages", "post-live checks", "signup probe", "webhook retries", "keyword ideas"];
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b), SHOP = `ws.tabs.find(t => t.name === "Shop")`;

// a device of its own (own storage). sync: it keeps the shared layout, as a real browser does
async function device(width, height, mobile, sync = false) {
  const B = await launch(base, TOK, {width, height, mobile, tag: "mainstack"}); open.push(B);
  if (sync) { const {userAgent} = await B.cdp("Browser.getVersion"); await B.cdp("Emulation.setUserAgentOverride", {userAgent: userAgent.replace("Headless", "")}); }
  if (mobile) await B.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await B.cdp("Emulation.setFocusEmulationEnabled", {enabled: true});
  await B.goto(); await ready(B); return B;
}
const ready = B => B.until(`booted && D.sessions.length >= 16 && (!WS_SYNC || wsSynced)`, 40000);
const spot = (B, sel) => B.ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return null; const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
  return r.width && e.contains(document.elementFromPoint(x, y)) ? {x, y} : null; })()`);
async function click(B, sel) {            // a real mouse click; false when it isn't there or something else is on top
  const at = await spot(B, sel); if (!at) return false;
  for (const type of ["mousePressed", "mouseReleased"]) await B.cdp("Input.dispatchMouseEvent", {type, ...at, button: "left", clickCount: 1});
  await sleep(450); return true;
}
async function drag(B, sel, dx, dy) {
  const at = await spot(B, sel); if (!at) return false; const to = {x: at.x + dx, y: at.y + dy};
  await B.cdp("Input.dispatchMouseEvent", {type: "mousePressed", ...at, button: "left", clickCount: 1});
  for (let i = 1; i <= 5; i++) { await B.cdp("Input.dispatchMouseEvent", {type: "mouseMoved", x: at.x + dx * i / 5, y: at.y + dy * i / 5, button: "left", buttons: 1}); await sleep(40); }
  await B.cdp("Input.dispatchMouseEvent", {type: "mouseReleased", ...to, button: "left", clickCount: 1}); await sleep(500); return true;
}
async function press(B, key, code, vk, alt = false) {
  for (const type of ["keyDown", "keyUp"]) await B.cdp("Input.dispatchKeyEvent", {type, key, code, windowsVirtualKeyCode: vk, modifiers: alt ? 1 : 0, text: type === "keyDown" && key === "Enter" ? "\r" : undefined});
  await sleep(450);
}
const blur = B => B.ev(`document.activeElement?.blur(), 1`);
// the tiles on screen: which session, where
const RECTS = `[...document.querySelectorAll("#ws > .panel")].filter(p => p.offsetWidth).map(p => { const r = p.getBoundingClientRect(); return [nm(byId(p.dataset.key) || {label: p.dataset.key}), ...[r.left, r.top, r.width, r.height].map(Math.round)].join(); })`;
const PINS = `W().slots.map(s => s.pin)`;
const MENU = `[...document.querySelectorAll("#hmenu button")].filter(e => e.offsetParent && e.dataset.hm !== "mainlist").map(e => (e.title || "") + "|" + (e.querySelector("span") || e).textContent.trim() + "|" + e.className)`;
const LIST = `(() => { const L = document.querySelector("#ws > .mlist"); if (!L) return null; const box = L.getBoundingClientRect(), W_ = document.querySelector("#ws").clientWidth, m = [...document.querySelectorAll("#ws > .panel")].filter(p => p.offsetWidth);
  return {rows: [...L.querySelectorAll("button")].map(b => ({id: b.dataset.id, name: b.querySelector("b").textContent, state: b.querySelector("small").textContent, last: b.querySelector("p").textContent, says: b.getAttribute("aria-label"), h: Math.round(b.offsetHeight), wide: b.scrollWidth <= b.clientWidth + 1})),
    main: m.map(p => p.dataset.key), share: m[0].offsetWidth / W_, list: Math.round(box.width), gap: Math.round(box.left - m[0].getBoundingClientRect().right), inView: box.right <= innerWidth && box.bottom <= innerHeight, divs: document.querySelectorAll("#ws > .tdiv").length}; })()`;

async function shop(B) {                  // the tab "Shop": 12 sessions
  await B.ev(`(async () => { const N = ${JSON.stringify(NAMES)}, S = [...D.sessions].sort((a, b) => +a.id.slice(1) - +b.id.slice(1)).slice(0, 12);
    for (let i = 0; i < 12; i++) if (S[i].group !== "Shop" || S[i].label !== N[i]) await api("/api/meta", {id: S[i].id, label: N[i], group: "Shop"}); await poll(); return 1; })()`);
  await B.until(`D.sessions.filter(s => s.group === "Shop").length === 12`, 20000);
  await B.ev(`COP.open && copToggle(false), ${SHOP} || addTab({name: "Shop", kind: "group", rule: "Shop"}), 1`);
  if (await B.ev(`!phone()`)) await B.until(`document.querySelectorAll("#ws > .panel.tile[data-key]").length === 12 && [...document.querySelectorAll("#ws pre.scr")].every(e => e.textContent.includes("account"))`, 30000);
  await sleep(1000);
}
// what baton does with the setting off, step by step; the same steps on the page of an older commit must give the same answers
async function offDesktop(B) {
  const r = {}, menu = async sel => { await B.ev(`hmOpen(true), 1`); await sleep(150); const m = await B.ev(MENU); if (sel) await click(B, sel); await B.ev(`hmOpen(false), 1`); await sleep(700); return m; };
  await B.ev(`W().focus = 0, setLayout("auto"), 1`); await sleep(700); await blur(B);
  r.auto = await B.ev(RECTS); r.menu = await menu();
  r.dragged = await drag(B, "#ws > .tdiv.h", 70, 0); r.custom = await B.ev(RECTS);
  await blur(B); await press(B, "3", "Digit3", 51, true); r.focus = await B.ev(`W().focus`);
  await blur(B); await press(B, "m", "KeyM", 77, true); r.max = await B.ev(RECTS);
  await press(B, "m", "KeyM", 77, true); r.unmax = await B.ev(RECTS);
  await blur(B); await press(B, "e", "KeyE", 69, true); r.equal = await B.ev(RECTS);
  await blur(B); await press(B, "r", "KeyR", 82, true); r.retiled = await B.ev(RECTS);
  await B.ev(`W().focus = 0, 1`);
  r.menu32 = await menu(`#layouts [data-lay="3x2"]`); r.fixed = await B.ev(RECTS); r.menuFixed = await menu(`#layouts [data-lay="auto"]`); r.back = await B.ev(RECTS);
  await B.ev(`palette(), 1`); await sleep(200); r.commands = await B.ev(`(() => { const q = document.querySelector("#pq"); q.value = "layout"; q.dispatchEvent(new Event("input", {bubbles: true})); return [...document.querySelectorAll("#pres button, #pres [data-k], #pres > *")].map(e => e.textContent.trim()); })()`); await B.ev(`closeOv(), 1`);
  return r;
}
async function offPhone(B) {
  const r = {};
  await B.ev(`COP.open && copToggle(false), setMode("term"), mTabSet(${SHOP}.id), 1`); await sleep(800);
  r.rows = await B.ev(`[...document.querySelectorAll("#rlist .row .t")].map(e => e.textContent)`);
  await B.ev(`hmOpen(true), 1`); await sleep(200); r.menu = await B.ev(MENU); r.layouts = await B.ev(`document.querySelector("#layouts").offsetHeight`); await B.ev(`hmOpen(false), 1`);
  await B.ev(`openMobile(D.sessions.find(s => nm(s) === "launch kit plan").id), 1`); await sleep(900); r.session = await B.ev(RECTS);
  await B.ev(`history.back(), 1`); await sleep(600); r.closed = await B.ev(`document.querySelector("#ws").classList.contains("closed")`);
  return r;
}
// every function of the page, by its source: with the setting off none is wrapped or replaced
const FNS = `Object.fromEntries(Object.getOwnPropertyNames(window).filter(k => { try { return typeof window[k] === "function" && !/\\[native code\\]/.test(Function.prototype.toString.call(window[k])); } catch (e) { return false; } }).sort().map(k => [k, String(window[k])]))`;
const fns = async B => Object.fromEntries(Object.entries(await B.ev(FNS)).map(([k, v]) => [k, createHash("sha256").update(v.replace(/\/\/ .*$/gm, "").replace(/\s+/g, " ")).digest("hex").slice(0, 12)]));
const say = (k, v) => console.log(`OFF:${k}:${Buffer.from(JSON.stringify(v)).toString("base64")}`);
const asked = B => B.requests.filter(r => r.includes("/page/mainlist.js")).length;

const snap = async (B, name) => { await B.ev(`document.querySelector("#notes").textContent = "", 1`); await B.shot(name); };

async function desktopOff() {
const A = await device(1440, 900, false); await shop(A);
const f0 = await fns(A), off0 = await offDesktop(A);
say("functions", f0); say("desktop", off0);
if (before) {
  await A.ev(`W().max = 2, W().focus = 2, render(), setTimeout(redrawAll, 30), 1`); await sleep(1200); await snap(A, "before-desktop-1440"); return;
}

// ── the setting off (nobody has touched it) ──
check("off by default: the layout's code is not asked for, and the menu says off", asked(A) === 0 && await A.ev(`localStorage.getItem("baton.mainlist") === null && document.querySelector('[data-hm="mainlist"] small').textContent === "off" && !document.querySelector(".mlist")`));
check("…the steps did what they should (12 tiles, a drag, one maximised, 6 in a 3×2)", off0.auto.length === 12 && off0.dragged && !same(off0.auto, off0.custom) && off0.max.length === 1 && same(off0.unmax, off0.custom) && off0.fixed.length === 6 && off0.focus === 2, off0);

// ── on, then off again: as if it had never been on, though the tab still carries the layout ──
await click(A, "#hmore"); await click(A, `[data-hm="mainlist"]`); await A.until(`!!document.querySelector('#layouts [data-lay="main"]')`, 5000); await click(A, `#layouts [data-lay="main"]`); await sleep(400);
check("switched on: main + list is on screen", !!await A.ev(LIST));
await click(A, `[data-hm="mainlist"]`); await sleep(300);
check("the setting off again: tiles at once, no list, no button for it", await A.ev(`document.querySelector('[data-hm="mainlist"] small').textContent === "off" && localStorage.getItem("baton.mainlist") === null && !document.querySelector(".mlist") && !document.querySelector('[data-lay="main"]') && ${SHOP}.main === true`) && (await A.ev(RECTS)).length === 12);
await A.ev(`hmOpen(false), 1`);
const differ = r => Object.keys(off0).filter(k => !same(off0[k], r[k])).map(k => [k, off0[k], r[k]]);
const off1 = await offDesktop(A);
check("OFF, switched off without a reload: every step gives what it gave before", same(off1, off0), differ(off1));
await A.ev(`W().main = true, saveWs(), wsFlush(), 1`); const n = asked(A); await A.goto(); await ready(A); await shop(A);
check("OFF, after a reload: the code isn't asked for, and every function of the page is its own", asked(A) === n && same(await fns(A), f0));
const off2 = await offDesktop(A);
check("…and every step gives what it gave before, in a tab that carried the layout", same(off2, off0), differ(off2));
}

async function desktopOn() {
// ── turning it on, from an arrangement of your own ──
const A = await device(1440, 900, false); await shop(A);
await A.ev(`setLayout("auto"), 1`); await sleep(600);
await drag(A, "#ws > .tdiv.h", 90, 0); await drag(A, "#ws > .tdiv.v", 0, 40); await blur(A);
await A.ev(`W().focus = 2, render(), 1`); await sleep(400);
const mine = await A.ev(RECTS), pins = await A.ev(PINS), tree = await A.ev(`JSON.stringify(W().tree)`);
check("the More menu opens", await click(A, "#hmore")); await sleep(200);
check("a click on the setting turns it on; the menu stays open and offers the layout", await click(A, `[data-hm="mainlist"]`) && await A.until(`!!document.querySelector('#layouts [data-lay="main"]')`, 5000)
  && await A.ev(`HM.open && document.querySelector('[data-hm="mainlist"] small').textContent === "on" && document.querySelector('[data-hm="mainlist"]').getAttribute("aria-checked") === "true"`) && asked(A) === 1);
check("…and changes no tile by itself", same(await A.ev(RECTS), mine));
check("…in one row of buttons", await A.ev(`new Set([...document.querySelectorAll("#layouts .lay")].map(e => e.offsetTop)).size === 1`));
await snap(A, "after-desktop-1440-menu");
check("a click on Main + list", await click(A, `#layouts [data-lay="main"]`)); await sleep(500);
check("…its button is lit, auto-tile's isn't, and the tile-size buttons are gone", await A.ev(`document.querySelector('[data-lay="main"]').classList.contains("on") && !document.querySelector('[data-lay="auto"]').classList.contains("on") && [...document.querySelectorAll("#layouts [data-tact]")].every(e => !e.offsetParent)`));
await A.ev(`hmOpen(false), 1`); await A.until(`[...document.querySelectorAll(".mlist p")].every(e => e.textContent)`, 5000);
let L = await A.ev(LIST);
check(`the focused session is large (${Math.round(L.share * 100)}% of the width), alone, with the other 11 beside it`, L.share >= .6 && same(L.main, [pins[2]]) && same(L.rows.map(r => r.id), pins.filter((_, i) => i !== 2)) && L.gap === 4 && L.inView && L.divs === 0, L);
check("…each with its name, state and last line", same(L.rows.map(r => [r.name, r.state, r.last]), await A.ev(`${PINS}.filter((_, i) => i !== 2).map(id => { const s = byId(id); return [nm(s), TAG[s.state], wlSummary(s).slice(0, 200)]; })`)) && L.rows.every(r => r.name && r.last && r.wide && r.h >= 44), L.rows);
const narrow = await A.ev(`(() => { const b = document.querySelector("#ws").clientWidth; return tileSize([...document.querySelectorAll("#ws > .panel")].find(p => p.offsetWidth)); })()`);
check("…and the large terminal is asked for its new width", +narrow.split("x")[0] > 80, narrow);
await snap(A, "after-desktop-1440");

// ── swapping ──
const to = L.rows[6].id;
check("a click on a row", await click(A, `.mlist [data-id="${to}"]`)); await sleep(500);
L = await A.ev(LIST);
check("…swaps it in; the one that was large is in the list", same(L.main, [to]) && L.rows.some(r => r.id === pins[2]) && !L.rows.some(r => r.id === to) && L.rows.length === 11, L);
check("…its terminal takes the typing", await A.until(`document.activeElement.classList.contains("kin") && document.activeElement.closest(".panel").dataset.key === ${JSON.stringify(to)}`, 3000));
check("…and no tile, order or size of the arrangement changed", same(await A.ev(PINS), pins) && await A.ev(`JSON.stringify(W().tree)`) === tree);
await snap(A, "after-desktop-1440-swapped");
await blur(A); await press(A, "5", "Digit5", 53, true);
check("Alt+5 makes tile 5 the large one", same((await A.ev(LIST)).main, [pins[4]]));
await A.ev(`document.querySelector(".mlist button").focus(), 1`); await press(A, "Tab", "Tab", 9); await press(A, "Enter", "Enter", 13); await sleep(300);
check("from the keyboard: Tab to a row, Enter", same((await A.ev(LIST)).main, [pins[1]]), (await A.ev(LIST)).main);
await A.ev(`place(${JSON.stringify(pins[7])}), 1`); await sleep(500);
check("a session opened from the list on the left (or Jump) becomes the large one", same((await A.ev(LIST)).main, [pins[7]]));

// ── what the other layouts do meanwhile ──
await blur(A); await press(A, "m", "KeyM", 77, true);
check("Maximise still maximises: one tile, no list", await A.ev(`!document.querySelector(".mlist")`) && (await A.ev(RECTS)).length === 1 && await A.ev(`[...document.querySelectorAll("#ws > .panel")].find(p => p.offsetWidth).offsetWidth === document.querySelector("#ws").clientWidth - 8`));
await press(A, "m", "KeyM", 77, true);
check("…and back to main + list", same((await A.ev(LIST))?.main, [pins[7]]));
await blur(A); await press(A, "e", "KeyE", 69, true); await press(A, "r", "KeyR", 82, true); await A.ev(`dropTile(dropZone({clientX: 700, clientY: 400}), ${JSON.stringify(pins[9])}), 1`); await sleep(500);
check("Alt+E, Alt+R and a session dropped here leave the kept arrangement alone", await A.ev(`JSON.stringify(W().tree)`) === tree && same(await A.ev(PINS), pins) && same((await A.ev(LIST)).main, [pins[9]]));
await sleep(1500); await A.ev(`window.__mut = 0, new MutationObserver(m => { __mut += m.length; }).observe(document.querySelector(".mlist"), {subtree: true, childList: true, attributes: true, characterData: true}), 1`); await sleep(6000);
check("6 s at rest: the list isn't redrawn, and its dots are not moving marks", await A.ev(`__mut`) === 0 && await A.ev(`[...document.querySelectorAll(BEAT_SEL)].every(e => !e.closest(".mlist"))`), await A.ev(`__mut`));
const seen = {}; for (const js of [`setMode("inbox")`, `setMode("overview")`, `setMode("work")`, `setMode("term"), addTab({name: "Two"}), W().slots = ${JSON.stringify(pins.slice(0, 2).map(id => ({pin: id, cur: id})))}, render(true)`]) { await A.ev(js + ", 1"); await sleep(400); seen[js] = await A.ev(`[...document.querySelectorAll(".mlist")].some(e => e.offsetHeight)`); }
check("no list in Waiting, Overview and Work, nor in another tab", Object.values(seen).every(v => !v), seen);
await A.ev(`switchTab(${SHOP}.id), 1`); await sleep(600);
check("…and it is there again in this tab", (await A.ev(LIST))?.rows.length === 11);

// ── it stays; and it goes ──
await A.ev(`wsFlush(), 1`); await A.goto(); await ready(A); await A.until(`!!document.querySelector(".mlist")`, 8000); await sleep(600);
L = await A.ev(LIST); check("a reload keeps it", same(L?.main, [pins[9]]) && L.rows.length === 11, L);
await click(A, "#hmore"); await click(A, `#layouts [data-lay="auto"]`); await A.ev(`hmOpen(false), 1`); await sleep(700);
check("auto-tile restores the old arrangement, to the pixel", same(await A.ev(RECTS), mine) && await A.ev(`!document.querySelector(".mlist") && document.querySelectorAll("#ws > .tdiv").length > 0`), [mine, await A.ev(RECTS)]);
await A.ev(`setLayout("3x2"), 1`); await sleep(500); await A.ev(`setLayout("main"), 1`); await sleep(500);
check("from a fixed layout too: every session of the tab is there", (await A.ev(LIST))?.rows.length === 11);
await A.ev(`addTab({name: "All", kind: "project", rule: D.sessions[0].cwd}), setLayout("main"), 1`); await sleep(700);          // 16 sessions match: 12 tiles
const line = await A.ev(`document.querySelector("#tabmore button")?.dataset.more`);
check("a name in the line under the tiles swaps in as well", !!line && await click(A, `#tabmore [data-more="${line}"]`) && same((await A.ev(LIST))?.main, [line]), line);
await A.ev(`(ws.panels ||= {})["@web:x"] = {kind: "web", target: "http://127.0.0.1:9/", title: "Report"}, W().slots[5] = {pin: "@web:x", cur: "@web:x"}, render(true), 1`); await sleep(500);
check("a page tile is a row too", (await A.ev(LIST)).rows.some(r => r.name === "Report" && r.state === "page"), (await A.ev(LIST)).rows);
await A.ev(`W().slots.splice(5, 1), delete ws.panels["@web:x"], render(true), 1`); await sleep(400);
await A.ev(`addTab({name: "One"}), place(${JSON.stringify(pins[0])}), setLayout("main"), 1`); await sleep(500);
check("a tab with one session fills the space, with no list", await A.ev(`!document.querySelector(".mlist") && [...document.querySelectorAll("#ws > .panel")].find(p => p.offsetWidth).offsetWidth === document.querySelector("#ws").clientWidth - 8`));
await A.ev(`untile(0), 1`); await sleep(300); check("…and an empty one says so", await A.ev(`!!document.querySelector("#ws .tilehint") && !document.querySelector(".mlist")`));
}

// ── a phone: no change, with the setting off or on ──
async function phoneBoth() {
const M = await device(390, 844, true); await shop(M);
const p0 = await offPhone(M); say("phone", p0);
if (before) return snap(M, "before-phone-390");
check("@390 off: the tab lists its 12 sessions; no layout menu, no switch, no code asked for", p0.rows.length === 12 && p0.layouts === 0 && p0.session.length === 1 && p0.closed && asked(M) === 0, p0);
await snap(M, "after-phone-390-off");
await M.ev(`localStorage.setItem("baton.mainlist", "true"), ws.tabs.forEach(t => { t.main = true; }), wsFlush(), 1`); await M.goto(); await ready(M); await M.until(`!!document.querySelector('[data-hm="mainlist"][aria-checked="true"]') || setLayout.toString().includes("main")`, 6000);
check("@390 on: the switch is not shown", await M.ev(`(hmOpen(true), document.querySelector('[data-hm="mainlist"]').offsetHeight === 0)`)); await M.ev(`hmOpen(false), 1`);
const p1 = await offPhone(M);
check("@390 on: the same list, menu and session as with it off, no list beside it and nothing past the edge", same(p1, p0) && await M.ev(`!document.querySelector(".mlist") && document.documentElement.scrollWidth <= 390`), [p0, p1]);
await snap(M, "after-phone-390-on");
}

await Promise.all(before ? [desktopOff(), phoneBoth()] : [desktopOff(), desktopOn(), phoneBoth()]);      // each in a browser of its own
console.log(ok() ? "\npage: all passed" : "\npage: failed");
end(ok() ? 0 : 1);
