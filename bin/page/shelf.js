// A tab's pages on a shelf: report pages, GitHub views and sketches are one thin row of names under the tab bar, not tiles.
// They take none of the tab's 12 places; a click opens one over the tab and Esc puts it back. Sessions are never here. A tab
// is switched over in its menu ("Pages: tiles / shelf"); one that isn't works as it always did. The page
// (bin/tokenbaton-board-web.html, shelfJs) imports this file only once a tab has a shelf (tests/shelf).
//
// t.shelf holds the pages' ids, the newest first; what they show is in ws.panels, as for a tile. It is part of the tab, so it
// is shared between devices like its tiles. t.shelfWas is the arrangement from before, for the way back. Which page is open
// over a tab is this window's alone. A phone has no row: its list shows a tab's pages, these too (tabPages).
const TAKES = /^@(web|gh|sketch):/, takes = id => TAKES.test(id);
globalThis.batonShelf = (t, id) => !!t.shelf && takes(id);                         // tabFits: a shelf has room, however full the tab
const uniq = l => [...new Set(l)], slot = id => ({pin: id, cur: id});

const css = document.createElement("style");
css.textContent = `
.shelf{border-top:0;border-bottom:1px solid var(--line2)}
.shelf [data-sh]{display:flex;align-items:center;gap:5px;min-width:0;height:100%} .shelf i{flex:none;font-style:normal;font-size:8px;color:var(--idle)}
.shelf [data-shx]{flex:none;width:22px;height:100%;color:var(--faint)} .shelf [data-shx]:hover{color:var(--text)}
.shelf button:focus-visible{outline:1px solid var(--hl);outline-offset:-1px}
.mainc{position:relative} .ws[inert]{isolation:isolate}
.mainc>.panel.shov{position:absolute;z-index:3;outline:0;box-shadow:0 0 0 4px var(--bg);animation:shov .14s ease-out} .mainc>.panel.shov.hidden{display:none}
.shov .no,.shov [data-pact="max"]{display:none}
@keyframes shov{from{opacity:0}}
@media (prefers-reduced-motion:reduce){.mainc>.panel.shov{animation:none}}`;
document.head.append(css);

// ── the row ──
const bar = document.createElement("nav");
bar.className = "subtabs tabmore shelf hidden"; bar.setAttribute("aria-label", "Pages of this tab");
$("#tabs").after(bar);
const changed = sp => (sp?.v || 0) > (sp?.seen || 0);
function drawBar(t) {
  const ids = t ? t.shelf : [];
  bar.classList.toggle("hidden", !ids.length);
  setHtml(bar, `<span class="sbl">Pages</span>` + ids.map(id => {
    const sp = ptSpec(id), n = esc(ptTitle(id)), on = at?.id === id && at.tab === t.id, upd = changed(sp);
    return `<span class="sub pg ${on ? "on" : ""}"><button data-sh="${esc(id)}" aria-pressed="${on}" title="${n}${upd ? " · changed" : ""} · click: ${on ? "put it back" : "open it over the tab"}" aria-label="${n}${upd ? ", changed" : ""}">${PG_ICON[sp.kind]} <span>${n}</span>${upd ? "<i>●</i>" : ""}</button>`
      + `<button data-shx="${esc(id)}" title="Close this page" aria-label="Close ${n}">✕</button></span>`;
  }).join(""));
}
bar.addEventListener("mousedown", e => e.preventDefault());                        // the focus stays where it is: Esc gives it back to that terminal
bar.addEventListener("click", e => {
  const b = e.target.closest("button"), t = curTab(); if (!b || e.detail > 1) return;   // not a double-click's second: it would put the page back
  if (b.dataset.shx) return drop(t, b.dataset.shx);
  const id = b.dataset.sh;
  if (popdId(id)) popFocus(popViewOf(id)); else at?.id === id ? putBack() : open(t, id);
});
bar.addEventListener("wheel", e => { if (Math.abs(e.deltaY) > Math.abs(e.deltaX) && bar.scrollWidth > bar.clientWidth) { bar.scrollLeft += e.deltaY; e.preventDefault(); } }, {passive: false});
const ownKeys = e => { if ((e.key === "Enter" || e.key === " ") && !e.altKey && !e.ctrlKey && !e.metaKey) e.stopPropagation(); };   // presses the button; the page's own Enter goes to the terminal
bar.addEventListener("keydown", ownKeys);

