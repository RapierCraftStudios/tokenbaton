// A tile you closed in a project or group tab opens again from the list and from Jump, at 1440 px, and a phone (390 px) still
// lists that session. Against a TEST baton seeded with 22 stand-in sessions (tests/perf/seed.py). Run by tests/reopen/e2e.sh:
//   BATON_TEST_TOKEN=.. node tests/reopen/page.mjs <base url> [before]
//   before: the same clicks on the page as it was, screenshots only. Shots come back as SHOTB64 lines
import {launch, sleep, checker} from "../tray/lib.mjs";
const [base, only] = process.argv.slice(2), TOK = process.env.BATON_TEST_TOKEN, before = only === "before", tag = before ? "before" : "after";
const {check, ok} = checker(), open = [];
const end = code => { open.forEach(B => B.close()); process.exit(code); };
process.on("uncaughtException", e => { console.log("FAIL  " + (e?.stack || e)); end(1); });
const NAMES = ["launch kit plan", "pricing page copy", "release CI green", "dashboard density audit", "usage nudge audit", "signup probe"];
async function device(width, height, mobile) {      // storage of its own; not "Headless" by name, so it keeps the shared layout as a real browser does
  const B = await launch(base, TOK, {width, height, mobile, tag: "reopen"}); open.push(B);
  const {userAgent} = await B.cdp("Browser.getVersion");
  await B.cdp("Emulation.setUserAgentOverride", {userAgent: userAgent.replace("Headless", "")});
  if (mobile) await B.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await B.cdp("Emulation.setFocusEmulationEnabled", {enabled: true});
  await B.goto(); await B.until(`booted && D.sessions.length >= 22 && (!WS_SYNC || wsSynced)`, 40000);
  return B;
}
async function click(B, sel) {            // a real mouse click; false when it is not there or something else is on top
  const at = await B.ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return null; e.scrollIntoView({block: "nearest"}); const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    return r.width && e.contains(document.elementFromPoint(x, y)) ? {x, y} : null; })()`);
  if (!at) return false;
  for (const type of ["mousePressed", "mouseReleased"]) await B.cdp("Input.dispatchMouseEvent", {type, ...at, button: "left", clickCount: 1});
  await sleep(400); return true;
}
async function jump(B, name) {            // Jump: type the name, Enter
  await B.ev(`palette(), 1`); await sleep(200); await B.cdp("Input.insertText", {text: name}); await sleep(200);
  for (const type of ["keyDown", "keyUp"]) await B.cdp("Input.dispatchKeyEvent", {type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : undefined});
  await sleep(400);
}
const PINS = `W().slots.map(s => s.pin)`, SHOP = `ws.tabs.find(t => t.name === "Shop")`, HIDDEN = `(${SHOP}.hidden || [])`;
const COUNT = `+document.querySelector('#tabs .tab.on .tc').textContent`;
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const tile = id => `#ws > .panel[data-key="${id}"]`, row = id => `#rlist .row[data-id="${id}"]`;
const live = id => `document.querySelector('${tile(id)} pre.scr')?.textContent.includes("account") && document.activeElement.closest(".panel")?.dataset.key === "${id}"`;
const refresh = async B => { await B.ev(`(async () => { for (let i = 0; i < 3; i++) { await poll(true); render(true); } return 1; })()`); await sleep(500); };

const A = await device(1440, 900, false);
check("this browser keeps the shared layout, as a real one does", await A.ev(`WS_SYNC && wsSynced`));
const ids = await A.ev(`(async () => { const N = ${JSON.stringify(NAMES)}, S = [...D.sessions].sort((a, b) => +a.id.slice(1) - +b.id.slice(1)).slice(0, 6);
  for (let i = 0; i < 6; i++) await api("/api/meta", {id: S[i].id, label: N[i], group: "Shop"}); await poll(); return S.map(s => s.id); })()`);
await A.until(`D.sessions.filter(s => s.group === "Shop").length === 6`, 20000);
await A.ev(`COP.open && copToggle(false), railView = "all", addTab({name: "Shop", kind: "group", rule: "Shop"}), 1`);
await A.until(`document.querySelectorAll("#ws > .panel.tile[data-key]").length === 6 && [...document.querySelectorAll("#ws pre.scr")].every(e => e.textContent.includes("account"))`, 30000); await sleep(800);

