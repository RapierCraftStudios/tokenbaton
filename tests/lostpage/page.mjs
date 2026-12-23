// A page announced for a full tab, at 1440 px and 390 px, against a TEST baton seeded with 22 stand-in sessions
// (tests/perf/seed.py). Run by tests/lostpage/e2e.sh:   BATON_TEST_TOKEN=.. PT_W=.. PT_CTL=.. PT_CTL_SECRET=.. node tests/lostpage/page.mjs <base url> [before]
//   before: the same announcement on the page as it was, screenshots only. Shots come back as SHOTB64 lines
import {launch, sleep, checker} from "../tray/lib.mjs";
const [base, only] = process.argv.slice(2), {BATON_TEST_TOKEN: TOK, PT_W: WD, PT_CTL: CTL, PT_CTL_SECRET: SECRET} = process.env;
const before = only === "before", tag = before ? "before" : "after";
const {check, ok} = checker(), open = [];
const end = code => { open.forEach(B => B.close()); process.exit(code); };
process.on("uncaughtException", e => { console.log("FAIL  " + (e?.stack || e)); end(1); });
const NAMES = ["launch kit plan", "pricing page copy", "release CI green", "dashboard density audit", "usage nudge audit", "signup probe", "webhook retries",
  "keyword ideas", "nav cleanup", "invoice export", "docs search index", "flaky cart test", "status page", "login redirect"];
async function device(width, height, mobile) {      // storage of its own; not "Headless" by name, so it keeps the shared layout as a real browser does
  const B = await launch(base, TOK, {width, height, mobile, tag: "lostpage"}); open.push(B);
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
  await sleep(500); return true;
}
// a session that prints the BATON: ARTIFACT line in its reply
const announce = async (dir, title, tab) => { const r = await fetch(CTL + "/fake", {method: "POST", headers: {"X-Ctl": SECRET}, body: JSON.stringify({text: `The report is ready.\n\nBATON: ARTIFACT: ${WD}/reports/${dir}/ | ${title} | tab: ${tab}`})}); if (!r.ok) throw new Error("/fake: " + await r.text()); };
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const PINS = `W().slots.map(s => s.pin)`, SHOP = `ws.tabs.find(t => t.name === "Shop")`, COUNT = `+document.querySelector('#tabs .tab.on .tc').textContent`;
const seen = title => `ART.list.some(a => a.title === ${JSON.stringify(title)} && ws.arts.h[a.id])`;
const LINE = `(() => { const e = document.querySelector("#tabmore"); if (!e.offsetHeight) return null; const L = e.getBoundingClientRect(), r = [...e.querySelectorAll(".sub")].map(x => x.getBoundingClientRect());
  return {label: e.querySelector(".sbl").textContent, pages: [...e.querySelectorAll("[data-wait]")].map(b => b.querySelector("span").textContent), ids: [...e.querySelectorAll("[data-more]")].map(b => b.dataset.more), h: L.height, inView: r.every(x => x.left >= L.left && x.right <= L.right + .5)}; })()`;
const pageBtn = (title, act = "wait") => `#tabmore [data-${act}][aria-label="${act === "wait" ? title + ", page" : "Dismiss " + title}"]`;
const refresh = async B => { await B.ev(`(async () => { for (let i = 0; i < 3; i++) { await poll(true); render(true); } return 1; })()`); await sleep(500); };
const noToast = B => B.until(`document.querySelector("#toast").classList.contains("hidden")`, 9000);

const A = await device(1440, 900, false);
check("this browser keeps the shared layout, as a real one does", await A.ev(`WS_SYNC && wsSynced`));
await A.ev(`(async () => { const N = ${JSON.stringify(NAMES)}, S = [...D.sessions].sort((a, b) => +a.id.slice(1) - +b.id.slice(1)).slice(0, N.length);
  for (let i = 0; i < N.length; i++) await api("/api/meta", {id: S[i].id, label: N[i], group: "Shop"}); await poll(); return 1; })()`);
