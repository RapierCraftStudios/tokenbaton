// A tab's pages on a phone and every page in Jump, at 1440 px and 390 px, against a TEST baton seeded with 22 stand-in sessions
// (tests/perf/seed.py). Run by tests/phonepages/e2e.sh:   BATON_TEST_TOKEN=.. PT_W=.. PT_CTL=.. PT_CTL_SECRET=.. node tests/phonepages/page.mjs <base url> [before]
//   before: the same layout on the page as it was, screenshots only. Shots come back as SHOTB64 lines
import {launch, sleep, checker} from "../tray/lib.mjs";
const [base, only] = process.argv.slice(2), {BATON_TEST_TOKEN: TOK, PT_W: WD, PT_CTL: CTL, PT_CTL_SECRET: SECRET} = process.env;
const before = only === "before", tag = before ? "before" : "after";
const {check, ok} = checker(), open = [];
const end = code => { open.forEach(B => B.close()); process.exit(code); };
process.on("uncaughtException", e => { console.log("FAIL  " + (e?.stack || e)); end(1); });
async function device(width, height, mobile) {      // storage of its own; not "Headless" by name, so it keeps the shared layout as a real browser does
  const B = await launch(base, TOK, {width, height, mobile, tag: "phonepages"}); open.push(B);
  const {userAgent} = await B.cdp("Browser.getVersion");
  await B.cdp("Emulation.setUserAgentOverride", {userAgent: userAgent.replace("Headless", "")});
  if (mobile) await B.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await B.cdp("Emulation.setFocusEmulationEnabled", {enabled: true});
  await B.goto(); await B.until(`booted && D.sessions.length >= 22 && (!WS_SYNC || wsSynced)`, 40000);
  return B;
}
async function click(B, sel) {            // a real mouse click; false when it is not there or something else stays on top for 5 s
  const at = await B.until(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return null; e.scrollIntoView({block: "nearest"}); const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    return r.width && e.contains(document.elementFromPoint(x, y)) ? {x, y} : null; })()`, 5000);
  if (!at) return false;
  for (const type of ["mousePressed", "mouseReleased"]) await B.cdp("Input.dispatchMouseEvent", {type, ...at, button: "left", clickCount: 1});
  await sleep(500); return true;
}
const key = async (B, k, code) => { for (const type of ["keyDown", "keyUp"]) await B.cdp("Input.dispatchKeyEvent", {type, key: k, code: k, windowsVirtualKeyCode: code, ...(k === "Enter" && type === "keyDown" ? {text: "\r"} : {})}); await sleep(500); };
const announce = async (dir, title, tab) => { const r = await fetch(CTL + "/fake", {method: "POST", headers: {"X-Ctl": SECRET}, body: JSON.stringify({text: `The page is ready.\n\nBATON: ARTIFACT: ${WD}/reports/${dir}/ | ${title} | tab: ${tab}`})}); if (!r.ok) throw new Error("/fake: " + await r.text()); };
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const T = n => `ws.tabs.find(t => t.name === ${JSON.stringify(n)})`, PINS = n => `${T(n)}.slots.map(s => s.pin)`;
const noToast = B => B.until(`document.querySelector("#toast").classList.contains("hidden")`, 9000);
const jump = async (B, q) => { await B.ev(`palette(), 1`); await sleep(200); if (q) await B.cdp("Input.insertText", {text: q}); await sleep(300); };
const RES = `(() => { const r = {}; let k = ""; for (const e of document.querySelectorAll("#pres > *")) e.className === "sec" ? r[k = e.textContent] = [] : r[k].push(e.querySelector(".x").textContent); return r; })()`;
const PG = title => `D && ws.panels && Object.keys(ws.panels).find(id => ws.panels[id].title === ${JSON.stringify(title)})`;

const A = await device(1440, 900, false);
check("this browser keeps the shared layout, as a real one does", await A.ev(`WS_SYNC && wsSynced`));
await A.ev(`(async () => { const S = [...D.sessions].sort((a, b) => +a.id.slice(1) - +b.id.slice(1)); await api("/api/meta", {id: S[0].id, label: "SSB prep", group: "SSB"}); await poll(); return 1; })()`);
await A.until(`D.sessions.filter(s => s.group === "SSB").length === 1 && !!ws.arts`, 20000);
await A.ev(`COP.open && copToggle(false), addTab({name: "Main two", slots: D.sessions.filter(s => s.group !== "SSB").slice(0, 2).map(s => ({pin: s.id, cur: s.id}))}), addTab({name: "SSB", kind: "group", rule: "SSB"}), 1`);
await announce("audit", "Study plan week 3", "SSB");
check("the first page opens in its tab", await A.until(PG("Study plan week 3"), 25000)); const old = await A.ev(PG("Study plan week 3"));
await A.until(`document.querySelector('#ws > .panel[data-key="${old}"]')`, 8000);
const shut = await click(A, `#ws > .panel[data-key="${old}"] [data-pact="untile"]`); await A.until(`${PINS("SSB")}.length === 1`, 3000);
check("…and is closed there", shut && (await A.ev(PINS("SSB"))).length === 1, [shut, await A.ev(PINS("SSB"))]);
await announce("launch", "PIQ practice form", "SSB");
check("the second one stays", await A.until(PG("PIQ practice form"), 25000)); const piq = await A.ev(PG("PIQ practice form"));
await A.until(`document.querySelector('#ws > .panel[data-key="${piq}"]')`, 8000); await sleep(800); await noToast(A);

