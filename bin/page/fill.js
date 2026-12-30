// "What fills this tab…", in a tab's menu: tick folders and groups to include, tick ones to leave out, and pin single sessions.
// A module that uses the page's globals; bin/page/menus.js imports it when the entry is chosen (tests/tabfill).
//
// What is saved is the tab itself, so every device has it. One folder or group and nothing else is the plain project or group
// tab it always was (kind, rule). Only pinned sessions is a tab you fill yourself (kind "manual"). Anything else is kind
// "rules" with tab.fill = {in, out, pins}, which the page reads in tabMatch and tabRule.
const isSmart = t => !!t.kind && t.kind !== "manual";
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// what fills a tab now, whatever its kind
export function read(t) {
  if (t.fill) return structuredClone(t.fill);
  return isSmart(t) ? {in: [[t.kind, t.rule]], out: [], pins: []} : {in: [], out: [], pins: tabIds(t).filter(id => !isPt(id))};
}
// tab t is filled by f from now on. Returns why it can't be, or ""
export function apply(t, f) {
  const had = read(t), was = isSmart(t), out = f.in.length ? f.out : [], pages = [...t.slots.map(sl => sl.pin), ...(t.extra || [])].filter(isPt);
  if (same(had, {...f, out})) return "";
  const focus = t.slots[t.focus]?.pin, fresh = f.pins.filter(id => !had.pins.includes(id));
  if (!f.in.length && (t.layout !== "auto" || f.pins.length + pages.length <= MAX_TILES)) {   // a tab you fill yourself
    const has = id => isPt(id) || f.pins.includes(id), auto = t.layout === "auto";
    t.kind = "manual"; delete t.rule; delete t.fill; delete t.hidden;
    t.slots = auto ? t.slots.filter(sl => has(sl.pin)) : t.slots.map(sl => has(sl.pin) ? sl : {pin: null, cur: null});
    const extra = (t.extra || []).filter(has), rest = f.pins.filter(id => !extra.includes(id) && !t.slots.some(sl => sl.pin === id));
    if (auto) t.slots.push(...rest.map(id => ({pin: id, cur: id}))); else extra.push(...rest);
    if (extra.length) t.extra = extra; else delete t.extra;
  } else {
    // from a tab you filled yourself with a fixed layout: its pages out of the panes would have no place in one that fills itself
    const aside = was ? [] : (t.extra || []).filter(isPt), stuck = aside.find(id => ptSpec(id)?.kind !== "web");
    if (stuck) return `${ptTitle(stuck)} is not in a pane: put it in one or close it first`;
    for (const id of aside) waitAdd(t, ptSpec(id));
    if (!was) { delete t.extra; delete t.art; }
    if (f.in.length === 1 && !out.length && !f.pins.length) { [t.kind, t.rule] = f.in[0]; delete t.fill; }
    else { t.kind = "rules"; delete t.rule; t.fill = {in: f.in, out, pins: f.pins}; }
    if (t.hidden) t.hidden = t.hidden.filter(id => !fresh.includes(id));      // pinned: it shows, though its tile was closed here once
    if (t.layout === "auto") t.slots = t.slots.filter(sl => isPt(sl.pin) || PEEK.has(sl.pin) || (byId(sl.pin) && tabMatch(t, byId(sl.pin))));
  }
  t.max = null; t.focus = Math.max(0, t.slots.findIndex(sl => sl.pin && sl.pin === focus));
  return "";
}

