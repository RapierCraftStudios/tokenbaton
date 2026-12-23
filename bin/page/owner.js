// Owner pairing's banner and dialogs (what it is: see ownerLoad in bin/tokenbaton-board-web.html, which imports this only while
// pairing is on). A module that uses the page's globals.
export function ownerDraw() {
  let el = document.getElementById("ownerbar");
  if (!OWNER.flag) { if (el) el.remove(); return; }
  if (!el) { el = document.createElement("div"); el.id = "ownerbar"; document.body.appendChild(el);
    el.addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return;
      if (b.dataset.op === "pair") ownerPair(); else if (b.dataset.op === "devices") ownerDevices(); else if (b.dataset.op === "hide") { OWNER.hidden = true; ownerDraw(); } }); }
  const p = OWNER.pair;
  el.className = OWNER.paired ? "paired" : OWNER.hidden && !p ? "min" : "";
  el.innerHTML = OWNER.paired ? `<button data-op="devices" title="This device is paired as the owner. Approve another device, or unpair one">🔒 owner</button>`
    : OWNER.hidden && !p ? `<button data-op="pair" title="Not paired as the owner: what you send here counts as a session's">🔓 not paired</button>`
    : p ? `<span>Pairing code <b class="ownercode">${esc(p.code)}</b> · approve it on a paired device (🔒 owner → Approve), or at the Arch console: <code>sudo tokenbaton-owner approve ${esc(p.code)}</code></span><button data-op="hide" aria-label="Hide">✕</button>`
    : `<span>This device isn't paired as the owner: your copilot messages count as a session's (unverified), and you can't answer the copilot's questions here.</span><button class="btn pri" data-op="pair">Pair this device</button><button data-op="hide" aria-label="Hide">✕</button>`;
}
async function ownerPair() {
  OWNER.hidden = false;
  let j; try { j = await api("/api/owner/pair/start", {}); } catch (e) { return toast(e.message, true); }
  OWNER.pair = {id: j.id, claim: j.claim, code: j.code, until: Date.now() + (j.ttl || 600) * 1000}; ownerDraw();
  while (OWNER.pair && OWNER.pair.id === j.id && Date.now() < OWNER.pair.until) {
    await new Promise(r => setTimeout(r, 2000));
    let r; try { r = await api("/api/owner/pair/poll", {id: j.id, claim: j.claim}); } catch (e) { continue; }
    if (r.state === "approved") { OWNER.pair = null; OWNER.paired = true; OWNER.csrf = r.csrf; toast("This device is paired: it counts as the owner now"); await ownerLoad(); return; }
    if (r.state === "gone") break;
  }
  if (OWNER.pair && OWNER.pair.id === j.id) { OWNER.pair = null; toast("That pairing code expired: pair again", true); ownerDraw(); }
}
function ownerDevices() {
  const ds = OWNER.devices || [], when = t => t ? new Date(t * 1000).toLocaleString() : "never";
  overlay(`<div class="form"><h2>Owner devices</h2><p class="hint2">Only these devices count as you. To add one, open baton there, tap <b>Pair this device</b> and type the code it shows here.</p>
    <div class="fld"><label>Code shown on the new device</label><input id="owcode" placeholder="ABCD-EFGH" autocomplete="off" autocapitalize="characters"></div>
    <div class="acts"><button class="btn pri" id="owok">Approve</button></div></div>
    <div class="menu"><hr>${ds.map(d => `<button data-rev="${esc(d.id)}" title="Unpair it">✕ ${d.id === OWNER.dev ? "<b>this device</b> · " : ""}${esc(d.ip)} · ${esc((d.ua || "").slice(0, 60))} <small>paired ${esc(when(d.t))} by ${esc(d.by)}</small></button>`).join("")}</div>`, "", async e => {
    const b = e.target.closest("button"); if (!b) return;
    try {
      if (b.id === "owok") { const r = await api("/api/owner/approve", {code: $("#owcode").value}); closeOv(); toast(`Paired ${r.ip || "the device"}`); ownerLoad(); }
      else if (b.dataset.rev) { if (b.dataset.armed !== "1") { b.dataset.armed = "1"; b.firstChild.textContent = "✕ Click again to unpair "; return; }
        await api("/api/owner/revoke", {dev: b.dataset.rev}); closeOv(); toast("Unpaired"); ownerLoad(); }
    } catch (err) { toast(err.message, true); }
  });
  $("#owcode").focus();
}