await jump(A, "study plan");
if (before) { check("(before: Jump doesn't know the closed page)", await A.ev(`document.querySelector("#pres").textContent`) === "Nothing matches"); await A.shot("before-desktop-1440"); await A.ev(`closeOv(), 1`); }
else {
  check("Jump finds the closed page by its title", same(await A.ev(RES), {Pages: ["Study plan week 3"]}), await A.ev(RES));
  await A.shot("after-desktop-1440"); await A.ev(`closeOv(), 1`);
  await jump(A, "");
  let r = await A.ev(RES);
  check("with nothing typed: the sessions first as before, then the pages, the newest first", Object.keys(r).join() === "Sessions,Pages" && r.Sessions.length === await A.ev(`D.sessions.length`) && same(r.Pages, ["PIQ practice form", "Study plan week 3"]), r);
  await A.ev(`closeOv(), 1`); await jump(A, "ssb"); r = await A.ev(RES);
  check("a session still comes before a command and a page", Object.keys(r)[0] === "Sessions" && r.Sessions[0] === "SSB prep" && await A.ev(`document.querySelector("#pres .it.on .x").textContent`) === "SSB prep", r);
  await A.ev(`closeOv(), 1`); await jump(A, "study plan"); await key(A, "Enter", 13);
  check("Enter opens it: a tile in the tab on screen, focused, showing the page", same((await A.ev(PINS("SSB"))).slice(1), [piq, old]) && await A.ev(`W().slots[W().focus].pin`) === old
    && await A.ev(`/\\/audit\\/$/.test(document.querySelector('#ws > .panel[data-key="${old}"] iframe.web')?.getAttribute("src"))`), await A.ev(PINS("SSB")));
  await A.ev(`switchTab(${T("Main two")}.id), 1`); await sleep(500); await jump(A, "piq"); await key(A, "Enter", 13);
  check("one that has a tile: goes to it, no second tile", await A.ev(`curTab().name`) === "SSB" && await A.ev(`W().slots[W().focus].pin`) === piq && (await A.ev(PINS("Main two"))).length === 2);
  check("the list beside the tiles has no pages on a desktop, as before", await A.ev(`!document.querySelector("#rlist [data-pg]") && !document.querySelector('#rlist [data-g="Pages"]')`));
  await click(A, `#ws > .panel[data-key="${old}"] [data-pact="untile"]`);
}

