// "Devices and machines" (the More menu, and Jump): the browsers paired as the owner's, and the owner's other machines whose
// sessions show here (bin/machines.py). Also the menu of a session that runs on another machine. A module that uses the page's
// globals, loaded when it is opened or when a machine asks to be linked.
const css = document.createElement("style");
css.textContent = `
.mdl{padding:0 16px 14px} .mdl h3{margin:16px 0 6px;font-size:13.5px;color:var(--text2)} .mdl p{margin:4px 0 8px;font-size:13.5px;line-height:1.5;color:var(--text2)}
.mdl .mr{display:flex;align-items:center;gap:10px;width:100%;min-height:40px;padding:6px 0;border:0;border-top:1px solid var(--line);background:none;color:var(--text);font:inherit;font-size:14px;text-align:left}
.mdl button.mr{cursor:pointer} .mdl button.mr:hover{background:var(--hover)} .mdl .mr>span{flex:1;min-width:0;overflow-wrap:anywhere} .mdl .mr small{display:block;font-size:13px;color:var(--dim)}
.mdl .ask{border:1px solid var(--line2);padding:10px 12px;margin:8px 0} .mdl .ask p{margin:4px 0} .mdl code{overflow-wrap:anywhere}
.mdl .hue{display:flex;gap:6px;flex-wrap:wrap} .mdl .hue button{width:34px;height:34px;border:2px solid transparent;background:oklch(0.68 0.14 var(--h));cursor:pointer} .mdl .hue button[aria-pressed=true]{border-color:var(--text)}
@media (pointer:coarse){.mdl .mr{min-height:48px} .mdl .hue button{width:44px;height:44px} .mdl .btn,.mdl input{min-height:44px}}`;
document.head.append(css);
const when = t => t ? new Date(t * 1000).toLocaleString([], {dateStyle: "medium", timeStyle: "short"}) : "never", n1 = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const post = b => api("/api/machines", b);
// a button that acts on its second click
const sure = (b, words) => { if (b.dataset.armed) return true; b.dataset.armed = "1"; b.textContent = words; };

