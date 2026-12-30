// The flow, in the copilot panel (owner, 2026-12-27): topics hang off what they wait for, down the page in the order things happen.
// It stands where the Topics list stood; a topic still opens its thread (page/topics.js, which loads this file the first time the
// flow is shown). What each topic is right now comes worked out from the server (bin/topicflow.py); nothing is decided here.
const css = document.createElement("style");
css.textContent = `
.flw{display:none;flex-direction:column;min-height:0;min-width:0;height:100%;background:var(--bg);color:var(--body);line-height:1.45}
.flw{--soft:color-mix(in oklab,var(--dim) 76%,var(--text))} #coptopics .flw small{color:var(--soft)} #coptopics .flw .need{color:color-mix(in oklab,var(--acc) 66%,var(--text))!important}
#coptopics.fl>.flw{display:flex} #coptopics.fl:not(.in)>:not(.flw){display:none!important} #coptopics.fl.in:not(.big)>.flw{display:none}
#cop.tpon #coptopics.fl.in.big{display:grid;grid-template:auto auto auto minmax(0,1fr) auto/minmax(0,5fr) minmax(0,6fr)} #coptopics.fl.in.big>*{grid-column:2} #coptopics.fl.in.big>.flw{grid-area:1/1/-1/2;border-right:1px solid var(--line2)}
#coptopics.fl.in.big>.tph{grid-row:1} #coptopics.fl.in.big>.tpn{grid-row:2} #coptopics.fl.in.big>.tpd{grid-row:3} #coptopics.fl.in.big>.tpb{grid-row:4} #coptopics.fl.in.big>.tpc{grid-row:5}
#cop.focusmode:has(#coptopics.fl)>:is(#coptopics,.coph,.copsw,.roomnav,.copwait,.copstat){width:min(100%,1400px)}
.flw b,.flw h3{font-weight:600;color:var(--text)} #coptopics .flw h3{margin:0;padding:0;font-size:var(--cm);color:var(--text)} .flw p{margin:0}
.flw button,.flw input{font:inherit;color:inherit} .flw button{cursor:pointer} .flw :is(button,input):focus-visible{outline:2px solid var(--focus);outline-offset:-2px}
.flw .bt{min-height:28px;padding:0 10px;border:1px solid var(--line2);background:none;color:var(--text2);white-space:nowrap} .flw .bt:hover{background:var(--hover);color:var(--text)} .flw .bt[aria-pressed=true],.flw .bt.pri{background:var(--text);border-color:var(--text);color:var(--bg)}
.flw .ft{display:flex;align-items:center;gap:8px;flex:none;min-height:44px;padding:6px 8px 6px 12px;border-bottom:1px solid var(--line2)} .flw .ft>div{flex:1;min-width:0} .flw .ft small{display:block}
.flw .fd{color:var(--soft)} .flw .sc{flex:1;min-height:0;overflow-y:scroll;overscroll-behavior:contain}
.flw .say{flex:none;max-height:40%;overflow-y:auto;padding:9px 12px;border-bottom:1px solid var(--line2);background:var(--panel);display:flex;gap:10px;align-items:center} .flw .say p{flex:1;min-width:0;color:var(--text);overflow-wrap:anywhere}
.flw .foc{border-bottom:1px solid var(--line2);padding:4px 0} .flw .foc>div{display:flex;align-items:center;padding:3px 8px 3px 12px} .flw .foc>div>span{flex:1}
.flw .fr{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:0 12px;align-items:center;width:100%;min-height:28px;padding:4px 12px;border:0;background:none;text-align:left} .flw .fr:hover{background:var(--hover)} .flw .fr b,.flw .fr span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap} .flw .fr span{max-width:46cqw;text-align:right;color:var(--text2)}
.flw .line{padding:12px 12px 4px} .flw .fg{position:relative;padding:0 0 14px 24px} .flw .fg::before{content:"";position:absolute;left:6px;top:9px;bottom:-9px;border-left:2px solid var(--line2)} .flw .fg:last-child::before{bottom:14px}
.flw .fh{position:relative;display:flex;gap:8px;align-items:baseline;width:100%;padding:0 0 6px;border:0;background:none;text-align:left} .flw .fh h3{min-width:0;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden} .flw .fh>span{flex:none;margin-left:auto;max-width:50%;text-align:right;color:var(--soft)}
.flw .fh::before{content:"";position:absolute;left:-23px;top:4px;width:10px;height:10px;box-sizing:border-box;background:var(--bg);border:2px solid var(--text2);transform:rotate(45deg)} .flw .fnow>.fh::before{border-radius:50%;background:var(--text2)} .flw .fy>.fh::before{border-radius:50%;background:var(--acc);border-color:var(--acc)}
.flw .fs{margin:-3px 0 7px;color:var(--soft);font-size:12px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.flw .tp{position:relative;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:0 8px;width:100%;min-height:32px;margin:0 0 5px;padding:6px 9px;border:1px solid var(--line2);background:var(--panel);text-align:left;transition:background-color 120ms ease-out} .flw .tp:hover{background:var(--hover)}
.flw .tp::before{content:"";position:absolute;left:-19px;top:15px;width:18px;border-top:1px solid var(--line2)} .flw .tp:is(:hover,:focus-visible,.on)::before{border-color:var(--text2)}
.flw .tp b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:400;color:var(--text2)} .flw .tp:is(.new,.f) b{font-weight:600;color:var(--text)} .flw .tp.f{border-color:var(--text2)} .flw .tp.on{background:var(--panel2)}
.flw .tp p{grid-column:1/-1;font-size:12px;color:var(--soft);display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere} .flw .tp.new p{color:var(--text2);-webkit-line-clamp:2} .flw .tp small{white-space:nowrap}
.flw :is(.fh.new h3,.tp.new b)::before{content:"";display:inline-block;width:6px;height:6px;margin:0 7px 2px 0;border-radius:50%;background:var(--text)} .flw .tp.fq{border-style:dashed;background:none} #coptopics .flw .tp small.ck{color:var(--text);border-bottom:1px solid var(--text2)}
.flw .ask{display:flex;gap:6px;align-items:center;margin:0 0 7px} .flw .ask span{flex:1;min-width:0;color:var(--text2);font-size:12px;overflow-wrap:anywhere}
.flw .fold{display:flex;gap:8px;width:100%;min-height:34px;align-items:center;padding:4px 12px;border:0;border-top:1px solid var(--line);background:none;color:var(--text2);text-align:left} .flw .fold:hover{background:var(--hover)} .flw .fold span{margin-left:auto;color:var(--soft)}
.flw a.bt{display:inline-flex;align-items:center;text-decoration:none}
.flw .in{padding:4px 12px 10px} .flw .in .tp::before{display:none} .flw .hit{padding:8px 12px;border-bottom:1px solid var(--line);overflow-wrap:anywhere} .flw .hit p{margin-bottom:4px}
.flw .fb{flex:none;display:flex;gap:6px;padding:8px;border-top:1px solid var(--line2)} .flw input{flex:1;min-width:0;min-height:32px;padding:0 9px;border:1px solid var(--line2);border-radius:0;background:var(--field);color:var(--text)} .flw input::placeholder{color:var(--soft)}
.flw{container-type:inline-size} .flw .cols{display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));align-items:start;gap:0 12px} .flw .cols .line{padding-bottom:0}
/* a small request: one line of words, its state and who holds it. Pressed, it opens to the whole of it */
.flw .tp.fsm{border-color:transparent;background:none;margin:0;padding-block:4px} .flw .tp.fsm:hover{background:var(--hover)} .flw .tp.fsm small{max-width:40cqw;overflow:hidden;text-overflow:ellipsis} .flw .cols .tp.fsm small{max-width:130px}
.flw .tp.fop b{white-space:normal;overflow-wrap:anywhere;color:var(--text)} .flw .tp.fop p{display:block} .flw .fg:has(.fsm:last-child){padding-bottom:12px}
@container (min-width:700px){.flw .foc{display:grid;grid-template-columns:auto repeat(var(--f),minmax(0,1fr));padding:0} .flw .foc>div{flex-direction:column;align-items:flex-start;gap:4px;padding:8px 12px} .flw .foc .fr{display:block;padding:8px 10px;border-left:1px solid var(--line)} .flw .foc .fr :is(b,span){display:block;max-width:none;text-align:left}}
@media (max-width:820px),(pointer:coarse){.flw :is(.bt,.tp,.fold,.fr,.fh,input){min-height:44px} .flw .bt{min-width:44px} .flw input{font-size:16px} .flw button.fh{align-items:center;padding:0} .flw .fh::before{top:17px} .flw .fh:not(button){min-height:0;align-items:baseline;padding-bottom:6px} .flw .fh:not(button)::before{top:5px} .flw .fg::before{top:18px} .flw .tp::before{top:21px} .flw :is(.tp p,.fs,.ask span){font-size:13px} .flw .ft{flex-wrap:wrap} .flw .ft>div{flex:1 1 140px}}
@media (prefers-reduced-motion:reduce){.flw .tp{transition:none}}`;
document.head.append(css);

