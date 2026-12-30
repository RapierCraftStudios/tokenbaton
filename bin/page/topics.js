// Topics, in the copilot panel: the list takes the chat's place, a thread takes the list's (bin/topics.py files what is in them).
// What you write in a thread goes to the copilot that holds the topic. On a phone Back goes thread, list, chat. A module that uses
// the page's globals; the page imports it when Topics is first pressed (tests/topics).
const css = document.createElement("style");
css.textContent = `
#cop.tpon>:is(.coplog,.copf,#coplatest,#copconflict){display:none!important}
#coptopics{display:none;flex:1;min-height:0;flex-direction:column;font-size:var(--cm)} #cop.tpon #coptopics{display:flex}
#cop.focusmode #coptopics{width:min(100%,800px);align-self:center}
#cop.tpon .roomnav #copchat{background:none;color:var(--dim)} #cop.tpon .roomnav #coptopicsb{color:var(--text);background:var(--panel)}
#coptopics [hidden]{display:none!important}
#coptopics .tph{display:flex;align-items:center;gap:8px;flex:none;min-height:40px;padding:4px 8px 4px 12px;border-bottom:1px solid var(--line2)}
#coptopics .tph b{flex:1;min-width:0;font-weight:600;color:var(--text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#coptopics .tpb{flex:1;min-height:0;overflow-y:auto;overscroll-behavior:contain}
#coptopics h3{margin:0;padding:14px 12px 5px;font-size:var(--cs);font-weight:600;color:var(--dim)}
#coptopics .tpr{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 10px;width:100%;padding:9px 12px;border:0;border-bottom:1px solid var(--line);background:none;color:var(--dim);text-align:left;font:inherit;cursor:pointer;transition:background-color 120ms ease-out}
#coptopics .tpr:hover{background:var(--hover)} #coptopics :is(.tpr,.tpf):focus-visible{outline:2px solid var(--focus);outline-offset:-2px}
#coptopics .tpr b{font-weight:600;color:var(--text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap} #coptopics .tpr.off b{color:var(--text2);font-weight:400}
#coptopics .tpr p{margin:0;font-size:12px;color:var(--text2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap} #coptopics small{font-size:var(--cs);color:var(--dim)}
#coptopics .tpr>:nth-child(even){text-align:right} #coptopics small.new{color:var(--text)} #coptopics .need{color:var(--acc)!important}
#coptopics .tpf{display:block;width:100%;min-height:36px;padding:8px 12px;border:0;background:none;color:var(--dim);text-align:left;font:inherit;cursor:pointer}
#coptopics .tpe{padding:18px 12px;max-width:56ch;line-height:1.5;color:var(--text2)}
#coptopics .tpn{flex:none;padding:8px 12px;border-bottom:1px solid var(--line2);line-height:1.45;color:var(--body);overflow-wrap:anywhere} #coptopics .tpn div+div{margin-top:3px} #coptopics .tpn span{color:var(--dim)}
#coptopics .tpd{flex:none;max-height:46%;overflow-y:auto;overscroll-behavior:contain;padding:8px 12px 12px;border-bottom:1px solid var(--line2);line-height:1.5;color:var(--body);overflow-wrap:anywhere} #coptopics .tpd h4{margin:10px 0 3px;font-size:var(--cs);font-weight:600;color:var(--dim)}
#coptopics .tpd a,#coptopics .tpd .lnk{color:var(--text);margin-right:12px} #coptopics .tpa{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
#coptopics .tpm{display:flex;flex-direction:column;padding:10px 12px 2px} #coptopics .tpm .cm{max-width:100%} #coptopics .tpm.me{align-items:flex-end} #coptopics .tpm.me .cm{max-width:90%}
#coptopics .tpm footer{display:flex;align-items:center;gap:8px;min-height:24px} #coptopics .mv{padding:0 4px;border:0;background:none;color:var(--dim);font:inherit;font-size:var(--cs);cursor:pointer} #coptopics .mv:hover{color:var(--text)}
#coptopics .tpq{padding:9px 10px;border:1px solid var(--line2);line-height:1.45;color:var(--text)} #coptopics .tpq.need{border-color:var(--acc);color:var(--text)!important} #coptopics .tpq p{margin:4px 0 0;color:var(--text2)}
#coptopics .tpc{flex:none;padding:8px 10px 10px;border-top:1px solid var(--line2);background:var(--bg)} #coptopics .tpc small{display:block;margin-bottom:5px} #coptopics .tpc .cmp::before{content:none}
#coptopics .tpw{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:3px 10px;align-items:baseline} #coptopics .tpw small{white-space:nowrap}
#coptopics .btn[aria-pressed=true]{color:var(--bg);background:var(--text);border-color:var(--text)}
#coptopics .tpa .btn{height:auto;white-space:normal;text-align:left}
@media (max-width:820px),(pointer:coarse){#coptopics :is(.btn,.mv,.tpf,.tpa .btn){min-height:44px;min-width:44px} #coptopics .tpr{min-height:56px} #coptopics textarea{font-size:16px} #coptopics .send{width:44px;height:44px}}
@media (prefers-reduced-motion:reduce){#coptopics .tpr{transition:none}}`;
document.head.append(css);