const X = ids[2], Y = ids[4];
check("closing a tile: 5 left", await click(A, `${tile(X)} [data-act="untile"]`) && (await A.ev(PINS)).length === 5 && same(await A.ev(HIDDEN), [X]), await A.ev(PINS));
check("a click on its row in the list", await click(A, row(X))); await sleep(1200);
if (before) {
  check("(before: nothing came back)", !(await A.ev(PINS)).includes(X));
  await A.shot("before-desktop-1440");
} else {
  check("…brings the tile back, focused, its terminal taking the typing", (await A.ev(PINS)).length === 6 && await A.ev(`W().slots[W().focus].pin`) === X && await A.until(live(X), 8000), await A.ev(PINS));
  check("…and the tab counts it again", await A.ev(COUNT) === 6 && same(await A.ev(HIDDEN), []));
  const pins = await A.ev(PINS); await refresh(A);
  check("…it stays after the next updates", same(await A.ev(PINS), pins), await A.ev(PINS));
  await A.shot("after-desktop-1440");
  await sleep(1500); await A.goto(); await A.until(`booted && wsSynced && ${SHOP}`, 30000); await sleep(1000);
  check("…and after a reload", same(await A.ev(PINS), pins), await A.ev(PINS));

  check("closing another", await click(A, `${tile(Y)} [data-act="untile"]`) && same(await A.ev(HIDDEN), [Y]));
  await jump(A, NAMES[4]);
  check("Jump brings it back, focused", (await A.ev(PINS)).length === 6 && await A.until(live(Y), 8000), await A.ev(PINS));
  await refresh(A); check("…it stays too", (await A.ev(PINS)).includes(Y) && same(await A.ev(HIDDEN), []));

  // a full tab: 14 sessions, one closed, the 12 tiles fill up again
  const more = await A.ev(`(async () => { const S = D.sessions.filter(s => s.group !== "Shop").slice(0, 8); for (const s of S) await api("/api/meta", {id: s.id, group: "Shop"}); await poll(); return S.map(s => s.id); })()`);
  await A.until(`D.sessions.filter(s => s.group === "Shop").length === 14 && document.querySelectorAll("#ws > .panel.tile[data-key]").length === 12`, 20000); await sleep(800);
  for (const [how, go] of [["a click on its row", id => click(A, row(id))], ["Jump", async id => jump(A, await A.ev(`nm(byId("${id}"))`))]]) {
    const Z = (await A.ev(PINS))[1];
    await click(A, `${tile(Z)} [data-act="untile"]`); await sleep(400);
    await A.ev(`W().focus = 6, render(), 1`); const was = await A.ev(PINS), out = was[6];
    check(`a full tab (${how}): 12 tiles without the closed one`, was.length === 12 && !was.includes(Z), was);
    await go(Z); await sleep(400); await refresh(A);
    check("…it takes the focused tile's place and stays; the other tiles don't move", same(await A.ev(PINS), was.map((id, i) => i === 6 ? Z : id)) && await A.until(live(Z), 8000), [was, await A.ev(PINS)]);
    check("…the one it replaced is named under the tiles", await A.ev(`!!document.querySelector('#tabmore [data-more="${out}"]')`));
  }
  // ids of sessions that are gone
  await A.ev(`${SHOP}.hidden = ["%9001", "%9002"], saveWs(), poll(true)`); await A.until(`HIDGONE.size === 2`, 20000);
  check("ids with no session are still there at first", (await A.ev(HIDDEN)).length === 2);
  await A.ev(`hiddenGc(Date.now() + 61000), 1`);
  check("…and dropped after a minute", same(await A.ev(HIDDEN), [])); await sleep(1500);
  check("…in the shared layout too", await A.ev(`api("/api/ws").then(j => !(j.ws.tabs.find(t => t.name === "Shop").hidden || []).length)`));
  await A.ev(`(async () => { for (const id of ${JSON.stringify(more)}) await api("/api/meta", {id, group: "Perf"}); await poll(); return 1; })()`);
  await A.until(`D.sessions.filter(s => s.group === "Shop").length === 6 && W().slots.length === 6`, 20000);
  check("closing one before the phone looks", await click(A, `${tile(X)} [data-act="untile"]`) && same(await A.ev(HIDDEN), [X]));
}

await sleep(2000);                        // the layout is saved
const M = await device(390, 844, true); await M.until(`!!${SHOP}`, 10000);
await M.ev(`COP.open && copToggle(false), setMode("term"), mTabSet(${SHOP}.id), 1`); await sleep(800);
if (!before) {
  const m = await M.ev(`({rows: [...document.querySelectorAll("#rlist .row")].map(r => r.dataset.id), chip: document.querySelector("#ptabs .tab.on .tc").textContent, wide: document.documentElement.scrollWidth})`);
  check("@390: the tab lists all 6, the one closed on the desktop too, nothing past the edge", m.rows.length === 6 && m.rows.includes(X) && m.chip === "6" && m.wide <= 390, m);
}
await M.until(`document.querySelector("#toast").classList.contains("hidden")`, 8000);   // "Resumed your tabs…" covers the tab names
await M.shot(tag + "-phone-390");
if (!before) {
  check("@390: a tap opens it", await click(M, row(X)) && await M.until(`mobId === "${X}"`, 3000)); await sleep(1500);
  check("…and the desktop keeps its tile closed", !(await A.ev(PINS)).includes(X) && same(await A.ev(HIDDEN), [X]) && await A.ev(COUNT) === 5);
}
console.log(ok() ? "\npage: all passed" : "\npage: failed");
end(ok() ? 0 : 1);
