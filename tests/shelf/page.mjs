// A tab's pages on a shelf at 1440 and 390 px, and tabs without one, against a TEST baton seeded with 16 stand-in sessions.
// Run by tests/shelf/e2e.sh:   BATON_TEST_TOKEN=.. PT_W=.. PT_CTL=.. PT_CTL_SECRET=.. node tests/shelf/page.mjs <base url> <before|off|on>
//   on: the shelf; off: tabs without one; before: the same as off on the page of an older commit, and its screenshots; same.mjs compares what the two print (OFF: lines)
import {createHmac} from "node:crypto";
import {launch, sleep, checker} from "../tray/lib.mjs";
const [base, only] = process.argv.slice(2), {BATON_TEST_TOKEN: TOK, PT_W: WD, PT_CTL: CTL, PT_CTL_SECRET: SECRET} = process.env, before = only === "before";
const {check, ok} = checker(), open = [];
const end = code => { open.forEach(B => B.close()); process.exit(code); };
process.on("uncaughtException", e => { console.log("FAIL  " + (e?.stack || e)); end(1); });
process.on("unhandledRejection", e => { console.log("FAIL  " + (e?.stack || e)); end(1); });
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b), J = JSON.stringify;
const NAMES = ["launch kit plan", "pricing page copy", "release CI green", "dashboard density audit", "usage nudge audit", "ticket prodtest", "main PC test stack",
  "redesign: thin pages", "post-live checks", "signup probe", "webhook retries", "keyword ideas", "invoice export", "docs refresh"];
const KEY = createHmac("sha256", TOK).update("baton-reports").digest("hex").slice(0, 20), URL_ = p => `/r/${KEY}/${p}/`;

async function device(width, height, mobile, sync = false) {       // storage of its own. sync: it keeps the shared layout, as a real browser does
  const B = await launch(base, TOK, {width, height, mobile, tag: "shelf"}); open.push(B);
  if (sync) { const {userAgent} = await B.cdp("Browser.getVersion"); await B.cdp("Emulation.setUserAgentOverride", {userAgent: userAgent.replace("Headless", "")}); }
  if (mobile) await B.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await B.cdp("Emulation.setFocusEmulationEnabled", {enabled: true});
  await B.goto(); await ready(B); return B;
}
const ready = B => B.until(`booted && D.sessions.length >= 16 && (!WS_SYNC || wsSynced)`, 40000);
async function click(B, sel, button = "left") {        // a real mouse click; false when it isn't there or something else is on top
  const at = await B.ev(`(() => { const e = document.querySelector(${J(sel)}); if (!e) return null; e.scrollIntoView({block: "nearest", inline: "nearest"}); const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    return r.width && e.contains(document.elementFromPoint(x, y)) ? {x, y} : null; })()`);
  if (!at) return false;
  for (const type of ["mousePressed", "mouseReleased"]) await B.cdp("Input.dispatchMouseEvent", {type, ...at, button, clickCount: 1});
  await sleep(500); return true;
}
async function press(B, key, code, vk, alt = false) {
  for (const type of ["keyDown", "keyUp"]) await B.cdp("Input.dispatchKeyEvent", {type, key, code, windowsVirtualKeyCode: vk, modifiers: alt ? 1 : 0, text: type === "keyDown" && key === "Enter" ? "\r" : undefined});
  await sleep(450);
}
const esc = B => press(B, "Escape", "Escape", 27), blur = B => B.ev(`document.activeElement?.blur(), 1`);
const ctl = async (path, body) => { const r = await fetch(CTL + path, {method: "POST", headers: {"X-Ctl": SECRET}, body: J(body)}); if (!r.ok) throw new Error(path + ": " + await r.text()); return r.text(); };
const announce = (dir, title, tab) => ctl("/fake", {text: `The page is ready.\n\nBATON: ARTIFACT: ${WD}/reports/${dir}/ | ${title} | tab: ${tab}`});
const T = n => `ws.tabs.find(t => t.name === ${J(n)})`;
const NAME = `(id => isPt(id) ? ptSpec(id) ? ptTitle(id) : "a closed page" : byId(id) ? nm(byId(id)) : id)`, PINS = n => `${T(n)}.slots.map(s => ${NAME}(s.pin))`;
const RECTS = `[...document.querySelectorAll("#ws > .panel")].filter(p => p.offsetWidth).map(p => { const r = p.getBoundingClientRect(); return [${NAME}(p.dataset.key), ...[r.left, r.top, r.width, r.height].map(Math.round)].join(); })`;
const TABS = `[...document.querySelectorAll("#tabs .tab")].map(e => [e.querySelector(".tn").textContent, e.querySelector(".tc").textContent, !!e.querySelector(".tupd"), e.classList.contains("on")].join())`;
const LINE = `document.querySelector("#tabmore").classList.contains("hidden") ? null : [...document.querySelectorAll("#tabmore [data-wait], #tabmore [data-more]")].map(e => e.textContent.trim())`;
const quiet = B => B.ev(`document.querySelector("#notes").textContent = "", document.querySelector("#toast").className = "toast hidden", 1`);
const snap = async (B, name) => { await quiet(B); await B.shot(name); };

