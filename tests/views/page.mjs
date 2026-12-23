// Changing views leaves nothing of the last one behind, at 1440 px and 390 px, against a TEST baton seeded by tests/perf/seed.py.
//   BATON_TEST_TOKEN=.. node tests/views/page.mjs <base url>       (run by tests/views/e2e.sh)
// Waiting → Overview → Work → Waiting by real clicks (a phone: through its menu): one view on screen, over the whole area
// under the top bar. At 1440 px then every view from every other. Overview's usage section (bin/page/usage.js) is fetched
// when Overview first opens, not before, and once; if it doesn't load, Overview still works and tries again.
import {launch, sleep, checker} from "../tray/lib.mjs";
const base = process.argv[2], TOK = process.env.BATON_TEST_TOKEN;
const {check, ok} = checker(), open = [];
const end = code => { open.forEach(B => B.close()); process.exit(code); };
process.on("uncaughtException", e => { console.log("FAIL  " + (e?.stack || e)); end(1); });
const NAME = {term: "Terminals", inbox: "Waiting", overview: "Overview", work: "Work"};
const USAGE_JS = "GET /page/usage.js";

async function click(B, sel) {            // a real mouse click; false when it is not there or something else is on top
  const at = await B.ev(`(() => { for (const e of document.querySelectorAll(${JSON.stringify(sel)})) { const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    if (r.width && e.contains(document.elementFromPoint(x, y))) return {x, y}; } return null; })()`);
  if (!at) return false;
  for (const type of ["mousePressed", "mouseReleased"]) await B.cdp("Input.dispatchMouseEvent", {type, ...at, button: "left", clickCount: 1});
  return true;
}
async function go(B, mode, phone) {
  if (phone) { if (!await click(B, "#menubtn")) return false; await sleep(500); }
  const hit = await click(B, phone ? `[data-menu="view"][data-v="${mode}"]` : `#modes [data-mode="${mode}"]`);
  await sleep(700);
  return hit;
}
// the view's element, and how much of the area under the top bar it has
const look = (B, mode) => B.ev(`(() => { const R = e => e.getBoundingClientRect(), vis = e => e.getClientRects().length > 0 && R(e).height > 0;
  const own = ${JSON.stringify(mode)} === "overview" || ${JSON.stringify(mode)} === "work" ? "ovw" : "ws", b = R(document.getElementById("bodyel")), v = R(document.getElementById(own));
  return {mode: ws.mode, on: ["ws", "ovw"].filter(id => vis(document.getElementById(id))), rail: vis(document.querySelector(".rail")), list: [...document.querySelectorAll(".wlv")].some(vis), area: [b.top, b.bottom, b.width].map(Math.round),
    view: [v.top, v.bottom, v.width].map(Math.round), share: v.height / b.height, over: document.documentElement.scrollWidth - innerWidth, text: document.getElementById(own).textContent.trim().length}; })()`);
const fills = (s, mode) => s.mode === mode && s.on.length === 1 && !s.rail && s.list === (mode === "inbox") && Math.abs(s.view[0] - s.area[0]) <= 1 && Math.abs(s.view[1] - s.area[1]) <= 1 && Math.abs(s.view[2] - s.area[2]) <= 1 && s.text > 0;

for (const [width, height, phone] of [[1440, 900, false], [390, 844, true]]) {
  const B = await launch(base, TOK, {width, height, mobile: phone, tag: "views"}); open.push(B);
  if (phone) await B.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await B.goto(); await B.until(`booted && D.sessions.length >= 12`, 40000);
  await B.ev(`COP.open && copToggle(false), setMode("term"), 1`); await sleep(500);
  const at = `@${width}: `;
  check(at + "Overview's usage code isn't part of the first load", !B.requests.includes(USAGE_JS));
  let from = "term";
  for (const mode of ["inbox", "overview", "work", "inbox"]) {
    check(at + `${NAME[mode]} is a click away from ${NAME[from]}`, await go(B, mode, phone));
    const s = await look(B, mode);
    check(at + `${NAME[from]} → ${NAME[mode]}: it alone fills the screen (${Math.round(s.share * 100)}%)`, fills(s, mode), s);
    check(at + "…and nothing is wider than the screen", s.over <= 0, s.over);
    if (mode === "overview") {
      check(at + "…with the usage section in it", await B.until(`typeof usageHtml === "function" && /spend · today|usage summary|Scanning/.test(document.querySelector("#ovw #usage")?.textContent || "")`, 15000), await B.ev(`document.querySelector("#ovw #usage")?.textContent.slice(0, 200)`));
    }
    await B.shot(`${width}-${from}-${mode}`);
    from = mode;
  }
  if (!phone) {
    await go(B, "term"); from = "term"; const bad = [];
    for (const mode of ["inbox", "term", "overview", "term", "work", "inbox", "overview", "inbox", "work", "overview", "work", "term"]) {      // every ordered pair once
      await go(B, mode); const s = await look(B, mode);
      if (mode === "term" ? !(s.mode === "term" && s.on.join() === "ws" && !s.list && s.rail && Math.abs(s.view[1] - s.area[1]) <= 1) : !fills(s, mode)) bad.push({from, mode, s});
      from = mode;
    }
    check(at + "every view opened from every other is alone on screen", !bad.length, bad);
  }
  check(at + "the usage code was fetched once", B.requests.filter(r => r === USAGE_JS).length === 1);
  B.close();
}

// between a phone and a laptop (760 px) there is no menu button: the four view buttons stay, the session list doesn't
const M = await launch(base, TOK, {width: 760, height: 900, tag: "views"}); open.push(M);
await M.goto(); await M.until(`booted && D.sessions.length >= 12`, 40000);
await M.ev(`COP.open && copToggle(false), setMode("inbox"), 1`); await sleep(500);
for (const mode of ["overview", "work", "inbox"]) {
  const hit = await click(M, `#mtabs [data-mode="${mode}"]`); await sleep(700); const s = await look(M, mode);
  check(`@760: ${NAME[mode]} fills the screen under the view buttons (${Math.round(s.share * 100)}%)`, hit && s.on.length === 1 && s.list === (mode === "inbox") && s.share > 0.9 && await M.ev(`!document.getElementById("rlist").getClientRects().length`), s);
  await M.shot(`760-${mode}`);
}
M.close();

// the usage code doesn't arrive (a lost connection): the rest of Overview is there, says so, and it comes by itself
const C = await launch(base, TOK, {tag: "views"}); open.push(C);
await C.goto(); await C.until(`booted && D.sessions.length >= 12`, 40000);
await C.cdp("Network.setBlockedURLs", {urls: ["*/page/usage.js"]});
await C.ev(`COP.open && copToggle(false), setMode("overview"), 1`);
check("usage code blocked: Overview says it didn't load, and shows its sessions", await C.until(`/didn't load/.test(document.querySelector("#ovw #usage")?.textContent || "") && document.querySelectorAll("#ovw .stbl tr.click").length >= 12`, 10000));
await C.cdp("Network.setBlockedURLs", {urls: []});
check("…and the section comes once it can be fetched", await C.until(`typeof usageHtml === "function" && !/didn't load/.test(document.querySelector("#ovw #usage").textContent)`, 25000));
console.log(ok() ? "all passed" : "FAILED");
end(ok() ? 0 : 1);
