// Before/after numbers for the copilot panel on the seeded fixture (tests/copmode/mock.py): DOM nodes in the panel and
// the time to render it (every block and message rebuilt from scratch, plus the layout it forces), median of 15 runs.
//   node tests/copmode/perf.mjs http://127.0.0.1:7547 [label]      prints one JSON line per device
import {launch, sleep} from "../tray/lib.mjs";
const [base, label = ""] = process.argv.slice(2);
const RUN = `(() => {
  const draw = () => { const t = performance.now();
    const l = document.querySelector("#coplog"); l.innerHTML = "";
    for (const id of ["#copdec", "#coptrack", "#copgoals", "#coptasks", "#copwatches", "#copqs", "#copbar"]) { const e = document.querySelector(id); if (e) { e.innerHTML = ""; e._k = ""; e._h = ""; } }
    copDraw(); copQsDraw(); decDraw(); trackDraw(); goalsDraw(); watchesDraw(); copTasks(); copFoldSync();
    document.querySelector("#cop").offsetHeight; return performance.now() - t; };
  draw(); draw();
  const T = []; for (let i = 0; i < 15; i++) T.push(draw());
  T.sort((a, b) => a - b);
  return {nodes: document.querySelectorAll("#cop *").length, ms: +T[7].toFixed(2), min: +T[0].toFixed(2), logH: document.querySelector("#coplog").offsetHeight, H: innerHeight};
})()`;
for (const [dev, w, h, m] of [["desktop", 1440, 900, false], ["phone", 390, 844, true]]) {
  const B = await launch(base, "", {width: w, height: h, tag: "copperf"}); await B.viewport(w, h, m);
  await B.cdp("Page.navigate", {url: base + "/?theme=black"}); await B.until("window.COPMODE_READY === true", 30000); await sleep(1500);
  console.log(JSON.stringify({label, dev, ...(await B.ev(RUN))})); B.close();
}
process.exit(0);
