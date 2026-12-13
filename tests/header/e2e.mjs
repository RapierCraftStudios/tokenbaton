// The top header at every width: nothing overflows or is clipped, every action is reachable (in the header, under More, or
// where it already lives on a phone), the More menu works by mouse and keyboard and fits on screen. On the seeded mock
// (tests/copmode/mock.py); a fresh headless Chromium per device.
//   node tests/header/e2e.mjs http://127.0.0.1:7557 [shotdir]
import {mkdirSync, writeFileSync} from "node:fs";
import {launch, sleep, checker} from "../tray/lib.mjs";
const [base, out = ""] = process.argv.slice(2);
if (out) mkdirSync(out, {recursive: true});
const {check, ok} = checker();
const PERF = {now: Date.now() / 1000, budget: 150, load: [2.1, 1.8, 1.6], cpus: 4, sessions: 9, tests: 0, starts: {up: 7200, today: 1, last30: 0},
  recent: {sessions: {n: 40, p50: 14, p95: 38, max: 60}, aborts: 0}, aborts: {n: 0, by: {}}, endpoints: {"/api/sessions": {n: 40, p50: 14, p95: 38, max: 60, spark: []}}};

// the header's overflow and clipping at the current width: [] when all is well
const FIT = `(() => {
  const top = document.querySelector("header.top"), hr = top.getBoundingClientRect(), W = document.documentElement.clientWidth, bad = [];
  if (top.scrollWidth > top.clientWidth + 1) bad.push("header scrolls: " + top.scrollWidth + " > " + top.clientWidth);
  if (hr.height > 50) bad.push("header wraps: " + Math.round(hr.height) + " px tall");
  for (const e of top.querySelectorAll(":scope > *, :scope > * > *")) {
    const r = e.getBoundingClientRect(); if (!r.width || getComputedStyle(e).visibility === "hidden") continue;
    if (r.right > Math.min(hr.right, W) + 0.5 || r.left < -0.5 || r.bottom > hr.bottom + 0.5 || r.top < hr.top - 0.5) bad.push((e.id || e.className) + " clipped at " + Math.round(r.left) + "-" + Math.round(r.right));
    if (e.matches("button") && e.scrollWidth > e.clientWidth + 1) bad.push((e.id || e.className) + " text cut");
  }
  return bad;
})()`;
const shown = sel => `(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.right <= innerWidth + 0.5 && r.bottom <= innerHeight + 0.5 && r.left >= -0.5; })()`;
const openMore = async B => { await B.ev(`HM.open || document.querySelector("#hmore").click(), 1`); await sleep(200); };
const closeMore = B => B.ev(`hmOpen(false), 1`);

