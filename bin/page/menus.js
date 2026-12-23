// The menu of a tab (right-click), and the More menu's switch for the opt-in "Main + list" layout. A module that uses the page's
// globals; the page (bin/tokenbaton-board-web.html, menusJs) imports it once it has started, a phone as you reach for the More menu.
export const mainList = () => import("/page/mainlist.js").catch(e => toast("Main + list didn't load: " + e.message, true));
$("#hmenu .hmlay").insertAdjacentHTML("beforeend", `<button class="hmi" data-hm="mainlist" role="menuitemcheckbox" aria-checked="false" style="margin:0 -10px -8px;width:auto;align-self:stretch"><span>Main + list layout</span><small>off</small></button>`);
$('[data-hm="mainlist"]').addEventListener("click", () => mainList().then(m => m?.toggle()));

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
