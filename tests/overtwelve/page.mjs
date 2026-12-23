// A project or group tab with more than 12 sessions, at 1440 px and 390 px, against a TEST baton seeded with 22 stand-in
// sessions (tests/perf/seed.py). Run by tests/overtwelve/e2e.sh:   BATON_TEST_TOKEN=.. node tests/overtwelve/page.mjs <base url> [before]
//   before: only the screenshots of the page as it was (e2e.sh then serves an older copy). Shots come back as SHOTB64 lines
import {launch, sleep, checker} from "../tray/lib.mjs";
const [base, only] = process.argv.slice(2), TOK = process.env.BATON_TEST_TOKEN, before = only === "before", tag = before ? "before" : "after";
const {check, ok} = checker(), open = [];
// every browser goes with the test, also when it fails: one left running keeps saving its layout to the next test's instance
const end = code => { open.forEach(B => B.close()); process.exit(code); };
process.on("uncaughtException", e => { console.log("FAIL  " + (e?.stack || e)); end(1); });
const NAMES = ["launch kit plan", "pricing page copy", "release CI green", "dashboard density audit", "usage nudge audit", "ticket prodtest", "main PC test stack",
  "redesign: thin pages", "post-live checks", "signup probe", "webhook retries", "keyword ideas", "nav cleanup", "invoice export", "docs search index",
  "flaky cart test", "status page", "login redirect", "image resizer", "nightly import"];
// a device of its own (own storage); not "Headless" by name, so it keeps the shared layout as a real browser does
async function device(width, height, mobile) {
  const B = await launch(base, TOK, {width, height, mobile, tag: "overtwelve"}); open.push(B);
  const {userAgent} = await B.cdp("Browser.getVersion");
  await B.cdp("Emulation.setUserAgentOverride", {userAgent: userAgent.replace("Headless", "")});
  if (mobile) await B.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await B.cdp("Emulation.setFocusEmulationEnabled", {enabled: true});
  await B.goto(); await B.until(`booted && D.sessions.length >= 22 && (!WS_SYNC || wsSynced)`, 40000);
  return B;
}
async function click(B, sel, n = 1) {     // a real mouse click; false when something else is on top
  const at = await B.ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return null; const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    return r.width && e.contains(document.elementFromPoint(x, y)) ? {x, y} : null; })()`);
  if (!at) return false;
  for (let i = 1; i <= n; i++) for (const type of ["mousePressed", "mouseReleased"]) await B.cdp("Input.dispatchMouseEvent", {type, ...at, button: "left", clickCount: i});
  await sleep(300); return true;
}
const LINE = `(() => { const e = document.querySelector("#tabmore"); if (!e || !e.offsetHeight) return null; const b = [...e.querySelectorAll("button")], L = e.getBoundingClientRect();
  return {label: e.querySelector(".sbl").textContent, ids: b.map(x => x.dataset.more), names: b.map(x => x.textContent), says: b.map(x => x.getAttribute("aria-label")), dots: b.map(x => x.querySelector(".d").className), h: L.height,
    inView: b.every(x => { const r = x.getBoundingClientRect(); return r.width > 40 && r.left >= L.left && r.right <= L.right + .5; }), under: L.top >= document.querySelector("#ws").getBoundingClientRect().bottom - 1 && L.bottom <= innerHeight}; })()`;
const PINS = `W().slots.map(s => s.pin)`, COUNT = `+document.querySelector('#tabs .tab.on .tc').textContent`;
const RECTS = `[...document.querySelectorAll("#ws > .panel")].map(p => { const r = p.getBoundingClientRect(); return [r.left, r.top, r.width, r.height].map(Math.round).join(); }).join(" ")`;
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const SHOP = `ws.tabs.find(t => t.name === "Shop")`;

const A = await device(1440, 900, false);
check("this browser keeps the shared layout, as a real one does", await A.ev(`WS_SYNC && wsSynced`));
await A.ev(`(async () => { const N = ${JSON.stringify(NAMES)}, S = [...D.sessions].sort((a, b) => +a.id.slice(1) - +b.id.slice(1)).slice(0, 20);
  for (let i = 0; i < 20; i++) await api("/api/meta", {id: S[i].id, label: N[i], group: "Shop"}); await poll(); return 1; })()`);
await A.until(`D.sessions.filter(s => s.group === "Shop").length === 20`, 20000);
await A.ev(`COP.open && copToggle(false), addTab({name: "Shop", kind: "group", rule: "Shop"}), 1`);
await A.until(`document.querySelectorAll("#ws > .panel.tile[data-key]").length === 12 && [...document.querySelectorAll("#ws pre.scr")].every(e => e.textContent.includes("account"))`, 30000); await sleep(1000);
check("closing one tile by hand", await click(A, `#ws > .panel[data-slot="0"] [data-act="untile"]`)); await sleep(1500);