const HOUR = 3600, SHOW = 3, WIDE = 700;
const opened = new Set();                               // requests shown in full
let H, el, box, V = null, bad = "", edit = false, only = false, say = null, hits = null, big = false, pend = 0, told = null, kept = null;
const fold = new Set();
const hm = t => ghm(t), day = t => { const d = new Date(t * 1000); return d.getDate() + " " + d.toLocaleDateString([], {month: "short"}); };
const at = t => day(t) === day(Date.now() / 1000) ? hm(t) : day(t);
const plain = s => named(String(s || "").replace(/[*_`#]/g, ""));
const T = i => V.topics.find(t => t.id === i), G = k => V.gates.find(g => g.k === k);
const openT = i => { kept = box[2].scrollTop; H.open(i); };
const inn = t => t.st === "live" || t.st === "done";
const order = (a, b) => b.need - a.need || b.foc - a.foc || b.new - a.new || !!a.small - !!b.small || (a.at === "wait" && b.at === "wait" ? (a.until_t || 9e9) - (b.until_t || 9e9) : 0) || b.last - a.last;

// ── what is on the line ──
const NOW = {you: ["You", "only you can do these", "fy"], done: ["Finished", "since you looked", "fnow"], wait: ["Waiting", "each for its own thing", "fnow"], run: ["Running", "nothing needed", "fnow"]};
const groups = () => V.order.map(k => ({...(NOW[k] ? {k, title: NOW[k][0], sub: NOW[k][1], c: NOW[k][2]} : G(k)), xs: V.topics.filter(t => t.at === k).sort(order)})).filter(g => g.xs.length);
const when = g => g.failed ? "failed" : g.sub || (g.kind === "topic" ? g.t && !g.guess ? "about " + at(g.t) : "no time yet" : g.kind === "time" ? "" : "no date");
const keep = t => (!only || t.new || t.need) && !(edit && (t.ask || t.run));            // core focus is for topics
const who = w => w === "main copilot" ? "Main" : String(w || "").replace(/ copilot$/, "");
function task(t) {                                        // something you asked for that has no topic
  const op = opened.has(t.id), s = t.need ? "" : t.st === "done" ? "done " + at(t.since) : t.until && t.at === "wait" ? "until " + plain(t.until) : t.wait ? "waiting" : "running";
  return `<button class="tp ${t.small && !op ? "fsm" : ""} ${op ? "fop" : ""} ${t.new ? "new" : ""}" data-id="${esc(t.id)}" aria-expanded="${op}"><b>${esc(plain(t.title))}</b><small>${esc((op ? [s] : [/^(running|waiting)$/.test(s) ? "" : s, who(t.who)]).filter(Boolean).join(" · "))}</small>${t.line && (op || !t.small) ? `<p>${esc(plain(t.line))}</p>` : ""}${op ? `<p>You asked ${esc(at(t.asked))}. ${t.st === "done" ? "It was with" : "It is with"} ${esc(who(t.who))}${t.until ? `, waiting for: ${esc(plain(t.until))}` : ""}.</p>` : ""}</button>`;
}
// a production run that failed (bin/prodact.py): what failed where, and why. Pressed, it says which run, with the way there
const cut = s => s.length > 70 ? s.slice(0, 69).trimEnd() + "…" : s;
function ranBad(t) {
  const r = t.run, op = opened.has(t.id);
  return `<button class="tp fsm fop" data-id="${esc(t.id)}" aria-expanded="${op}"><b>${esc(r.repo.split("/")[1])}: “${esc(cut(r.what || "action " + (r.action || "not known")))}” failed: ${esc(r.fail)}</b><small>${esc(at(r.end))}</small></button>`
    + (op ? `<div class="ask"><span>${esc(r.repo)}. Action ${esc(r.action || "not known for certain")}${r.issue ? `, #${esc(r.issue)}` : ""}, run ${esc(r.id)}.${r.done ? ` A later run of the same plan finished ${esc(at(r.done))}.` : ""}</span><a class="bt" href="${esc(r.run)}" target="_blank" rel="noopener noreferrer" data-ghout>Open the run</a></div>` : "");
}
function card(t) {
  if (t.run) return ranBad(t);
  if (t.ask) return task(t);
  if (t.small && !edit) return `<button class="tp fsm ${t.id === H.id() ? "on" : ""}" data-id="${esc(t.id)}"><b>${esc(named(t.title))}</b><small>${esc(state(t)[0])}</small></button>`;
  const right = edit ? `<small class="${t.foc ? "ck" : ""}">${t.foc ? "in focus" : "add"}</small>` : `<small>${t.new ? at(t.t) : t.st === "quiet" ? "leaves " + day(t.leaves) : t.eta ? "about " + at(t.eta) : t.vague ? "waiting" : t.nasks > 1 ? t.nasks + " asks" : ""}</small>`;
  return `<button class="tp ${t.foc ? "f" : ""} ${t.new ? "new" : ""} ${t.st === "quiet" ? "fq" : ""} ${t.id === H.id() ? "on" : ""}" data-id="${esc(t.id)}" ${edit ? `aria-pressed="${t.foc}"` : ""}><b>${esc(named(t.title))}</b>${right}${t.line ? `<p>${esc(plain(t.line))}</p>` : ""}</button>`
    + (t.old && !edit ? `<div class="ask"><span>Waiting for you for 7 days. Still want it?</span><button class="bt" data-still="${esc(t.id)}">Keep</button><button class="bt" data-park="${esc(t.id)}">Drop</button></div>` : "");
}
const shown = (g, n) => { let h = 0; const xs = g.xs.filter(keep); return fold.has(g.k) || edit ? xs : xs.filter(t => (h += t.small ? .6 : 1) <= n || t.new || t.foc || t.need || t.run || opened.has(t.id)); };      // five small ones take the room of three
function group(g, n = SHOW) {
  const xs = shown(g, n), rest = g.xs.filter(keep).length - xs.length, tag = g.id ? "button" : "div";
  if (only && !xs.length && !g.new) return "";
  return `<div class="fg ${g.c || ""}" data-g="${esc(g.k)}"><${tag} class="fh ${g.new ? "new" : ""}" ${g.id ? `data-id="${esc(g.id)}"` : ""}><h3>${esc(named(g.title))}</h3><span>${esc(when(g))}</span></${tag}>${g.note ? `<p class="fs">${esc(plain(g.note))}</p>` : ""}${xs.map(card).join("")}${rest > 0 ? `<button class="bt" data-fold="${esc(g.k)}">${rest} more, no change</button>` : ""}</div>`;
}
// wide: the line goes on in the next column, cut where the columns come out equally long, so none is left half empty. A column
// that is still the shorter one shows more of what it has folded
const size = (g, n) => 1 + (g.note ? .5 : 0) + shown(g, n).reduce((s, t) => s + (opened.has(t.id) ? 2.4 : t.small ? .65 : t.line ? 1.35 : .9) + (t.old ? .9 : 0), 0) + (g.xs.filter(keep).length > shown(g, n).length ? .8 : 0);
function columns(gs, most) {
  gs.forEach(g => { g.n_ = SHOW; });
  const tall = c => c.reduce((s, g) => s + size(g, g.n_), 0), full = cs => { const h = cs.map(tall); return h.reduce((a, b) => a + b) / h.length / Math.max(...h) + Math.min(...h) / Math.max(...h); };
  const cuts = (from, n) => n === 1 ? [[gs.slice(from)]] : gs.slice(from, gs.length - n + 1).flatMap((_, i) => cuts(from + i + 1, n - 1).map(r => [gs.slice(from, from + i + 1), ...r]));
  let cs = null, best = 0;                                // as many columns as fill well; else the number that fills best
  for (let n = most; n > 1 && best < 1.4; n--) for (const c of cuts(0, n)) { const f = full(c); if (f > best + 1e-9) { best = f; cs = c; } }
  const top = Math.max(...cs.map(tall));
  for (const c of cs) for (let more = true; more;) { more = false; for (const g of c) if (g.xs.filter(keep).length > shown(g, g.n_).length) { g.n_++; if (tall(c) > top) g.n_--; else more = true; } }
  return cs;
}
const line = () => { const gs = groups(), n = !big || H.id() === null ? Math.min(4, gs.length, Math.floor(el.clientWidth / 300)) : 1;
  if (n < 2) return `<div class="line">${gs.map(g => group(g)).join("")}</div>`;
  const cs = columns(gs, n); return `<div class="cols" style="--n:${cs.length}">${cs.map(c => `<div class="line">${c.map(g => group(g, g.n_)).join("")}</div>`).join("")}</div>`; };

function state(t) {
  if (t.need) return ["needs you", "need"];
  if (t.st === "done") return [t.why === "failed" ? "failed" : "finished", ""];
  const own = V.gates.find(g => g.id === t.id), g = G(t.wait);
  if (t.eta) return ["about " + at(t.eta), ""];
  return [g ? (g.kind === "topic" ? "after " : g.kind === "time" ? "on " : "waits: ").replace("on ", /:/.test(g.title) ? "at " : "on ") + named(g.title) : own ? "no time yet" : t.vague ? "waiting" : "running", ""];
}
function focus() {
  const xs = V.focus.map(f => T(f.id)).filter(t => t && t.st !== "gone").sort((a, b) => b.need - a.need);
  return `<div class="foc" style="--f:${Math.max(1, xs.length)}"><div><span class="fd">Core focus, ${xs.length} of 5</span><button class="bt" data-edit aria-pressed="${edit}">${edit ? "Done" : "Change"}</button></div>${xs.map(t => { const [s, c] = state(t); return `<button class="fr" data-go="${esc(t.id)}"><b>${esc(named(t.title))}</b><span class="${c}">${esc(s)}</span></button>`; }).join("")}</div>`
    + (edit ? `<p class="fs" style="margin:0;padding:8px 12px">Tap a topic below to add it or take it out.</p>` : "");
}
function folds() {
  const of = s => V.topics.filter(t => t.st === s).sort((a, b) => b.since - a.since), gone = t => t.why === "parked" ? "You parked it" : t.why === "quiet" ? "No news or word from you since " + day(t.last) : (t.why === "failed" ? "Failed " : t.why === "done" ? "Finished " : "Not tracked since ") + day(t.since);
  const L = [["quiet", "Quiet", "dimmed after 48 hours", of("quiet"), card], ["said", "Said once", "nothing started yet", of("said"), card],
    ["gone", "Left", "search still finds them", of("gone").slice(0, 60), t => `<div class="ask"><span><b>${esc(named(t.title))}</b><br>${esc(gone(t))}</span><button class="bt" ${/done|failed|untracked/.test(t.why) ? "data-id" : "data-still"}="${esc(t.id)}">${/done|failed|untracked/.test(t.why) ? "Open" : "Bring back"}</button></div>`]];
  const cops = (V.cops || []).map(c => `<div class="ask"><span>${esc(copName(c.key))}</span><button class="bt" data-cop="${esc(c.key)}" aria-pressed="${c.in}">${c.in ? "In the flow" : "Left out"}</button></div>`).join("");
  return L.filter(f => f[3].length).map(([k, a, b, xs, f]) => `<button class="fold" data-fold="${k}" aria-expanded="${fold.has(k)}">${a} ${V.topics.filter(t => t.st === k).length}<span>${b}</span></button>${fold.has(k) ? `<div class="in">${xs.map(f).join("")}</div>` : ""}`).join("")
    + `<button class="fold" data-list>All topics as a list<span>unfiled, settings</span></button>`
    + (cops ? `<button class="fold" data-fold="cops" aria-expanded="${fold.has("cops")}">Personal<span>which copilots stay out</span></button>${fold.has("cops") ? `<div class="in">${cops}</div>` : ""}` : "");
}
const ASK = {doing: "running", waiting: "waiting", needs: "needs you", done: "done", noask: "answered"};
const ST = {gone: "left the flow", done: "finished", quiet: "quiet", said: "nothing started yet"};
const found = () => `<div class="hit fd">What you said, ${hits.length === 30 ? "the newest 30" : hits.length + " found"}</div>` + hits.map(h => `<div class="hit"><p>“${esc(plain(h.text))}” <small>${esc(day(h.t))}</small></p>${h.note ? `<p class="fd">${esc(plain(h.note))}</p>` : ""}${h.ask && T(h.ask) ? `<button class="bt" data-go="${esc(h.ask)}">Show in the flow</button> <small>${esc([h.until ? "until " + plain(h.until) : ASK[h.state], who(h.who)].filter(Boolean).join(" · "))}</small>` : h.id
  ? `<button class="bt" data-id="${esc(h.id)}">${esc(named(h.title))}</button> <small>${esc(ST[h.st] || state(T(h.id) || {st: "live"})[0])}</small>` : `<small>${esc(ASK[h.state] || "never became a topic")}</small>`}</div>`).join("");

// ── drawing ──
const put = (n, h) => { if (n._h !== h) n.innerHTML = n._h = h; };
export function draw() {
  if (!el || H.held()) return;                            // a button is being pressed: drawn once its click has run
  const [top, note, sc] = box;
  if (!V) { note.hidden = true; return put(sc, `<div class="tpe">${bad ? `The flow didn't load: ${esc(bad)}. Trying again.` : "Loading…"}</div>`); }
  const n = V.topics.filter(t => t.new && inn(t)).length, [from, till] = V.away, s = Date.now() / 1000, back = till && s - till < HOUR, h = Math.round((till - from) / HOUR);
  put(top, `<div><b>${back ? `You were away ${h < 48 ? h + " h" : Math.floor(h / 24) + " days"}` : n ? `${n} changed` : "Nothing new"}</b><small>${back ? `${n || "Nothing"} new since ${at(from)}` : `${hm(s)}, ${day(s)}`}</small></div>${n || only ? `<button class="bt" data-only aria-pressed="${only}">Only changes</button><button class="bt" data-seen>Seen</button>` : ""}`);
  if (told) say = told.live ? {text: told.t ? plain(told.t) : "Asking the copilot…"} : {text: told.err ? "Not answered: " + told.err : plain(told.t), chat: 1};
  note.hidden = !say;
  if (say) put(note, `<p>${esc(say.text)}</p>${say.undo ? `<button class="bt" data-undo>Undo</button>` : ""}${say.chat ? `<button class="bt" data-chat>Open chat</button>` : ""}<button class="bt" data-hush aria-label="Close">OK</button>`);
  put(sc, hits ? found() : focus() + (V.topics.some(inn) ? line() : `<div class="tpe">Nothing is under way. A topic shows here when work on it starts, when it gets a date, or when you mention it again.</div>`) + folds());
  if (kept !== null && H.id() === null) { sc.scrollTop = kept; kept = null; }
  const f = $("[data-find]", el); f.textContent = hits ? "Clear" : "Search";
}
export async function load() {
  const n = ++pend;
  try { const j = await api("/api/flow"); await H.free(); if (n !== pend) return; j.topics.push(...j.tasks, ...(j.runs || []).map(r => ({id: "run:" + r.id, run: r, title: "", at: "done", st: "done", small: true, last: r.end, since: r.end}))); V = j; bad = ""; }
  catch (e) { if (n !== pend) return; bad = e.message; setTimeout(() => n === pend && load(), 4000); }
  draw();
}
// H: the Topics panel: id() the open thread or null, open(id), list(), chat(); held() while a button is pressed, free() when it is over
export function mount(host, h) {
  H = h; el = document.createElement("div"); el.className = "flw";
  el.innerHTML = `<div class="ft"></div><div class="say" role="status" hidden></div><div class="sc" tabindex="-1"></div><div class="fb"><input placeholder="Tell baton, or search" aria-label="Tell baton, or search what you said" enterkeyhint="send"><button class="bt" data-find>Search</button><button class="bt pri" data-tell>Tell</button></div>`;
  box = [...el.children]; host.prepend(el);
  el.addEventListener("click", click);
  $("input", el).addEventListener("keydown", e => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); tell(); } else if (e.key === "Escape" && hits) { e.stopPropagation(); hits = null; draw(); } });
  new ResizeObserver(() => { const b = host.clientWidth >= WIDE, c = Math.floor(host.clientWidth / 300); if (b !== big || c !== host._c) { big = b; host._c = c; host.classList.toggle("big", b); draw(); } }).observe(host);
}
async function op(o, text) {                              // one of your changes; text(answer) says what it did
  try { const r = await api("/api/topic", o); told = null; say = text ? {text: text(r), undo: r.undo} : null; await load(); return true; }
  catch (e) { toast(e.message[0].toUpperCase() + e.message.slice(1), true); return false; }
}
const setFocus = (i, on) => op({op: "focus", id: i, on}, r => on ? `${T(i).title} is core focus.${r.out ? ` ${r.out} made room: you last touched it longest ago.` : ""}` : `${T(i).title} is no longer core focus. It stays in the flow.`);
function go(i) {                                          // a focus line: to its place in the flow. Only the flow scrolls, never the page around it
  if (hits) { hits = null; $("input", el).value = ""; opened.add(i); draw(); }
  const sc = box[2], g = V.gates.find(g => g.id === i), t = T(i);
  if (!(g && !t.need)) { const k = groups().find(g => g.xs.some(x => x.id === i))?.k; if (!k) return openT(i); if (!sc.querySelector(`.tp[data-id="${CSS.escape(i)}"]`)) { fold.add(k); only = false; draw(); } }
  const x = sc.querySelector(g && !t.need ? `.fh[data-id="${CSS.escape(i)}"]` : `.tp[data-id="${CSS.escape(i)}"]`); if (!x) return openT(i);
  const a = x.getBoundingClientRect(), b = sc.getBoundingClientRect();
  sc.scrollTop += a.top - b.top - Math.max(0, (b.height - a.height) / 2); x.focus({preventScroll: true});
}
async function toggle(t) {                                // a request, in full and back. Opened is seen
  opened.has(t.id) ? opened.delete(t.id) : opened.add(t.id); draw();
  $(`.tp[data-id="${CSS.escape(t.id)}"]`, el)?.focus({preventScroll: true});
  if (t.new) try { await api("/api/topic", {op: "looked", ids: [t.id]}); await load(); } catch { }
}
async function tell() {
  const i = $("input", el), text = i.value.trim(); if (!text) return i.focus();
  if (told?.live) return toast("Wait for this answer first");
  i.value = ""; hits = null;
  try {                                                   // plain enough to do at once; else the copilot reads it
    const r = await api("/api/topic", {op: "tell", text});
    if (r.did) { told = null; say = {text: r.did, undo: r.undo}; return load(); }
  } catch (e) { i.value = text; return toast("Not sent: " + e.message, true); }
  told = H.ask(text, () => { draw(); if (!told?.live) load(); }); draw();
}
async function find() {
  const i = $("input", el), q = i.value.trim();
  if (hits) { hits = null; i.value = ""; return draw(); }
  if (!q) return i.focus();
  try { hits = (await api("/api/flow?q=" + encodeURIComponent(q))).said; draw(); box[2].scrollTop = 0; } catch (e) { toast("Search didn't work: " + e.message, true); }
}
function click(e) {
  const b = e.target.closest("button"); if (!b) return; const d = b.dataset;
  if (d.id && (T(d.id)?.ask || T(d.id)?.run)) return toggle(T(d.id));
  if (d.id) return edit && b.matches(".tp") ? setFocus(d.id, !T(d.id).foc) : openT(d.id);
  if (d.go) return go(d.go);
  if (d.fold) { fold.has(d.fold) ? fold.delete(d.fold) : fold.add(d.fold); return draw(); }
  if (d.edit !== undefined) { edit = !edit; return draw(); }
  if (d.only !== undefined) { only = !only; return draw(); }
  if (d.seen !== undefined) { only = false; return op({op: "looked", ids: V.topics.filter(t => t.new).map(t => t.id)}); }
  if (d.undo !== undefined) return op({op: "undo", rows: say.undo});
  if (d.hush !== undefined) { say = told = null; return draw(); }
  if (d.chat !== undefined) { say = told = null; draw(); return H.chat(); }
  if (d.still) return op({op: "still", id: d.still}, () => `${T(d.still).title} stays.`);
  if (d.park) return op({op: "park", id: d.park}, () => `${T(d.park).title} left the flow. It comes back when you mention it.`);
  if (d.cop) return op({op: "flowcop", cop: d.cop, on: b.getAttribute("aria-pressed") !== "true"});
  if (d.list !== undefined) return H.list();
  if (d.find !== undefined) return find();
  if (d.tell !== undefined) return tell();
}
// what a thread shows of the topic's place: what was new when you opened it, what it waits for, and your marks
export function place(i, was) {
  const t = V && T(i); if (!t) return "";
  const g = G(t.wait) || G(t.after), f = V.focus.find(f => f.id === i), wait = V.topics.filter(x => x.st === "live" && x.wait === "topic:" + i);
  return (was ? `<div><span>New since you looked:</span> ${esc(plain(was))}</div>` : "")
    + `<div><span>Waits for:</span> ${esc([t.need ? "you" : "", g ? named(g.title) + (g.kind === "topic" && g.t && !g.guess ? ", about " + at(g.t) : "") : ""].filter(Boolean).join(", then ") || "nothing")}</div>`
    + (t.asks?.length ? `<div><span>You asked:</span> ${t.asks.map(a => `“${esc(plain(a))}”`).join(", ")}${t.nasks > t.asks.length ? ` and ${t.nasks - t.asks.length} more` : ""}</div>` : "")
    + (wait.length ? `<div><span>Behind it:</span> ${esc(wait.slice(0, 4).map(x => named(x.ask && x.title.length > 60 ? x.title.slice(0, 59) + "…" : x.title)).join(", "))}${wait.length > 4 ? ` and ${wait.length - 4} more` : ""}</div>` : "")
    + (f ? `<div><span>Core focus:</span> ${esc(f.why)}</div>` : "")
    + `<div class="tpa"><button class="btn" data-fl="focus" aria-pressed="${!!f}">${f ? "In core focus" : "Core focus"}</button><button class="btn" data-fl="park">Not now</button><button class="btn" data-fl="own">Personal</button></div>`;
}
export const news = i => { const t = V && T(i); return t?.new ? t.line : ""; };
export async function mark(what, i) {                     // the thread's own buttons; true: it left, so the thread closes
  const t = T(i), name = t.title;
  if (what === "focus") { await setFocus(i, !t.foc); return false; }
  if (what === "park") return op({op: "park", id: i}, () => `${name} left the flow. It comes back when you mention it.`);
  return op({op: "own", id: i, on: true}, () => `${name} is personal now: it stays out of the flow.`);
}
