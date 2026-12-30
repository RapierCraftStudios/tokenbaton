// Before/after speed of the top header on the seeded mock: DOM nodes in the header (and its menu), first contentful paint
// of the page, and the header's own draw (renderTop with every cached piece forgotten, plus the layout it forces), median
// of 41 draws, over LOADS fresh page loads each, on desktop (1440x900) and phone (390x844, touch).
// Fails when the header gets slower or heavier on either device.
//   node tests/header/perf.mjs <before-url> <after-url>
import {launch, sleep} from "../tray/lib.mjs";
const [before, after] = process.argv.slice(2), LOADS = +(process.env.LOADS || 5);
const DRAW = `(() => {
  const top = document.querySelector("header.top"), menu = document.querySelector("#hmenu");
  const forget = () => { for (const e of [top, ...top.querySelectorAll("*"), ...(menu ? [menu, ...menu.querySelectorAll("*")] : [])]) { if ("_h" in e) e._h = undefined; if (e.dataset?.h) delete e.dataset.h; } };
  const one = () => { forget(); const t = performance.now(); renderTop(); top.offsetHeight; top.getBoundingClientRect(); return performance.now() - t; };
  for (let i = 0; i < 5; i++) one();
  const T = []; for (let i = 0; i < 41; i++) T.push(one()); T.sort((a, b) => a - b);
  const fcp = performance.getEntriesByName("first-contentful-paint")[0]?.startTime ?? null;
  return {draw: T[20], fcp, nodes: top.querySelectorAll("*").length, menuNodes: menu ? menu.querySelectorAll("*").length : 0, docNodes: document.querySelectorAll("*").length};
})()`;
const med = a => { const s = [...a].sort((x, y) => x - y); return s[s.length >> 1]; };
const R = {};
for (const [dev, w, h, touch] of [["desktop", 1440, 900, false], ["phone", 390, 844, true]]) {
  for (const [label, url] of [["before", before], ["after", after]]) {
    const runs = [];
    for (let i = 0; i < LOADS; i++) {
      const B = await launch(url, "", {width: w, height: h, tag: "hdrperf"}); await B.viewport(w, h, touch);
      if (touch) await B.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
      await B.cdp("Page.navigate", {url: url + "/?theme=black"}); await B.until("window.COPMODE_READY === true", 30000); await sleep(800);
      await B.ev(`COP.open && copToggle(false), 1`); await sleep(300);
      runs.push(await B.ev(DRAW)); B.close();
    }
    R[dev + label] = {dev, label, draw_ms: +med(runs.map(r => r.draw)).toFixed(3), fcp_ms: Math.round(med(runs.map(r => r.fcp))), header_nodes: runs[0].nodes, menu_nodes_closed: runs[0].menuNodes, doc_nodes: med(runs.map(r => r.docNodes))};
    console.log(JSON.stringify(R[dev + label]));
  }
}
let good = true;
for (const dev of ["desktop", "phone"]) {
  const b = R[dev + "before"], a = R[dev + "after"];
  const slower = a.draw_ms > b.draw_ms * 1.05 + 0.02, heavier = a.header_nodes + a.menu_nodes_closed > b.header_nodes + b.menu_nodes_closed, fcp = a.fcp_ms > b.fcp_ms * 1.10 + 20;
  console.log(`${slower || heavier || fcp ? "FAIL" : "PASS"}  ${dev}: header draw ${b.draw_ms} -> ${a.draw_ms} ms, header nodes ${b.header_nodes} -> ${a.header_nodes} (+${a.menu_nodes_closed} in the closed menu), first paint ${b.fcp_ms} -> ${a.fcp_ms} ms`);
  if (slower || heavier || fcp) good = false;
}
process.exit(good ? 0 : 1);
