// Screenshots of the copilot-mode mock (tests/copmode/mock.py) in headless Chromium over CDP (tests/tray/lib.mjs):
// the current panel and the two directions, desktop 1440 and phone 390 (touch), dark and light. Also prints the audit
// metrics of the current panel (distinct type sizes, weights, radii, button heights, colours) as JSON.
//   node tests/copmode/shots.mjs http://127.0.0.1:7547 <outdir> [only=current|a|b]
import {mkdirSync, writeFileSync} from "node:fs";
import {launch, sleep} from "../tray/lib.mjs";

const [base, out = "shots", only = ""] = process.argv.slice(2);
mkdirSync(out, {recursive: true});
let B = null;
const fresh = async () => { if (B) B.close(); B = await launch(base, "", {width: 1440, height: 900, tag: "copmode"}); };   // a new browser per view: no state carried over
const save = async (name, clip) => { const {data} = await B.cdp("Page.captureScreenshot", Object.assign({format: "png"}, clip ? {clip: {...clip, scale: 1}} : {}));
  writeFileSync(`${out}/${name}.png`, Buffer.from(data, "base64")); console.log("shot", name); };
const view = async (w, h, phone) => { go.vp = [w, h, phone]; if (!B) return; await B.viewport(w, h, phone); await B.cdp("Emulation.setTouchEmulationEnabled", phone ? {enabled: true, maxTouchPoints: 5} : {enabled: false}); };
const go = async (path, ready) => { if (!go.keep) { const vp = go.vp; await fresh(); if (vp) await view(...vp); } await B.cdp("Page.navigate", {url: base + path}); await B.until(ready, 30000, 150); await sleep(700); };

const METRICS = `(() => {
  const root = document.querySelector("#cop"), S = {size: {}, weight: {}, radius: {}, btnh: {}, color: {}, bg: {}, border: {}, shadow: 0, upper: 0, glyphs: new Set()};
  const inc = (m, k) => { m[k] = (m[k] || 0) + 1; };
  for (const el of root.querySelectorAll("*")) {
    const cs = getComputedStyle(el); if (cs.display === "none" || !el.getClientRects().length) continue;
    const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (own) { inc(S.size, cs.fontSize); inc(S.weight, cs.fontWeight); inc(S.color, cs.color); if (cs.textTransform === "uppercase") S.upper++;
      for (const ch of el.textContent) if (/[\\u2190-\\u2BFF\\u2600-\\u27BF\\u25A0-\\u25FF\\u2700-\\u27BF]/.test(ch)) S.glyphs.add(ch); }
    if (cs.borderTopLeftRadius !== "0px") inc(S.radius, cs.borderTopLeftRadius);
    if (cs.backgroundColor !== "rgba(0, 0, 0, 0)") inc(S.bg, cs.backgroundColor);
    if (cs.borderTopWidth !== "0px" && cs.borderTopStyle !== "none") inc(S.border, cs.borderTopColor + " " + cs.borderTopWidth + " " + cs.borderTopStyle);
    if (cs.borderLeftWidth !== cs.borderTopWidth && cs.borderLeftStyle !== "none") inc(S.border, "left " + cs.borderLeftColor + " " + cs.borderLeftWidth);
    if (cs.boxShadow !== "none") S.shadow++;
    if (el.tagName === "BUTTON") inc(S.btnh, Math.round(el.getBoundingClientRect().height) + "px");
  }
  S.glyphs = [...S.glyphs].join(" ");
  const n = s => document.querySelectorAll(s).length;
  S.counts = {cards: n("#cop .card"), asks: n("#cop .dq"), tray: n("#cop .deci"), trackers: n("#cop .tk"), tasks: n("#coptasks .tr"), watches: n("#copwatches .tr"), goals: n("#cop .gl"),
    sections: [...document.querySelectorAll("#coptop .cblk")].filter(e => e.offsetHeight).length, buttons: n("#cop button"),
    topH: document.querySelector("#coptop")?.offsetHeight, logH: document.querySelector("#coplog")?.offsetHeight, panelH: root.offsetHeight};
  return S;
})()`;

const PRE = process.env.PREFIX || "current";      // "after": the shipped panel, beside the before shots
if (!only || only === "current") {
  for (const theme of ["black", "light"]) {
    await view(1440, 900, false);
    await go(`/?theme=${theme}`, "window.COPMODE_READY === true");
    await save(`${PRE}-desktop-${theme}`);
    if (theme === "black") console.log("METRICS " + JSON.stringify(await B.ev(METRICS)));
    if (await B.ev(`typeof WAIT === "object"`)) {   // copilot mode: the queue, then the status, opened
      await B.ev(`WAIT.open = true, DEC.v++, decDraw(), 1`); await sleep(400); await save(`${PRE}-desktop-${theme}-queue`);
      await B.ev(`WAIT.open = false, WAIT.stat = true, DEC.v++, decDraw(), statDraw(), copWaitSync(), 1`); await sleep(400); await save(`${PRE}-desktop-${theme}-status`);
      await B.ev(`WAIT.stat = false, statDraw(), copWaitSync(), 1`); await sleep(200);
    }
    // the whole copilot column at once: a tall window, the panel's own scroller laid flat
    await view(1440, 4200, false); await sleep(500);
    await B.ev(`(() => { const l = document.querySelector("#coplog"); l.style.flex = "none"; l.style.height = "auto"; l.style.overflow = "visible"; return 1; })()`); await sleep(300);
    const h = await B.ev(`Math.ceil(document.querySelector("#cop").scrollHeight)`), x = await B.ev(`Math.floor(document.querySelector("#cop").getBoundingClientRect().left)`);
    await view(1440, Math.min(h + 60, 8000), false); await sleep(400);
    await save(`${PRE}-desktop-${theme}-full`, {x, y: 0, width: 1440 - x, height: Math.min(h + 50, 8000)});
    await view(390, 844, true);
    await go(`/?theme=${theme}`, "window.COPMODE_READY === true");
    await save(`${PRE}-phone-${theme}`);
    if (theme === "black") {
      console.log("METRICS_PHONE " + JSON.stringify(await B.ev(METRICS)));
      await B.ev(`document.querySelector("#coplog").scrollTop = 0`); await sleep(200); await save(`${PRE}-phone-${theme}-top`);
      await B.ev(`document.querySelector('[data-sheet="dec"]')?.click()`); await sleep(500); await save(`${PRE}-phone-${theme}-decisions`);
      await B.ev(`decSheet(false); (document.querySelector('[data-sheet="track"]') || document.querySelector('[data-sheet="status"]'))?.click()`); await sleep(500); await save(`${PRE}-phone-${theme}-trackers`);
    }
  }
}
for (const d of ["a", "b"]) {
  if (only && only !== d) continue;
  for (const theme of ["dark", "light"]) {
    for (const [dev, w, h, phone] of [["desktop", 1440, 900, false], ["phone", 390, 844, true]]) {
      await view(w, h, phone);
      await go(`/__copmode/${d}.html?theme=${theme}`, "window.CM_READY === true");
      await save(`${d}-${dev}-${theme}`);
      if (theme !== "dark") continue;
      const extra = await B.ev(`(window.CM_SHOTS || []).map(s => s.phone === ${phone} ? s.name : "")`) || [];
      for (const [i, name] of extra.entries()) { if (!name) continue; await B.ev(`window.CM_SHOTS[${i}].run()`); await sleep(500); await save(`${d}-${dev}-${theme}-${name}`); }
    }
  }
}
B.close();
process.exit(0);
