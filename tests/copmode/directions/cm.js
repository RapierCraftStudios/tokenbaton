// copilot mode: shared renderers for both directions (a.html, b.html). One card, one ask, one row, one line: every item
// the copilot shows is one of these four. Data: /__copmode/data.json (tests/copmode/data.py), or window.CM_DATA when inlined.
"use strict";
const CM = {};
CM.esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[c]);
const esc = CM.esc;
CM.theme = () => { const t = new URLSearchParams(location.search).get("theme"); document.documentElement.dataset.theme = t === "light" ? "light" : "dark"; };
CM.load = async () => window.CM_DATA || (await (await fetch("/__copmode/data.json")).json());
CM.phone = () => matchMedia("(max-width:699px)").matches;

// one icon set: 16 px, 1.5 stroke, square caps
const P = {
  menu: "M2 4h12M2 8h12M2 12h12", more: "M3 8h.01M8 8h.01M13 8h.01", x: "M4 4l8 8M12 4l-8 8", check: "M3 8.5l3 3 7-7",
  up: "M8 13V3M4 7l4-4 4 4", clip: "M10.5 5.5l-4.8 4.8a1.4 1.4 0 002 2l5.3-5.3a2.8 2.8 0 00-4-4L3.7 8.3a4.2 4.2 0 006 6l4.3-4.3",
  mic: "M8 2.5a2 2 0 012 2v3.5a2 2 0 01-4 0V4.5a2 2 0 012-2zM4 8a4 4 0 008 0M8 12v2", ext: "M9 3h4v4M13 3L7 9M11 9.5V13H3V5h3.5",
  pen: "M10.5 2.5l3 3L6 13H3v-3z", page: "M4 2h5l3 3v9H4zM9 2v3h3", down: "M4 6l4 4 4-4", right: "M6 4l4 4-4 4", undo: "M5 4L2 7l3 3M2 7h7.5a3.5 3.5 0 010 7H7",
  back: "M10 4L6 8l4 4", bolt: "M9 2L4 9h4l-1 5 5-7H8z"};
CM.ico = (k, cls = "") => `<svg class="ico ${cls}" viewBox="0 0 16 16" aria-hidden="true"><path d="${P[k]}"/></svg>`;

CM.init = F => {
  CM.F = F; CM.now = F.now; CM.S = Object.fromEntries(F.sessions.sessions.map(s => [s.id, s]));
};
CM.name = id => CM.S[id]?.label || id || "";
CM.named = t => String(t || "").replace(/%\d+\b/g, m => CM.S[m] ? CM.S[m].label : m);
const STATE = {ask: "needs you", idle: "your move", busy: "working"};
CM.state = id => STATE[CM.S[id]?.state] || "";
CM.age = t => { const s = Math.max(0, CM.now - t); return s < 60 ? "now" : s < 3600 ? Math.round(s / 60) + "m" : s < 86400 ? Math.round(s / 3600) + "h" : Math.round(s / 86400) + "d"; };
CM.hm = t => new Date(t * 1000).toTimeString().slice(0, 5);

// ── markdown: paragraphs, lists, tables, code, bold, italic, links. Sketch blocks become chips; report links become page chips ──
CM.inline = t => esc(t).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").replace(/(^|[\s(])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>")
  .replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
