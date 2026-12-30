// The menu of a tab (right-click), a session dropped on a tab that takes in a group (regroup), and the More menu's switch for the opt-in "Main + list" layout. A module that uses the page's
// globals; the page (bin/tokenbaton-board-web.html, menusJs) imports it once it has started, a phone as you reach for the More menu.
export const mainList = () => import("/page/mainlist.js").catch(e => toast("Main + list didn't load: " + e.message, true));
$("#hmenu .hmlay").insertAdjacentHTML("beforeend", `<button class="hmi" data-hm="mainlist" role="menuitemcheckbox" aria-checked="false" style="margin:0 -10px -8px;width:auto;align-self:stretch"><span>Main + list layout</span><small>off</small></button>`);
$('[data-hm="mainlist"]').addEventListener("click", () => mainList().then(m => m?.toggle()));
$("#hmenu").insertAdjacentHTML("beforeend", `<button class="hmi" data-hm="msgs" role="menuitem"><svg class="hic" viewBox="0 0 16 16" aria-hidden="true"><path d="M2 3h9v6H6l-2.5 2V9H2zM13 6h1v6h-1.500v2L10 12H7"/></svg><span>Messages between sessions</span></button>`);
$('[data-hm="msgs"]').addEventListener("click", () => import("/page/messages.js").then(m => m.open(), e => toast("The messages didn't load: " + e.message, true)));
// shown once this browser is paired, or a machine is linked or asks to be; before that it is found in Jump
$("#hmenu").insertAdjacentHTML("beforeend", `<button class="hmi" data-hm="mach" role="menuitem"><svg class="hic" viewBox="0 0 16 16" aria-hidden="true"><path d="M1.500 3h9v6.500h-9zM4 12h4M12 6h2.500v7H12z"/></svg><span>Devices and machines</span><small></small></button>`);
const machItem = $('[data-hm="mach"]'), machShow = () => { machItem.style.display = OWNER.paired || D.machines ? "" : "none"; $("small", machItem).textContent = D.machines?.ask ? D.machines.ask + " waiting" : ""; };
machItem.addEventListener("click", () => machJs(m => m.open())); $("#hmore").addEventListener("click", machShow); machShow();