// "Shop", a group tab with 14 sessions: 12 tiles, three of them pages, so five sessions have none. "Mine", a tab of your own:
// three sessions and a page. "Docs": two pages
async function layout(B) {
  await B.ev(`(async () => { const N = ${J(NAMES)}, S = [...D.sessions].sort((a, b) => +a.id.slice(1) - +b.id.slice(1)).slice(0, 14);
    for (let i = 0; i < 14; i++) if (S[i].group !== "Shop" || S[i].label !== N[i]) await api("/api/meta", {id: S[i].id, label: N[i], group: "Shop"}); await poll(); return 1; })()`);
  await B.until(`D.sessions.filter(s => s.group === "Shop").length === 14 && !!ws.arts`, 20000);
  await B.ev(`(() => { COP.open && copToggle(false);
    const id = n => D.sessions.find(s => nm(s) === n).id, sl = l => l.map(x => ({pin: x, cur: x})), N = ${J(NAMES)};
    const web = (dir, title) => { const u = "/r/${KEY}/" + dir + "/", i = "@web:" + ptHash(u); (ws.panels ||= {})[i] = {kind: "web", target: u, title, dir: "", src: "~/reports/" + dir + "/", v: 1, seen: 1}; return i; };
    const a = web("launch", "Launch report"), b = web("usage", "Usage by plan"), c = web("signup", "Signup funnel");
    const o = D.sessions.filter(s => s.group !== "Shop").slice(0, 2).map(s => s.id);
    addTab({name: "Docs", slots: sl([a, c])}); addTab({name: "Mine", slots: sl([o[0], b, o[1]])});
    addTab({name: "Shop", kind: "group", rule: "Shop", slots: sl([id(N[0]), id(N[1]), a, id(N[2]), id(N[3]), id(N[4]), b, id(N[5]), id(N[6]), c, id(N[7]), id(N[8])])});
    ws.tabs = ws.tabs.filter(t => ["Docs", "Mine", "Shop"].includes(t.name)); render(true); return 1; })()`);
  if (await B.ev(`!phone()`)) await B.until(`document.querySelectorAll("#ws > .panel[data-key]").length === 12 && [...document.querySelectorAll("#ws pre.scr")].every(e => e.textContent.includes("account"))`, 30000);
  await sleep(1200);
}