const css = document.createElement("style");
css.textContent = `
.dlg.fill{width:min(680px,94vw);max-height:80vh}
.fill header{padding:16px 18px 12px} .fill h2{margin:0 0 10px;font-size:17px}
.fill .q{width:100%;height:36px;padding:0 10px;border:1px solid var(--line2);background:var(--field);color:var(--text);font-size:14px;outline:none} .fill .q:focus{border-color:var(--focus)}
.fill .fl{flex:1;min-height:0;overflow-y:auto;border-top:1px solid var(--line2)}
.fill .fr{display:grid;grid-template-columns:minmax(0,1fr) auto 72px 76px;align-items:center;min-height:34px;padding-left:18px}
.fill .fr[hidden]{display:none}
.fill .fr:not(.fh):hover{background:var(--hover)}
.fill .fh{position:sticky;top:0;z-index:1;min-height:30px;background:var(--panel);border-bottom:1px solid var(--line);font-size:12px;color:var(--dim)} .fill .fr+.fh{border-top:1px solid var(--line2)}
.fill .fh span:first-child{font-weight:600;color:var(--text2)} .fill .fh span+span{text-align:center}
.fill .fn{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:13.5px} .fill .fr small{padding:0 12px;font-size:12px;color:var(--dim);white-space:nowrap;max-width:240px;overflow:hidden;text-overflow:ellipsis}
.fill label{display:grid;place-items:center;align-self:stretch;cursor:pointer} .fill input[type=checkbox]{width:16px;height:16px;margin:0;accent-color:var(--hl);cursor:pointer}
.fill footer{display:flex;align-items:center;gap:8px;padding:12px 18px;border-top:1px solid var(--line2)} .fill footer p{flex:1;margin:0;min-width:0;font-size:13px;line-height:1.45;color:var(--text2)}
@media (max-width:560px){.fill .fr{grid-template-columns:minmax(0,1fr) auto 58px 74px;padding-left:12px} .fill .fr small{padding:0 6px;max-width:90px} .fill header,.fill footer{padding-left:12px;padding-right:12px}}
@media (pointer:coarse){.fill .fr:not(.fh){min-height:44px} .fill .q,.fill footer .btn{height:44px} .fill input[type=checkbox]{width:20px;height:20px}}`;
document.head.append(css);