export function tabCtx(id) {
  const t = ws.tabs.find(x => x.id === id); if (!t) return;
  const v = "tab:" + id, out = POPLIVE.has(v), I = t.fill?.in, pj = I ? I.length === 1 && I[0][0] === "project" && I[0][1] : t.kind === "project" && t.rule;
  overlay(`<div class="form" style="padding-bottom:4px"><h2>${esc(t.name)}</h2></div><div class="menu">
      ${out ? `<button data-tc="focus">⧉ Show its window</button><button data-tc="dock">↩ Dock it back here</button>` : `<button data-tc="pop">⧉ Pop out into its own window <small>or drag the tab out of baton</small></button>`}
      ${pj ? `<hr><button data-tc="cop">${(D.copilots || []).some(c => c.rule === pj) ? "Show" : "Open"} its copilot <small>its sessions' updates, cards and memory, apart from the main chat</small></button>` : ""}
      <hr><button data-tc="fill">What fills this tab… <small>folders, groups and single sessions</small></button><button data-tc="shelf">Pages: ${t.shelf ? "shelf" : "tiles"} <small>${t.shelf ? "show them as tiles again" : "put them in a row under the tabs, not among the tiles"}</small></button><button data-tc="rename">Rename…</button>${ws.tabs.length > 1 ? `<button data-tc="close" class="danger">Close tab</button>` : ""}</div>`, "", e => {
    const b = e.target.closest("[data-tc]"); if (!b) return; closeOv();
    ({pop: () => popOut(v), focus: () => popFocus(v), dock: () => popDock(v), shelf: () => shelfJs().then(m => m?.toggle(id)), rename: () => renameTab(id), close: () => closeTab(id),
      fill: () => import("/page/fill.js").then(m => m.open(id)).catch(e => toast("It didn't load: " + e.message, true)),
      cop: () => { const c = (D.copilots || []).find(c => c.rule === pj); if (c) { copToggle(true); copSwitch(c.key); } else copOpenProject(pj, t.name); }})[b.dataset.tc]();
  });
}

// ── a session dropped on a tab that takes in a group ── it joins that group, and the tabs fill themselves as after any change of
// group. Undo gives it back the group it had, and its tile the place it had in the tab it was dragged from (tests/regroup)
const css = document.createElement("style");
css.textContent = `.toast .undo{margin:-4px -6px -4px 6px;padding:4px 8px;color:inherit;font-weight:700;text-decoration:underline;text-underline-offset:3px} .toast .undo:focus-visible{outline:2px solid currentColor}`;
document.head.append(css);
// The new group shows here as soon as the server has it: for 10 s an answer from a look it took earlier, with the old group, is read
// with the new one (a group somebody else sets shows as it is)
const HELD = new Map();
function hold(id, old, group) {
  if (!hold.on) { hold.on = true; const page = adopt; adopt = (j, ch) => { j.sessions?.forEach(held); page(j, ch); }; }
  HELD.set(id, {old, group, till: Date.now() + 10000}); held(byId(id)); poll();
}
function held(s) { const h = HELD.get(s?.id); if (h && Date.now() < h.till && (s.group || "") === h.old) s.group = h.group; }
export async function regroup(to, id, from) {
  const s = byId(id), groups = to.fill ? to.fill.in.filter(r => r[0] === "group") : [["group", to.rule]]; if (!s) return;
  if (groups.length > 1) return toast(`${to.name} takes in several groups: drop it on a tab with one`, true);
  const was = s.group || "", now = groups[0][1] === "Ungrouped" ? "" : groups[0][1], name = nm(s), put = (group, old) => api("/api/meta", {id, group}).then(() => hold(id, old, group));
  if (!tabMatch(to, {...s, group: now})) return toast(`${to.name} leaves ${name} out`, true);
  const closed = reopen(to, id); if (closed) saveWs();                  // its tile was closed there: dropped on that tab, it shows again
  if (was === now) { if (closed) render(true); return toast(closed ? `${name} shows in ${to.name} again` : `${name} is already in ${to.name}`); }
  const k = from && from.kind !== "manual" ? from.slots.findIndex(sl => sl.pin === id) : -1, tree = k >= 0 && from.custom && structuredClone(from.tree);
  const close = () => { const t = closed && tabById(to.id); if (t) { (t.hidden ??= []).push(id); saveWs(); } };   // by id: another device's change brings new tab objects
  try { await put(now, was); } catch (e) { close(); return toast("Group not changed: " + e.message, true); }
  render(true);
  toast(now ? `${name} is now in group ${now}` : `${name} has no group now`, false, 10000);
  const b = document.createElement("button"); b.className = "undo"; b.textContent = "Undo"; $("#toast").append(b); $("#toast").classList.add("act");
  b.onclick = async () => {
    b.disabled = true;
    const g = byId(id)?.group || ""; if (g !== now) return toast(`Not undone: ${name} ${byId(id) ? "has changed group since" : "is gone"}`, true);
    try { await put(was, now); } catch (e) { return toast("Not undone: " + e.message, true); }
    close(); const t = k >= 0 && tabById(from.id); if (t) { back(t, id, k, tree); saveWs(); stay(from.id, id, k, tree); }
    render(true); toast(was ? `${name} is back in group ${was}` : `${name} has no group, as before`);
  };
}
// another window with that tab on screen adds the session at the end, and its layout can be the last one saved: for 5 s, or until
// you click or type here, the tile goes back to its place when that happens
function stay(tab, id, k, tree) {
  let n = 0; const stop = () => { clearInterval(h); removeEventListener("pointerdown", stop, true); removeEventListener("keydown", stop, true); };
  const h = setInterval(() => {
    const t = tabById(tab), l = t?.slots || []; if (!t || t.layout !== "auto" || ++n > 20) return stop();
    if (l.length - 1 > k && l.at(-1).pin === id || tree && t.custom && JSON.stringify(t.tree) !== JSON.stringify(tree)) { back(t, id, k, tree); saveWs(); render(true); }
  }, 250);
  addEventListener("pointerdown", stop, true); addEventListener("keydown", stop, true);
}
function back(t, id, k, tree) {                   // its tile to place k of tab t, as far as the tab still takes it
  if (!tabMatch(t, byId(id))) return;
  const j = t.slots.findIndex(sl => sl.pin === id), l = t.slots;
  if (t.layout !== "auto") { if (j >= 0) [l[j], l[k]] = [l[k], l[j]]; else if (l[k]) l[k] = {pin: id, cur: id}; }
  else if (j >= 0 || l.length < MAX_TILES) { if (j >= 0) l.splice(j, 1); l.splice(k, 0, {pin: id, cur: id}); }
  if (tree && t.custom && JSON.stringify(leavesOf(tree).sort()) === JSON.stringify(l.map(sl => sl.pin).sort())) t.tree = tree;
}