if (before) {
  await A.shot("before-desktop-1440");
} else {
  let L = await A.ev(LINE), pins = await A.ev(PINS);
  const groupIds = await A.ev(`D.sessions.filter(s => s.group === "Shop" && !${SHOP}.hidden.includes(s.id)).map(s => s.id)`);
  check("19 matching sessions: 12 tiles, a count of 19, and a line with the other 7", pins.length === 12 && await A.ev(COUNT) === 19 && L?.label === "7 more" && same([...pins, ...L.ids].sort(), [...groupIds].sort()), [pins, L]);
  check("…each with its name and state, all in view, in one line under the tiles", L.inView && L.under && L.h <= 30 && L.names.every(n => NAMES.includes(n))
    && same(L.says, await A.ev(`${JSON.stringify(L.ids)}.map(id => nm(byId(id)) + ", " + TAG[byId(id).state])`)) && same(L.dots, await A.ev(`${JSON.stringify(L.ids)}.map(id => "d " + byId(id).state)`)), L);
  await A.shot("after-desktop-1440");

  // the line takes its 28 px from the tiles' height only: the same rows and columns as without it
  const cols = `new Set([...document.querySelectorAll("#ws > .panel")].map(p => p.style.left)).size + "x" + new Set([...document.querySelectorAll("#ws > .panel")].map(p => p.style.top)).size + " " + [...new Set([...document.querySelectorAll("#ws > .panel")].map(p => Math.round(p.offsetWidth)))].sort().join()`;
  const withLine = await A.ev(cols);
  const bare = await A.ev(`(async () => { const real = renderMore; renderMore = () => document.querySelector("#tabmore").classList.add("hidden"); render(true); await new Promise(r => setTimeout(r, 400)); render(true); await new Promise(r => setTimeout(r, 400)); const c = ${cols}; renderMore = real; render(true); return c; })()`);
  await sleep(600);
  check("…and every tile is as wide as without it", withLine === bare && await A.ev(cols) === withLine, [withLine, bare]);

  // at rest: nothing in the line is touched, nothing swaps, and its working dots don't count as moving marks
  await A.ev(`window.__mut = 0, new MutationObserver(m => { __mut += m.length; }).observe(document.querySelector("#tabmore"), {subtree: true, childList: true, attributes: true, characterData: true}), 1`);
  await sleep(6000);
  check("6 s at rest: the line isn't redrawn and no tile changes", await A.ev(`__mut`) === 0 && same(await A.ev(PINS), pins), await A.ev(`__mut`));
  check("…its dots are not moving marks", await A.ev(`[...document.querySelectorAll(BEAT_SEL)].every(e => !e.closest("#tabmore")) && [...document.querySelectorAll("#tabmore .d")].every(e => getComputedStyle(e).opacity === "1")`));

  // a click on a name
  await click(A, `#ws > .panel[data-slot="6"] pre.scr`);
  check("tile 7 is focused", await A.ev(`W().focus`) === 6);
  const rects = await A.ev(RECTS), out = pins[6], into = L.ids[3];
  check("a click on a name", await click(A, `#tabmore [data-more="${into}"]`)); await sleep(600);
  const want = pins.map((id, i) => i === 6 ? into : id);
  check("…puts that session in the focused tile's place, and nothing else moves", same(await A.ev(PINS), want) && await A.ev(RECTS) === rects && await A.ev(`W().focus`) === 6, [want, await A.ev(PINS)]);
  check("…its terminal is there and takes the typing", await A.until(`document.querySelector('#ws > .panel[data-slot="6"]').dataset.key === ${JSON.stringify(into)} && document.querySelector('#ws > .panel[data-slot="6"] pre.scr').textContent.includes("account") && document.activeElement.closest(".panel")?.dataset.slot === "6"`, 8000));
  L = await A.ev(LINE);
  check("…the line names the one it replaced; still 7 and 19", L.label === "7 more" && L.ids.includes(out) && !L.ids.includes(into) && await A.ev(COUNT) === 19, L);
  await A.shot("after-desktop-1440-swapped");

  // it stays: a reload, a second window, another device
  await sleep(1500); await A.goto(); await A.until(`booted && wsSynced && ws.tabs.length > 1`, 30000); await sleep(1500);
  check("a reload keeps it", same(await A.ev(PINS), want) && (await A.ev(LINE))?.label === "7 more", await A.ev(PINS));
  const B = await A.tab(); await B.goto(); await B.until(`booted && ws.tabs.length > 1`, 30000);
  await B.ev(`ws.tab = ${SHOP}.id, ws.mode = "term", render(true), 1`); await sleep(1000);
  check("a second window shows the same", same(await B.ev(PINS), want) && same((await B.ev(LINE))?.ids, L.ids), await B.ev(PINS));
  await B.ev(`W().focus = 0, document.querySelector("#tabmore button").click(), 1`);
  const want2 = want.map((id, i) => i === 0 ? L.ids[0] : id);
  check("a swap there reaches this window", await A.until(`JSON.stringify(${PINS}) === ${JSON.stringify(JSON.stringify(want2))} && document.querySelector('#tabmore [data-more="${want[0]}"]')`, 8000), await A.ev(PINS));
  await B.ev(`location.href = "about:blank", 1`).catch(() => {});

  // the edges
  L = await A.ev(LINE); pins = await A.ev(PINS);
  await A.ev(`W().focus = 2, render(), 1`);
  await click(A, `#tabmore [data-more="${L.ids[1]}"]`, 2); await sleep(400);
  check("a double-click swaps once", same(await A.ev(PINS), pins.map((id, i) => i === 2 ? L.ids[1] : id)), await A.ev(PINS));
  pins = await A.ev(PINS); L = await A.ev(LINE);
  await sleep(2000);                        // this window saves the layout for other devices 0.7 s after a change
  const C = await device(1440, 900, false); await C.ev(`ws.tab = ${SHOP}?.id, ws.mode = "term", render(true), 1`); await sleep(800);
  check("another device shows the same", same(await C.ev(PINS), pins) && same((await C.ev(LINE))?.ids, L.ids), [pins, await C.ev(PINS)]);
  C.close(); await sleep(3000);             // whatever that device saved is in here too
  await A.ev(`W().max = 5, W().focus = 5, render(), 1`); await sleep(300);
  await click(A, `#tabmore [data-more="${L.ids[2]}"]`); await sleep(400);
  check("maximised: the session comes in maximised", await A.ev(`W().max === 5 && [...document.querySelectorAll("#ws > .panel")].filter(p => p.offsetWidth).map(p => p.dataset.key).join()`) === L.ids[2]);
  await A.ev(`W().max = null, render(), document.querySelector("#tabmore button").focus(), 1`); await sleep(200);
  L = await A.ev(LINE); await A.cdp("Input.dispatchKeyEvent", {type: "keyDown", key: "Tab", code: "Tab", windowsVirtualKeyCode: 9}); await A.cdp("Input.dispatchKeyEvent", {type: "keyUp", key: "Tab", code: "Tab", windowsVirtualKeyCode: 9});
  for (const type of ["keyDown", "keyUp"]) await A.cdp("Input.dispatchKeyEvent", {type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : undefined});
  await sleep(500);
  check("from the keyboard: Tab to a name, Enter", (await A.ev(PINS))[5] === L.ids[1], [L.ids, await A.ev(PINS)]);
  const page = await A.ev(`(() => { const w = W(); (ws.panels ||= {})["@web:x"] = {kind: "web", target: "http://127.0.0.1:9/", title: "Report"}; w.slots[5] = {pin: "@web:x", cur: "@web:x"}; w.focus = 5; render(true); return ${PINS}; })()`);
  await sleep(300); await click(A, `#tabmore button`);
  check("a page in the focused tile is not put aside; a message says what to do", same(await A.ev(PINS), page) && await A.ev(`document.body.textContent.includes("The focused tile is not a session")`), await A.ev(PINS));
  await A.ev(`W().slots.splice(5, 1), delete ws.panels["@web:x"], render(true), 1`); await sleep(300);
  check("…and with it gone the first name takes the free place, as before", (await A.ev(PINS)).length === 12 && (await A.ev(LINE)).label === "7 more");
  const hid = async js => { await A.ev(js + ", 1"); await sleep(300); return await A.ev(`document.querySelector("#tabmore").offsetHeight`) === 0; };
  check("no line in Waiting, Overview and Work", await hid(`setMode("inbox")`) && await hid(`setMode("overview")`) && await hid(`setMode("work")`));
  await A.ev(`setMode("term"), 1`); await sleep(300);
  check("…back in Terminals it is there", (await A.ev(LINE))?.label === "7 more");
  check("no line in a tab you fill yourself", await hid(`addTab({name: "Mine"}), place(D.sessions[0].id)`));
  await A.ev(`ws.tab = ${SHOP}.id, render(true), 1`);
  const P = await A.tab(); await P.goto(); const url = await P.ev(`POPC.url("tab:" + ${SHOP}.id)`);
  await P.ev(`location.href = ${JSON.stringify(url)}, 1`).catch(() => {}); await sleep(1500); await P.until(`booted && POP && W().slots.length === 12`, 20000); await sleep(800);
  check("the tab in its own window has the line; this window then doesn't", (await P.ev(LINE))?.label === "7 more" && await A.until(`document.querySelector("#tabmore").offsetHeight === 0`, 9000), await P.ev(LINE));
  await P.ev(`location.href = "about:blank", 1`).catch(() => {});
}

