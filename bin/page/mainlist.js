// "Main + list": one more layout for a tab of terminals. The focused session is large; the others are a narrow column with
// their name, state and last line, and a click on one swaps it in. An opt-in setting of this device, off by default
// (More menu, Layout). The page (bin/tokenbaton-board-web.html, mainList) imports this file only when the setting is on, or
// when it is switched on there; so with it off, nothing below exists and the page is as it was (tests/mainstack).
//
// The tab stays an auto-tile tab with its tiles, their order and their sizes untouched. The layout is one flag on it
// (tab.main) and the focused tile (tab.focus) is the main one, so everything that moves the focus swaps: Alt+1…9, the
// session list, Jump, a notification. Back to auto-tile only drops the flag, and the old arrangement is there again.
// The page's own functions are wrapped here; each wrapper goes straight to the original unless this layout is on screen.
const KEY = "baton.mainlist";
let on = LS(KEY, false) === true, shown = null, scroll = 0;

const el = document.createElement("nav");
el.className = "mlist"; el.setAttribute("aria-label", "Other sessions of this tab");
const css = document.createElement("style");
css.textContent = `
.mlist{position:absolute;overflow-y:auto;overflow-x:hidden;border:1px solid var(--line2);background:var(--panel);scrollbar-width:thin}
.mlist button{display:grid;grid-template-columns:14px 8px minmax(0,1fr) auto;column-gap:8px;align-items:center;width:100%;padding:7px 10px;text-align:left;border-bottom:1px solid var(--line)}
.mlist button:hover{background:var(--hover)} .mlist button:focus-visible{outline:1px solid var(--hl);outline-offset:-1px}
.mlist .n{font:11px var(--mono);color:var(--faint)} .mlist .d{box-shadow:none}
.mlist b{font-size:13px;font-weight:600;color:var(--text)} .mlist b,.mlist p{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mlist small{font-size:11.5px;color:var(--dim)} .mlist .ask small{color:var(--ask)}
.mlist p{grid-column:3/5;margin:0;min-height:18px;font-size:12px;line-height:18px;color:var(--dim)}
@media (pointer:coarse){.mlist button{min-height:52px}}
#layouts:has([data-lay="main"]) .lay{width:25px}`;                                 // one button more, still one row
document.head.append(css);

const can = () => on && ws.mode === "term" && !phone() && !POP?.tab;            // where the layout is offered
const chosen = () => can() && isAuto() && !!W().main;
const live = () => { const w = W(); return chosen() && w.slots.length > 1 && !w.slots[w.max ?? -1] && !!w.tree; };   // on screen: not maximised, and with something to list
const mainAt = w => Math.max(0, Math.min(w.focus || 0, w.slots.length - 1));
const listWidth = W_ => Math.round(Math.max(180, Math.min(300, W_ * .28)));

function rowHtml(id, i) {
  const s = byId(id), sp = !s && isPt(id) ? ptSpec(id) : null;
  const name = s ? nm(s) : sp ? ptTitle(id) : "closed", out = popdId(id);
  const state = out ? "own window" : s ? TAG[s.state] || s.state : sp ? (sp.kind === "web" ? "page" : sp.kind) : "";
  const last = (s ? s.tbprompt || wlSummary(s) : sp?.kind === "web" ? sp.src || sp.target : "").slice(0, 200);
  // a working session's dot stands still, as in the line under the tiles: .job has its colour without the pulse
  const dot = s ? `<i class="d ${s.state === "busy" ? "job" : s.state}"></i>` : `<i></i>`;
  return `<button data-id="${esc(id)}" class="${s ? s.state : "page"}" title="${esc(name)} · ${esc(state)} · click: make it the large one" aria-label="${esc(name)}, ${esc(state)}">`
    + `<span class="n">${i + 1}</span>${dot}<b>${esc(name)}</b><small>${esc(state)}</small><p>${esc(last)}</p></button>`;
}
function drop() { shown = null; if (el.isConnected) el.remove(); }
function draw() {
  const box = $("#ws"), w = W(), k = mainAt(w), id = w.slots[k].pin, [W_, H_] = wsBox(), lw = listWidth(W_), mw = W_ - lw - TGAP;
  for (const p of $$(":scope > .panel", box)) {
    if ((p.dataset.key || "").replace(/^⧉/, "") !== id) { p.style.display = "none"; continue; }
    Object.assign(p.style, {display: "", left: "4px", top: "4px", width: mw + "px", height: H_ + "px"});
  }
  $$(":scope > .tdiv", box).forEach(g => g.remove()); box._divs = [];
  Object.assign(el.style, {left: 4 + mw + TGAP + "px", top: "4px", width: lw + "px", height: H_ + "px"});
  setHtml(el, w.slots.map((sl, i) => i === k ? "" : rowHtml(sl.pin, i)).join(""));
  if (el.parentNode !== box) { box.append(el); el.scrollTop = scroll; }
  if (shown !== id) { shown = id; setTimeout(redrawAll, 30); }                    // as Maximise does: the terminal takes its new size
  skfSync();
}
el.addEventListener("scroll", () => { if (el.isConnected) scroll = el.scrollTop; }, {passive: true});
el.addEventListener("keydown", e => { if ((e.key === "Enter" || e.key === " ") && !e.altKey && !e.ctrlKey && !e.metaKey) e.stopPropagation(); });   // presses the row; the page's own Enter goes to the terminal
el.addEventListener("click", e => {
  const id = e.target.closest("button")?.dataset.id; if (!id || e.detail > 1) return;      // not a double-click's second: another row is there by then
  if (!POP && popdId(id)) { popFocus(popViewOf(id)); return; }
  const w = W(), k = w.slots.findIndex(sl => sl.pin === id); if (k < 0) return;
  w.focus = k; saveWs(); renderSoon(false, () => setTimeout(() => focusInput(k), 30));
});