// ── tabs without a shelf, step by step: the page of the older commit must give the same answers ──
async function offDesktop(B) {
  const r = {}, close = id => click(B, `#ws > .panel[data-key="${id}"] [data-pact="untile"]`), idOf = t => B.ev(`Object.keys(ws.panels).find(id => ws.panels[id].title === ${J(t)})`);
  r.bar = await B.ev(TABS); r.tiles = await B.ev(RECTS); r.line = await B.ev(LINE);
  await blur(B); await press(B, "4", "Digit4", 52, true); r.focus = await B.ev(`W().focus`);
  await blur(B); await press(B, "m", "KeyM", 77, true); r.max = await B.ev(RECTS); await press(B, "m", "KeyM", 77, true); r.unmax = await B.ev(RECTS);
  await announce("pricing", "Pricing test", "Shop"); r.waits = !!await B.until(`${T("Shop")}.wait?.length === 1`, 25000);
  await sleep(800); r.waitLine = await B.ev(LINE); r.waitBar = await B.ev(TABS);
  r.x = await close(await idOf("Usage by plan")); r.filled = await B.ev(PINS("Shop")); r.noWait = await B.ev(LINE);
  await announce("audit", "Study plan", "Shop"); await B.until(`${T("Shop")}.wait?.length === 1`, 25000); await sleep(600);
  await B.ev(`W().focus = 0, 1`); r.waitIn = await click(B, "#tabmore [data-wait]"); r.swapped = await B.ev(PINS("Shop"));
  await blur(B); await press(B, "x", "KeyX", 88, true); r.altX = await B.ev(PINS("Shop")); r.hidden = await B.ev(`${T("Shop")}.hidden.map(${NAME})`);
  await blur(B); await press(B, "e", "KeyE", 69, true); r.equal = await B.ev(RECTS); await blur(B); await press(B, "r", "KeyR", 82, true); r.retiled = await B.ev(RECTS);
  await B.ev(`setLayout("3x2"), 1`); await sleep(600); r.fixed = await B.ev(RECTS); await B.ev(`setLayout("auto"), 1`); await sleep(600); r.auto = await B.ev(RECTS);
  r.menu = await click(B, `#tabs .tab[data-tab="${await B.ev(`${T("Shop")}.id`)}"]`, "right") && await B.ev(`[...document.querySelectorAll("#ov .menu button")].filter(e => !["shelf", "fill"].includes(e.dataset.tc)).map(e => e.textContent)`); await esc(B);
  r.toMine = await click(B, `#tabs .tab[data-tab="${await B.ev(`${T("Mine")}.id`)}"]`); r.mine = await B.ev(RECTS); r.mineBar = await B.ev(TABS);
  await B.ev(`setLayout("2"), 1`); await sleep(500); r.mineFixed = [await B.ev(RECTS), await B.ev(`${T("Mine")}.extra?.map(${NAME})`)]; await B.ev(`setLayout("auto"), 1`); await sleep(500); r.mineAuto = await B.ev(RECTS);
  await B.ev(`place(D.sessions.find(s => nm(s) === "docs refresh").id), 1`); await sleep(600); r.placed = await B.ev(RECTS);
  await blur(B); await press(B, "[", "BracketLeft", 219, true); r.prev = await B.ev(TABS); r.docs = await B.ev(RECTS);
  await B.ev(`pageOpen(pagesAll().find(p => p.title === "Pricing test")), 1`); await sleep(500); r.jump = [await B.ev(`curTab().name`), await B.ev(RECTS)];
  await B.ev(`wsFlush(), 1`); await B.goto(); await ready(B); await sleep(1500); r.reload = [await B.ev(TABS), await B.ev(RECTS)];
  await B.ev(`closeTab(${T("Docs")}.id), 1`); await sleep(500); r.tabClosed = [await B.ev(TABS), await B.ev(`Object.values(ws.panels).map(p => p.title).sort()`)];
  return r;
}
async function offPhone(B) {
  const r = {};
  await B.ev(`setMode("term"), mTabSet(${T("Shop")}.id), 1`); await sleep(800);
  const list = () => B.ev(`({chips: [...document.querySelectorAll("#ptabs .tab")].map(e => e.textContent), rows: [...document.querySelectorAll("#rlist .row .t")].map(e => e.textContent), heads: [...document.querySelectorAll("#rlist .gh")].map(e => e.dataset.g + " " + e.querySelector(".n").textContent), wide: document.documentElement.scrollWidth})`);
  r.shop = await list(); r.tap = await click(B, `#rlist [data-pg] .t`); r.page = await B.ev(`document.querySelector("#webfull b")?.textContent`);
  await B.ev(`history.back(), 1`); await sleep(600); r.back = await list();
  await B.ev(`mTabSet(${T("Mine")}.id), 1`); await sleep(500); r.mine = await list();
  return r;
}
const say = (k, v) => console.log(`OFF:${k}:${Buffer.from(J(v)).toString("base64")}`), asked = B => B.requests.filter(r => r.includes("/page/shelf.js")).length;