// a phone: its tab lists all 20 (the one closed on the desktop too: tests/reopen), with no line
await sleep(2000);                        // the layout is saved
const M = await device(390, 844, true); await M.until(`!!${SHOP}`, 10000);
await M.ev(`COP.open && copToggle(false), setMode("term"), mTabSet(${SHOP}.id), 1`); await sleep(800);
if (!before) {
  const m = await M.ev(`({rows: document.querySelectorAll("#rlist .row").length, chip: document.querySelector("#ptabs .tab.on .tc").textContent, line: document.querySelector("#tabmore").offsetHeight, wide: document.documentElement.scrollWidth})`);
  check("@390: the tab lists all 20, with no line and nothing past the edge", m.rows === 20 && m.chip === "20" && m.line === 0 && m.wide <= 390, m);
  const id = await M.ev(`tabLeft(${SHOP})[0]`);
  check("@390: a session without a desktop tile opens with a tap", await M.ev(`(() => { const r = document.querySelector('#rlist .row[data-id="${id}"]'); if (!r) return false; r.click(); return true; })()`) && await M.until(`mobId === ${JSON.stringify(id)}`, 3000));
  await M.ev(`openMobile(null), 1`); await sleep(500);
}
await M.shot(tag + "-phone-390");
console.log(ok() ? "\npage: all passed" : "\npage: failed");
end(ok() ? 0 : 1);