// ── the page over the tab ── one element, over #ws and not in it, so no redraw of the tiles touches it. A web page put back
// stays loaded until another one opens: back to it, it is where you left it
let at = null, from = null;                    // at: {tab, id}, open now, or as soon as that tab is on screen
const el = document.createElement("section");
el.className = "panel ptile shov hidden"; el.tabIndex = -1; el.setAttribute("role", "dialog");
const shown = () => !el.classList.contains("hidden");
const fit = () => Object.assign(el.style, {left: ws_.offsetLeft + 4 + "px", top: ws_.offsetTop + 4 + "px", width: ws_.offsetWidth - 8 + "px", height: ws_.offsetHeight - 8 + "px"});
function empty() { el.innerHTML = ""; el.dataset.key = ""; el.remove(); }
function show() {                              // the open page, drawn or brought up to date
  const {id} = at, sp = ptSpec(id), fresh = !shown();
  if (fresh) { if (!el.isConnected) $(".mainc").append(el); from = document.activeElement; }
  if ((fresh || el.dataset.key !== id) && changed(sp)) { sp.seen = sp.v; el.dataset.key = ""; saveWs(); page.renderTabs(); }   // changed since: loaded again, and its tab's dot goes
  const other = el.dataset.key !== id;
  el.classList.remove("hidden"); fit(); ws_.inert = true;
  ptPatch(el, slot(id), -1);
  if (other) {
    $(".ph", el).draggable = false; el.setAttribute("aria-label", ptTitle(id));
    const x = $('[data-pact="untile"]', el); x.title = "Put it back on the shelf (Esc)"; x.setAttribute("aria-label", "Put it back on the shelf");
  }
  if (fresh || other) el.focus({preventScroll: true});
  const f = SKF.by.get(id); if (f) { sketchEsc(f); if (!f._shelf) { f._shelf = true; f.addEventListener("load", () => sketchEsc(f)); } }
  skfSoon();
}
function sketchEsc(f) {                        // Esc typed in a sketch's frame; while you edit it, Esc is the drawing's
  const w = f.contentWindow; if (!w || w._shelf) return; w._shelf = true;
  w.addEventListener("keydown", e => { if (e.key === "Escape" && shown() && at.id === f._id && !PT.edit[f._id]) putBack(); }, true);
}
function hide() {
  at = null; if (!shown()) return;
  el.classList.add("hidden"); ws_.inert = false;
  if (!el.dataset.key.startsWith("@web:")) empty();
  skfSoon();
}
function open(t, id) { at = {tab: t.id, id}; renderTabs(); }
function putBack() { const f = from; hide(); renderTabs(); if (f?.isConnected) f.focus({preventScroll: true}); }
function drop(t, id) {                         // ✕ in the row: the page is closed, as a tile's ✕ does
  if (at?.id === id) putBack();
  t.shelf = t.shelf.filter(x => x !== id); ptGc(); saveWs(); render();
}
el.addEventListener("click", e => ptClick(e, el));
el.addEventListener("keydown", ownKeys);
el.addEventListener("change", e => {           // a sketch's version picker, as in its tile
  const sel = e.target.closest(".ptsel"); if (!sel) return;
  const id = el.dataset.key, vs = PT.sk[id]?.cur?.versions || [], v = +sel.value;
  skTileLoad(id, v === vs[vs.length - 1]?.v ? 0 : v);
});
new ResizeObserver(() => { if (shown()) { fit(); skfSoon(); } }).observe(ws_);
const above = () => $("#ov").innerHTML || $("#drawer").innerHTML || HM.open;       // something over the page: Esc is for that first
addEventListener("keydown", e => {
  if (!shown() || above()) return;
  if (e.key === "Escape" && !e.target.closest?.("#cop, #skp, #q")) { e.preventDefault(); e.stopPropagation(); putBack(); }
  else if (e.altKey && /^[mer]$/i.test(altKey(e))) { hide(); renderTabs(); }        // maximise, equal sizes, re-tile: for the tiles under it
}, true);
addEventListener("message", e => {             // Esc typed inside a report (REPORT_GH_JS)
  if (shown() && e.data?.src === "baton-report" && e.data.t === "esc" && e.source === $("iframe", el)?.contentWindow) putBack();
});

