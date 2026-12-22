// Session names in the headers of narrow tiles: 12 tiles at 1440 and 1920 px, a wide tile, and a session on a phone, each
// compared with the page before the change. Run by tests/tilenames/run.sh on the seeded mock.
//   node tests/tilenames/e2e.mjs <after-url> <before-url>       screenshots come back as SHOTB64 lines (tests/tray/lib.mjs)
import {launch, sleep, checker} from "../tray/lib.mjs";
const [after, before] = process.argv.slice(2);
const {check, ok} = checker();

const HEADS = `[...document.querySelectorAll("#ws > .panel.tile")].filter(p => p.offsetWidth).map(p => {
  const vis = q => { const e = p.querySelector(".ph " + q); return !!e && e.getBoundingClientRect().width > 0; };
  const x = p.querySelector(".tl .x"), h = p.querySelector(".ph").getBoundingClientRect();
  return {w: p.offsetWidth, name: x.textContent, nw: Math.round(x.getBoundingClientRect().width), whole: x.scrollWidth <= x.clientWidth, state: vis(".ms"), dot: vis(".tl .d"),
    btns: ["chat", "popout", "max", "menu", "untile"].filter(a => vis('[data-act="' + a + '"]')),
    inside: [...p.querySelectorAll(".ph > *")].every(e => { const r = e.getBoundingClientRect(); return !r.width || (r.left >= h.left - .5 && r.right <= h.right + .5); })}; })`;
const tiles = (B, n, cop = false) => B.ev(`(() => { closeOv(); if (COP.open !== ${cop}) copToggle(${cop}); ws.mode = "term"; const w = W(); w.layout = "auto"; w.max = null; w.tree = null;
  w.slots = D.sessions.slice(0, ${n}).map(s => ({pin: s.id, cur: s.id})); w.focus = 0; render(true); return w.slots.length; })()`);
const NARROW = ["max", "menu", "untile"], ALL = ["chat", "popout", "max", "menu", "untile"];

async function open(url, tag, w, h, touch) {
  const B = await launch(url, "", {width: w, height: h, mobile: touch, tag: "tilenames"});
  if (touch) await B.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await B.cdp("Emulation.setFocusEmulationEnabled", {enabled: true});
  await B.cdp("Page.navigate", {url: url + "/?theme=black"});
  if (!await B.until("window.COPMODE_READY === true", 30000)) throw new Error(tag + ": the page did not load");
  // a project icon on every tile, as real sessions have (the mock has none): it takes room from the name
  await B.ev(`projIcon = () => '<i class="pic ini" style="--pc:#2f6f5e">S</i>', render(true), 1`);
  await sleep(700);
  return B;
}
// a real mouse click in the middle of what the selector finds; false when something else is on top of it
async function click(B, sel) {
  const at = await B.ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return null; const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    return r.width && e.contains(document.elementFromPoint(x, y)) ? {x, y} : null; })()`);
  if (!at) return false;
  for (const type of ["mousePressed", "mouseReleased"]) await B.cdp("Input.dispatchMouseEvent", {type, ...at, button: "left", clickCount: 1});
  await sleep(250); return true;
}
const T = k => `#ws > .panel.tile[data-slot="${k}"] `;
const speed = B => B.ev(`(() => { const t = []; for (let i = 0; i < 30; i++) { document.querySelector("#ws").style.width = i % 2 ? "99%" : ""; const a = performance.now(); render(); document.body.offsetHeight; t.push(performance.now() - a); }
  document.querySelector("#ws").style.width = ""; render(); t.sort((a, b) => a - b); return +t[15].toFixed(1); })()`);