async function off() {
  const A = await device(1440, 900, false); await layout(A);
  if (before) await snap(A, "before-desktop-1440");
  const M = await device(390, 844, true); await layout(M);
  const p = await offPhone(M); say("phone", p);
  if (before) { await M.ev(`mTabSet(${T("Shop")}.id), document.querySelector("#rlist [data-pg]").scrollIntoView({block: "center"}), 1`); await sleep(400); await snap(M, "before-phone-390"); }
  const r = await offDesktop(A); say("desktop", r);
  check("without a shelf: the steps did what they should (12 tiles, a page waits in the full tab, ✕, a swap, 6 in a 3×2)", r.tiles.length === 12 && r.line?.length === 5 && r.waits && r.waitLine?.[0].includes("Pricing test") && r.x && r.filled.includes("Pricing test")
    && r.waitIn && r.swapped[0] === "Study plan" && !r.altX.includes("Study plan") && r.max.length === 1 && r.fixed.length === 6 && r.docs.length === 2 && r.jump[1].length === 3 && r.tabClosed[0].length === 2, r);
  check("@390 without a shelf: 14 sessions, then 3 pages; a tap opens one", p.shop.rows.length === 17 && same(p.shop.heads.slice(-1), ["Pages 3"]) && !!p.page && same(p.shop, p.back), p);
  if (!before) check("…and the shelf's code was never asked for", asked(A) === 0 && asked(M) === 0 && await A.ev(`!document.querySelector(".shelf, .shov")`));
}

// ── the shelf ──
const BAR = `(() => { const b = document.querySelector(".shelf"); if (!b || !b.offsetHeight) return null; const t = document.querySelector("#tabs").getBoundingClientRect(), r = b.getBoundingClientRect();
  return {names: [...b.querySelectorAll("[data-sh] span")].map(e => e.textContent), dots: [...b.querySelectorAll("[data-sh]")].filter(e => e.querySelector("i")).map(e => e.querySelector("span").textContent), on: [...b.querySelectorAll('[aria-pressed="true"] span')].map(e => e.textContent), h: r.height, under: Math.abs(r.top - t.bottom) < 2}; })()`;
const OVER = `(() => { const e = document.querySelector(".shov"); if (!e || !e.offsetWidth) return null; const r = e.getBoundingClientRect(), w = document.querySelector("#ws").getBoundingClientRect();
  return {title: e.querySelector(".tl .x").textContent, src: e.querySelector("iframe")?.getAttribute("src") || "", covers: Math.abs(r.width - w.width + 8) < 2 && Math.abs(r.height - w.height + 8) < 2 && Math.abs(r.left - w.left - 4) < 2, top: e.contains(document.elementFromPoint(r.left + 60, r.top + 14))}; })()`;
const item = async (B, title) => `.shelf [data-sh="${await B.ev(`Object.keys(ws.panels).find(id => ptTitle(id) === ${J(title)})`)}"]`;
const onShelf = n => `(${T(n)}.shelf || []).map(ptTitle)`;
async function menu(B, tab) { const id = await B.ev(`${T(tab)}.id`); return await click(B, `#tabs .tab[data-tab="${id}"]`, "right") ? B.ev(`document.querySelector('#ov [data-tc="shelf"]')?.textContent`) : null; }

