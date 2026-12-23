// The reply-box draft functions of the page (bin/tokenbaton-board-web.html), run without a browser: a sent text leaves
// every box and the stored map, a window with an old copy can't write it back, and unsent text stays.   node tests/drafts/unit.mjs
import {readFileSync} from "node:fs";
import vm from "node:vm";
const src = readFileSync(new URL("../../bin/tokenbaton-board-web.html", import.meta.url), "utf8");
const a = src.indexOf("const saveDrafts ="), b = src.indexOf('document.addEventListener("visibilitychange", () => { if (!document.hidden) draftsSync()');
if (a < 0 || b < a) { console.log("FAIL the draft functions are in the page"); process.exit(1); }
const code = src.slice(a, b) + "; globalThis.F = {draftSet, draftDrop, draftSent, draftsSync, get drafts() { return drafts; }}";
let fails = 0; const check = (n, c, i) => { console.log((c ? "ok   " : "FAIL ") + n + (c ? "" : "  " + JSON.stringify(i))); if (!c) fails++; };
function browser() {                        // two windows over one storage; each has one box for %5
  const store = {}, wins = [];
  const win = () => {
    const box = {value: "", style: {}, closest: () => null}, posts = [];
    const c = vm.createContext({CSS: {escape: x => x}, grow() {}, $$: s => s.startsWith(".panel") && s.includes('"%5"') ? [box] : [], bcPost: m => posts.push(m),
      LS: (k, d) => k in store ? JSON.parse(store[k]) : d, localStorage: {setItem: (k, v) => { store[k] = v; }}});
    vm.runInContext(`let drafts = LS("baton.drafts", {});` + code, c);
    const w = {box, posts, F: c.F, type(t) { box.value = t; c.F.draftSet("%5", t); }}; wins.push(w); return w;
  };
  return {win, stored: () => JSON.parse(store["baton.drafts"] || "{}")};
}
{
  const B = browser(), w = B.win(); w.type("sent the report, check it");
  w.F.draftSent("%5", "sent the report, check it", w.box);
  check("sent: the box and the stored draft are empty", w.box.value === "" && B.stored()["%5"] === "", [w.box.value, B.stored()]);
  check("…and the other windows are told", w.posts.some(m => m.t === "sent" && m.key === "%5"), w.posts);
}
{
  const B = browser(), w = B.win(); w.type("half a thought");
  w.F.draftSent("%5", "yes"); w.F.draftSent("%6", "half a thought");
  check("another text sent, or this one to another session: the draft stays", w.box.value === "half a thought" && B.stored()["%5"] === "half a thought", B.stored());
}
{
  const B = browser(), w = B.win(); w.type("check it and then this");
  w.F.draftSent("%5", "check it", w.box);
  check("typed on while it was being sent: only the rest stays", w.box.value === "and then this" && B.stored()["%5"] === "and then this", [w.box.value, B.stored()]);
  w.type("yes, but later"); w.F.draftSent("%5", "yes");
  check("a quick answer that the draft begins with takes nothing from it", w.box.value === "yes, but later", w.box.value);
}
{
  const B = browser(), one = B.win(); one.type("sent once");
  const old = B.win(); old.box.value = "sent once";              // a frozen window: it hears nothing
  one.F.draftSent("%5", "sent once", one.box);
  old.F.draftSet("%7", "for another session");
  check("a window with an old copy doesn't write the sent text back", !B.stored()["%5"] && B.stored()["%7"] === "for another session", B.stored());
  old.F.draftsSync();
  check("…and its box empties when it is back in view", old.box.value === "" && !old.F.drafts["%5"], old.box.value);
  one.F.draftSet("%5", "newer"); old.box.value = "typed here, not saved yet"; old.F.draftsSync();
  check("…but text typed there since stays", old.box.value === "typed here, not saved yet", old.box.value);
}
console.log(fails ? `drafts unit: ${fails} failed` : "drafts unit: all passed"); process.exit(fails ? 1 : 0);
