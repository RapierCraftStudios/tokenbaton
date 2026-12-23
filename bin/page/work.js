// The Work view. A classic script: it shares the page's globals (D, ws, esc, age, ts, pct, setHtml, $ …).
// The page (bin/tokenbaton-board-web.html, workLoad) adds it when Work first opens.
// ── Work: mission control for every repo you're active in: pipeline, CI, merges, worktrees and ForgeDock telemetry ──
let WK = null, WKs = "", wkOpen = LS("baton.wkopen", {});
const FD = {}, fdVer = LS("baton.fdver", {});
// categorical slots validated with the dataviz checks on baton's dark surface (CVD ΔE ≥ 10, contrast ≥ 3:1); light theme takes the light steps
const SER_D = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"];
const SER_L = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
const ST = {good: "#0aac23", warn: "#fbb315", serious: "#f18a59", crit: "#dc3c3d"};
const ser = i => i < 8 ? (document.documentElement.dataset.theme === "light" ? SER_L : SER_D)[i] : "var(--faint)";
const repoCol = ser;
const msDur = ms => !ms && ms !== 0 ? "–" : ms < 60e3 ? Math.round(ms / 1e3) + "s" : ms < 3600e3 ? Math.round(ms / 60e3) + "m" : (ms / 3600e3).toFixed(ms < 36e6 ? 1 : 0) + "h";
const usd = x => x === null || x === undefined ? "–" : "$" + (x < 10 ? x.toFixed(2) : Math.round(x));
const tipA = t => ` data-tip="${esc(t)}"`;
const semv = v => v.split(/[.-]/).map(x => +x || 0);
const vcmp = (a, b) => { const x = semv(a), y = semv(b); for (let i = 0; i < 4; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) - (y[i] || 0); return 0; };

async function loadWork(force) {
  try {
    if (force) await api("/api/work/refresh");
    const r = await fetch("/api/work", {cache: "no-store"}); const txt = await r.text();
    if (txt !== WKs || force) { WKs = txt; WK = JSON.parse(txt); if (ws.mode === "work") renderWork(); }
    for (const r2 of WK.repos) if (r2.forge && r2.slug && r2.fd && (!FD[r2.slug] || Date.now() - FD[r2.slug].at > 5 * 60e3)) loadFd(r2.slug);
  } catch (e) {}
}
async function loadFd(slug) {
  FD[slug] = {...(FD[slug] || {}), at: Date.now()};
  try { const j = await api("/api/work/fd?slug=" + encodeURIComponent(slug)); FD[slug] = {...j, at: Date.now()}; if (ws.mode === "work") renderWork(); } catch (e) {}
}
function wtName(w, repo) { const b = w.path.split("/").pop(); return w.path === repo.path ? "main checkout" : w.internal ? b + " (internal)" : b.startsWith(repo.name + "-") ? b.slice(repo.name.length + 1) : b; }
function ciDot(ci) { return `<i class="ci ${ci}" title="${{ok: "checks pass", fail: "checks failing", run: "checks running", none: "no checks"}[ci] || ci}"></i>`; }
function reviewTag(r) { return r === "APPROVED" ? `<b class="rv ok">approved</b>` : r === "CHANGES_REQUESTED" ? `<b class="rv bad">changes</b>` : r === "REVIEW_REQUIRED" ? `<b class="rv">review</b>` : ""; }
function abBar(w) {
  if (w.ahead === undefined) return `<span class="ab none">·</span>`;
  const a = Math.min(w.ahead, 40), b = Math.min(w.behind, 40);
  return `<span class="ab"${tipA(`${w.ahead} commits ahead of main · ${w.behind} behind`)}><span class="abb" style="width:${b * 1.2}px"></span><span class="mid"></span><span class="aba" style="width:${a * 1.2}px"></span><small>${w.ahead ? "+" + w.ahead : ""}${w.behind ? " −" + w.behind : ""}</small></span>`;
}
function sparkBars(vals, w = 120, h = 26) {
  const mx = Math.max(1, ...vals), bw = w / vals.length;
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}">${vals.map((v, i) => `<rect x="${(i * bw + 0.5).toFixed(1)}" y="${(h - v / mx * h).toFixed(1)}" width="${(bw - 2).toFixed(1)}" height="${Math.max(v ? 1 : 0, v / mx * h).toFixed(1)}" rx="1" fill="var(--hl)" opacity="${i === vals.length - 1 ? 1 : 0.55}"/>`).join("")}</svg>`;
}
const mcp = (title, sub, body, cls = "") => `<section class="mcp ${cls}"><div class="mch"><i class="lamp"></i><span>${title}</span>${sub ? `<small>${sub}</small>` : ""}</div>${body}</section>`;
const lamp = (c, label) => `<i class="lamp" style="color:${c}"></i>${label ? `<span>${label}</span>` : ""}`;

// ForgeDock keeps pipeline state on GitHub as labels: map them onto its stages
const STAGES = [["triage", /triage|backlog|ready|todo|\bnew\b/], ["investigate", /investigat/], ["decompose", /decompos/], ["build", /build|implement|progress/],
  ["review", /review/], ["remediate", /remediat|recover|rework/], ["merge", /merg|validat|deploy|waiting/]];
