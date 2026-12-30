// Owner pairing's banner (the paired devices are in machines.js; what pairing is: see ownerLoad in bin/tokenbaton-board-web.html, which imports this only while
// pairing is on). A module that uses the page's globals.
export function ownerDraw() {
  let el = document.getElementById("ownerbar");
  if (!OWNER.flag) { if (el) el.remove(); return; }
  if (!el) { el = document.createElement("div"); el.id = "ownerbar"; document.body.appendChild(el);
    el.addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return;
      if (b.dataset.op === "pair") ownerPair(); else if (b.dataset.op === "devices") machJs(m => m.open()); else if (b.dataset.op === "hide") { OWNER.hidden = true; ownerDraw(); } }); }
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