const short = r => r.replace(/^~\/Projects\//, ""), rname = r => r[0] === "machine" ? D.machines?.l.find(m => m.id === r[1])?.name || "a machine no longer linked" : short(r[1]);
const key = r => r.join("\0"), n1 = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;

export function open(id) {
  const t = tabById(id); if (!t) return;
  const f = read(t), first = structuredClone(f);
  const inn = new Set(f.in.map(key)), out = new Set(f.out.map(key)), pins = new Set(f.pins);
  // the folders and groups sessions are in now, those other tabs follow, and this tab's own, which come first
  const rules = kind => {
    const own = [...f.in, ...f.out].filter(r => r[0] === kind).map(r => r[1]), tabs = ws.tabs.flatMap(x => x.fill ? [...x.fill.in, ...x.fill.out] : [[x.kind, x.rule]]).filter(r => r[0] === kind).map(r => r[1]);
    const live = kind === "group" ? D.sessions.map(s => s.group || "Ungrouped") : kind === "machine" ? (D.machines?.l || []).map(m => m.id) : D.sessions.filter(s => !s.mach).map(s => s.cwd.split("/").slice(0, 3).join("/").replace(/-wt$/, ""));
    return [...new Set([...own, ...[...new Set([...live, ...tabs])].sort((a, b) => (a === "Ungrouped") - (b === "Ungrouped") || short(a).localeCompare(short(b)))])]
      .map(rule => ({r: [kind, rule], n: D.sessions.filter(s => tabMatch({kind, rule}, s)).length}));
  };
  const box = (attr, k, on, label) => `<label><input type="checkbox" ${attr}="${esc(k)}" ${on ? "checked" : ""} aria-label="${esc(label)}"></label>`;
  const rows = [], head = (name, a, b) => `<div class="fr fh"><span>${name}</span><span></span><span>${a}</span><span>${b}</span></div>`;
  const ruleRow = ({r, n}) => { rows.push(r); const k = rows.length - 1, nm_ = rname(r);
    return `<div class="fr" data-f="${esc((r[1] + " " + nm_).toLowerCase())}"><span class="fn" title="${esc(r[0] === "machine" ? nm_ : r[1])}">${esc(nm_)}</span><small>${n1(n, "session")}</small>${box("data-in", k, inn.has(key(r)), "Include " + nm_)}${box("data-out", k, out.has(key(r)), "Leave out " + nm_)}</div>`; };
  const S = [...new Set([...f.pins.map(byId).filter(Boolean), ...[...D.sessions].sort((a, b) => nm(a).localeCompare(nm(b)))])];
  const sessRow = s => `<div class="fr" data-f="${esc([nm(s), s.group, s.cwd].join(" ").toLowerCase())}"><span class="fn" title="${esc(nm(s))}">${esc(nm(s))}</span><small>${esc([s.group, s.dir].filter(Boolean).join(" · "))}</small>${box("data-pin", s.id, pins.has(s.id), "Pin " + nm(s))}<span></span></div>`;
  overlay(`<header><h2>What fills ${esc(t.name)}</h2><input class="q" placeholder="Filter" aria-label="Filter folders, groups and sessions" autocomplete="off"></header>
    <div class="fl">${head("Groups", "Include", "Leave out")}${rules("group").map(ruleRow).join("")}${head("Folders", "Include", "Leave out")}${rules("project").map(ruleRow).join("")}${rules("machine").length ? head("Machines", "Include", "Leave out") + rules("machine").map(ruleRow).join("") : ""}${head("Single sessions", "Pin", "")}${S.map(sessRow).join("")}</div>
    <footer><p role="status"></p><button class="btn" data-x="1">Cancel</button><button class="btn pri" data-ok="1">Save</button></footer>`, "fill", e => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.x) return closeOv();
    const now_ = tabById(id); if (!now_) { closeOv(); toast("That tab is closed", true); return; }     // (another device may have changed the tabs meanwhile)
    if (!same(pick(), first)) { const why = apply(now_, pick()); if (why) { toast(why, true); return; } }
    closeOv(); ptGc(); saveWs(); render(true);
  });
  const dlg = $("#ov .dlg.fill"), q = $(".q", dlg);
  const pick = () => ({in: list(inn), out: list(out), pins: [...pins]});
  const list = set => [...set].map(k => k.split("\0"));
  const say = () => {
    const p = pick(), x = {kind: "rules", fill: {...p, out: p.in.length ? p.out : []}, slots: [], hidden: (t.hidden || []).filter(i => !pins.has(i))}, n = tabIds(x, false).length;
    const names = l => l.map(rname).join(", ");
    $("footer p", dlg).textContent = p.in.length ? `${n1(n, "session")} now, from ${names(p.in)}${p.out.length ? " without " + names(p.out) : ""}${pins.size ? `, ${pins.size} pinned` : ""}.${n > MAX_TILES ? ` ${MAX_TILES} show as tiles.` : ""}`
      : pins.size ? `${n1(n, "pinned session")}. New sessions don't join by themselves.` : "Nothing ticked: an empty tab you fill yourself.";
  };
  dlg.addEventListener("change", e => {
    const d = e.target.dataset, on = e.target.checked;
    if (d.pin) on ? pins.add(d.pin) : pins.delete(d.pin);
    else {
      const k = key(rows[d.in ?? d.out]), [to, other, sel] = d.in ? [inn, out, "data-out"] : [out, inn, "data-in"];
      on ? to.add(k) : to.delete(k);
      if (on && other.delete(k)) $(`[${sel}="${d.in ?? d.out}"]`, dlg).checked = false;       // never both
    }
    say();
  });
  q.addEventListener("input", () => { const w = q.value.trim().toLowerCase(); for (const r of $$(".fr[data-f]", dlg)) r.hidden = !r.dataset.f.includes(w); });
  say(); if (!matchMedia("(pointer:coarse)").matches) q.focus();
}