function stageOf(x) {
  if (x.labels.some(l => /needs.?human|blocked/i.test(l))) return "human";
  for (const l of x.labels) if (/^(workflow|status|stage)[:/]/i.test(l)) { const n = l.toLowerCase(); const s = STAGES.find(([, re]) => re.test(n)); if (s) return s[0]; }
  return "";
}
function pipeTimeline(R, issues, merged7) {    // the pipeline read top to bottom: every open issue sits under its ForgeDock stage
  const ORDER = STAGES.map(st => st[0]), by = {};
  for (const x of issues) { const st = stageOf(x); if (st) (by[st] ??= []).push(x); }
  for (const k in by) by[k].sort((a, b) => ts(a.updated) - ts(b.updated));          // longest idle first
  const item = x => `<div class="pb-it"><a href="${esc(x.url || "")}" target="_blank">#${x.n}</a><span class="pb-t"${tipA(x.title)}>${esc(x.title)}</span><span class="pd-r" style="--c:${repoCol(x.ri)}">${esc(x.repo.name)}</span><small${tipA("idle since the last update")}>${age(ts(x.updated))}</small></div>`;
  const stage = (k, label, cls) => {
    const xs = by[k] || [], open = wkOpen["pb:" + k], show = open ? xs : xs.slice(0, 4);
    return `<div class="pb-st ${xs.length ? "on" : ""} ${cls || ""}"><div class="pb-dot"></div><div class="pb-h"><b>${label}</b><span>${xs.length}</span>${xs.length ? `<small>oldest ${age(ts(xs[0].updated))}</small>` : ""}</div>
      ${show.map(item).join("")}${xs.length > 4 ? `<button class="pb-more" data-pbmore="${k}">${open ? "show fewer" : `+${xs.length - 4} more`}</button>` : ""}</div>`;
  };
  const perRepo = R.map((r, i) => [r, i, merged7.filter(m => m.repo === r).length]).filter(z => z[2]);
  const unl = issues.filter(x => !stageOf(x)).length;
  return `<div class="pb">${ORDER.map(k => stage(k, k.toUpperCase())).join("")}${stage("human", "NEEDS HUMAN", "hum")}
    <div class="pb-st on ship"><div class="pb-dot"></div><div class="pb-h"><b>SHIPPED · 7D</b><span>${merged7.length}</span><small>PRs merged</small></div>
      <div class="pb-ship">${perRepo.map(([r, i, n]) => `<span class="pd-r" style="--c:${repoCol(i)}">${esc(r.name)} <b>${n}</b></span>`).join("")}</div></div></div>
    <div class="mcfoot">${unl} open issues carry no pipeline label and aren't listed · oldest first in each stage</div>`;
}
function swimlanes(R, nowS) {
  const span = 86400, t0 = nowS - span, W_ = 1000, lab = 110, pw = W_ - lab - 10, lh = 26;
  const rows = R.map((r, i) => ({r, i, runs: (r.gh?.runs || []).filter(x => ts(x.at) > t0), mg: (r.gh?.merged || []).filter(x => ts(x.at) > t0)})).filter(z => z.runs.length || z.mg.length);
  if (!rows.length) return `<div class="mcempty">No CI runs or merges in the last 24 hours.</div>`;
  const X = t => lab + (t - t0) / span * pw;
  let svg = "";
  for (let h = 0; h <= 24; h += 6) { const x = X(t0 + h * 3600); svg += `<line x1="${x}" x2="${x}" y1="0" y2="${rows.length * lh}" class="gl"/><text x="${x}" y="${rows.length * lh + 13}" class="ax" text-anchor="middle">${h === 24 ? "now" : "−" + (24 - h) + "h"}</text>`; }
  rows.forEach((z, k) => {
    const y = k * lh + lh / 2;
    svg += `<text x="0" y="${y + 4}" class="lnl">${esc(z.r.name)}</text><line x1="${lab}" x2="${W_ - 10}" y1="${y}" y2="${y}" class="lane"/>`;
    for (const x of z.runs) {
      const c = x.status !== "completed" ? "var(--sug)" : x.conc === "success" ? ST.good : x.conc === "skipped" || x.conc === "cancelled" ? "var(--line2)" : ST.crit;
      svg += `<a href="${esc(x.url)}" target="_blank"><rect x="${(X(ts(x.at)) - 2).toFixed(1)}" y="${y - 7}" width="4" height="14" rx="1" fill="${c}" class="${x.status !== "completed" ? "blink" : ""}"${tipA(`${x.name} · ${x.conc || x.status} · ${x.branch} · ${age(ts(x.at))} ago`)}/></a>`;
    }
    for (const m of z.mg) svg += `<path d="M${X(ts(m.at)).toFixed(1)},${y - 10} l5,5 l-5,5 l-5,-5 z" class="mgd"${tipA(`merged #${m.n}${m.bot ? " (bot)" : ""} · ${m.title} · ${age(ts(m.at))} ago`)}/>`;
  });
  return `<svg class="swim" viewBox="0 0 ${W_} ${rows.length * lh + 18}" preserveAspectRatio="xMidYMin meet">${svg}</svg>
    <div class="leg">${lamp(ST.good, "CI passed")}${lamp(ST.crit, "CI failed")}${lamp("var(--sug)", "running")}${lamp("var(--line2)", "skipped")}<span><i class="dia"></i>merged</span></div>`;
}
function mergeBars(R, merged, nowS) {
  const days = 21, day = 86400, dayStart = Math.floor(nowS / day) * day, W_ = 1000, H_ = 120;
  const cnt = [...Array(days)].map((_, k) => R.map(r => (r.gh?.merged || []).filter(m => { const t = ts(m.at), a = dayStart - (days - 1 - k) * day; return t >= a && t < a + day; }).length));
  const tot = cnt.map(c => c.reduce((a, b) => a + b, 0)), mx = Math.max(1, ...tot), bw = W_ / days;
  let bars = "";
  cnt.forEach((c, k) => {
    let y = H_; const t0 = dayStart - (days - 1 - k) * day, when = new Date(t0 * 1000).toLocaleDateString([], {weekday: "short", month: "short", day: "numeric"});
    c.forEach((n, i) => { if (!n) return; const hh = n / mx * (H_ - 14); y -= hh; bars += `<rect x="${(k * bw + 2).toFixed(1)}" y="${(y + 1).toFixed(1)}" width="${(bw - 4).toFixed(1)}" height="${Math.max(1, hh - 2).toFixed(1)}" rx="1" fill="${repoCol(i)}"${tipA(`${when}\n${R.map((r, j) => c[j] ? `${r.name}: ${c[j]}` : "").filter(Boolean).join("\n")}\ntotal ${tot[k]}`)}/>`; });
  });
  const ticks = [0, 7, 14, 20].map(k => `<text x="${(k * bw + bw / 2).toFixed(0)}" y="${H_ + 13}" text-anchor="middle" class="ax">${new Date((dayStart - (days - 1 - k) * day) * 1000).toLocaleDateString([], {month: "short", day: "numeric"})}</text>`).join("");
  const grid = [0.5, 1].map(f => `<line x1="0" x2="${W_}" y1="${(H_ - f * (H_ - 14)).toFixed(0)}" y2="${(H_ - f * (H_ - 14)).toFixed(0)}" class="gl"/><text x="${W_ + 4}" y="${(H_ - f * (H_ - 14) + 4).toFixed(0)}" class="ax">${Math.round(f * mx)}</text>`).join("");
  const legend = R.map((r, i) => (r.gh?.merged || []).length ? `<span><i style="background:${repoCol(i)}"></i>${esc(r.name)} <b>${r.gh.merged.length}</b></span>` : "").join("");
  return `<svg class="bars" viewBox="0 0 ${W_ + 30} ${H_ + 18}" preserveAspectRatio="xMidYMin meet">${grid}${bars}${ticks}</svg><div class="leg">${legend}</div>`;
}
function ciStrips(R) {
  return R.filter(r => (r.gh?.runs || []).length).map(r => {
    const rr = [...r.gh.runs].reverse().slice(-40), ok = rr.filter(x => x.conc === "success").length, done = rr.filter(x => x.status === "completed" && x.conc !== "skipped" && x.conc !== "cancelled").length;
    return `<div class="cis"><span class="cn">${esc(r.name)}</span><span class="cq">${rr.map(x => `<a href="${esc(x.url)}" target="_blank" class="q ${x.status !== "completed" ? "run" : x.conc === "success" ? "ok" : x.conc === "skipped" || x.conc === "cancelled" ? "skip" : "fail"}"${tipA(`${x.name} · ${x.conc || x.status} · ${x.branch} · ${age(ts(x.at))} ago`)}></a>`).join("")}</span><b class="cr">${done ? Math.round(ok / done * 100) + "%" : "–"}</b></div>`;
  }).join("") || `<div class="mcempty">No CI runs.</div>`;
}