async function on() {
const A = await device(1440, 900, false, true); await layout(A);
check("this browser keeps the shared layout, as a real one does", await A.ev(`WS_SYNC && wsSynced`));
const pins = await A.ev(PINS("Shop")), rects = await A.ev(RECTS), bar0 = await A.ev(TABS);
check("a tab's menu says its pages are tiles", /^Pages: tiles/.test(await menu(A, "Shop")));
await snap(A, "after-desktop-1440-menu");
check("a click on it puts them on the shelf", await click(A, `#ov [data-tc="shelf"]`) && !!await A.until(BAR, 5000)); await sleep(900);
let b = await A.ev(BAR), now = await A.ev(PINS("Shop"));
const PAGES = ["Launch report", "Usage by plan", "Signup funnel"];
check("…one thin row of names under the tab bar, pages only", same(b.names, PAGES) && b.h <= 30 && b.under && !b.dots.length, b);
check("…12 tiles, all sessions: those there keep their order, and three that had no place have one", now.length === 12 && same(now.slice(0, 9), pins.filter(n => !PAGES.includes(n))) && (await A.ev(RECTS)).length === 12 && now.every(n => NAMES.includes(n)), now);
check("…the tab still counts everything in it, the other tabs are as they were", same(await A.ev(TABS), bar0), [bar0, await A.ev(TABS)]);
check("…its code came once, when it was asked for", asked(A) === 1);
await snap(A, "after-desktop-1440");

// opening and putting back
await A.ev(`focusInput(2), 1`); await sleep(200); const kin = `document.activeElement.classList.contains("kin") && +document.activeElement.closest(".panel").dataset.slot`, term = await A.ev(RECTS);
check("a click opens the page over the whole tab", await click(A, await item(A, "Launch report")) && await A.until(`document.querySelector(".shov .pfw.on")`, 8000));
let o = await A.ev(OVER);
check("…it covers the tiles, which stay where they are", o?.title === "Launch report" && o.src === URL_("launch") && o.covers && o.top && same((await A.ev(BAR)).on, ["Launch report"]) && (await A.ev(RECTS)).length === 12, o);
check("…and the keyboard is not in a terminal under it", await A.ev(`document.activeElement === document.querySelector(".shov") && document.querySelector("#ws").inert`));
await snap(A, "after-desktop-1440-open");
await esc(A);
check("Esc puts it back; the terminal you typed in has the keyboard again", await A.ev(OVER) === null && await A.ev(kin) === 2 && same(await A.ev(RECTS), term) && await A.ev(`!document.querySelector("#ws").inert`), await A.ev(`document.activeElement.className`));
await click(A, await item(A, "Launch report")); await sleep(600);
const at = await A.ev(`(() => { const r = document.querySelector(".shov iframe").getBoundingClientRect(); return {x: r.left + 200, y: r.top + 200}; })()`);
for (const type of ["mousePressed", "mouseReleased"]) await A.cdp("Input.dispatchMouseEvent", {type, ...at, button: "left", clickCount: 1});
await sleep(300); check("(a click in the page gives it the keyboard)", await A.ev(`document.activeElement.tagName`) === "IFRAME"); await esc(A);
check("Esc typed inside the report puts it back too", await A.ev(OVER) === null, await A.ev(OVER));
await click(A, await item(A, "Usage by plan")); o = await A.ev(OVER); await click(A, await item(A, "Signup funnel"));
check("from one page to the next with one click", o?.title === "Usage by plan" && (await A.ev(OVER))?.title === "Signup funnel");
check("✕ on the page puts it back: it stays on the shelf", await click(A, `.shov [data-pact="untile"]`) && await A.ev(OVER) === null && (await A.ev(BAR)).names.length === 3);
await click(A, await item(A, "Signup funnel")); await press(A, "x", "KeyX", 88, true);
check("Alt+X with a page open: the page goes back, no tile under it is closed", await A.ev(OVER) === null && same(await A.ev(PINS("Shop")), now));
await click(A, await item(A, "Signup funnel")); await press(A, "5", "Digit5", 53, true);
check("Alt+5 with a page open: tile 5, on screen, with the keyboard", await A.ev(OVER) === null && await A.ev(kin) === 4);
await click(A, await item(A, "Signup funnel")); await A.ev(`place(D.sessions.find(s => nm(s) === "release CI green").id), 1`); await sleep(500);
check("a session chosen in the list or in Jump: the same", await A.ev(OVER) === null && await A.ev(`nm(byId(W().slots[W().focus].pin))`) === "release CI green");
await click(A, await item(A, "Signup funnel")); await A.ev(`palette(), 1`); await sleep(200); await esc(A);
check("Esc closes a dialog over the page first", await A.ev(`!document.querySelector("#ov").innerHTML`) && (await A.ev(OVER))?.title === "Signup funnel");
await A.ev(`switchTab(${T("Mine")}.id), 1`); await sleep(600);
check("another tab: no page over it, no row, and its own page is a tile as before", await A.ev(OVER) === null && await A.ev(BAR) === null && (await A.ev(RECTS)).length === 3 && (await A.ev(PINS("Mine")))[1] === "Usage by plan");
await A.ev(`switchTab(${T("Shop")}.id), 1`); await sleep(600); check("…and back: the row, with nothing open", (await A.ev(BAR))?.names.length === 3 && await A.ev(OVER) === null);
for (const m of ["inbox", "overview", "work"]) { await A.ev(`setMode(${J(m)}), 1`); await sleep(400); if (await A.ev(BAR)) check("no row in " + m, false); }
await A.ev(`setMode("term"), 1`); await sleep(500);

// new pages, changed pages
const live = await A.ev(PINS("Shop"));
await announce("pricing", "Pricing test", "Shop");
check("a page announced for the full tab goes straight on its shelf", !!await A.until(`${onShelf("Shop")}[0] === "Pricing test"`, 25000) && same(await A.ev(PINS("Shop")), live) && !await A.ev(`${T("Shop")}.wait?.length`), await A.ev(onShelf("Shop")));
await sleep(500); check("…the newest first, and it doesn't open by itself", same((await A.ev(BAR)).names, ["Pricing test", ...PAGES]) && await A.ev(OVER) === null);
await sleep(2500); await announce("pricing", "Pricing test", "Shop");
check("a page that changes gets a dot, on its name and on its tab", !!await A.until(`document.querySelector(".shelf [data-sh] i")`, 25000) && same((await A.ev(BAR)).dots, ["Pricing test"]) && (await A.ev(TABS)).some(t => t.startsWith("Shop,") && t.includes(",true,")), await A.ev(BAR));
await snap(A, "after-desktop-1440-changed");
await click(A, await item(A, "Pricing test")); check("…gone once you open it", !(await A.ev(BAR)).dots.length && (await A.ev(OVER))?.src === URL_("pricing") && !(await A.ev(TABS)).some(t => t.includes(",true,"))); await esc(A);
await A.ev(`ptOpen("sketch", "concepts", {focus: false}), ptOpen("gh", "acme/shop#run/7001", {focus: false}), ptOpen("decisions", "tray"), 1`); await sleep(600);
b = await A.ev(BAR);
check("a sketch and a GitHub view go there too, in a full tab; Decisions is not a page and says the tab is full", b.names.length === 6 && !await A.ev(`${onShelf("Shop")}.some(n => /decision/i.test(n))`) && same(await A.ev(PINS("Shop")), live), b);
await click(A, `.shelf [data-sh="@sketch:concepts"]`); await A.until(`PT.shown["@sketch:concepts"] || PT.sk["@sketch:concepts"]?.cur`, 15000); await sleep(1500);
check("the sketch opens in its place over the tab", await A.ev(`(() => { const f = SKF.by.get("@sketch:concepts"), r = f?.getBoundingClientRect(), p = document.querySelector(".shov .ptb").getBoundingClientRect(); return f.style.display === "" && Math.abs(r.width - p.width) < 2 && Math.abs(r.top - p.top) < 2 && r.width > 600; })()`));
const sk = await A.ev(`(() => { const r = SKF.by.get("@sketch:concepts").getBoundingClientRect(); return {x: r.left + 300, y: r.top + 300}; })()`);
for (const type of ["mousePressed", "mouseReleased"]) await A.cdp("Input.dispatchMouseEvent", {type, ...sk, button: "left", clickCount: 1});
await sleep(300); const inSketch = await A.ev(`document.activeElement.tagName`);
await esc(A); check("Esc typed inside the sketch puts it back", inSketch === "IFRAME" && await A.ev(OVER) === null, inSketch); check("…and leaves nothing behind", await A.ev(OVER) === null && await A.ev(`SKF.by.get("@sketch:concepts").style.display === "none"`));
await click(A, `.shelf [data-sh^="@gh:"]`); check("the GitHub view too", !!await A.until(`document.querySelector(".shov .ghv [data-ghjob]")`, 15000)); await esc(A);
check("✕ on a name closes the page", await click(A, `.shelf [data-shx="@sketch:concepts"]`) && (await A.ev(BAR)).names.length === 5 && await A.ev(`!ws.panels["@sketch:concepts"]`)); await click(A, `.shelf [data-shx^="@gh:"]`);
await A.ev(`document.querySelector(".shelf [data-sh]").focus(), 1`); await press(A, "Enter", "Enter", 13); o = await A.ev(OVER); await esc(A);
check("from the keyboard: Enter opens the name, Esc comes back to it", o?.title === "Pricing test" && await A.ev(OVER) === null && await A.ev(`!!document.activeElement.dataset.sh`), o);
await sleep(1500); await A.ev(`window.__mut = 0, new MutationObserver(m => { __mut += m.length; }).observe(document.querySelector(".shelf"), {subtree: true, childList: true, attributes: true, characterData: true}), 1`); await sleep(5000);
check("5 s at rest: the row isn't redrawn", await A.ev(`__mut`) === 0, await A.ev(`__mut`));

// it stays, on every device
await sleep(1500); await A.ev(`wsFlush(), 1`); await A.goto(); await ready(A);
check("a reload keeps it: the same names, 12 sessions", !!await A.until(BAR, 8000) && same((await A.ev(BAR)).names, ["Pricing test", ...PAGES]) && same(await A.ev(PINS("Shop")), live), await A.ev(BAR));
const M = await device(390, 844, true, true); await M.until(`!!${T("Shop")}?.shelf`, 10000);
await M.ev(`COP.open && copToggle(false), setMode("term"), mTabSet(${T("Shop")}.id), 1`); await sleep(1200);
const LIST = `({rows: [...document.querySelectorAll("#rlist .row[data-id] .t")].length, pages: [...document.querySelectorAll("#rlist [data-pg] .t")].map(e => e.textContent).sort(), waiting: document.querySelectorAll("#rlist [data-wait]").length, chip: document.querySelector("#ptabs .tab.on .tc").textContent, h: document.querySelector("#rlist [data-pg]")?.offsetHeight, wide: document.documentElement.scrollWidth})`;
const m = await M.ev(LIST);
check("@390, another device: the same pages are rows under the tab's sessions", m.rows === 14 && same(m.pages, ["Pricing test", ...PAGES].sort()) && !m.waiting && m.chip === "18" && m.h >= 40 && m.wide <= 390, m);
check("@390: no row of names, nothing over the list", await M.ev(BAR) === null && await M.ev(OVER) === null);
await M.ev(`document.querySelector("#rlist [data-pg]").scrollIntoView({block: "center"}), 1`); await sleep(400); await snap(M, "after-phone-390");
check("@390: a tap opens one full screen", await click(M, `#rlist [data-pg] .t`) && await M.ev(`(() => { const r = document.querySelector("#webfull")?.getBoundingClientRect(); return !!r && r.width === innerWidth && r.height === innerHeight; })()`)); await sleep(500); await snap(M, "after-phone-390-open");
await M.ev(`history.back(), 1`); await sleep(600); check("@390: Back returns to the list", await M.ev(`!document.querySelector("#webfull")`) && same(await M.ev(LIST), m));
await sleep(1500); check("@390: the phone left the shelf as it was", same((await A.ev(BAR))?.names, ["Pricing test", ...PAGES]));

// and back
await menu(A, "Shop"); await click(A, `#ov [data-tc="shelf"]`); await sleep(900);
check("Shop's pages are tiles again: the old arrangement, to the pixel; the newer page waits for a tile", same(await A.ev(PINS("Shop")), pins) && await A.ev(BAR) === null && await A.ev(`${T("Shop")}.wait.map(w => w.title).join()`) === "Pricing test" && !await A.ev(`"shelf" in ${T("Shop")}`), [await A.ev(PINS("Shop")), await A.ev(LINE)]);
await A.ev(`waitOut(${T("Shop")}.wait[0].id), 1`); await sleep(700); check("…once that one is dismissed", same((await A.ev(RECTS)).map(r => r.split(",").slice(0, 1).concat(r.split(",").slice(-4)).join()), rects), [await A.ev(RECTS), rects]);
}