// ── pages into the shelf, and back ──
function take(t) {                             // whatever put a page among the tiles, or left one waiting for a tile: it goes on the shelf
  const got = [...waits(t).map(sp => waitTile(sp).pin), ...[...t.slots.map(sl => sl.pin), ...(t.extra || [])].filter(takes)];
  if (got.length) {
    if (t.layout === "auto") got.forEach(id => tabDrop(t, id)); else for (const sl of t.slots) if (got.includes(sl.pin)) sl.pin = sl.cur = null;
    if (t.extra) t.extra = t.extra.filter(id => !takes(id));
  }
  const now = uniq([...got, ...t.shelf]).filter(ptSpec);
  if (got.length || now.length !== t.shelf.length) { t.shelf = now; saveWs(); }
}
// Tiles again: the old arrangement, as far as it is still there. Pages that then find no room wait for a tile, as they do
// in any full tab; a session you put in a tab yourself is never pushed out. False: no room for a GitHub view or a sketch,
// which can't wait
function giveBack(t) {
  const smart = t.kind && t.kind !== "manual", was = t.shelfWas?.p || [], pins = t.slots.map(sl => sl.pin), web = id => id.startsWith("@web:");
  const pages = [...t.shelf].sort((a, b) => web(a) - web(b)), focus = pins[t.focus]; let slots, wait, extra = [];
  if (t.layout === "auto") {
    const have = new Set([...pins, ...pages]), old = was.filter(id => have.has(id));
    const first = smart ? uniq([...old, ...pages.filter(id => !web(id)), ...pins, ...pages]) : uniq([...pins, ...pages.filter(id => !web(id)), ...old, ...pages]);
    const tiles = new Set(first.slice(0, MAX_TILES));
    slots = uniq([...old, ...first]).filter(id => tiles.has(id)).map(slot); wait = pages.filter(id => !tiles.has(id));
  } else {
    slots = t.slots.map(sl => ({...sl})); wait = [];
    for (const id of pages) {
      let k = was.indexOf(id); if (!slots[k] || isPt(slots[k].pin)) k = slots.findIndex(sl => !sl.pin);
      if (k < 0 && smart && !web(id)) k = slots.findLastIndex(sl => !isPt(sl.pin));
      if (k < 0) { smart ? wait.push(id) : extra.push(id); continue; }
      if (slots[k].pin && !smart) extra.push(slots[k].pin);                          // stays in the tab, out of the panes
      slots[k] = slot(id);
    }
  }
  if (!wait.every(web)) { toast(`${t.name} has no tile free for ${ptTitle(wait.find(id => !web(id)))}: close a tile first`, true); return false; }
  for (const id of pages) if (!web(id) && ptSpec(id).v) ptSpec(id).seen = ptSpec(id).v;
  t.slots = slots; t.focus = Math.max(0, slots.findIndex(sl => sl.pin === focus)); t.max = null;
  if (extra.length) t.extra = uniq([...(t.extra || []), ...extra]);
  if (t.custom && t.shelfWas?.t) t.tree = t.shelfWas.t;                              // tsync takes out and adds what changed since
  delete t.shelf; delete t.shelfWas;
  for (const id of wait) waitAdd(t, ptSpec(id));
  ptGc(); return true;
}
export function toggle(id) {                   // "Pages: tiles / shelf" in the tab's menu
  const t = tabById(id); if (!t) return;
  if (t.shelf) { take(t); if (!giveBack(t)) return; toast(`${t.name}: pages are tiles again`); }
  else {
    t.shelfWas = {p: t.slots.map(sl => sl.pin), ...(t.custom && t.tree ? {t: structuredClone(t.tree)} : {})};
    t.shelf = []; take(t); toast(`${t.name}: pages go on the shelf under the tabs`);
  }
  saveWs(); render(true);
}