// ── ForgeDock telemetry: one panel per ForgeDock repo, from `forgedock stats` (per release of the pipeline) ──
function miniLine(title, pts, fmt, sel, slug, opt = {}) {
  const W_ = 250, H_ = 92, pl = 4, pr = 40, n = pts.length;
  if (!n) return "";
  const ys = pts.map(p => p.y).filter(v => v !== null && v !== undefined), mx = opt.max ?? (Math.max(...ys, 0) * 1.1 || 1), mn = 0;
  const X = i => pl + (n === 1 ? (W_ - pl - pr) / 2 : i / (n - 1) * (W_ - pl - pr)), Y = v => 8 + (1 - (v - mn) / (mx - mn)) * (H_ - 22);
  let d = "", pts_ = "";
  pts.forEach((p, i) => { if (p.y === null || p.y === undefined) return; d += (d ? "L" : "M") + X(i).toFixed(1) + "," + Y(p.y).toFixed(1); });
  pts.forEach((p, i) => {
    if (p.y === null || p.y === undefined) return;
    const on = p.x === sel;
    pts_ += `<g class="pt ${on ? "on" : ""}" data-fdv="${esc(p.x)}" data-slug="${esc(slug)}"${tipA(`v${p.x} · ${fmt(p.y)} · ${p.n} runs${p.low ? " (small sample)" : ""}`)}><circle cx="${X(i).toFixed(1)}" cy="${Y(p.y).toFixed(1)}" r="9" class="hit"/><circle cx="${X(i).toFixed(1)}" cy="${Y(p.y).toFixed(1)}" r="${on ? 5 : 3.5}" class="${p.low ? "low" : ""}"/></g>`;
  });
  const last = [...pts].reverse().find(p => p.y !== null && p.y !== undefined), li = pts.indexOf(last);
  return `<div class="ml"><div class="mlt">${title}</div><svg viewBox="0 0 ${W_} ${H_}" preserveAspectRatio="none">
    <line x1="${pl}" x2="${W_ - pr}" y1="${Y(mx)}" y2="${Y(mx)}" class="gl"/><line x1="${pl}" x2="${W_ - pr}" y1="${Y(0)}" y2="${Y(0)}" class="base"/>
    <text x="${W_ - pr + 4}" y="${Y(mx) + 4}" class="ax">${fmt(mx)}</text><text x="${W_ - pr + 4}" y="${Y(0) + 4}" class="ax">${fmt(0)}</text>
    <path d="${d}" class="ln"/>${pts_}</svg><div class="mlv">${last ? fmt(last.y) : "–"}<small> v${last ? esc(last.x) : ""}</small></div></div>`;
}
function hbars(rows, fmt, opt = {}) {           // rows: [{label, v, v2?, color?, tip}]
  const mx = Math.max(1e-9, ...rows.map(r => r.v2 ?? r.v));
  return `<div class="hb">${rows.map(r => `<div class="hbr"${tipA(r.tip || "")}><span class="hbl">${r.lamp ? lamp(r.lamp) : ""}${esc(r.label)}</span><span class="hbt"><span class="hbf" style="width:${(r.v / mx * 100).toFixed(1)}%;background:${r.color || "var(--hl)"}"></span>${r.v2 !== undefined ? `<span class="hbw" style="left:${(r.v / mx * 100).toFixed(1)}%;width:${((r.v2 - r.v) / mx * 100).toFixed(1)}%"></span>` : ""}</span><b>${fmt(r.v)}${r.v2 !== undefined ? `<small> · ${fmt(r.v2)}</small>` : ""}</b></div>`).join("")}</div>`;
}
function stackRow(label, parts, total, mx, tip) {  // parts: [{k, v, c}]
  let x = 0;
  return `<div class="sr"${tipA(tip)}><span class="hbl">${label}</span><span class="srt">${parts.filter(p => p.v).map(p => { const w = p.v / mx * 100, s = `<span style="left:${x.toFixed(2)}%;width:calc(${w.toFixed(2)}% - 2px);background:${p.c}"></span>`; x += w; return s; }).join("")}</span><b>${total}</b></div>`;
}
function fdPanel(r) {
  const f = FD[r.slug], d = f?.data;
  if (!d && r.fd) return mcp(`ForgeDock telemetry · ${esc(r.name)}`, "loading…", `<div class="mcempty blink">reading the saved telemetry…</div>`, "fdp");
  if (!d) return mcp(`ForgeDock telemetry · ${esc(r.name)}`, r.fdBusy ? `<span class="blink">crawling the last 14 days of pipeline history…</span>` : esc(r.fdErr || "waiting for the first crawl"), `<div class="mcempty">${r.fdBusy ? "The first crawl reads GitHub history and can take several minutes. It refreshes hourly after that." : "No telemetry yet."}</div>`, "fdp");
  const vs = (d.groups || []).filter(g => g.n > 0 && g.version !== "unknown").sort((a, b) => vcmp(a.version, b.version));
  if (!vs.length) return mcp(`ForgeDock telemetry · ${esc(r.name)}`, "", `<div class="mcempty">No finished pipeline runs in the last 14 days.</div>`, "fdp");
  const minN = d.minN || 10, sel = vs.find(g => g.version === fdVer[r.slug]) || [...vs].reverse().find(g => g.n >= minN) || vs[vs.length - 1];
  const P = (fn, opt) => vs.map(g => ({x: g.version, y: fn(g), n: g.n, low: g.n < minN}));
  const g = sel, fl = g.flow || {}, cost = g.cost || {}, tm = g.time || {}, fu = g.funnel || {}, ifl = g.issueFlow || {}, rw = g.rework || {};
  const chips = vs.map(v => `<button class="vchip ${v === sel ? "on" : ""} ${v.n < minN ? "low" : ""}" data-fdv="${esc(v.version)}" data-slug="${esc(r.slug)}"${tipA(`${v.n} runs${v.n < minN ? " · fewer than " + minN + ": read with care" : ""}`)}>${esc(v.version)}</button>`).join("");
  const alerts = (d.alerts || []).map(a => `<div class="alrt">${lamp(ST.warn)}<b>${esc(a.event)}</b><span>${pct(a.rate)} of the last ${a.sample} runs (${a.count}) · threshold ${a.threshold}${a.prevRate !== undefined ? " · was " + pct(a.prevRate) : ""}${a.example ? " · e.g. " + esc(a.example) : ""}</span></div>`).join("");
  const tile = (v, l, x, c = "") => `<div class="kpi ${c}"><div class="v">${v}</div><div class="l">${l}</div>${x ? `<div class="x">${x}</div>` : ""}</div>`;
  const tiles = `<div class="kpis fdk">
    ${tile(g.n, "pipeline runs", g.n < minN ? `small sample: under ${minN}` : "", g.n < minN ? "idle" : "")}
    ${tile(pct(fl.mergedPct), "merged", `${pct(fl.verifiedPct)} verified · ${pct(fl.needsHumanPct)} needed a human`, "busy")}
    ${tile(pct(g.firstPass?.rate), "first-pass review", `${g.firstPass?.firstPass ?? "–"} of ${g.firstPass?.n ?? "–"} · zero rework ${pct(g.zeroRework?.rate)}`)}
    ${tile(usd(cost.usdMean), "cost per run", `median ${usd(cost.usdMedian)} · ${usd(cost.usdTotal)} in total`)}
    ${tile(msDur(tm.wall?.p50), "wall time · median", `p90 ${msDur(tm.wall?.p90)}`)}
    ${tile(fu.perReview !== undefined ? (+fu.perReview).toFixed(fu.perReview < 10 ? 1 : 0) : "–", "review findings / review", `${fu.findings ?? 0} findings in ${fu.reviews ?? 0} reviews`)}
  </div>`;
  const trends = `<div class="mls">${miniLine("first-pass review rate", P(g => g.firstPass?.rate), pct, sel.version, r.slug, {max: 1})}${miniLine("merged rate", P(g => g.flow?.mergedPct), pct, sel.version, r.slug, {max: 1})}${miniLine("cost per run", P(g => g.cost?.usdMean), usd, sel.version, r.slug)}${miniLine("wall time · median", P(g => g.time?.wall?.p50), msDur, sel.version, r.slug)}</div>
    <div class="mcfoot">one point per ForgeDock release · hollow points have fewer than ${minN} runs · click a point to inspect that release</div>`;
  const ph = Object.entries(tm.phases || {}).filter(([, v]) => v && v.n).map(([k, v]) => ({label: k, v: v.p50, v2: Math.max(v.p50, v.p90), tip: `${k}: median ${msDur(v.p50)}, p90 ${msDur(v.p90)} over ${v.n} runs`}));
  const SEV = [["HIGH", ST.crit], ["MEDIUM", ST.serious], ["LOW", ST.warn]], DIS = [["ISSUE", ser(0), "filed as issue"], ["NOTE", ser(2), "noted"], ["INPR_FIX", ser(1), "fixed in the PR"], ["other", "var(--faint)", "other"]];
  const smx = Math.max(1, ...SEV.map(([k]) => fu.bySeverity?.[k]?.total || 0));
  const findings = SEV.filter(([k]) => fu.bySeverity?.[k]).map(([k, c]) => { const s = fu.bySeverity[k]; return stackRow(`${lamp(c)}${k.toLowerCase()}`, DIS.map(([dk, dc]) => ({k: dk, v: s[dk] || 0, c: dc})), s.total, smx, `${k}: ${s.total} findings · ` + DIS.map(([dk, , dl]) => `${dl} ${s[dk] || 0}`).join(" · ")); }).join("");
  const iIn = Object.entries(ifl.created || {}), iOut = Object.entries(ifl.closed || {}), imx = Math.max(1, ifl.createdTotal || 0, ifl.closedTotal || 0);
  const keys = [...new Set([...iIn, ...iOut].map(e => e[0]))], kc = k => ser(keys.indexOf(k) % 8);
  const flowRows = stackRow("opened", iIn.map(([k, v]) => ({k, v, c: kc(k)})), ifl.createdTotal || 0, imx, iIn.map(([k, v]) => `${k} ${v}`).join(" · ") || "none") + stackRow("closed", iOut.map(([k, v]) => ({k, v, c: kc(k)})), ifl.closedTotal || 0, imx, iOut.map(([k, v]) => `${k} ${v}`).join(" · ") || "none");
  const rwRows = Object.entries(rw.byTrigger || {}).sort((a, b) => b[1].usd - a[1].usd).map(([k, v]) => ({label: k.replace(/_/g, " "), v: v.usd, tip: `${k}: ${v.n} rework attempts, ${usd(v.usd)}`, color: ST.serious}));
  const gates = Object.entries(g.gates || {}).filter(([, v]) => v && typeof v === "object" && "n" in v);
  const gateRows = gates.some(([, v]) => v.n) ? `<div class="gt">${gates.map(([k, v]) => `<div${tipA(`${k}: ${v.blocked} blocked of ${v.n}`)}>${lamp(!v.n ? "var(--line2)" : v.blocked ? ST.warn : ST.good)}<span>${esc(k)}</span><b>${v.n ? pct(v.rate ?? v.blocked / v.n) + " blocked" : "–"}</b><small>n=${v.n}</small></div>`).join("")}</div>` : `<div class="mcempty">No gate decisions recorded in this release.</div>`;
  const src = d.sources?.github, ex = d.excluded || {};
  const sub = `${src ? src.items.toLocaleString() + " GitHub items" : ""} · last 14 days · refreshed ${f.t ? age(f.t) + " ago" : "–"}${r.fdBusy ? ` · <span class="blink">refreshing</span>` : ""}`;
  return mcp(`ForgeDock telemetry · ${esc(r.name)}`, sub, `
    ${alerts ? `<div class="alrts">${alerts}</div>` : ""}
    <div class="vrow"><span class="vl">release</span>${chips}</div>
    ${tiles}${trends}
    <div class="fdg">
      ${mcp("phase time", `v${esc(sel.version)} · bar median, line to p90`, ph.length ? hbars(ph, msDur) : `<div class="mcempty">No phase timings.</div>`, "in")}
      ${mcp("review findings", `v${esc(sel.version)} · by severity and what happened to them`, findings ? findings + `<div class="leg">${DIS.slice(0, 3).map(([, c, l]) => `<span><i style="background:${c}"></i>${l}</span>`).join("")}</div>` : `<div class="mcempty">No reviews.</div>`, "in")}
      ${mcp("issue flow", `v${esc(sel.version)} · net ${ifl.net > 0 ? "+" : ""}${ifl.net ?? 0}`, flowRows + `<div class="leg">${keys.map(k => `<span><i style="background:${kc(k)}"></i>${esc(k)}</span>`).join("")}</div>`, "in")}
      ${mcp("rework cost", `v${esc(sel.version)} · ${rw.n || 0} attempts, ${usd(rw.usd)}`, rwRows.length ? hbars(rwRows, usd) : `<div class="mcempty">No rework.</div>`, "in")}
      ${mcp("gates", `v${esc(sel.version)}`, gateRows, "in")}
    </div>
    <div class="mcfoot">${ex.unfinished || ex.noUsage ? [ex.unfinished ? ex.unfinished + " unfinished runs" : "", ex.noUsage ? ex.noUsage + " without usage data" : ""].filter(Boolean).join(" and ") + " left out · " : ""}from <code>forgedock stats</code></div>`, "fdp");
}