// a tab you fill yourself, in a browser of its own
async function own() {
const A = await device(1440, 900, false); await layout(A);
// terminals not at their last line, after each way out of the tab and back: with a shelf no more than without one
const UP = `[...document.querySelectorAll("#ws .scrwrap")].filter(w => w.offsetHeight && w.scrollHeight - w.scrollTop - w.clientHeight > 30).length`;
const ways = async () => { const r = {}; for (const [k, js] of [["tab", `switchTab(${T("Mine")}.id)`], ["waiting", `setMode("inbox")`], ["overview", `setMode("overview")`], ["work", `setMode("work")`]]) {
  await A.ev(js + ", 1"); await sleep(700); await A.ev(`ws.mode !== "term" && setMode("term"), switchTab(${T("Shop")}.id), 1`); await sleep(1500); r[k] = await A.ev(UP); } return r; };
const w0 = await ways(); await A.ev(`shelfJs().then(m => m.toggle(${T("Shop")}.id))`); await sleep(1500); const w1 = await ways(); console.log("terminals scrolled up, tiles / shelf: " + J(w0) + " / " + J(w1));
  check("going to another tab or view and back leaves the terminals at their last line, as without a shelf", Object.keys(w0).every(k => w1[k] <= w0[k]), [w0, w1]);
const S12 = `D.sessions.slice(0, 12).map(s => ({pin: s.id, cur: s.id}))`;
await A.ev(`addTab({name: "Full", slots: ${S12}, shelf: []}), 1`); await sleep(600); check("a tab with an empty shelf shows no row", await A.ev(BAR) === null);
await A.ev(`ptOpen("web", ${J(URL_("audit"))}, {init: {title: "Study plan"}}), 1`); await sleep(600);
check("12 sessions of your own and a page: it fits, and opens as you asked for it", (await A.ev(PINS("Full"))).length === 12 && (await A.ev(OVER))?.title === "Study plan" && same((await A.ev(BAR)).names, ["Study plan"])); await esc(A);
check("…its menu says shelf", /^Pages: shelf/.test(await menu(A, "Full")) && await click(A, `#ov [data-tc="shelf"]`)); await sleep(500);
check("…back to tiles with no room: no session is pushed out, the page waits as in any full tab", (await A.ev(PINS("Full"))).length === 12 && await A.ev(`${T("Full")}.wait.length === 1 && !${T("Full")}.shelf`) && await A.ev(BAR) === null && same(await A.ev(LINE), ["◫ Study plan"]), await A.ev(LINE));
}

await (only === "on" ? Promise.all([on(), own()]) : off());
console.log(ok() ? "\npage: all passed" : "\npage: failed");
end(ok() ? 0 : 1);