await A.until(`D.sessions.filter(s => s.group === "Shop").length === 14 && !!ws.arts`, 20000);
await A.ev(`COP.open && copToggle(false), addTab({name: "Shop", kind: "group", rule: "Shop"}), 1`);
await A.until(`document.querySelectorAll("#ws > .panel.tile[data-key]").length === 12 && [...document.querySelectorAll("#ws pre.scr")].every(e => e.textContent.includes("account"))`, 30000); await sleep(800);
const pins = await A.ev(PINS);
await announce("launch", "Launch report", "Shop");
check("the page is announced", await A.until(seen("Launch report"), 25000)); await sleep(600);
if (before) {
  check("(before: it is in no tab)", await A.ev(`!Object.keys(ws.panels || {}).length`));
  await noToast(A); await A.shot("before-desktop-1440");
} else {
  let L = await A.ev(LINE);
  check("the full tab names it in the line under the tiles, first, and counts it", L?.label === "3 more" && same(L.pages, ["Launch report"]) && L.ids.length === 2 && await A.ev(COUNT) === 15, L);
  check("…in one line, all in view; no tile changed and no tab was made", L.h <= 30 && L.inView && same(await A.ev(PINS), pins) && await A.ev(`ws.tabs.filter(t => t.art).length`) === 0, L);
  await noToast(A); await A.shot("after-desktop-1440");
  await A.ev(`window.__mut = 0, new MutationObserver(m => { __mut += m.length; }).observe(document.querySelector("#tabmore"), {subtree: true, childList: true, attributes: true, characterData: true}), 1`);
  await sleep(5000); check("5 s at rest: the line isn't redrawn", await A.ev(`__mut`) === 0, await A.ev(`__mut`));
  await sleep(1000); await A.goto(); await A.until(`booted && wsSynced && ${SHOP}`, 30000); await sleep(1500);
  check("a reload keeps it waiting", same((await A.ev(LINE))?.pages, ["Launch report"]) && same(await A.ev(PINS), pins));

  // closing a tile
  await announce("usage", "Usage report", "Shop"); await A.until(`document.querySelectorAll("#tabmore [data-wait]").length === 2`, 25000);
  check("a second one waits after it", same((await A.ev(LINE)).pages, ["Launch report", "Usage report"]), await A.ev(LINE));
  check("closing a tile", await click(A, `#ws > .panel[data-key="${pins[2]}"] [data-act="untile"]`)); await sleep(600);
  const now = await A.ev(PINS), web = now[11];
  check("…opens the first page in the free place; the other goes on waiting", now.length === 12 && /^@web:/.test(web) && same(now.slice(0, 11), pins.filter(x => x !== pins[2])) && same((await A.ev(LINE)).pages, ["Usage report"]), now);
  check("…it shows the page", await A.ev(`/\\/launch\\/$/.test(document.querySelector('#ws > .panel[data-key="${web}"] iframe.web')?.getAttribute("src"))`));
  // a click on its name
  await click(A, `#ws > .panel[data-slot="4"] pre.scr`);
  check("a click on its name", await click(A, pageBtn("Usage report"))); await sleep(600);
  const then = await A.ev(PINS); L = await A.ev(LINE);
  check("…puts it in the focused tile's place, and that session in the line", /^@web:/.test(then[4]) && same(then.filter((_, i) => i !== 4), now.filter((_, i) => i !== 4)) && L.ids.includes(now[4]) && !L.pages.length, [then, L]);
  await refresh(A); check("…it stays", same(await A.ev(PINS), then), await A.ev(PINS));
  // dismissing
  await announce("signup", "Signup report", "Shop"); await A.until(`!!document.querySelector("#tabmore [data-wait]")`, 25000);
  check("✕ dismisses one", await click(A, pageBtn("Signup report", "waitx")) && !(await A.ev(LINE)).pages.length && same(await A.ev(PINS), then), await A.ev(LINE));
  await refresh(A); check("…it doesn't come back", !(await A.ev(LINE)).pages.length && !(await A.ev(`JSON.stringify(ws.tabs)`)).includes("Signup"));
  // a tab you fill yourself
  await A.ev(`addTab({name: "Mine", slots: D.sessions.filter(s => s.group !== "Shop").slice(0, 7).concat(D.sessions.filter(s => s.group === "Shop").slice(0, 5)).map(s => ({pin: s.id, cur: s.id}))}), 1`); await sleep(500);
  const mine = await A.ev(PINS);
  await announce("pricing", "Pricing report", "Mine"); await A.until(`!!document.querySelector("#tabmore [data-wait]")`, 25000);
  check("a full tab you fill yourself has the line for it too", mine.length === 12 && (await A.ev(LINE)).label === "1 more" && same(await A.ev(PINS), mine), await A.ev(LINE));
  check("…a click pushes no session out, and says what to do", await click(A, pageBtn("Pricing report")) && same(await A.ev(PINS), mine) && await A.ev(`document.querySelector("#toast").textContent.includes("close a tile")`));
  check("…closing a tile opens it, and the line goes", await click(A, `#ws > .panel[data-slot="1"] [data-act="untile"]`) && /^@web:/.test((await A.ev(PINS))[11]) && await A.ev(LINE) === null, await A.ev(PINS));
  await A.ev(`ws.tab = ${SHOP}.id, render(true), 1`);
  await announce("audit", "Audit report", "Shop"); await A.until(`!!document.querySelector("#tabmore [data-wait]")`, 25000);
}

await sleep(2000);                        // the layout is saved
const M = await device(390, 844, true); await M.until(`!!${SHOP}`, 10000);
await M.ev(`COP.open && copToggle(false), setMode("term"), mTabSet(${SHOP}.id), 1`); await sleep(800);
await noToast(M); await M.ev(`document.querySelector("#rlist").scrollTop = 1e6, 1`); await sleep(300);
await M.shot(tag + "-phone-390");
if (!before) {
  const ROW = `(() => { const r = document.querySelector("#rlist .row[data-wait]"); if (!r) return null; const x = r.querySelector("[data-waitx]").getBoundingClientRect(), t = r.querySelector(".t"); return {t: t.textContent, x: [x.width, x.height], right: x.right, cut: t.scrollWidth > t.clientWidth, wide: document.documentElement.scrollWidth}; })()`;
  const m = await M.ev(ROW);
  check("@390: the tab's list has it, with a ✕ a finger can hit, nothing past the edge", m?.t === "Audit report" && m.x[0] >= 36 && m.x[1] >= 36 && m.right <= 390 && !m.cut && m.wide <= 390, m);
  check("@390: a tap opens it full screen", await click(M, `#rlist .row[data-wait] .t`) && await M.ev(`/\\/audit\\/$/.test(document.querySelector("#webfull iframe")?.getAttribute("src"))`));
  check("…closed again, it is still in the list and on the desktop", await click(M, `#webfull [data-webx]`) && !!(await M.ev(ROW)) && same((await A.ev(LINE)).pages, ["Audit report"]));
  check("@390: ✕ dismisses it", await click(M, `#rlist [data-waitx]`) && await M.ev(ROW) === null);
  check("…on the desktop too", await A.until(`!document.querySelector("#tabmore [data-wait]")`, 15000));
}
console.log(ok() ? "\npage: all passed" : "\npage: failed");
end(ok() ? 0 : 1);