CM.md = src => {
  const out = [], L = String(src || "").split("\n"); let i = 0;
  while (i < L.length) {
    const l = L[i];
    if (/^```/.test(l)) { const b = []; i++; while (i < L.length && !/^```/.test(L[i])) b.push(L[i++]); i++; out.push(`<pre><code>${esc(b.join("\n"))}</code></pre>`); continue; }
    if (/^\|/.test(l)) { const rows = []; while (i < L.length && /^\|/.test(L[i])) rows.push(L[i++]);
      const cells = r => r.replace(/^\||\|$/g, "").split("|").map(c => c.trim()); const body = rows.filter(r => !/^\|[\s:|-]+\|$/.test(r));
      out.push(`<table><tr>${cells(body[0]).map(c => `<th>${CM.inline(c)}</th>`).join("")}</tr>${body.slice(1).map(r => `<tr>${cells(r).map(c => `<td>${CM.inline(c)}</td>`).join("")}</tr>`).join("")}</table>`); continue; }
    if (/^\s*(\d+\.|[-*])\s/.test(l)) { const ord = /^\s*\d+\./.test(l), it = [];
      while (i < L.length && /^\s*(\d+\.|[-*])\s/.test(L[i])) it.push(L[i++].replace(/^\s*(\d+\.|[-*])\s/, ""));
      out.push(`<${ord ? "ol" : "ul"}>${it.map(x => `<li>${CM.inline(x)}</li>`).join("")}</${ord ? "ol" : "ul"}>`); continue; }
    if (!l.trim()) { i++; continue; }
    const p = []; while (i < L.length && L[i].trim() && !/^(```|\||\s*(\d+\.|[-*])\s)/.test(L[i])) p.push(L[i++]);
    out.push(`<p>${CM.inline(p.join(" "))}</p>`);
  }
  return out.join("");
};
CM.split = t => {               // text, sketch chips, page chips
  const chips = [];
  t = String(t || "").replace(/```baton-sketch\s*\n([\s\S]*?)```/g, (_, b) => { try { const j = JSON.parse(b); chips.push({k: "pen", label: j.title, kind: "sketch"}); } catch (e) {} return ""; });
  t = t.replace(/\n?[^\n]*\[([^\]]+)\]\((http:\/\/100\.105\.62\.23:7460\/[^)]+)\)[^\n]*/g, (_, title, url) => { chips.push({k: "page", label: title, url, kind: "page"}); return ""; });
  return {t: CM.named(t).trim(), chips};
};
CM.chips = cs => cs.length ? `<div class="chips">${cs.map(c => c.url ? `<a class="chip" href="${esc(c.url)}" target="_blank" rel="noopener">${CM.ico(c.k)}${esc(c.label)}</a>`
  : `<button class="chip">${CM.ico(c.k)}${esc(c.label)}</button>`).join("")}</div>` : "";

// ── the card ──
const KIND = {send: "Send", draft: "Draft", new: "New session", exit: "End session", key: "Answer prompt", open: "Open tile", label: "Rename",
  tab: "Tab", layout: "Tiles", archive: "Archive", watch: "Watch", unwatch: "Stop watch"};
CM.kind = c => KIND[c.do] || c.do;
CM.target = c => c.do === "new" ? c.dir : c.do === "tab" ? (c.name || c.tab || "") : c.do === "layout" ? "this tab" : c.do === "watch" ? "" : CM.name(c.to);
CM.what = c => {                 // one line: what it does
  if (c.do === "send" || c.do === "draft") return c.text;
  if (c.do === "new") return `${c.name || "session"}: ${c.prompt}`;
  if (c.do === "key") { const o = (CM.S[c.to]?.options || []).find(o => o[0] === c.key); return `press ${c.key}${o ? " (" + o[1] + ")" : ""}`; }
  if (c.do === "label") return `rename to ${c.label}${c.group ? ", group " + c.group : ""}`;
  if (c.do === "tab") return c.op === "create" ? `new tab ${c.name}, filled from group ${c.rule}` : `${c.op} tab ${c.tab || c.name}`;
  if (c.do === "layout") return "even out the tiles";
  if (c.do === "open") return `${c.kind === "sketch" ? "sketch" : "page"} “${c.title}” in tab ${c.tab || "this tab"}`;
  if (c.do === "archive") return `archive ${CM.name(c.to)}`;
  if (c.do === "exit") return "/exit once idle, clean and pushed";
  if (c.do === "watch") return c.shown;
  return c.why || "";
};
CM.body = c => {
  if (c.do === "send" || c.do === "draft") return `<div class="cb"><textarea class="txt" rows="${Math.min(6, Math.ceil(c.text.length / 52) + 0)}">${esc(c.text)}</textarea></div>`;
  if (c.do === "new") return `<div class="cb"><textarea class="txt" rows="3">${esc(c.prompt)}</textarea></div><div class="cy">${esc([c.name, c.group && "group " + c.group, c.worktree && "new worktree off origin/main"].filter(Boolean).join(" · "))}</div>`;
  if (c.do === "exit") { const s = CM.S[c.to]; return `<div class="cb">Sends /exit once it is idle, its worktree clean and every commit pushed.</div>${s ? `<div class="cy">${esc(s.cwd)} · ${esc(s.branch)}</div>` : ""}`; }
  return `<div class="cb">${esc(CM.what(c))}</div>`;
};
// pending | auto (queued) | spent (done, auto-done, dismissed, invalid) | option (a decision's card: runs with the pick)
CM.cardState = c => c.invalid ? "invalid" : c.dismissed ? "dismissed" : c.done ? (c.auto === "done" || c.aauto === "ran" ? "auto" : "done") : c.aauto === "queued" || c.auto === "queued" ? "queued" : "pending";
CM.card = (c, o = {}) => {
  const st = CM.cardState(c), who = CM.target(c), sess = c.to && CM.S[c.to];
  if (st === "done" || st === "auto") return `<div class="line">${CM.ico("check")}<span class="x"><b>${esc(CM.kind(c))}</b>${who ? " · " + esc(who) : ""} · ${esc(c.done || "done")}${st === "auto" ? " · auto" : ""}</span></div>`;
  if (st === "dismissed") return `<div class="line faint">${CM.ico("x")}<span class="x">Dismissed · ${esc(CM.kind(c))}: ${esc(CM.what(c))}</span></div>`;
  if (st === "invalid") return `<div class="line bad">${CM.ico("x")}<span class="x"><b>${esc(CM.kind(c))}</b> ${esc(who)} couldn't run: ${esc(c.invalid)}</span></div>`;
  const draftNote = (c.do === "send" || c.do === "draft") && sess?.draft ? `<span class="w">replaces its unsent “${esc(sess.draft)}”</span>` : "";
  const aa = c.aa?.decision === "ask" ? `<span class="w">always asks: ${esc(c.aa.reason.replace(/ always asks$/, ""))}</span>` : c.why_not ? `not automatic: ${esc(c.why_not)}` : "";
  const why = [c.why && esc(CM.named(c.why)), draftNote, aa].filter(Boolean).join(" · ");
  const old = o.at && CM.now - o.at > 900;
  const foot = st === "queued" ? `<span class="st">Auto-approved (${esc(c.aa?.reason || "low risk")}) · runs in <b data-due="${c.adue || 0}">9</b> s</span><span class="sp"></span><button class="b q">${CM.ico("undo")}Undo</button>`
    : `<span class="st">${old ? `written ${CM.age(o.at)} ago: approve asks twice` : ""}</span><span class="sp"></span><button class="b q">Dismiss</button><button class="b p">${CM.ico("check")}Approve</button>`;
  return `<div class="card${o.need !== false ? " need" : ""}" data-card><div class="ch"><span class="k">${esc(CM.kind(c))}</span>${who ? `<span class="t">${esc(who)}</span>` : ""}${sess ? `<span>${esc(STATE[sess.state])}</span>` : ""}${o.tag ? `<span class="acc">${esc(o.tag)}</span>` : ""}${o.age ? `<span class="age">${esc(o.age)}</span>` : ""}</div>
    ${CM.body(c)}${why ? `<div class="cy">${why}</div>` : ""}<div class="cf">${foot}</div></div>`;
};
CM.pending = it => (it.acts || []).filter(c => c.do !== "ask" && !c.q && CM.cardState(c) === "pending");
CM.cards = (it, o = {}) => {
  const L = (it.acts || []).filter(c => c.do !== "ask" && !c.q); if (!L.length) return "";
  const pend = L.filter(c => CM.cardState(c) === "pending"), spent = L.filter(c => CM.cardState(c) !== "pending" && CM.cardState(c) !== "queued"), q = L.filter(c => CM.cardState(c) === "queued");
  const all = pend.length > 1 ? `<div class="groupbar"><button class="b q">Dismiss all</button><button class="b p">Approve all ${pend.length}</button></div>` : "";
  return `<div class="cards">${[...pend, ...q].map(c => CM.card(c, {at: it.at})).join("")}${all}${spent.map(c => CM.card(c)).join("")}</div>`;
};

// ── the ask: one question, options as rows ──
CM.ask = (q, cards = [], o = {}) => {
  if (q.answered) return `<div class="line">${CM.ico("check")}<span class="x"><b>${esc(q.answered)}</b> · ${esc(q.title)}</span></div>`;
  const runs = opt => { const L = cards.filter(c => c.for === opt); if (!L.length) return "";
    return "runs: " + L.map(c => `${CM.kind(c).toLowerCase()} → ${CM.target(c)}`).join(", "); };
  return `<div class="ask" data-ask="${esc(q.q || q.id)}"><div class="ch"><span class="k">Decision</span>${o.src ? `<span class="t">${esc(o.src)}</span>` : ""}${q.t ? `<span class="age">${CM.age(q.t)}</span>` : ""}</div>
    <div class="qt">${esc(q.title)}</div>${q.context ? `<div class="ctx">${esc(q.context)}</div>` : ""}
    <div class="opts">${q.options.map((op, i) => { const rec = i === q.rec, d = (q.descs || [])[i], r = runs(op);
      return `<button class="opt${rec ? " rec" : ""}"><i class="r"></i><span class="l">${esc(op)}${rec ? `<span class="tag">recommended</span>` : ""}</span>${d ? `<span class="d">${esc(d)}</span>` : ""}${r ? `<span class="run">${esc(r)}</span>` : ""}</button>`; }).join("")}</div>
    <div class="other"><input placeholder="Or answer in your own words"><button class="b q">Dismiss</button></div></div>`;
};
// a session's permission prompt, as an ask whose options are its keys
CM.prompt = x => CM.ask({q: x.id, t: x.t, title: x.question.replace(/^Bash command: (.*?)\.? Do you want to proceed\?$/, "Run $1?"), options: x.options.map(o => o[1]), rec: x.options.findIndex(o => o[0] === x.rec), descs: x.options.map(o => "press " + o[0])}, [], {src: CM.name(x.to) + " · prompt"});

// ── messages ──
CM.you = it => `<div class="you">${it.corr ? `<span class="tag">correction</span>` : ""}${esc(it.t)}</div>`;
CM.wake = it => { const L = (it.lines || []).map(l => CM.named(l.replace(/^- \d\d:\d\d /, "").replace(/^task t\d+ to /, "task for ")));
  const title = it.kind === "tempclean" ? "safe temp cleanup" : it.kind === "learned" ? "learned approval" : "automatic update";
  return `<div class="wake"><span>${title} · ${CM.age(it.at)} · ${L.length} event${L.length === 1 ? "" : "s"}</span></div>${L.length ? `<div class="wakel">${L.map(esc).join("<br>")}</div>` : ""}`; };
CM.meta = it => {
  const bits = [...(it.mem || []).map(m => `${esc(m.op)} <b>${esc(m.name)}</b>`), ...(it.trk || []).map(k => `${esc(k.op)} tracker <b>${esc(k.title)}</b>`)];
  if (it.activity) bits.push(`<button data-act>what baton sent and ran</button>`);
  return bits.length ? `<div class="meta">${bits.map(b => `<span>${b}</span>`).join("")}</div>` : "";
};
CM.activity = it => { const a = it.activity; if (!a) return "";
  return `<div class="act hidden" data-actb>${`<span>snapshot ~${(a.snap_tok / 1000).toFixed(1)}k tokens: ${a.sections.map(([k, v]) => `${k} ${(v / 1000).toFixed(1)}k`).join(" · ")}</span>`}
    ${a.reads.map(r => `<span>read ${esc(r.kind)} ${esc(CM.name(r.target))}</span>`).join("")}${a.tools.map(t => `<span>ran ${esc(t.name)} <code>${esc(t.what)}</code></span>`).join("")}</div>`; };
CM.reply = (it, o = {}) => {
  if (it.live) return `<div class="live"><i></i>${esc(it.status || "thinking")}</div>`;
  const {t, chips} = CM.split(it.t), asks = (it.acts || []).filter(c => c.do === "ask");
  let body;
  if (asks.length) {           // TL;DR, the decisions, then the rest folded
    const paras = t.split(/\n\s*\n/), tl = paras.shift(), more = paras.join("\n\n");
    body = `<div class="ai msg">${CM.md(tl)}</div>${asks.map(q => CM.ask(q, it.acts.filter(c => c.q === q.q && c.do !== "ask"), {})).join("")}${more ? `<details class="meta" style="display:block"><summary>background</summary><div class="ai" style="margin-top:6px">${CM.md(more)}</div></details>` : ""}`;
  } else body = `<div class="ai msg">${CM.md(t)}</div>`;
  return `${body}${CM.chips(chips)}${CM.meta(it)}${CM.activity(it)}${o.cards === false ? "" : CM.cards(it)}`;
};

// ── rows: trackers, tasks, watches, goals ──
const TS = {blocked: 0, failed: 1, waiting: 2, "on track": 3, done: 4};
CM.trackers = () => CM.F.sessions.trackers.slice().sort((a, b) => TS[a.status] - TS[b.status]);
CM.tracker = k => { const i = k.stages.indexOf(k.stage), need = k.status === "blocked" || k.status === "failed", done = k.status === "done";
  return `<div class="row${done ? " done" : ""}"><i class="dot${need ? " acc" : done ? "" : " on"}"></i><span class="t">${esc(k.title)}</span><span class="r${need ? " acc" : ""}">${esc(k.status)}${k.eta && !done ? " · ETA " + esc(k.eta) : ""}</span>
    <span class="sub">${esc(k.stage)} ${i + 1}/${k.stages.length} · ${esc(CM.named(k.note))} · ${CM.age(k.upd)}</span>
    <span class="steps">${k.stages.map((s, j) => `<i class="${j < i || (done && j <= i) ? "p" : j === i ? "c" + (need ? " acc" : "") : ""}" title="${esc(s)}"></i>`).join("")}</span></div>`; };
CM.tasks = () => CM.F.sessions.coptasks.filter(t => t.state !== "reported" || CM.now - t.tc < 1800);
CM.task = t => { const nw = t.state === "answered", ask = t.state === "asked";
  const g = ask ? `working on it: ${t.q}` : String(t.answer).replace(/[*`]/g, "");
  return `<div class="row${t.state === "reported" ? " done" : ""}"><i class="dot${nw ? " acc" : ask ? " on" : ""}"></i><span class="t">${esc(t.label)}</span><span class="r${nw ? " acc" : ""}">${nw ? "new · " : ""}${CM.age(t.ta || t.t)}</span><span class="sub">${esc(g)}</span></div>`; };
CM.watch = w => { const on = w.state === "active", h = Math.max(0, w.expires - CM.now);
  const what = w.kind === "session" ? `${CM.name(w.target)} until ${w.until}` : `${w.target}`;
  return `<div class="row${on ? "" : " done"}"><i class="dot${on ? " on" : ""}"></i><span class="t">${esc(what)}</span><span class="r">${on ? (h < 3600 ? Math.round(h / 60) + " min left" : (h / 3600).toFixed(1) + " h left") : esc(w.outcome || w.state)}</span><span class="sub">${esc([w.status, w.why].filter(Boolean).join(" · ") || w.kind)}</span></div>`; };
CM.goal = g => { const d = g.tasks.filter(t => t.status === "done").length, pct = Math.min(100, 100 * g.usage.spent / g.limits.budget), p = g.status === "paused";
  return `<div class="row"><i class="dot${p ? " acc" : " on"}"></i><span class="t">${esc(g.title)}</span><span class="r${p ? " acc" : ""}">${p ? "paused" : g.status}</span>
    <span class="sub">${d}/${g.tasks.length} tasks · $${g.usage.spent.toFixed(2)} of $${g.limits.budget.toFixed(0)} · ${g.usage.live} live${g.paused_why ? " · " + esc(g.paused_why) : ""}</span><span class="meter"><i class="${pct >= 80 ? "acc" : ""}" style="width:${pct}%"></i></span></div>`; };
CM.statusCounts = () => { const k = CM.F.sessions.trackers.filter(k => k.status !== "done" && k.status !== "failed"), bad = CM.F.sessions.trackers.filter(k => k.status === "blocked" || k.status === "failed").length;
  return {trk: k.length, bad, tasksNew: CM.tasks().filter(t => t.state === "answered").length, tasks: CM.tasks().length,
    watches: CM.F.sessions.watches.filter(w => w.state === "active").length, goals: CM.F.sessions.goals.length}; };
CM.statusHTML = () => { const S = CM.F.sessions, c = CM.statusCounts();
  const sec = (title, n, body, sub = "") => `<div class="sec"><div class="bar"><b>${title}</b><span class="n">${n}</span>${sub}<span class="sp"></span></div>${body}</div>`;
  return sec("Tracking", c.trk, CM.trackers().map(CM.tracker).join(""), c.bad ? `<span class="acc">${c.bad} need you</span>` : "")
    + sec("Tasks", c.tasks, CM.tasks().map(CM.task).join(""), c.tasksNew ? `<span class="acc">${c.tasksNew} new</span>` : "")
    + sec("Goals", S.goals.length, S.goals.map(CM.goal).join(""))
    + sec("Watches", c.watches, S.watches.map(CM.watch).join("")); };

// ── decisions: everything waiting on the owner, one list, newest first within: prompts, questions, approvals ──
CM.decisions = () => { const D = CM.F.sessions.decisions; return {items: D.items.filter(x => !x.retired), retired: D.items.filter(x => x.retired), later: D.later}; };
CM.decItem = x => {
  const tag = x.upd ? `updated ${CM.hm(x.upd)}` : x.edited ? "edited by you" : "";
  if (x.kind === "session") return CM.prompt(x);
  if (x.kind === "question") return CM.ask(x, [], {src: "copilot"});
  return CM.card(x.card, {age: CM.age(x.t), tag});
};
CM.decHTML = (o = {}) => { const d = CM.decisions(), rec = d.items.filter(x => (x.kind === "approval" && x.batch) || (x.kind === "question" && x.rec >= 0)).length;
  const order = {session: 0, question: 1, approval: 2};
  const items = d.items.slice().sort((a, b) => order[a.kind] - order[b.kind] || b.t - a.t);
  return `${o.bar === false ? "" : `<div class="bar">${o.title === false ? "" : `<b>Decisions</b><span class="n acc">${d.items.length}</span>`}<span class="sp"></span>${rec ? `<button class="b">Approve ${rec} recommended</button>` : ""}</div>`}
    <div style="padding:0 var(--pad)">${items.map(CM.decItem).join("")}</div>
    <div style="padding:10px 0 0">${d.later.map(x => `<div class="line">${CM.ico("undo")}<span class="x">Snoozed until ${CM.hm(x.until)} · ${esc(x.what)}</span></div>`).join("")}
    ${d.retired.map(x => `<div class="line faint">${CM.ico("x")}<span class="x">Retired · ${esc(x.what)}: ${esc(x.retired.reason)}</span></div>`).join("")}</div>`; };

CM.composer = (ph = "Ask the copilot") => `<div class="comp"><button class="b q i" aria-label="Attach">${CM.ico("clip")}</button><div class="box"><textarea rows="1" placeholder="${esc(ph)}"></textarea><button class="b q i" aria-label="Dictate">${CM.ico("mic")}</button></div><button class="b p i" aria-label="Send">${CM.ico("up")}</button></div>`;

// shared behaviour: the activity toggle, the countdown, sheets
CM.wire = root => {
  root.addEventListener("click", e => { const a = e.target.closest("[data-act]"); if (a) a.closest(".meta").parentElement.querySelector("[data-actb]")?.classList.toggle("hidden"); });
  let n = 9; setInterval(() => { n = Math.max(0, n - 1); document.querySelectorAll("[data-due]").forEach(b => b.textContent = n); }, 1000);
};
CM.sheet = (title, html) => {
  let s = document.querySelector("#sheet");
  if (!s) { document.body.insertAdjacentHTML("beforeend", `<div class="scrim" id="scrim"></div><div class="sheet" id="sheet" role="dialog"><div class="grip"><i></i></div><div class="bar"><b class="st"></b><span class="sp"></span><button class="b q i" data-close aria-label="Close">${CM.ico("x")}</button></div><div class="sb"></div></div>`);
    s = document.querySelector("#sheet"); document.querySelector("#scrim").onclick = CM.unsheet; s.querySelector("[data-close]").onclick = CM.unsheet; }
  s.querySelector(".st").innerHTML = title; s.querySelector(".sb").innerHTML = html;
  requestAnimationFrame(() => { s.classList.add("on"); document.querySelector("#scrim").classList.add("on"); });
};
CM.unsheet = () => { document.querySelector("#sheet")?.classList.remove("on"); document.querySelector("#scrim")?.classList.remove("on"); };
