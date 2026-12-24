// "Messages between sessions", in the More menu: what sessions wrote to each other with tokenbaton-msg (bin/peermsg.py), newest first,
// each thread in full, and the owner's Pause, Close and Allow 12 more. A module that uses the page's globals; menus.js imports it
// when the entry is chosen (tests/msgs).
const css = document.createElement("style");
css.textContent = `
.dlg.pmv{width:min(760px,94vw);height:min(720px,86vh)}
.pmv header{display:flex;align-items:center;gap:10px;padding:14px 18px 12px;border-bottom:1px solid var(--line2)} .pmv h2{flex:1;min-width:0;margin:0;font-size:17px;overflow-wrap:anywhere}
.pmv .pmb{flex:1;min-height:0;overflow-y:auto;overscroll-behavior:contain}
.pmv .pmr{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:3px 12px;width:100%;padding:11px 18px;border:0;border-bottom:1px solid var(--line);background:none;color:var(--text);text-align:left;font:inherit;cursor:pointer}
.pmv .pmr:hover{background:var(--hover)} .pmv .pmr:focus-visible{outline:2px solid var(--focus);outline-offset:-2px}
.pmv .pmr b{font-size:14px;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap} .pmv .pmr small,.pmv .pmw{font-size:12px;color:var(--dim)}
.pmv .pmr p{grid-column:1/-1;margin:0;font-size:13px;color:var(--text2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pmv .pmm{padding:12px 18px;border-bottom:1px solid var(--line)} .pmv .pmm h3{display:flex;flex-wrap:wrap;gap:2px 10px;align-items:baseline;margin:0 0 5px;font-size:13px;font-weight:600}
.pmv .pmm pre{margin:0;font:inherit;font-size:14px;line-height:1.5;white-space:pre-wrap;overflow-wrap:anywhere} .pmv .pmm.sys pre{color:var(--dim);font-size:13px}
.pmv [hidden]{display:none!important} .pmv .bad,.pmv .pmr .bad,.pmv .pmm .bad{color:var(--ask)} .pmv .pmm .btn{margin-top:9px;margin-right:6px}
.pmv .pme{padding:22px 18px;max-width:58ch;font-size:14px;line-height:1.5;color:var(--text2)}
.pmv footer{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:12px 18px;border-top:1px solid var(--line2)} .pmv footer p{flex:1 1 180px;margin:0;font-size:13px;color:var(--text2)}
@media (max-width:560px){.dlg.pmv{height:88dvh} .pmv footer p{flex-basis:100%} .pmv header,.pmv footer,.pmv .pmr,.pmv .pmm,.pmv .pme{padding-left:14px;padding-right:14px}}
@media (pointer:coarse){.pmv .btn{min-height:44px;min-width:44px}}`;
document.head.append(css);

let T = null, at = "", timer = 0;
const box = () => $("#ov .dlg.pmv");
const both = t => `${t.a.name} and ${t.b.name}`;
const STATE = {waiting: "waiting", typing: "being delivered", delivered: "delivered", stuck: "not confirmed", returned: "not delivered"};
const status = t => t.state === "closed" ? "closed" : t.state === "paused" ? "paused" : t.used >= t.cap ? `full, ${t.used} of ${t.cap}` : `${t.used} of ${t.cap}`;

function list() {
  if (!T.length) return `<div class="pme">No session has written to another yet. A session does it with <code>tokenbaton-msg send &lt;name&gt; "text"</code>, and what they say shows here.</div>`;
  return T.map(t => { const m = t.msgs.at(-1) || {text: "", t: t.t, state: ""}, bad = t.msgs.some(m => m.state === "stuck");
    return `<button class="pmr" data-pm="${esc(t.id)}"><b>${esc(both(t))}</b><small>${esc(age(m.t))}</small><p>${esc(m.text)}</p><small class="${bad ? "bad" : ""}">${bad ? "a message needs you" : esc(status(t)) + (STATE[m.state] ? ", last " + STATE[m.state] : "")}</small></button>`; }).join("");
}
function thread(t) {
  return t.msgs.map(m => `<article class="pmm ${m.src === "baton" ? "sys" : ""}"><h3><span>${esc(m.src === "baton" ? "baton" : t[m.src].name)}</span><span class="pmw ${m.state === "stuck" ? "bad" : ""}">${hhmm(new Date(m.t * 1000).toISOString())} · ${esc(STATE[m.state] || m.state)}${m.why ? ": " + esc(m.why) : ""}</span></h3><pre>${esc(m.text)}</pre>${
    m.state === "stuck" ? `<button class="btn" data-op="again" data-mid="${m.id}">Send again</button><button class="btn" data-op="drop" data-mid="${m.id}">Leave it</button>` : ""}</article>`).join("");
}
function foot(t) {
  if (t.state === "closed") return `<p>Closed. They can start a new thread.</p>`;
  const full = t.used >= t.cap;
  return `<p>${t.state === "paused" ? "Paused: nothing is sent or delivered." : full ? `All ${t.cap} messages are used.` : `${t.used} of ${t.cap} messages used.`}</p>`
    + (full ? `<button class="btn pri" data-op="more">Allow 12 more</button>` : "") + (t.state === "paused" ? `<button class="btn" data-op="resume">Resume</button>` : `<button class="btn" data-op="pause">Pause</button>`) + `<button class="btn" data-op="close">Close thread</button>`;
}
function draw() {
  const d = box(); if (!d || !T) return;
  const t = at && T.find(t => t.id === at), b = $(".pmb", d), html = t ? thread(t) : list(), ft = t ? foot(t) : "";
  $("h2", d).textContent = t ? both(t) : "Messages between sessions"; $("[data-back]", d).hidden = !t;
  const end = b.scrollTop + b.clientHeight >= b.scrollHeight - 8;
  const f = $("footer", d); f.hidden = !t; if (f._h !== ft) f.innerHTML = f._h = ft;          // first: it takes height from the messages
  if (b._h !== html) { b.innerHTML = b._h = html; if (t && (end || b._t !== at)) b.scrollTop = b.scrollHeight; else if (b._t !== (t ? at : "")) b.scrollTop = 0; b._t = t ? at : ""; }
}
async function load() {
  clearTimeout(timer);
  try { const r = await fetch("/api/msgs"), j = await r.json(); if (!r.ok) throw Error(j.error || r.status); T = j.threads; draw(); }
  catch (e) { const d = box(); if (d && !T) $(".pmb", d).innerHTML = `<div class="pme">The messages didn't load: ${esc(e.message)}. Trying again.</div>`; }
  if (box()) timer = setTimeout(load, 4000);                    // only while it is open
}
export function open(id = "") {
  at = id;
  overlay(`<header><button class="btn" data-back="1" hidden>Back</button><h2>Messages between sessions</h2><button class="btn" data-x="1">Done</button></header><div class="pmb" tabindex="-1"><div class="pme">Loading…</div></div><footer hidden></footer>`, "pmv", async e => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.x) return closeOv();
    if (b.dataset.back) { at = ""; return draw(); }
    if (b.dataset.pm) { at = b.dataset.pm; return draw(); }
    if (!b.dataset.op) return;
    b.disabled = true;
    try { T = (await api("/api/msg", {op: b.dataset.op, thread: at, mid: +b.dataset.mid || 0})).threads; draw(); }
    catch (x) { b.disabled = false; toast("Not changed: " + x.message, true); }
  });
  draw(); load();
}