await sleep(2000);                        // the layout is saved
const M = await device(390, 844, true); await M.until(`!!${T("SSB")}`, 10000);
await M.ev(`COP.open && copToggle(false), setMode("term"), mTabSet(${T("SSB")}.id), 1`); await sleep(800);
await M.until(`ART.list.length === 2`, 10000); await noToast(M);
await M.shot(tag + "-phone-390");
const LIST = `(() => { const q = s => [...document.querySelectorAll("#rlist " + s)], p = q("[data-pg]")[0], r = p?.getBoundingClientRect(), t = p?.querySelector(".t"), s = q(".row[data-id] .t")[0]?.getBoundingClientRect();
  return {sessions: q(".row[data-id]").length, pages: q("[data-pg] .t").map(e => e.textContent), heads: q(".gh").map(e => e.dataset.g + " " + e.querySelector(".n").textContent), chip: document.querySelector("#ptabs .tab.on .tc").textContent,
    h: r?.height, right: r?.right, cut: t && t.scrollWidth > t.clientWidth, off: t && s && Math.abs(t.getBoundingClientRect().left - s.left), wide: document.documentElement.scrollWidth}; })()`;
if (before) { const m = await M.ev(LIST); check("(before: the tab says 2 and lists 1)", m.chip === "2" && m.sessions === 1 && !m.pages.length, m); }
else {
  const m = await M.ev(LIST), SHEET = `document.querySelector("#webfull iframe")?.getAttribute("src") || ""`, PGROW = `#rlist [data-pg] .t`;
  check("@390: the tab says 2 and lists 1 session and 1 page", m.chip === "2" && m.sessions === 1 && same(m.pages, ["PIQ practice form"]) && same(m.heads, ["SSB 1", "Pages 1"]), m);
  check("@390: …a row a finger can hit, its title in line with the session's, nothing past the edge", m.h >= 40 && m.right <= 390 && !m.cut && m.off < 1 && m.wide <= 390, m);
  const len = await M.ev(`history.length`);
  check("@390: a tap opens it full screen", await click(M, PGROW) && /\/launch\/$/.test(await M.ev(SHEET)) && await M.ev(`(() => { const r = document.querySelector("#webfull").getBoundingClientRect(); return r.width === innerWidth && r.height === innerHeight; })()`));
  await sleep(700); await M.shot("after-phone-page-390");
  await M.ev(`history.back(), 1`); await sleep(600);
  check("@390: Back returns to the list", await M.ev(`!document.querySelector("#webfull") && !mobId && booted`) && same((await M.ev(LIST)).pages, m.pages) && await M.ev(`mTabOn()?.name`) === "SSB");
  check("@390: ✕ does too", await click(M, PGROW) && await click(M, `#webfull [data-webx]`) && await M.ev(`!document.querySelector("#webfull") && !history.state?.m`));
  check("@390: …and leaves no extra steps for Back", await M.ev(`history.length`) <= len + 1, [len, await M.ev(`history.length`)]);
  await click(M, `#rlist .row[data-id] .t`); await M.until(`!!mobId`, 5000);
  await M.ev(`webSheet(${JSON.stringify("/r/x/")}, "x"), 1`); await sleep(300); await click(M, `#webfull [data-webx]`);
  check("@390: a page closed over an open session leaves the session open", await M.ev(`!!mobId && history.state?.m`) === 1);
  await M.ev(`history.back(), 1`); await sleep(600); check("@390: …whose Back goes to the list, as before", await M.ev(`!mobId`));
  await click(M, `#rlist .gh[data-g="Pages"]`); check("@390: the section folds like a group", !(await M.ev(LIST)).pages.length && (await M.ev(LIST)).heads[1] === "Pages 1"); await click(M, `#rlist .gh[data-g="Pages"]`);
  await jump(M, "study plan"); check("@390: a closed page opens from Jump, full screen; the tab is left as it was", await click(M, `#pres .it`) && /\/audit\/$/.test(await M.ev(SHEET)) && (await M.ev(PINS("SSB"))).length === 2);
  await M.ev(`history.back(), 1`); await sleep(500);
  await M.ev(`window.__mut = 0, new MutationObserver(m => { __mut += m.filter(x => x.target.parentElement?.closest("[data-pg]")).length; }).observe(document.querySelector("#rlist"), {subtree: true, childList: true, attributes: true, characterData: true}), 1`);
  await sleep(5000); const mut = await M.ev(`__mut`); check("@390: 5 s at rest: the page's row isn't redrawn (its age may tick once)", mut <= 1, mut);
}
console.log(ok() ? "\npage: all passed" : "\npage: failed");
end(ok() ? 0 : 1);