// ── the page's functions, wrapped ── each goes straight to the original unless the tab has a shelf, or a page is open
const page = {renderTabs, ptOpen, untile, focusInput, skShow, skArrived, ptToBoard};
renderTabs = () => {                           // part of every render, before the tiles are assigned
  for (const t of ws.tabs) if (t.shelf) take(t);
  page.renderTabs();
  const c = curTab(), t = ws.mode === "term" && !phone() && c.shelf && (POP || !POPLIVE.has("tab:" + c.id)) ? c : null;
  if (at && t?.id === at.tab) { if (!t.shelf.includes(at.id) || popdId(at.id)) hide(); }
  else if (at && shown()) { const next = el.dataset.key !== at.id ? at : null; hide(); at = next; }     // another tab or view: put back; one just opened for another tab waits for it
  if (at && t?.id === at.tab) show();
  if (el.dataset.key && !shown() && !ptHolders(el.dataset.key).length) empty();
  drawBar(t);
};
ptOpen = (kind, target, o = {}) => {
  const K = PT.kinds[kind], t = o.tabObj || (o.tab ? tabByName(o.tab) : curTab());
  if (!K || !t?.shelf || !takes("@" + kind + ":")) return page.ptOpen(kind, target, o);
  const id = "@" + kind + ":" + K.key(target);
  (ws.panels ||= {})[id] = Object.assign({kind, target, ...(o.init || {})}, ptSpec(id) || {}, o.set || {});
  waitDrop(id); if (!ptIn(t).includes(id)) t.shelf = [id, ...t.shelf];
  if (o.focus !== false) { if (!phone()) at = {tab: t.id, id}; else if (kind === "web") webSheet(target, ptTitle(id)); }
  saveWs(); if (ws.mode === "term" && t === curTab()) render(); else renderTabs();
  return {id, tab: t};
};
untile = i => shown() ? putBack() : page.untile(i);                                // Alt+X, ✕ and Jump's "close the focused tile": what is on screen is the page
focusInput = i => { if (shown()) { hide(); renderTabs(); } page.focusInput(i); };  // a tile was chosen (Alt+1…9, the list, Jump): it is what you want to see
const shelfOf = id => [curTab(), ...ws.tabs].find(t => t.shelf?.includes(id));
skShow = sid => {
  const id = "@sketch:" + sid, t = !SK.open && skTileOn() && shelfOf(id); if (!t) return page.skShow(sid);
  at = {tab: t.id, id}; t === curTab() ? renderTabs() : switchTab(t.id);
};
skArrived = ev => {                            // redrawn while on a shelf: its dot, unless you are looking at it
  const id = "@sketch:" + ev?.id, had = !!shelfOf(id); page.skArrived(ev);
  if (!had || !ev.v) return;
  const sp = ptSpec(id); sp.v = ev.v; if (shown() && at?.id === id) sp.seen = ev.v;
  saveWs(); renderTabs();
};
ptToBoard = id => { const t = curTab(); hide(); page.ptToBoard(id); if (t.shelf && t !== curTab()) { t.shelf = t.shelf.filter(x => x !== id); saveWs(); renderTabs(); } };
$("#tabs").addEventListener("drop", e => {     // a page's tile dropped on a full tab with a shelf: there is room for it
  const to = tabById(e.target.closest(".tab")?.dataset.tab), src = curTab(), id = drag && (drag.id || src.slots[drag.from]?.pin);
  if (!to?.shelf || to === src || to.kind !== "manual" || !id || !takes(id) || to.slots.length < MAX_TILES) return;
  e.preventDefault(); e.stopImmediatePropagation(); drag = null; $$(".tab").forEach(x => x.classList.remove("drop"));
  if (src.kind !== "manual") (src.hidden ??= []).push(id);
  tabDrop(src, id); to.shelf = uniq([id, ...to.shelf]); saveWs(); toast("Moved to " + to.name); render(true);
}, true);
if (booted) render();