for (const [dev, w, h, touch] of [["phone", 390, 844, true], ["tablet", 768, 1024, true], ["laptop", 1280, 800, false], ["desktop", 1920, 1080, false]]) {
  const B = await launch(base, "", {width: w, height: h, tag: "hdre2e"}); await B.viewport(w, h, touch);
  if (touch) await B.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await B.cdp("Page.navigate", {url: base + "/?theme=black"}); await B.until("window.COPMODE_READY === true", 30000); await sleep(900);
  await B.ev(`COP.open && copToggle(false); PF.r = ${JSON.stringify(PERF)}; pfReadout(); renderTop(); 1`); await sleep(300);
  console.log(`-- ${dev} ${w}x${h}`);
  check(`${dev}: nothing overflows or is clipped`, !(await B.ev(FIT)).length, await B.ev(FIT));
  // constant needs, always in the header
  for (const s of ["#decbtn", "#copbtn", "#bell", "#hmore", ".logo", "#live"]) check(`${dev}: ${s} in the header`, await B.ev(shown(s)));
  if (!touch) for (const s of ["#railbtn", "#cmdk", "#newbtn", '.md[data-mode="term"]', '.md[data-mode="inbox"]', '.md[data-mode="overview"]', '.md[data-mode="work"]'])
    check(`${dev}: ${s} in the header`, await B.ev(shown(s)));
  else {   // a phone keeps them where they already live
    check(`${dev}: New is the round button`, await B.ev(shown("#fab")));
    check(`${dev}: the views are reachable`, w < 700 ? await B.ev(shown("#menubtn")) : await B.ev(shown("#mtabs")));
    const tg = await B.ev(`[...document.querySelectorAll("header.top button")].filter(b => b.getBoundingClientRect().width).map(b => [b.id, Math.round(b.getBoundingClientRect().width), Math.round(b.getBoundingClientRect().height)]).filter(([, w, h]) => w < 44 || h < 44)`);
    check(`${dev}: header targets are at least 44 px`, !tg.length, tg);
  }
  // the speed readout: under More while fine, in the header when slow
  check(`${dev}: speed readout hidden in the header while fine`, !(await B.ev(shown("#perfro"))));
  if (!touch) { await B.ev(`PF.r = Object.assign({}, PF.r, {recent: {sessions: {n: 40, p50: 90, p95: 400, max: 600}, aborts: 0}}); pfReadout(); 1`);
    check(`${dev}: speed readout in the header when slow`, await B.ev(shown("#perfro")) && !(await B.ev(FIT)).length);
    await B.ev(`PF.r = ${JSON.stringify(PERF)}; pfReadout(); 1`); }
  // the mic shows only while dictating
  check(`${dev}: mic hidden while not dictating`, !(await B.ev(shown("#micbtn"))));
  if (!touch) { await B.ev(`document.querySelector("#micbtn").classList.add("rec"), 1`);
    check(`${dev}: mic in the header while dictating, nothing clipped`, await B.ev(shown("#micbtn")) && !(await B.ev(FIT)).length, await B.ev(FIT));
    await B.ev(`document.querySelector("#micbtn").classList.remove("rec"), 1`); }

  // More: every moved action is there and fits on screen
  await openMore(B);
  if (out) { const r = await B.ev(`(() => { const r = document.querySelector("#hmenu").getBoundingClientRect(); return {x: 0, y: 0, width: innerWidth, height: Math.min(innerHeight, r.bottom + 12)}; })()`);
    const {data} = await B.cdp("Page.captureScreenshot", {format: "png", clip: {...r, scale: 1}}); writeFileSync(`${out}/after-${w}-more.png`, Buffer.from(data, "base64")); }
  check(`${dev}: More opens, aria-expanded`, await B.ev(`!document.querySelector("#hmenu").classList.contains("hidden") && document.querySelector("#hmore").getAttribute("aria-expanded") === "true"`));
  check(`${dev}: the menu fits on screen`, await B.ev(`(() => { const r = document.querySelector("#hmenu").getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight && r.width > 150; })()`));
  check(`${dev}: focus moves into the menu`, await B.ev(`!!document.activeElement.closest("#hmenu")`));
  const items = ['[data-hm="speed"]', '[data-hm="voice"]', '[data-hm="voiceset"]', '[data-hm="theme"]', "#counts .cnt", '[data-fs="1"]', '[data-fs="-1"]', ...(touch ? ['[data-hm="jump"]'] : ['.lay[data-lay="2"]', '.lay[data-lay="auto"]'])];
  for (const s of items) check(`${dev}: More has ${s}`, await B.ev(shown("#hmenu " + s)));
  check(`${dev}: counts in More read need you / your move / working / running jobs`, await B.ev(`[...document.querySelectorAll("#counts .cnt .cl")].map(e => e.textContent.trim()).join("|") === "need you|your move|working|running jobs"`));
  check(`${dev}: the speed line is in More`, /^sessions .+ · p95 .+ · load \d+$/.test(await B.ev(`document.querySelector("#hmspeed").textContent`)));
  if (!touch) {
    await B.ev(`document.querySelector('#hmenu .lay[data-lay="2"]').click(), 1`); await sleep(150);
    check(`${dev}: a layout from More applies and the menu stays open`, await B.ev(`W().layout === "2" && HM.open && document.querySelector('#hmenu .lay[data-lay="2"]').classList.contains("on")`));
  }
  const fs0 = await B.ev(`termFs()`); await B.ev(`document.querySelector('#hmenu [data-fs="1"]').click(), 1`); await sleep(150);
  check(`${dev}: A+ from More grows the terminal text`, await B.ev(`termFs()`) === Math.min(20, fs0 + 1) && await B.ev(`document.querySelector("#fsv").textContent`) === String(Math.min(20, fs0 + 1)));
  await B.ev(`document.querySelector('#hmenu [data-hm="theme"]').click(), 1`); await sleep(200);
  check(`${dev}: Theme from More opens the picker and closes the menu`, await B.ev(`!!document.querySelector(".themes") && !HM.open`));
  await B.ev(`closeOv(), 1`); await sleep(100);
  await openMore(B); await B.ev(`document.querySelector('#hmenu [data-hm="speed"]').click(), 1`); await sleep(200);
  check(`${dev}: Speed from More opens the panel on screen`, await B.ev(`(() => { const p = document.querySelector("#perfp"); if (!p) return false; const r = p.getBoundingClientRect(); return r.width > 0 && r.left >= 0 && r.right <= innerWidth + 1; })()`));
  await B.ev(`pfToggle(false), 1`);
  if (touch) { await openMore(B); await B.ev(`document.querySelector('#hmenu [data-hm="jump"]').click(), 1`); await sleep(200);
    check(`${dev}: Jump from More opens the palette`, await B.ev(`!!document.querySelector(".pal")`)); await B.ev(`closeOv(), 1`); }
  await openMore(B); await B.ev(`document.querySelector("#bodyel").dispatchEvent(new PointerEvent("pointerdown", {bubbles: true})), 1`); await sleep(100);
  check(`${dev}: a click outside closes More`, await B.ev(`!HM.open && document.querySelector("#hmenu").classList.contains("hidden") && !document.querySelector("#counts").innerHTML`));

  // keyboard: Tab reaches More, Enter opens, arrows move, Escape closes and gives the focus back; the focus is visible
  if (!touch) {
    await B.ev(`document.activeElement?.blur(), document.querySelector("#newbtn").focus(), 1`);
    await B.cdp("Input.dispatchKeyEvent", {type: "keyDown", key: "Tab", code: "Tab", windowsVirtualKeyCode: 9}); await B.cdp("Input.dispatchKeyEvent", {type: "keyUp", key: "Tab", code: "Tab", windowsVirtualKeyCode: 9});
    check(`${dev}: Tab reaches More`, await B.ev(`document.activeElement.id`) === "hmore");
    check(`${dev}: the focus is visible`, await B.ev(`(() => { const c = getComputedStyle(document.activeElement); return c.outlineStyle !== "none" && parseFloat(c.outlineWidth) >= 2; })()`));
    await B.cdp("Input.dispatchKeyEvent", {type: "keyDown", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, text: "\r"}); await B.cdp("Input.dispatchKeyEvent", {type: "keyUp", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13}); await sleep(150);
    const f0 = await B.ev(`document.activeElement.outerHTML.slice(0, 60)`);
    await B.cdp("Input.dispatchKeyEvent", {type: "keyDown", key: "ArrowDown", code: "ArrowDown", windowsVirtualKeyCode: 40}); await sleep(50);
    check(`${dev}: Enter opens More, ArrowDown moves`, await B.ev(`HM.open && !!document.activeElement.closest("#hmenu")`) && await B.ev(`document.activeElement.outerHTML.slice(0, 60)`) !== f0);
    await B.cdp("Input.dispatchKeyEvent", {type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27}); await sleep(100);
    check(`${dev}: Escape closes More and the focus goes back`, await B.ev(`!HM.open && document.activeElement.id === "hmore"`));
    const tabs = await B.ev(`[...document.querySelectorAll("header.top button")].filter(b => b.getBoundingClientRect().width && b.tabIndex < 0).map(b => b.id)`);
    check(`${dev}: every header button is in the tab order`, !tabs.length, tabs);
  }
  // reduced motion: no transition or animation in the header or the menu
  await B.cdp("Emulation.setEmulatedMedia", {features: [{name: "prefers-reduced-motion", value: "reduce"}]}); await openMore(B);
  check(`${dev}: reduced motion honoured`, await B.ev(`[document.querySelector("#hmenu"), ...document.querySelectorAll("header.top button")].every(e => { const c = getComputedStyle(e); return c.animationName === "none" && (c.transitionDuration.split(",").every(d => parseFloat(d) === 0)); })`));
  await closeMore(B);
  B.close();
}

// the width sweep: 320 to 2000 px, desktop pointer above 820 and touch at and below it
{
  const B = await launch(base, "", {width: 1280, height: 800, tag: "hdrsweep"});
  await B.cdp("Page.navigate", {url: base + "/?theme=black"}); await B.until("window.COPMODE_READY === true", 30000); await sleep(900);
  await B.ev(`COP.open && copToggle(false); PF.r = ${JSON.stringify(PERF)}; pfReadout(); renderTop(); 1`);
  const fails = [];
  for (let w = 320; w <= 2000; w += 20) {
    await B.viewport(w, 900, w <= 820); await sleep(60);
    for (const mode of ["term", "inbox", "overview"]) { await B.ev(`ws.mode = ${JSON.stringify(mode)}, renderTop(), 1`); await sleep(20); const f = await B.ev(FIT); if (f.length) fails.push([w, mode, f]); }
  }
  check("sweep 320-2000 px (every 20 px, three views): the header never overflows or clips", !fails.length, fails.slice(0, 6));
  B.close();
}
console.log(ok() ? "\nheader: all passed" : "\nheader: failed");
process.exit(ok() ? 0 : 1);