for (const [w, h, cop] of [[1440, 900, false], [1440, 900, true], [1920, 1080, false], [1920, 1080, true]]) {
  const at = w + (cop ? "-copilot" : "");
  const A = await open(after, "after", w, h), P = await open(before, "before", w, h);
  await tiles(A, 12, cop); await tiles(P, 12, cop); await sleep(500);
  const a = await A.ev(HEADS), p = await P.ev(HEADS);
  console.log(`-- ${at}, 12 tiles ${Math.min(...a.map(x => x.w))}-${Math.max(...a.map(x => x.w))} px wide; names before ${p.map(x => x.nw).join(" ")}, after ${a.map(x => x.nw).join(" ")}`);
  check(`${at}: 12 tiles`, a.length === 12 && p.length === 12, [a.length, p.length]);
  check(`${at}: every name is 90 px wide or shown whole`, a.every(x => x.nw >= 90 || x.whole && x.nw > 0), a);
  check(`${at}: the dot always, the state word from 528 px, chat and pop-out from 360 px`, a.every(x => x.dot && x.state === (x.w >= 528) && x.btns.join() === (x.w < 360 ? NARROW : ALL).join()), a);
  check(`${at}: nothing sticks out of a header`, a.every(x => x.inside), a);
  await A.shot(`after-desktop-${at}-12-tiles`); await P.shot(`before-desktop-${at}-12-tiles`);
  const n = a.findIndex(x => x.w < 360);
  if (n >= 0) {
    // typing: the badge gives way too, the header is blue
    await A.ev(`focusInput(${n}), 1`); await sleep(250);
    const t = (await A.ev(HEADS))[n];
    check(`${at}: the name keeps its room while you type in the tile`, await A.ev(`document.querySelector('${T(n)}').classList.contains("typing")`) && (t.nw >= 90 || t.whole), t);
    // the three buttons and the two menu entries, with a real mouse
    const id = await A.ev(`W().slots[${n}].cur`);
    check(`${at}: ⋯ opens the menu`, await click(A, T(n) + '[data-act="menu"]') && await A.ev(`!!document.querySelector("#mchat") && !!document.querySelector("#mpop")`));
    await A.shot(`after-desktop-${at}-menu`);
    await A.ev(`window.__pop = null, window.__real = popOut, popOut = (v, r) => { window.__pop = {v, r}; }, 1`);
    check(`${at}: pop-out from ⋯, at the tile's place`, await click(A, "#mpop") && await A.ev(`__pop?.v === "session:" + ${JSON.stringify(id)} && __pop.r.w >= 480`), await A.ev(`__pop`));
    await A.ev(`popOut = __real, 1`);
    check(`${at}: maximise works, and a maximised tile has every button`, await click(A, T(n) + '[data-act="max"]') && await A.ev(`W().max === ${n}`) && (await A.ev(HEADS))[0].btns.join() === ALL.join(), await A.ev(HEADS));
    check(`${at}: …its ⋯ has no second chat entry`, await click(A, T(n) + '[data-act="menu"]') && await A.ev(`!document.querySelector("#mchat") && !!document.querySelector("#mpop")`));
    await A.ev(`closeOv(), 1`); await click(A, T(n) + '[data-act="max"]');
    check(`${at}: close works`, await click(A, T(n) + '[data-act="untile"]') && await A.ev(`W().slots.length === 11 && !W().slots.some(s => s.cur === ${JSON.stringify(id)})`));
    await tiles(A, 12, cop); await sleep(300);
    await click(A, T(n) + '[data-act="menu"]');
    check(`${at}: chat from ⋯ opens that session as chat`, await click(A, "#mchat") && await A.until(`ws.mode === "inbox" && W().slots.some(s => s.cur === ${JSON.stringify(id)}) && !document.querySelector("#ov .dlg")`, 3000));
  }
  // two tiles: as before the change
  await tiles(A, 2); await tiles(P, 2); await sleep(400);
  const a2 = await A.ev(HEADS), p2 = await P.ev(HEADS);
  check(`${at}: two wide tiles are as they were`, a2.length === 2 && a2.every(x => x.w >= 528 && x.state) && JSON.stringify(a2) === JSON.stringify(p2), [a2, p2]);
  await tiles(A, 12); await tiles(P, 12); await sleep(300);
  const sp = [], sa = []; for (let i = 0; i < 3; i++) { sp.push(await speed(P)); sa.push(await speed(A)); }
  const med = x => x.sort((q, r) => q - r)[1];
  console.log(`     redraw and layout of 12 tiles: before ${med(sp)} ms, after ${med(sa)} ms`);
  check(`${at}: a redraw is no slower (within 2 ms)`, med(sa) <= med(sp) + 2, [sp, sa]);
  A.close(); P.close();
}

// every width between: the name never loses its room, whatever the tile's size
{
  const A = await open(after, "after", 1440, 900); await tiles(A, 1); await sleep(300);
  const bad = await A.ev(`(() => { const p = document.querySelector("#ws > .panel.tile"), out = []; p.querySelector(".tl .x").textContent = "a-long-session-name-that-is-cut"; p.querySelector(".tl .ms").textContent = "your move · 59m · 1 queued"; p.querySelector(".no").textContent = "12";
    for (let w = 230; w <= 700; w += 2) { p.style.width = w + "px"; const n = p.querySelector(".tl .x").getBoundingClientRect().width; if (n < (w < 238 ? 80 : 90)) out.push([w, Math.round(n)]); } return out; })()`);
  check("230-700 px tiles: the name has at least 90 px (80 under 238)", !bad.length, bad);
  A.close();
}

// a phone, also one narrower than the 360 px a tile needs: the session header is the same, to the pixel
const HEAD = `(() => { const p = document.querySelector("#ws .panel.mob"); if (!p) return null; return [...p.querySelectorAll(".ph, .ph *")].filter(e => !e.closest("svg") && !e.closest(".sub") && !e.matches(".ms")).map(e => { const r = e.getBoundingClientRect(); return [e.className, r.left, r.top, r.width, r.height].join(" "); }); })()`;
for (const w of [390, 340]) {
  const A = await open(after, "after", w, 844, true), P = await open(before, "before", w, 844, true);
  for (const B of [A, P]) { await B.ev(`COP.open && copToggle(false), openMobile("%11"), 1`); await sleep(700); }
  const a = await A.ev(HEAD), p = await P.ev(HEAD);
  check(`phone ${w}: the session header is unchanged`, a && a.length > 5 && JSON.stringify(a) === JSON.stringify(p), [a, p]);
  if (w === 390) { await A.shot("after-phone-390-session"); await P.shot("before-phone-390-session"); }
  await A.ev(`document.querySelector('#ws .panel.mob [data-act="menu"]').click(), 1`); await sleep(200);
  check(`phone ${w}: its ⋯ menu is unchanged`, await A.ev(`!!document.querySelector("#mclose") && !document.querySelector("#mchat")`));
  A.close(); P.close();
}
console.log(ok() ? "\ntilenames: all passed" : "\ntilenames: failed");
process.exit(ok() ? 0 : 1);