function renderWork() {
  const el = $("#ovw");
  if (!WK) { setHtml(el, `<div class="wkload">acquiring telemetry…</div>`); loadWork(); return; }
  const R = WK.repos, nowS = WK.now, day = 86400, sess = id => byId(id);
  const allPR = R.flatMap((r, i) => (r.gh?.prs || []).map(p => ({...p, repo: r, ri: i})));
  const human = allPR.filter(p => !p.bot);
  const merged = R.flatMap((r, i) => (r.gh?.merged || []).map(p => ({...p, repo: r, ri: i})));
  const runs = R.flatMap(r => r.gh?.runs || []);
  const wts = R.flatMap(r => r.worktrees.map(w => ({...w, repo: r})));
  const liveWt = wts.filter(w => !w.missing && nowS - w.active < 7 * day), withS = wts.filter(w => w.sessions.length);
  const issues = R.flatMap((r, i) => (r.gh?.issues || []).map(x => ({...x, repo: r, ri: i})));
  const needsHuman = issues.filter(x => stageOf(x) === "human");
  const failing = human.filter(p => p.ci === "fail"), ready = human.filter(p => p.ci === "ok" && p.review === "APPROVED" && !p.draft);
  const dayStart = Math.floor(nowS / day) * day;
  const perDay = [...Array(14)].map((_, k) => merged.filter(m => { const t = ts(m.at), a = dayStart - (13 - k) * day; return t >= a && t < a + day; }).length);
  const m7 = merged.filter(m => nowS - ts(m.at) < 7 * day), mPrev = merged.filter(m => { const a = nowS - ts(m.at); return a >= 7 * day && a < 14 * day; }).length;
  const r24 = runs.filter(r => nowS - ts(r.at) < day && r.status === "completed" && r.conc !== "skipped" && r.conc !== "cancelled"), pass = r24.filter(r => r.conc === "success").length;
  const S = D.sessions, busy = S.filter(s => s.state === "busy").length;
  const trend = mPrev ? Math.round((m7.length - mPrev) / mPrev * 100) : null;
  const kpi = (v, l, x, c, extra = "") => `<div class="kpi ${c || ""}"><div class="v">${v}</div><div class="l">${l}</div>${x ? `<div class="x">${x}</div>` : ""}${extra}</div>`;
  const ghAge = Math.max(0, ...R.map(r => r.gh?.t || 0)), anyGhBusy = R.some(r => r.ghBusy), fdRepos = R.filter(r => r.forge);
  const src = (name, ok, busy_, note) => `<span class="src"${tipA(note)}>${lamp(busy_ ? "var(--sug)" : ok ? ST.good : "var(--line2)")}<b>${name}</b></span>`;
  const pass24 = r24.length ? pass / r24.length : null;
  let h = `<div class="mcbar"><span class="mct"><b>MISSION CONTROL</b><span>WORK</span></span>
    <span class="srcs">${src("GIT", true, false, "worktrees and sessions · every 10 s")}${src("GITHUB", R.some(r => r.gh), anyGhBusy, anyGhBusy ? "fetching from GitHub" : "PRs, issues, CI and merges · every 3 min")}${fdRepos.length ? src("FORGEDOCK", fdRepos.some(r => FD[r.slug]?.data), fdRepos.some(r => r.fdBusy), "pipeline telemetry · hourly") : ""}</span>
    <span class="sp"></span><span class="mclk" id="mclk"></span><button class="btn" id="wkref">↻ refresh</button></div>
  <div class="kpis wk">
    ${kpi(human.length, "open PRs", `${failing.length ? `<span class="crit">${failing.length} failing</span> · ` : ""}${ready.length} ready to merge${allPR.length - human.length ? ` · ${allPR.length - human.length} bot` : ""}`, failing.length ? "ask" : "")}
    ${kpi(m7.length, "merged · 7 days", trend === null ? "" : `${trend >= 0 ? "▲" : "▼"} ${Math.abs(trend)}% vs the week before`, "busy", sparkBars(perDay))}
    ${kpi(liveWt.length, "worktrees · active 7d", `${withS.length} with a session · ${wts.length} in total`)}
    ${kpi(needsHuman.length, "needs a human", needsHuman.slice(0, 3).map(x => "#" + x.n).join(" ") || "nothing blocked", needsHuman.length ? "idle" : "")}
    ${kpi(pass24 === null ? "–" : Math.round(pass24 * 100) + "%", "CI pass · 24h", `${r24.length - pass} failed of ${r24.length} finished runs`, pass24 !== null && pass24 < 0.8 ? "ask" : "busy")}
    ${kpi(`${busy}<small>/${S.length}</small>`, "agents working", `${S.filter(s => s.state === "ask").length} need you · ${S.filter(s => s.state === "idle").length} your move`, busy ? "busy" : "")}
  </div>`;
  h += mcp("pipeline", `open issues by ForgeDock stage · all repos`, pipeTimeline(R, issues, m7), "wide");
  h += `<div class="mcrow">${mcp("last 24 hours", "every CI run and merge, per repo · hover for detail", swimlanes(R, nowS), "grow")}${mcp("CI · last 40 runs", "newest right · pass rate of finished runs", ciStrips(R))}</div>`;
  h += mcp("merged PRs · 21 days", `${merged.length} merged · stacked by repo`, mergeBars(R, merged, nowS), "wide");
  for (const r of fdRepos) h += fdPanel(r);
  h += `<div class="mcsec"><b>WORKTREES</b><span>what each repo has checked out, and who's working in it</span></div>`;
  // ── per repo: worktrees as the board of what's being worked on, then PRs nobody's worktree holds ──
  R.forEach((r, ri) => {
    const g = r.gh || {}, prs = g.prs || [], prBy = Object.fromEntries(prs.map(p => [p.branch, p]));
    const mainPath = r.path;
    const cand = r.worktrees.filter(w => !w.missing && (w.sessions.length || nowS - w.active < 7 * 86400 || w.path === mainPath))
      .sort((a, b) => (b.sessions.length > 0) - (a.sessions.length > 0) || (b.path === mainPath) - (a.path === mainPath) || b.active - a.active);
    const all = wkOpen["all:" + r.dir], keep = cand.filter(w => w.sessions.length || w.path === mainPath).length;
    const rows = all ? cand : cand.slice(0, Math.max(keep, keep + 10)), hiddenLive = cand.length - rows.length;
    const idle = r.worktrees.filter(w => !w.missing && !cand.includes(w)), gone = r.worktrees.filter(w => w.missing);
    const open = wkOpen[r.dir] !== false;
    const ownedPR = new Set(rows.map(w => w.branch));
    const loose = prs.filter(p => !ownedPR.has(p.branch));
    const rIssues = g.issues || [], rNeeds = rIssues.filter(x => x.labels.some(l => /needs.?human|blocked/i.test(l)));
    h += `<section class="repo ${open ? "" : "shut"}" style="--rc:${repoCol(ri)}">
      <div class="rh" data-rtoggle="${esc(r.dir)}"><i class="rcol"></i><b>${esc(r.name)}</b><span class="small">${esc(r.slug || r.dir)}</span>
        ${r.forge ? `<span class="tag fd">forgedock</span>` : ""}
        <span class="rstat">${rows.filter(w => w.sessions.length).length ? `<span><i class="d busy"></i>${rows.reduce((n, w) => n + w.sessions.length, 0)} sessions</span>` : ""}
          <span>${cand.length} worktrees active this week</span><span>${prs.filter(p => !p.bot).length} PRs${prs.some(p => p.ci === "fail") ? ` <b style="color:var(--ask)">· ${prs.filter(p => p.ci === "fail").length} red</b>` : ""}</span>
          <span>${rIssues.length} issues${rNeeds.length ? ` <b style="color:var(--idle)">· ${rNeeds.length} need you</b>` : ""}</span></span>
        <span class="sp"></span>${g.error ? `<span class="small" style="color:var(--ask)">${esc(g.error)}</span>` : ""}
        <button class="btn" data-rnew="${esc(r.name)}" title="New session in this repo">＋ session</button><span class="chev">${open ? "▾" : "▸"}</span></div>
      ${open ? `<div class="wtt">
        <div class="wtr hd"><span></span><span>worktree</span><span>branch</span><span>vs main</span><span>changed</span><span>pull request</span><span>last commit</span><span>active</span></div>
        ${rows.map(w => {
          const ss = w.sessions.map(sess).filter(Boolean), st = ss.find(s => s.state === "ask") ? "ask" : ss.find(s => s.state === "idle") ? "idle" : ss.length ? "busy" : "";
          const pr = prBy[w.branch];
          return `<div class="wtr ${ss.length ? "has" : ""}" data-wt="${esc(w.path)}" data-sid="${esc(ss[0]?.id || "")}" title="${esc(w.path)}${ss.length ? "\nsessions: " + ss.map(nm).join(", ") : "\nno session: click to start one here"}">
            <span>${st ? `<i class="d ${st}"></i>` : `<i class="d none"></i>`}</span>
            <span class="wn">${esc(wtName(w, r))}${ss.length ? `<small>${esc(nm(ss[0]))}${ss.length > 1 ? " +" + (ss.length - 1) : ""}</small>` : ""}</span>
            <span class="wb">${w.detached ? "<i>detached</i>" : esc(w.branch)}</span>
            <span>${abBar(w)}</span>
            <span class="wd">${w.dirty === undefined ? "" : w.dirty ? `<b>${w.dirty}</b>` : `<span class="small">clean</span>`}</span>
            <span class="wp">${pr ? `<a href="${esc(pr.url)}" target="_blank" class="prc">${ciDot(pr.ci)}#${pr.n}${pr.draft ? " <i>draft</i>" : ""} ${reviewTag(pr.review)}</a>` : ""}</span>
            <span class="wl">${w.last ? esc(w.last[0]) : ""}</span>
            <span class="wa">${w.active ? age(w.active) : ""}</span></div>`;
        }).join("")}
        ${hiddenLive > 0 || all ? `<div class="wtmore"><button class="lnk" data-wtall="${esc(r.dir)}">${all ? "show fewer" : `show all ${cand.length} worktrees active this week`}</button></div>` : ""}
        ${idle.length || gone.length ? `<div class="wtmore">${idle.length} quiet worktrees (no activity for a week)${gone.length ? ` · ${gone.length} whose folder is gone (git worktree prune)` : ""}</div>` : ""}
      </div>
      ${loose.length ? `<div class="prl"><div class="prh">open PRs without a local worktree</div>${loose.slice(0, 12).map(p => `<a class="prr" href="${esc(p.url)}" target="_blank">${ciDot(p.ci)}<b>#${p.n}</b><span class="pt">${esc(p.title)}</span>${p.bot ? `<span class="tag">bot</span>` : ""}${reviewTag(p.review)}<span class="pd"><span class="add">+${p.add}</span> <span class="del">−${p.del}</span></span><span class="small">${age(ts(p.updated))}</span></a>`).join("")}</div>` : ""}
      ` : ""}
    </section>`;
  });
  const st = el.scrollTop; setHtml(el, h); el.scrollTop = st; tickClock();
}
function tickClock() { const c = document.getElementById("mclk"); if (c) { const d = new Date(); c.textContent = `${d.toLocaleTimeString([], {hour12: false})} · UTC ${d.toISOString().slice(11, 19)}`; } }
setInterval(() => { if (ws.mode === "work" && !document.hidden) tickClock(); }, 1000);
// one tooltip for every chart mark carrying data-tip
const mctip = document.createElement("div"); mctip.id = "mctip"; document.body.appendChild(mctip);
document.addEventListener("mousemove", e => {
  const t = e.target.closest?.("#ovw [data-tip]");
  if (!t || !t.dataset.tip) { mctip.style.display = "none"; return; }
  if (mctip._for !== t || mctip.textContent !== t.dataset.tip) { mctip.textContent = t.dataset.tip; mctip._for = t; }
  mctip.style.display = "block";
  const w = mctip.offsetWidth, hh = mctip.offsetHeight;
  mctip.style.left = Math.min(innerWidth - w - 8, e.clientX + 14) + "px"; mctip.style.top = (e.clientY + hh + 20 > innerHeight ? e.clientY - hh - 10 : e.clientY + 16) + "px";
}, {passive: true});
$("#ovw").addEventListener("click", e => {
  if (ws.mode !== "work") return;
  if (e.target.closest("#wkref")) { toast("Refreshing from git and GitHub…"); loadWork(true); return; }
  const pm = e.target.closest("[data-pbmore]"); if (pm) { const k = "pb:" + pm.dataset.pbmore; wkOpen[k] = !wkOpen[k]; localStorage.setItem("baton.wkopen", JSON.stringify(wkOpen)); renderWork(); return; }
  const wa = e.target.closest("[data-wtall]"); if (wa) { const k = "all:" + wa.dataset.wtall; wkOpen[k] = !wkOpen[k]; localStorage.setItem("baton.wkopen", JSON.stringify(wkOpen)); renderWork(); return; }
  const fv = e.target.closest("[data-fdv]"); if (fv) { fdVer[fv.dataset.slug] = fv.dataset.fdv; localStorage.setItem("baton.fdver", JSON.stringify(fdVer)); renderWork(); return; }
  const nw = e.target.closest("[data-rnew]"); if (nw) { e.stopPropagation(); newSession(nw.dataset.rnew); return; }
  const tg = e.target.closest("[data-rtoggle]"); if (tg && !e.target.closest("a,button")) { wkOpen[tg.dataset.rtoggle] = wkOpen[tg.dataset.rtoggle] === false; localStorage.setItem("baton.wkopen", JSON.stringify(wkOpen)); renderWork(); return; }
  const wt = e.target.closest(".wtr[data-wt]"); if (!wt || e.target.closest("a")) return;
  if (wt.dataset.sid) place(wt.dataset.sid); else newSession(wt.dataset.wt.split("/").pop());
});
