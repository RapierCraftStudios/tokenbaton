// On a phone the end of the session list scrolls clear of the round New button and every tab chip is 44 px, against a TEST
// baton seeded by tests/perf/seed.py.     BATON_TEST_TOKEN=.. node tests/phonetargets/page.mjs <base url>   (run by e2e.sh)
// 390 and 360 px, without and with an iPhone's 34 px home-indicator inset (it lifts the button, so the list must end higher);
// then 1440 px, where there is no New button or phone tab strip and the list keeps its 80 px.
import {launch, sleep, checker} from "../tray/lib.mjs";
const base = process.argv[2], TOK = process.env.BATON_TEST_TOKEN;
const {check, ok} = checker(), open = [];
const end = code => { open.forEach(B => B.close()); process.exit(code); };
process.on("uncaughtException", e => { console.log("FAIL  " + (e?.stack || e)); end(1); });
async function device(width, height, mobile) {
  const B = await launch(base, TOK, {width, height, mobile, tag: "phonetargets"}); open.push(B);
  if (mobile) await B.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await B.goto(); await B.until(`booted && D.sessions.length >= 22`, 40000);
  await B.ev(`COP.open && copToggle(false), setMode("term"), ws.tabs.length < 2 && addTab({name: "AlterLab", kind: "group", rule: "AlterLab"}), 1`);
  if (mobile) await B.ev(`mTabSet(""), railView = "all", renderRail(), 1`);
  await sleep(700); return B;
}
// the list scrolled to its end: its last row, the New button, and what a finger on the row's time would hit
const END = `(() => { const l = document.getElementById("rlist"); l.scrollTop = l.scrollHeight; const row = [...l.querySelectorAll(".row")].at(-1), r = row.getBoundingClientRect(), f = document.getElementById("fab").getBoundingClientRect();
  const hit = document.elementFromPoint(r.right - 30, r.top + r.height / 2);
  return {rows: l.querySelectorAll(".row").length, scrolls: l.scrollHeight > l.clientHeight, last: Math.round(r.bottom), fab: Math.round(f.top), fabH: Math.round(f.height), below: Math.round(innerHeight - f.bottom), hit: row.contains(hit), look: (c => c.borderRadius + " " + (c.boxShadow.match(/6px 6px/) || [""])[0])(getComputedStyle(document.getElementById("fab"))), pad: getComputedStyle(l).paddingBottom, wide: document.documentElement.scrollWidth - innerWidth}; })()`;
const CHIPS = `[...document.querySelectorAll("#ptabs .tab, #ptabs .tall")].map(e => { const r = e.getBoundingClientRect(); return [e.querySelector(".tn")?.textContent || "all tabs", Math.round(r.width), r.height]; })`;

const M = await device(390, 844, true);
for (const [w, h] of [[390, 844], [360, 780]]) for (const inset of [0, 34]) {
  await M.viewport(w, h, true); await M.cdp("Emulation.setSafeAreaInsetsOverride", {insets: {bottom: inset}}); await sleep(500);
  const at = `@${w}${inset ? " with a home indicator" : ""}: `, s = await M.ev(END), chips = await M.ev(CHIPS);
  check(at + "New is on screen, above the inset, and looks as it did", s.fabH === 50 && s.below === 18 + inset && s.look === "0px 6px 6px", s);
  check(at + `the last row ends above New (${s.fab - s.last} px)`, s.rows >= 22 && s.scrolls && s.last + 8 <= s.fab && s.hit, s);
  check(at + `every tab chip is at least 44 px (${Math.min(...chips.map(c => c[2]))} px)`, chips.length >= 3 && chips.every(c => c[1] >= 44 && c[2] >= 44), chips);
  check(at + "nothing is wider than the screen", s.wide <= 0, s.wide);
  await M.shot(`${w}-${inset}`);
}
for (const mode of ["inbox", "overview", "work"]) {      // the other views New is on, with the inset still there
  await M.ev(`setMode("${mode}"), 1`); await sleep(900);
  const s = await M.ev(`(() => { const v = [...document.querySelectorAll(".wlv, #ovw")].find(e => e.getClientRects().length), f = document.getElementById("fab").getBoundingClientRect(); return {view: v?.className, pad: v && parseFloat(getComputedStyle(v).paddingBottom), needs: innerHeight - f.top}; })()`);
  check(`@360 with a home indicator: ${mode} leaves room for New at its end too (${s.pad} px, New takes ${s.needs})`, s.needs === 102 && s.pad >= s.needs + 8, s);
}

const D = await device(1440, 900, false);
const d = await D.ev(`({fab: document.getElementById("fab").getClientRects().length, chips: document.getElementById("ptabs").getClientRects().length, bar: document.getElementById("tabs").getBoundingClientRect().height, pad: getComputedStyle(document.getElementById("rlist")).padding})`);
check("@1440: no New button over the list and no phone tab strip", d.fab === 0 && d.chips === 0, d);
check("@1440: the tab bar is still 28 px and the list still ends in 80 px", d.bar === 28 && d.pad === "0px 0px 80px", d);
await D.shot("1440");
console.log(ok() ? "all passed" : "FAILED");
end(ok() ? 0 : 1);
