// Header audit: every element of baton's top header at 390 (phone, touch), 768, 1280 and 1920 px on the seeded mock
// (tests/copmode/mock.py), with its box, whether it's shown, clipped (past the header's or viewport's right edge, or its
// own text cut), and the header's own overflow. Prints one JSON line per width, and screenshots of the header.
//   node tests/header/audit.mjs http://127.0.0.1:7547 [outdir] [label]
import {mkdirSync, writeFileSync} from "node:fs";
import {launch, sleep} from "../tray/lib.mjs";
const [base, out = "", label = "now"] = process.argv.slice(2);
if (out) mkdirSync(out, {recursive: true});
export const PERF = {now: Date.now() / 1000, budget: 150, load: [2.1, 1.8, 1.6], cpus: 4, sessions: 9, tests: 0, starts: {up: 7200, today: 1, last30: 0},
  recent: {sessions: {n: 40, p50: 14, p95: 38, max: 60}, aborts: 0}, aborts: {n: 0, by: {}}, endpoints: {"/api/sessions": {n: 40, p50: 14, p95: 38, max: 60, spark: []}}};
const AUDIT = `(() => {
  const top = document.querySelector("header.top"), hr = top.getBoundingClientRect(), W = innerWidth;
  const vis = e => { for (let x = e; x && x !== top; x = x.parentElement) { const cs = getComputedStyle(x); if (cs.display === "none" || cs.visibility === "hidden") return false; } return e.getClientRects().length > 0 && e.getBoundingClientRect().width > 0; };
  const name = e => e.id ? "#" + e.id : e.dataset.mode ? "tab:" + e.dataset.mode : e.dataset.lay ? "lay:" + e.dataset.lay : e.dataset.tact ? "tact:" + e.dataset.tact : e.dataset.fs ? "fs:" + e.dataset.fs : e.dataset.hm ? "more:" + e.dataset.hm : "." + [...e.classList].join(".");
  const els = [...top.querySelectorAll(":scope > *, .modes > button, .layouts > button, .fsz > button, button")].filter((e, i, a) => a.indexOf(e) === i);
  const items = els.map(e => { const r = e.getBoundingClientRect(), v = vis(e);
    const clip = v && (r.right > Math.min(hr.right, W) + 0.5 || r.left < Math.max(hr.left, 0) - 0.5 || r.bottom > hr.bottom + 0.5 || r.top < hr.top - 0.5 || e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow !== "visible" && !e.matches(".cmdk"));
    return {k: name(e), tag: e.tagName.toLowerCase(), text: (e.innerText || "").replace(/\\s+/g, " ").trim().slice(0, 40), title: e.title || e.getAttribute("aria-label") || "", vis: v, clip, x: Math.round(r.left), w: Math.round(r.width), h: Math.round(r.height)}; });
  return {W, H: innerHeight, headerH: Math.round(hr.height), headerOverflow: top.scrollWidth > top.clientWidth + 1, scrollW: top.scrollWidth, clientW: top.clientWidth,
    nodes: top.querySelectorAll("*").length, shown: items.filter(i => i.vis).length, clipped: items.filter(i => i.clip).map(i => i.k), items};
})()`;
for (const [w, h, m] of [[390, 844, true], [768, 1024, true], [1280, 800, false], [1920, 1080, false]]) {
  const B = await launch(base, "", {width: w, height: h, tag: "hdraudit"}); await B.viewport(w, h, m);
  if (m) await B.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await B.cdp("Page.navigate", {url: base + "/?theme=black"}); await B.until("window.COPMODE_READY === true", 30000); await sleep(1200);
  await B.ev(`COP.open && copToggle(false); 1`); await sleep(400);
  await B.ev(`PF.r = ${JSON.stringify(PERF)}; pfReadout(); renderTop(); 1`); await sleep(300);
  const a = await B.ev(AUDIT); console.log(JSON.stringify({label, ...a}));
  if (out) { const {data} = await B.cdp("Page.captureScreenshot", {format: "png", clip: {x: 0, y: 0, width: w, height: Math.min(h, a.headerH + 140), scale: 1}});
    writeFileSync(`${out}/${label}-${w}.png`, Buffer.from(data, "base64")); }
  B.close();
}
process.exit(0);