const el = document.createElement("section"); el.id = "coptopics"; el.setAttribute("aria-label", "Topics");
el.innerHTML = `<div class="tph"></div><div class="tpn" hidden></div><div class="tpd" hidden></div><div class="tpb" tabindex="-1"></div>
  <div class="tpc" hidden><small></small><div class="cmp"><textarea rows="1"></textarea><button class="send" data-send title="Send" aria-label="Send">${CI.up}</button></div></div>`;
$("#coplog").after(el);
const [head, note, more, body, foot] = el.children, ta = $("textarea", el);

const UNFILED = "-";
let on = false, id = null, L = null, T = null, bad = "", all = false, done = false, asks = false, info = false, top = 0, seen = 0, mine = null, tick = 0, req = 0, soon = 0;
// the flow (page/flow.js) stands in for the list while it is switched on; the list itself is one tap further (plain)
let F = null, fn = 0, plain_ = false, was = "";
const flow = () => D.topics?.flow != null && !plain_;
function flowJs() {
  if (F || fn < 0) return; const r = fn; fn = -1;
  import("/page/flow.js" + (r ? "?r=" + r : "")).then(m => { F = m;
    F.mount(el, {id: () => id, held, free, open: i => { if (phone()) sheetIn(5); go(i); }, list: () => { plain_ = true; go(null); }, chat: () => $("#copchat").onclick(),
      ask: (msg, fn) => { const a = {k: "ai", own: true, msg, t: "", acts: [], status: "", live: true, n: 0, run: Math.random().toString(36).slice(2, 10) + Date.now().toString(36)}, i = setInterval(fn, 200);
        elsewhere(COP.cur, a).then(() => { clearInterval(i); fn(); if (!COP.busy) copLoad(true); }); return a; }});
    draw(); F.load(); }, () => { fn = r + 1; bad = "the connection dropped"; draw(); setTimeout(() => on && flow() && flowJs(), 4000); });
}
// a press on a button counts even if news comes in under it: between press and click nothing is drawn and no new data is taken
// (the click would have no button left to land on, or act on something you didn't see), as in the decisions tray
let press = null;                                         // {late: a draw waits, after: loads that wait}
const held = () => !!press && (press.late = true), free = () => press ? new Promise(r => press.after.push(r)) : null;
const settle = p => { p.after.forEach(f => f()); if (p.late) draw(); };
const unpress = p => { if (p && press === p) { press = null; settle(p); } };
const older = new Map();                                  // thread -> the older messages fetched so far
const put = (n, h) => { if (n._h !== h) n.innerHTML = n._h = h; };
const holder = t => copOf(t.cop) ? t.cop : "";            // a closed project copilot's topics are Main's again
const draftKey = () => "baton.topicdraft." + id;
const day = t => { const d = new Date(t * 1000); return (d.toDateString() === new Date().toDateString() ? "" : d.toLocaleDateString([], {day: "numeric", month: "short"}) + " ") + ghm(t); };
const plain = s => named(String(s || "").replace(/[*_`#]/g, ""));

// ── the list ──
function row(t) {
  const pin = t.pin ? `<small>pinned</small> ` : "", st = t.need ? `<small class="need">waiting on you</small>` : t.status && t.status !== "on track" ? `<small>${esc(t.status)}</small>` : `<small></small>`;
  return `<button class="tpr ${t.live ? "" : "off"}" data-top="${esc(t.id)}"><b>${esc(named(t.title))}</b><small>${esc(age(t.t))}</small>
    <p>${esc(plain(t.now || t.last?.text) || "Nothing said yet")}</p><span>${t.new ? `<small class="new">${t.new} new</small> ` : ""}${pin}${st}</span></button>`;
}
function list() {
  const mineOnly = COP.cur && !all, ts = L.topics.filter(t => !mineOnly || holder(t) === COP.cur);
  const open = ts.filter(t => t.live || t.need), old = ts.filter(t => !t.live && !t.need).sort((a, b) => b.t - a.t);
  const keys = [...new Set(open.map(holder))].sort((a, b) => (b === COP.cur) - (a === COP.cur) || !a - !b || copName(a).localeCompare(copName(b)));
  const lines = L.asks.filter(x => !mineOnly || (x.where?.cop || "") === COP.cur);
  return keys.map(k => (keys.length > 1 ? `<h3>${esc(copName(k))}</h3>` : "") + open.filter(t => holder(t) === k).sort((a, b) => b.need - a.need || b.pin - a.pin || b.t - a.t).map(row).join("")).join("")
    + (ts.length ? "" : `<div class="tpe">No topics yet. Each thing a copilot tracks for you becomes one, and what it says about it is kept there.</div>`)
    + (old.length ? `<button class="tpf" data-fold="done" aria-expanded="${done}">${done ? "▾" : "▸"} Done · ${old.length}</button>${done ? old.map(row).join("") : ""}` : "")
    + (lines.length ? `<button class="tpf" data-fold="asks" aria-expanded="${asks}">${asks ? "▾" : "▸"} Asks without a topic · ${lines.length}</button>${asks ? lines.slice().reverse().map(ask).join("") : ""}` : "")
    + (L.unfiled ? `<button class="tpr off" data-top="${UNFILED}"><b>Not filed</b><small>${esc(age(L.unfiled.t))}</small><p>${esc(plain(L.unfiled.text))}</p></button>` : "") + prefs();
}
// how the chat shows automatic updates: one line each only once the filing was checked (the server holds it to that)
const prefs = () => `<div class="tpe"><div>${D.topics?.flow != null ? "Topics show as the flow: by what they wait for." : "Topics can show as the flow: by what they wait for, in the order things happen."}</div><div class="tpa"><button class="btn" data-flowon="${D.topics?.flow != null ? "" : 1}">${D.topics?.flow != null ? "Use the list instead" : "Show the flow"}</button></div><div style="margin-top:14px">Automatic updates show in the chat ${L.short ? "as one line that opens their topic" : "in full"}.</div>${L.short || !L.unready
  ? `<div class="tpa"><button class="btn" data-short="${L.short ? "" : 1}">${L.short ? "Show them in full" : "Show one line each"}</button></div>` : `<small>One line each comes when the filing is good enough: ${esc(L.unready)}.</small>`}
  <div style="margin-top:14px">${L.old ? "Status also shows trackers, task results and asks." : "Trackers, task results and asks are hidden from Status."}</div><div class="tpa"><button class="btn" data-old="${L.old ? "" : 1}">${L.old ? "Hide them" : "Show them in Status"}</button></div></div>`;
// one ledger line: your words, who has it, and your buttons
function ask(x) {
  const open = akOpen(x);
  return `<div class="tpd" style="max-height:none">${esc(x.part || x.words)}<br><small class="${x.state === "needs" ? "need" : ""}">${esc(AKST[x.state] || x.state)}</small> <small>${esc(x.id)} · ${esc(akDay(x.t))} · held by ${esc(named(x.hn || x.holder || ""))}${x.until?.text ? " · until " + esc(x.until.text) : ""}</small>
    ${(x.proof || []).length ? `<br>${x.proof.map(p => akA(p)).join(" ")}` : ""}
    <div class="tpa">${open ? `<button class="btn" data-ask="noask" data-id="${esc(x.id)}">Not an ask</button>` : `<button class="btn" data-ask="reopen" data-id="${esc(x.id)}">Reopen</button>`}${open && String(x.holder || "").startsWith("%") ? `<button class="btn" data-ask="release" data-id="${esc(x.id)}">Back to the copilot</button>` : ""}</div></div>`;
}

// ── a thread ──
function question(m) {
  const x = m.ans ? null : decItems().find(x => x.kind === "question" && x.q === m.q), opts = x?.options || [];
  return `<div class="tpq ${x ? "need" : ""}">${esc(named(m.text))}${x ? `${x.context ? `<p>${esc(named(x.context))}</p>` : ""}<div class="tpa">${opts.map((o, i) => `<button class="btn ${i === askRec(x) ? "pri" : ""}" data-ans="${i}" data-q="${esc(m.q)}">${esc(o)}</button>`).join("")}<button class="btn" data-dec-open>Another answer</button></div>`
    : `<p>${m.ans ? "You decided: " + esc(m.ans) : "Closed without an answer kept here"}</p>`}</div>`;
}
function msg(m) {
  const who = m.kind === "you" ? "You" : m.kind === "session" ? "A session" : m.kind === "update" ? "Update" : "Copilot";
  const kid = m.topic !== T.id && T.kids?.find(k => k.id === m.topic);     // from a topic grouped into this one
  return `<article class="tpm ${m.kind === "you" ? "me" : ""}" data-mid="${m.id}">${m.kind === "decision" ? question(m) : m.kind === "you" || m.kind === "session" ? `<div class="cm you">${esc(named(m.text, m.t))}</div>` : `<div class="cm ai">${md(named(m.text, m.t))}</div>`}
    <footer><small>${who} · ${esc(day(m.t))}${kid ? " · " + esc(kid.title) : ""}</small><button class="mv" data-move="${m.id}">Move</button></footer></article>`;
}
function sending() {                                     // what you just wrote here, and its answer as it comes
  const q = COP.queue.filter(x => x.topic === id).map(x => `<article class="tpm me"><div class="cm you">${esc(x.text)}</div><footer><small>Goes when the copilot's current answer ends</small></footer></article>`).join("");
  if (!mine || mine.topic !== id) return q;
  return `<article class="tpm me"><div class="cm you">${esc(mine.msg)}</div></article><article class="tpm"><div class="cm ai">${mine.t ? liveText(mine) : ""}</div><footer><small class="${mine.err ? "need" : ""}">${esc(mine.err ? "Not answered: " + mine.err : mine.status || "")}</small></footer></article>` + q;
}
function details() {
  const links = k => { const K = k.links || {}; return [...(K.sessions || []).map(p => byId(p) ? `<button class="mv lnk" data-ses="${esc(p)}">${esc(pidName(p))}</button>` : `<small>${esc(p.split("@")[0])}, ended</small>`),
    ...[...(K.prs || []), ...(K.runs || []), ...(K.urls || [])].map(u => `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(tkLink(u))}</a>`)].join(" "); };
  return T.trk.map(k => `${T.trk.length > 1 ? `<h4>${esc(k.title)}</h4>` : ""}<div>${esc(k.status)}${k.eta && !tkClosed(k) ? ` · ETA ${esc(k.eta)}` : ""}${k.proofwhy ? " · " + esc(k.proofwhy) : k.blocked_by ? " · " + esc(named(k.blocked_by)) : ""}</div>
    ${(k.stages || []).length ? `<div>${k.stages.map(s => s === k.stage ? `<b>${esc(s)}</b>` : `<small>${esc(s)}</small>`).join(" → ")}</div>` : ""}<div>${links(k)}</div>
    <h4>History</h4>${(k.hist || []).slice().reverse().map(h => `<div><small>${esc(day(h.t))}</small> ${esc(named(h.text, h.t))}</div>`).join("")}
    <div class="tpa"><button class="btn" data-untrack="${esc(k.id)}">Stop tracking</button></div>`).join("")
    + (T.kids.length ? `<h4>Topics in this one</h4>${T.kids.map(k => `<div class="tpa"><span style="flex:1;min-width:0;align-self:center">${esc(named(k.title))}${k.by === "copilot" ? " <small>by the copilot</small>" : ""}</span><button class="btn" data-apart="${esc(k.id)}">Take out</button></div>`).join("")}` : "")
    + `<div class="tpa"><button class="btn" data-pin="${T.pin ? "" : 1}">${T.pin ? "Unpin" : "Pin"}</button><button class="btn" data-merge>Merge into…</button></div>`
    + (T.decided.length ? `<h4>You decided</h4>${`<div class="tpw">${T.decided.map(d => `<small>${esc(day(d.t))}</small><div>${esc(d.title)}: ${esc(d.text)}</div>`).join("")}</div>`}` : "")
    + (T.asks.length ? `<h4>What you asked for</h4>${T.asks.map(ask).join("")}` : "") + (T.trk.length ? "" : `<div><small>Nothing is tracked here any more. ${T.pin ? "Pinned, so the topic stays." : "The messages stay for 30 days."}</small></div>`);
}

function draw() {
  if (!on || held()) return;
  const fl = flow(); el.classList.toggle("fl", fl && !!F); el.classList.toggle("in", id !== null);
  if (fl) { flowJs(); F?.draw(); if (F && id === null) return; }
  const t = id !== null && T?.key === id ? T : null, wait = bad ? `<div class="tpe">Topics didn't load: ${esc(bad)}. Trying again.</div>` : `<div class="tpe">Loading…</div>`;
  put(head, id === null ? `<b>${fl ? "Flow" : "Topics"}</b>${plain_ ? `<button class="btn" data-flow>Flow</button>` : ""}${COP.cur && !fl ? `<button class="btn" data-all aria-pressed="${all}">${all ? "Only " + esc(copName(COP.cur)) : "All projects"}</button>` : ""}`
    : `<button class="btn" data-back>Back</button><b title="${esc(t?.title || "")}">${esc(named(t?.title || ""))}</b>${t && id !== UNFILED ? `<button class="btn" data-info aria-expanded="${info}">Details</button>` : ""}`);
  const put_ = (t?.kids || []).filter(k => k.by === "copilot");      // the copilot's own grouping: yours to undo
  const pl = t && fl && id !== UNFILED ? F?.place(id, was) || "" : "";
  note.hidden = !t || !(t.now || t.open || put_.length || pl);
  put(note, t ? pl + (t.now ? `<div><span>Now:</span> ${esc(named(t.now))}</div>` : "") + (t.open ? `<div><span>Open:</span> ${esc(named(t.open))}</div>` : "")
    + put_.map(k => `<div class="tpa"><span style="flex:1;min-width:0;align-self:center">The copilot put “${esc(named(k.title))}” in this topic.</span><button class="btn" data-apart="${esc(k.id)}">Undo</button><button class="btn" data-keep="${esc(k.id)}">Keep</button></div>`).join("") : "");
  more.hidden = !t || !info; put(more, t && info ? details() : "");
  foot.hidden = !t || id === UNFILED;
  if (t) { const h = holder(t); put($("small", foot), h === COP.cur ? "" : `Goes to the ${esc(copName(h))} copilot`); $("small", foot).hidden = h === COP.cur; ta.placeholder = `Write in “${t.title}”`; }
  if (id === null) return put(body, L && !fl ? list() : wait);
  if (!t) return put(body, wait);
  const end = body._t !== id || body.scrollTop + body.clientHeight >= body.scrollHeight - 40, ms = [...(older.get(id) || []), ...t.msgs];
  put(body, ((older.get(id)?.more ?? t.more) ? `<button class="tpf" data-older>Older messages</button>` : "") + (ms.map(msg).join("") + sending() || `<div class="tpe">${id === UNFILED ? "Everything is filed." : "Nothing said here yet. What you write goes to the copilot that tracks it."}</div>`));
  if (end) body.scrollTop = body.scrollHeight;
  body._t = id;
}

// ── data: asked for when it opens, and again when the server says something changed ──
async function load() {
  const n = ++req, at = id;
  if (flow()) { F?.load(); if (at === null) return draw(); }
  try {
    const j = await api(at === null ? "/api/topics" : "/api/topic?id=" + encodeURIComponent(at === UNFILED ? "" : at));
    await free();
    if (n !== req || !on) return;
    bad = "";
    if (at === null) L = j;
    else {
      const old = older.get(at), first = j.msgs[0]?.id || 0;   // what newer messages pushed out of the last 60 joins the older ones
      if (old && T?.key === at) old.push(...T.msgs.filter(m => m.id < first && m.id > (old.at(-1)?.id || 0)));
      T = Object.assign(j, {key: at});
      if (mine && !mine.live && !mine.err && mine.topic === at && mine.over) mine = null;     // it is in the thread now
      const last = j.msgs.at(-1)?.id || 0;
      if (at !== UNFILED && last > seen && !document.hidden) { seen = last; api("/api/topic", {op: "seen", id: at}).catch(() => {}); }
    }
    draw();
  } catch (e) {
    if (n !== req || !on) return;
    if (at !== null && /no such topic/.test(e.message)) { toast("That topic is gone"); return back(true); }
    bad = e.message; draw(); setTimeout(() => { if (n === req && on) load(); }, 4000);
  }
}
export function changed() {
  if (!on || !COP.open || soon) return;
  draw();                                                 // at once what the page knows itself (the copilot shown, an answer given)
  soon = setTimeout(() => { soon = 0; load(); }, 200);
}
function follow() {                                       // while your message is being answered
  clearInterval(tick);
  tick = setInterval(() => {
    const q = COP.items?.findLast(x => x.k === "ai" && x.topic && x.live);
    if (q && q !== mine) mine = q;                        // one that had waited its turn
    if (mine && !mine.live && !mine.over) { mine.over = true; load(); }
    if (!mine?.live && !COP.queue.some(x => x.topic)) { clearInterval(tick); tick = 0; }
    draw();
  }, 150);
}
async function elsewhere(cop, a) {                        // to another copilot than the one in the chat
  const gone = "the connection dropped. If it was sent, the answer shows here when it ends";
  try {
    const r = await fetch("/api/copilot", {method: "POST", headers: BH(), body: JSON.stringify({msg: a.msg, topic: a.topic, run: a.run, ...(cop ? {cop} : {})})});
    if (!r.ok) { const j = await r.json().catch(() => ({})); a.err = j.error || "baton answered " + r.status; }
    else { await copRead(r, a, {abort: () => r.body.cancel().catch(() => {})}); if (!a.ended) a.err = gone; }
  } catch (e) { a.err = gone; }
  a.live = false; a.status = "";
}
function send() {
  const text = ta.value.trim(); if (!text || !T || T.key !== id) return;
  const cop = holder(T);
  if (mine?.live && mine.own) return toast("Wait for this answer first");
  ta.value = ""; ta.style.height = ""; localStorage.removeItem(draftKey());
  if (cop === COP.cur) { const busy = COP.busy; copSend(text, {topic: id}); if (!busy) mine = COP.items.at(-1); }
  else { mine = {k: "ai", own: true, topic: id, msg: text, t: "", acts: [], status: "thinking…", live: true, n: 0, run: Math.random().toString(36).slice(2, 10) + Date.now().toString(36)}; elsewhere(cop, mine); }
  draw(); body.scrollTop = body.scrollHeight; follow();
}
async function op(o, no) {                                // one of your changes to topics; what it says if it fails
  try { await api("/api/topic", o); older.delete(id); load(); return true; } catch (e) { toast(no + ": " + e.message, true); return false; }
}
function pick(head, none, fn) {                           // choose a topic
  const show = () => overlay(`<div class="form"><h2>${head}</h2></div><div class="menu">${L.topics.filter(t => t.id !== id).sort((a, b) => b.live - a.live || b.t - a.t).map(t => `<button data-to="${esc(t.id)}">${esc(named(t.title))}<small>${esc(copName(holder(t)))}</small></button>`).join("")}${none ? `<button data-to="">Not filed<small>about no topic</small></button>` : ""}</div>`, "",
    e => { const b = e.target.closest("[data-to]"); if (b) { closeOv(); fn(b.dataset.to); } });
  api("/api/topics").then(j => { L = j; show(); }, e => toast("The topics didn't load: " + e.message, true));
}

// ── where you are ──
function go(to) {                                         // null: the list
  if (id === null) top = body.scrollTop;
  older.delete(to); id = to; T = null; info = false; seen = 0; bad = ""; body._t = null; was = to === null || !flow() ? "" : F?.news(to) || "";
  ta.value = to === null ? "" : localStorage.getItem(draftKey()) || ""; draw();
  if (to === null) body.scrollTop = top; else if (!phone() && to !== UNFILED) ta.focus();
  copGrow(ta); load();
}
export function open(to = null) {
  const log = $("#coplog");
  if (!on) { log._top = log.scrollTop; on = true; id = null; plain_ = false; }
  $("#cop").classList.add("tpon"); $("#flowback")?.remove();
  if (phone()) { sheetIn(4); if (to !== null) sheetIn(5); }
  go(to);
}
function hide() {
  on = false; clearTimeout(soon); soon = 0; req++;
  $("#cop").classList.remove("tpon");
  const log = $("#coplog"); log.scrollTop = COP.stick ? log.scrollHeight : log._top;
}
export function close() {                                 // straight to the chat
  if (!on) return;
  hide();
  const n = {4: 1, 5: 2}[history.state?.m];
  if (n) { clearTimeout(SHEET.out); SHEET.out = setTimeout(() => { SHEET.out = 0; }, 500); history.go(-n); }
}
export function back(any) {                               // one step; the phone's Back comes here (true: it was ours)
  if (!on || !COP.open || (!any && !phone())) return false;
  if (id === null) hide(); else { go(null); if (phone()) sheetIn(4); }
  return true;
}
const step = () => phone() && history.state?.m === (id === null ? 4 : 5) ? history.back() : back(true);

el.addEventListener("pointerdown", e => {
  if (!e.isPrimary || e.button || !e.target.closest("button")) return;
  const p = press = {late: !!press?.late, after: press?.after || []}; setTimeout(() => unpress(p), 10000);
}, {passive: true, capture: true});
document.addEventListener("pointerup", () => { const p = press; if (p) setTimeout(() => unpress(p), 400); }, {passive: true, capture: true});     // let go elsewhere: no click comes
document.addEventListener("pointercancel", () => unpress(press), {passive: true, capture: true});     // it was a scroll
document.addEventListener("click", () => { const p = press; if (p) { press = null; setTimeout(() => settle(p)); } }, true);     // the button's own work first, then what waited
el.addEventListener("click", async e => {
  const b = e.target.closest("button"); if (!b || b.closest(".flw")) return;
  const d = b.dataset;
  if (d.top !== undefined) { if (phone()) sheetIn(5); return go(d.top); }
  if (d.back !== undefined) return step();
  if (d.all !== undefined) { all = !all; return draw(); }
  if (d.fold) { d.fold === "done" ? done = !done : asks = !asks; return draw(); }
  if (d.info !== undefined) { info = !info; return draw(); }
  if (d.flow !== undefined) { plain_ = false; return go(null); }
  if (d.fl) { if (await F.mark(d.fl, id) && d.fl !== "focus" && id !== null) step(); return draw(); }
  if (d.flowon !== undefined) { if (await op({op: "flow", on: !!d.flowon}, "Not changed")) { plain_ = false; poll(); } return; }
  if (d.send !== undefined) return send();
  if (d.move) return pick("Move to", id !== UNFILED, to => op({op: "move", msg: +d.move, id: to}, "Not moved"));
  if (d.pin !== undefined) return op({op: "pin", id, on: !!d.pin}, "Not changed");
  if (d.short !== undefined) return op({op: "short", on: !!d.short}, "Not changed");
  if (d.old !== undefined) return op({op: "old", on: !!d.old}, "Not changed");
  if (d.apart) return op({op: "apart", id: d.apart}, "Not taken out");
  if (d.keep) return op({op: "keep", id: d.keep}, "Not changed");
  if (d.merge !== undefined) { const at = id; return pick(`Merge “${esc(named(T.title))}” into`, false, async to => { if (await op({op: "merge", id: at, into: to}, "Not merged") && id === at) go(to); }); }
  if (d.ses) { if (phone()) copToggle(false); return wlOpen(d.ses); }
  if (d.decOpen !== undefined) return decOpen();
  if (d.ans) { const x = decItems().find(x => x.kind === "question" && x.q === d.q); if (!x) return; b.parentElement.querySelectorAll("button").forEach(b => { b.disabled = true; }); return decAnswer(x, +d.ans, ""); }
  if (d.ask) { b.disabled = true; await akAct(d.ask, d.id); return load(); }
  if (d.untrack) { if (!confirm("Stop tracking this? The copilot can start it again.")) return; try { await api("/api/tracker/untrack", {id: d.untrack}); poll(); load(); } catch (x) { toast(x.message, true); } return; }
  if (d.older !== undefined) {
    const had = older.get(id) || [], at = id, h = body.scrollHeight; b.disabled = true;
    try { const j = await api(`/api/topic?id=${encodeURIComponent(at === UNFILED ? "" : at)}&before=${(had[0] || T.msgs[0]).id}`); if (at !== id) return;
      older.set(at, Object.assign([...j.msgs, ...had], {more: j.more})); draw(); body.scrollTop += body.scrollHeight - h; }
    catch (x) { b.disabled = false; toast("Older messages didn't load: " + x.message, true); }
  }
});
ta.addEventListener("input", () => { copGrow(ta); ta.value.trim() ? localStorage.setItem(draftKey(), ta.value) : localStorage.removeItem(draftKey()); });
el.addEventListener("keydown", e => {
  if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); return step(); }
  if (e.target === ta && e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); }
});