export async function open() {
  let j; try { [j] = await Promise.all([api("/api/machines"), ownerLoad()]); } catch (e) { return toast(e.message, true); }
  const ds = OWNER.devices || [], p = OWNER.paired;
  overlay(`<div class="form" style="padding-bottom:0"><h2>Devices and machines</h2></div><div class="mdl">
    ${j.waiting.map(w => `<div class="ask"><b>${esc(w.name)}</b> wants to be linked<p>${esc(w.os)} · one of your Tailscale devices, ${esc(w.ip)} · asked ${esc(when(w.t))}</p>
      <p>You will see its sessions here and can type into them. It can't approve anything or see your other machines.</p>${p ? `<button class="btn" data-ref="${esc(w.id)}">Refuse</button>` : ""}</div>`).join("")}
    ${p ? `<div class="fld"><label for="owcode">Code shown on the new device or machine</label><input id="owcode" placeholder="ABCD-EFGH" autocomplete="off" autocapitalize="characters"></div>
      <div class="acts"><button class="btn pri" id="owok">Approve</button></div>`
    : `<p>To approve a code here, this browser has to be paired itself. Until then, on this baton's machine: <code>sudo tokenbaton-owner approve CODE</code></p>`}
    <h3>Machines</h3><div class="mr"><span><b>${esc(j.here)}</b><small>this baton${j.up ? `, linked to ${esc(j.up.hub)}${j.up.on ? "" : " (not connected now)"}, which may ${j.up.mode === "type" ? "see and type" : "only see"}` : ""}</small></span></div>
    ${j.machines.map(m => `<button class="mr" data-m="${esc(m.id)}"><span><b>${esc(m.name)}</b><small>${m.on ? "online" : m.seen ? "offline since " + esc(when(m.seen)) : "not connected yet"} · ${n1(m.n, "session")}${m.on && m.ask ? `, ${m.ask} need${m.ask === 1 ? "s" : ""} you` : ""}</small></span>›</button>`).join("")}
    ${j.up ? "" : `<p>To link another machine, run <code>tokenbaton join</code> on it (or ask an agent there to). It shows a code to type here.</p>`}
    ${ds.length ? `<h3>Devices that count as you</h3>${ds.map(d => `<div class="mr"><span>${d.id === OWNER.dev ? "<b>this device</b>" : esc(d.ip)}<small>${esc((d.ua || "").slice(0, 90))}<br>paired ${esc(when(d.t))}</small></span><button class="btn" data-rev="${esc(d.id)}">Unpair</button></div>`).join("")}
      <p>To add one, open baton on it: it shows a code to type here.</p>` : ""}
    <div class="acts"><button class="btn" data-x="1">Done</button></div></div>`, "", async e => {
    const b = e.target.closest("button"); if (!b) return;
    try {
      if (b.dataset.x) closeOv();
      else if (b.dataset.m) one(j.machines.find(m => m.id === b.dataset.m));
      else if (b.id === "owok") { const r = await api("/api/owner/approve", {code: $("#owcode").value}); toast(r.machine ? `${r.machine} is linked` : `Paired ${r.ip || "the device"}`); open(); }
      else if (b.dataset.ref) { await post({op: "refuse", id: b.dataset.ref}); open(); }
      else if (b.dataset.rev && sure(b, "Unpair: sure?")) { await api("/api/owner/revoke", {dev: b.dataset.rev}); toast("Unpaired"); open(); }
    } catch (err) { toast(err.message, true); }
  });
  if (!matchMedia("(pointer:coarse)").matches) $("#owcode")?.focus();
}

function one(m) {
  const see = m.mode !== "type";
  overlay(`<div class="form" style="padding-bottom:0"><h2>${esc(m.name)}</h2></div><div class="mdl">
    <p>${esc(m.os)} · ${m.on ? "online" : m.seen ? "offline since " + esc(when(m.seen)) : "not connected yet"} · ${n1(m.n, "session")}</p>
    <div class="fld"><label for="mname">Name here</label><input id="mname" maxlength="24" value="${esc(m.name)}"></div>
    <div class="fld"><label>Colour on its sessions</label><div class="hue">${[...Array(8)].map((_, k) => `<button data-hue="${k}" style="--h:${k * 45}" aria-label="Colour ${k + 1}" aria-pressed="${k === m.color}"></button>`).join("")}</div></div>
    <h3>From here you can ${see ? "only see" : "see and type"}</h3>
    <p>${see ? "To type from here again, run this on that machine: <code>tokenbaton join --see-and-type</code>" : "Typing is for your own clicks only: the copilot and other sessions can't type there."}</p>
    ${see ? "" : `<button class="btn" data-see="1" ${m.on ? "" : "disabled"}>Switch to only see</button>`}
    <h3>Unlink</h3><p>Its sessions keep running there, and leave this baton.</p><button class="btn danger" data-un="1">Unlink</button>
    <div class="acts"><button class="btn" data-x="1">Back</button><button class="btn pri" id="mok">Save</button></div></div>`, "", async e => {
    const b = e.target.closest("button"); if (!b) return;
    try {
      if (b.dataset.x) open();
      else if (b.dataset.hue) $$(".mdl [data-hue]").forEach(x => x.setAttribute("aria-pressed", x === b));
      else if (b.id === "mok") { await post({op: "set", id: m.id, name: $("#mname").value, color: +$('.mdl [data-hue][aria-pressed=true]').dataset.hue}); poll(); open(); }
      else if (b.dataset.see && sure(b, "Only that machine can undo this. Switch?")) { await post({op: "set", id: m.id, mode: "see"}); toast(`${m.name}: only see`); open(); }
      else if (b.dataset.un && sure(b, "Unlink: sure?")) { await post({op: "unlink", id: m.id}); toast(`${m.name} is unlinked`); poll(); open(); }
    } catch (err) { toast(err.message, true); }
  });
}

// a machine asks to be linked: said once for each request
export function asked() {
  toast("A machine asks to be linked", false, 15000);
  const b = document.createElement("button"); b.className = "undo"; b.textContent = "Look"; b.style.cssText = "margin-left:8px;color:inherit;font-weight:700;text-decoration:underline"; b.onclick = open;
  $("#toast").append(b); $("#toast").classList.add("act");
}

// the ⋯ menu of a session on another machine: what can be done from here
export function menu(s, p) {
  overlay(`<div class="form" style="padding-bottom:6px"><h2>${esc(nm(s))}</h2><p class="hint2">Runs on ${esc(s.mach)}${s.state === "off" ? " (offline now)" : ""} · ${esc(s.cwd)}${s.acct ? " · " + esc(s.acct) : ""}</p>
    <p class="hint2">Its name, group, restart and close are in the baton on ${esc(s.mach)}.</p></div>
    <div class="menu"><hr><button data-f="chat">${ICON.chat} Open as chat</button>${POP || phone() ? "" : `<button data-f="pop">⧉ Pop out into its own window</button>`}<button data-f="mach">${esc(s.mach)}: settings</button></div>`, "", e => {
    const f = e.target.closest("[data-f]")?.dataset.f; if (!f) return; closeOv();
    if (f === "chat") openAs(s.id, "chat"); else if (f === "pop") popOut("session:" + s.id, popRect(p)); else open();
  });
}