// ── the page's functions, wrapped ──
const page = {layoutTree, renderWs, setLayout, hmFill, equalize, retile, dropZone, dropTile, syWants};
layoutTree = () => { if (live()) return draw(); drop(); page.layoutTree(); };
renderWs = full => { page.renderWs(full); if (!live()) drop(); };                   // an emptied tab, or a fixed layout: no tree is laid out
setLayout = k => {
  const w = W();
  if (k === "main") {
    if (!can() || w.main && isAuto()) return;
    if (!isAuto()) page.setLayout("auto");                                          // from a fixed layout: its sessions become tiles first
    w.main = true; w.max = null; saveWs(); render(true); return;
  }
  const was = chosen(); delete w.main;
  if (was && k === "auto") { w.max = null; saveWs(); render(true); setTimeout(redrawAll, 30); return; }   // the tiles as they were; auto-tile itself would build them again
  page.setLayout(k);
};
const sizes = f => () => chosen() ? toast("Tile sizes are for auto-tile. This tab shows main + list") : f();
equalize = sizes(page.equalize); retile = sizes(page.retile);                       // they would change the arrangement that is kept
dropZone = e => {                                                                   // dropped anywhere here, a session becomes the large one
  if (!live()) return page.dropZone(e);
  const [W_, H_] = wsBox(); return {target: W().slots[mainAt(W())].pin, side: "swap", box: {x: 4, y: 4, w: W_ - listWidth(W_) - TGAP, h: H_}};
};
syWants = () => {                                                                   // the listed sessions' text, for their last lines
  const g = page.syWants(); if (!live()) return g;
  return [...new Set([...g, ...W().slots.filter(sl => /^%\d+$/.test(sl.pin)).map(sl => "p:" + sl.pin)])].sort();
};
dropTile = (z, id) => live() ? place(id) : page.dropTile(z, id);
hmFill = (...a) => {
  page.hmFill(...a);
  const box = $("#layouts"), auto = $('[data-lay="auto"]', box), row = $('[data-hm="mainlist"]'), c = chosen();
  setText($("small", row), on ? "on" : "off"); row.setAttribute("aria-checked", on);
  let b = $('[data-lay="main"]', box);
  if (can() && !b) {
    auto.insertAdjacentHTML("afterend", `<button class="lay" data-lay="main" title="Main + list: the focused session is large, the others are a list beside it" aria-label="Main + list">`
      + `<svg viewBox="0 0 16 12"><rect width="10.5" height="12" rx="1.2" fill="currentColor"/><rect x="12" width="4" height="3" rx="1" fill="currentColor"/><rect x="12" y="4.5" width="4" height="3" rx="1" fill="currentColor"/><rect x="12" y="9" width="4" height="3" rx="1" fill="currentColor"/></svg></button>`);
    b = $('[data-lay="main"]', box);
  } else if (!can() && b) { b.remove(); b = null; }
  b?.classList.toggle("on", c); auto.classList.toggle("on", isAuto() && !c);
  $$(".laysep, [data-tact]", box).forEach(x => x.classList.toggle("hidden", c));
};

export function toggle() {                    // the setting, in the More menu; a tab keeps its flag, unused while it is off
  on = !on; on ? localStorage.setItem(KEY, "true") : localStorage.removeItem(KEY);
  if (HM.open) hmFill();
  render(true); setTimeout(redrawAll, 30);
}
if (on && booted) render(true);
