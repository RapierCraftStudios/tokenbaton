// Copilot chat items, per turn: what each reply carries, how tall it is, and what the Decisions tray repeats.
// Runs on the seeded copmode mock (tests/copmode/mock.py). Screenshots go out as SHOTB64 lines (tests/tray/shots.sh decodes).
//   node tests/copcards/audit.mjs http://127.0.0.1:7547 [prefix]
import {launch, sleep} from "../tray/lib.mjs";
const [base, pre = "before"] = process.argv.slice(2);
const AUDIT = `(() => {
  const log = document.querySelector("#coplog"), turns = [];
  [...log.children].forEach((n, i) => { if (!n.classList.contains("ai")) return;
    const q = s => n.querySelectorAll(s).length, h = s => [...n.querySelectorAll(s)].reduce((a, e) => a + e.offsetHeight, 0);
    const t = {i, h: n.offsetHeight, text: n.querySelector(".ctext")?.offsetHeight || 0,
      pending: q(".card:not(.spent):not(.dq .card)"), folded: q(".card.fold"), spentOpen: q(".card.spent:not(.fold)"), askOpen: q(".dq:not(.done):not(.locked)"), askDone: q(".dq.done,.dq.locked"),
      notes: q(".cmemn") + q(".cnotes"), labels: q(".clab"), labPx: h(".clabs") + h(".cnotes"), all: q(".cacts.all"), itemPx: h(".card:not(.dq .card)") + h(".dq") + h(".cmemn") + h(".cacts.all")};
    t.items = t.labels + t.pending + t.folded + t.spentOpen + t.askOpen + t.askDone + t.notes; if (t.items) turns.push(t); });
  const tray = [...document.querySelectorAll("#copdec .deci, #decsheetb .deci")].map(x => x.dataset.kind);
  return {turns, logH: log.scrollHeight, viewH: log.clientHeight, tray: D.decisions ? D.decisions.items.map(x => x.kind) : tray,
    dupCards: [...log.querySelectorAll(".card:not(.spent):not(.dq .card)")].length, dupAsks: [...log.querySelectorAll(".dq:not(.done)")].length};
})()`;
const B = await launch(base, "", {width: 1440, height: 900, tag: "copcards"});
await B.cdp("Page.addScriptToEvaluateOnNewDocument", {source: "window.__errs = []; addEventListener('error', e => __errs.push(String(e.message)))"});
const ready = async () => { await B.cdp("Page.navigate", {url: base + "/?theme=black"}); await B.until("window.COPMODE_READY === true", 30000, 150); await sleep(800); };
for (const [dev, w, h, ph] of [["desktop", 1440, 900, false], ["phone", 390, 844, true]]) {
  await B.viewport(w, h, ph); await B.cdp("Emulation.setTouchEmulationEnabled", ph ? {enabled: true, maxTouchPoints: 5} : {enabled: false});
  await ready();
  console.log("AUDIT " + dev + " " + JSON.stringify(await B.ev(AUDIT)));
  console.log("ERRORS " + dev + " " + JSON.stringify(await B.ev("window.__errs")));
  await B.shot(`${pre}-${dev}-end`);
  if (!ph) { await B.ev(`WAIT.open = true, DEC.v++, decDraw(), 1`); await sleep(400); await B.shot(`${pre}-${dev}-tray`); await B.ev(`WAIT.open = false, DEC.v++, decDraw(), 1`); }
  for (const f of [0.25, 0.5, 0.75]) { await B.ev(`(l => (l.scrollTop = (l.scrollHeight - l.clientHeight) * ${f}, 1))(document.querySelector("#coplog"))`); await sleep(300); await B.shot(`${pre}-${dev}-scroll${f * 100}`); }
  if (ph) { await B.ev(`document.querySelector('[data-sheet="dec"]')?.click()`); await sleep(500); await B.shot(`${pre}-${dev}-sheet`); await B.ev(`typeof decSheet === "function" && decSheet(false)`); }
  // a label's jump to the tray (after only): the first open label, tapped
  if (await B.ev(`!!document.querySelector("#coplog .clab.open")`)) {
    await B.ev(`(l => (l.scrollTop = l.scrollHeight, 1))(document.querySelector("#coplog"))`); await sleep(200);
    await B.ev(`[...document.querySelectorAll("#coplog .clab.open")].pop().click()`); await sleep(400); await B.shot(`${pre}-${dev}-jump`);
  }
}
B.close(); process.exit(0);
