// Overview's Usage & spend section. A classic script: it shares the page's globals (USAGE, ACCTS, esc, dur, age, now, $ …).
// The page (bin/tokenbaton-board-web.html, usageLoad) adds it when Overview first opens.
const UOPEN = new Set(LS("baton.usage.open", []));
const fmtTok = n => n >= 1e9 ? (n / 1e9).toFixed(n >= 1e11 ? 0 : 2) + "B" : n >= 1e6 ? (n / 1e6).toFixed(n >= 1e8 ? 0 : 1) + "M" : n >= 1e4 ? Math.round(n / 1e3) + "k" : String(n);
const fmtUsd = (v, unp) => (v >= 1000 ? "$" + Math.round(v).toLocaleString("en-US") : "$" + v.toFixed(2)) + (unp ? "*" : "");
const tokTitle = a => `input ${a.in.toLocaleString()} · output ${a.out.toLocaleString()} · cache write ${a.cw.toLocaleString()} · cache read ${a.cr.toLocaleString()} · ${a.msgs.toLocaleString()} messages` + (a.unpriced ? ` · ${a.unpriced.toLocaleString()} tokens on models with no known price` : "");
document.addEventListener("toggle", e => {
  const d = e.target.closest?.("details[data-uk]"); if (!d || d.open === UOPEN.has(d.dataset.uk)) return;   // a re-render, not a click
  d.open ? UOPEN.add(d.dataset.uk) : UOPEN.delete(d.dataset.uk);
  localStorage.setItem("baton.usage.open", JSON.stringify([...UOPEN]));
  $("#ovw")._html = null;
}, true);
function usageHtml(S) {
  const U = USAGE, sm = U && U.summary, L = (U && U.limits) || ACCTS;
  const col = p => p >= 90 ? "var(--ask)" : p >= 70 ? "var(--idle)" : "var(--busy)";
  const left = t => t > now ? dur(t - now) : "", ago = t => age(t) === "now" ? "just now" : age(t) + " ago";
  // tokens and $ per account since a time, from the scanner's quarter-hour buckets (last 8 days)
  const since = (lbl, t0) => { let tk = 0, c = 0; for (const [t, n, d] of (sm?.hourly?.[lbl] || [])) if (t + 900 > t0) { tk += n; c += d; } return [tk, c]; };
  const lblOf = n => sm ? (sm.accounts.find(a => (a.n || []).includes(n)) || {}).acct || "account " + n : "account " + n;
  const win = (lbl, t0, ok) => { if (!ok) return "–"; const [tk, c] = since(lbl, t0); return `${fmtTok(tk)} · ${fmtUsd(c)}`; };
  let h = `<h3 title="Token use and estimated spend from every Claude Code transcript on this machine, and each account's limits">Usage &amp; spend<span class="sp"></span>${
    sm ? `<small class="unote">prices as of ${esc(sm.prices_date)} · API-equivalent estimate</small>` : ""}</h3>`;
  // headline: today, 7 days, all time
  if (sm) {
    const hd = sm.headline, k = (a, l) => `<div class="kpi" title="${esc(tokTitle(a))}"><div class="v">${fmtUsd(a.cost, a.unpriced)}</div><div class="l">${l}</div><div class="x">${fmtTok(a.tok)} tokens · ${fmtTok(a.out)} out · ${fmtTok(a.cr)} cache read</div></div>`;
    h += `<div class="kpis">${k(hd.today, "spend · today")}${k(hd.d7, "spend · last 7 days")}${k(hd.all, "spend · all time" + (sm.first_t ? " (since " + new Date(sm.first_t * 1000).toLocaleDateString([], {day: "numeric", month: "short", year: "numeric"}) + ")" : ""))}</div>`;
    // other harnesses (Codex): on a subscription plan, so tokens, the plan's credits and its meters; never $
    const hx = Object.entries(sm.harnesses || {});
    if (hx.length) h += `<div class="kpis uhx">${hx.map(([name, x]) => {
      const lim = Object.entries(x.limits || {}).map(([k, w]) => `${w.minutes === 300 ? "5h" : w.minutes === 10080 ? "7d" : k} ${Math.round(w.used ?? 0)}%`).join(" · ");
      if (x.estimate) {                  // pi: the cost pi records per message, its own estimate
        const pv = Object.entries(x.providers || {}).map(([p, a]) => `${esc(p)} ${fmtUsd(a.cost)}`).join(" · ");
        return `<div class="kpi" title="${esc(tokTitle(x.all))} · models: ${esc((x.models || []).join(", "))}"><div class="v">${fmtUsd(x.today.cost)}</div><div class="l">${esc(name)} estimate · today</div>
          <div class="x">${fmtUsd(x.d7.cost)} in 7 days · ${fmtUsd(x.all.cost)} all time · ${fmtTok(x.today.tok)} tokens today, ${fmtTok(x.all.tok)} all time${pv ? " · " + pv : ""}</div></div>`;
      }
      const cr = x.credits && x.credits.balance != null ? ` · credits ${Math.round(+x.credits.balance).toLocaleString("en-US")}` : x.credits?.unlimited ? " · credits unlimited" : "";
      return `<div class="kpi" title="${esc(tokTitle(x.all))} · models: ${esc((x.models || []).join(", "))}"><div class="v">${fmtTok(x.today.tok)}</div><div class="l">${esc(name)} tokens · today</div>
        <div class="x">${fmtTok(x.d7.tok)} in 7 days · ${fmtTok(x.all.tok)} all time${x.plan ? " · plan " + esc(x.plan) : ""}${cr}${lim ? " · " + esc(lim) : ""}</div></div>`; }).join("")}</div>
      <div class="small unote">${hx.filter(([, x]) => !x.estimate).map(([n]) => esc(n)).join(", ")}${hx.some(([, x]) => !x.estimate) ? ": a subscription plan, counted in tokens only (no $). " : ""}${hx.some(([, x]) => x.estimate) ? "pi estimate: the cost pi records for each message from its own price table (on the ChatGPT login an API-equivalent figure, not a bill). " : ""}The spend above is Claude's.</div>`;
  } else h += `<div class="small unote">${U ? (U.scanning ? "Scanning every transcript on this machine for the first time (in the background; this can take a few minutes)…" : "No usage summary yet: the scanner is " + esc(U.scanner) + ".") : "Loading usage…"}</div>`;
  // limits: per account and in total, the 5-hour and the weekly window side by side
  const lim = L.filter(a => a.at);
  if (lim.length) {
    const avg = k => Math.round(lim.reduce((t, a) => t + a[k], 0) / lim.length);
    const all = t0 => { let tk = 0, c = 0; for (const a of Object.keys(sm?.hourly || {})) { const [x, y] = since(a, t0); tk += x; c += y; } return `${fmtTok(tk)} · ${fmtUsd(c)}`; };
    const meter = (lbl, p, sub) => `<div class="um"><div class="bar"><span>${lbl}</span><i><u style="width:${Math.min(100, p)}%;background:${col(p)}"></u></i><span>${p}%</span></div><div class="small">${sub}</div></div>`;
    h += `<div class="accts ulim">
      <div class="acct utot"><div class="hd">All ${lim.length} accounts <small>average of the meters</small></div>
        <div class="ugrid">${meter("5h", avg("p5"), sm ? "last 5 h: " + all(now - 5 * 3600) : "")}${meter("7d", avg("p7"), sm ? "last 7 d: " + all(now - 7 * 86400) : "")}</div>
        <div class="small">${sm ? "last hour: " + all(now - 3600) + " · " : ""}headroom: ${lim.filter(a => a.p5 < 99 && a.p7 < 99).length} of ${lim.length} accounts under the switch threshold</div></div>` +
      lim.map(a => {
        const users = S.filter(s => s.acct === "account " + a.n).length, lbl = lblOf(a.n), old = now - a.at > 3600;
        return `<div class="acct ${a.current ? "cur" : ""}"><div class="hd">Account ${a.n} ${a.current ? `<span class="mode pin">CURRENT</span>` : ""}<small>${users} session${users === 1 ? "" : "s"}</small></div>
          <div class="ugrid">${meter("5h", a.p5, a.r5 > now ? `resets in ${left(a.r5)} · ${win(lbl, a.r5 - 5 * 3600, !!sm)}` : "window not running")}${
            meter("7d", a.p7, a.r7 > now ? `resets in ${left(a.r7)} · ${win(lbl, a.r7 - 7 * 86400, !!sm)}` : "window not running")}</div>
          <div class="small${old ? " uold" : ""}" title="Meters: Claude Code's status line (the rate-limit headers of the account's last reply). Polled: tokenbaton's own read of the usage endpoint, the highest of the account's meters.">meters from ${ago(a.at)}${
            a.polled != null ? ` · polled ${a.polled}% ${ago(a.polled_at)}` : ""}${sm ? ` · last hour ${win(lbl, now - 3600, true)}` : ""}</div></div>`;
      }).join("") + `</div><div class="small unote">Claude reports a 5-hour and a weekly window per account; there is no hourly limit, so "last hour" is only what the transcripts show. Token and $ figures beside each meter are the transcripts' use since that window started.</div>`;
  } else h += `<div class="small unote">No account limit data yet (tokenbaton's status line writes it once an account has replied).</div>`;
  if (!sm) return `<section id="usage">${h}</section>`;
  // breakdowns
  const det = (k, title, body) => `<details class="ubd" data-uk="${k}"${UOPEN.has(k) ? " open" : ""}><summary>${title}</summary><div class="uscroll">${body}</div></details>`;
  const th = `<th class="n ut">Tokens</th><th class="n uo">Output</th><th class="n uo">Cache read</th><th class="n">Est. spend</th>`;
  const plan = a => a.plan || ((sm.harnesses || {})[a.acct] && !(sm.harnesses || {})[a.acct].estimate);
  const td = a => `<td class="n ut" title="${esc(tokTitle(a))}">${fmtTok(a.tok)}</td><td class="n uo">${fmtTok(a.out)}</td><td class="n uo">${fmtTok(a.cr)}</td><td class="n">${plan(a) ? `<span class="small">plan</span>` : fmtUsd(a.cost, a.unpriced)}</td>`;
  const tbl = (head, rows, cls = "") => `<table class="stbl utbl ${cls}"><tr>${head}${th}</tr>${rows}</table>`;
  h += det("model", `By model <small>${sm.models.length}</small>`, tbl("<th>Model</th>", sm.models.map(m => `<tr><td>${esc(m.model)}${m.priced ? "" : m.estimate ? ` <span class="mode" title="the cost pi records per message">PI ESTIMATE</span>` : m.plan ? ` <span class="mode" title="${esc(m.plan)}: a subscription plan, tokens only">PLAN</span>` : ` <span class="mode">NO KNOWN PRICE</span>`}</td>${td(m)}</tr>`).join("")) +
    `<div class="small unote">Prices (USD per million tokens, as of ${esc(sm.prices_date)}): ${Object.entries(sm.prices).map(([k, p]) => `${esc(k)} in ${p.in} · out ${p.out} · cache write ${p.cw5m}/${p.cw1h} (5 m/1 h) · cache read ${p.cr}`).join("; ")}.${sm.unpriced.length ? " No known price: " + sm.unpriced.map(esc).join(", ") + " (counted in tokens, not in spend; marked *)." : ""}</div>`);
  h += det("acct", `By account <small>${sm.accounts.length}</small>`, tbl("<th>Account</th>", sm.accounts.map(a => `<tr><td>${esc(a.acct)}</td>${td(a)}</tr>`).join("")) +
    `<div class="small unote">From each transcript's session-owner records; "unattributed" is use before a session had one.</div>`);
  h += det("project", `By project folder <small>${sm.projects_total}</small>`, tbl("<th>Folder</th>", sm.projects.map(p => `<tr><td class="lbl" title="${esc(p.project)}">${esc(p.label)}</td>${td(p)}</tr>`).join("")) +
    (sm.projects_total > sm.projects.length ? `<div class="small unote">Top ${sm.projects.length} of ${sm.projects_total} folders by spend.</div>` : ""));
  const mx = Math.max(...sm.days.map(d => d.cost), 0.01);
  const dname = d => new Date(d + "T12:00").toLocaleDateString([], {weekday: "short", day: "numeric", month: "short"});
  h += det("day", `By day <small>last 30 days</small>`, `<div class="uspark">${sm.days.map(d => `<i title="${esc(dname(d.day))}: ${fmtUsd(d.cost)} · ${fmtTok(d.tok)} tokens" style="height:${Math.max(1.5, d.cost / mx * 100)}%"></i>`).join("")}</div>` +
    tbl("<th>Day</th><th class=\"ubarc\"></th>", sm.days.slice().reverse().map(d => `<tr><td>${esc(dname(d.day))}</td><td class="ubarc"><i style="width:${d.cost / mx * 100}%"></i></td>${td(d)}</tr>`).join("")));
  h += det("session", `By session <small>top 20 of ${sm.sessions_total}</small>`, tbl("<th>Session</th><th class=\"uo\">Folder</th><th class=\"uo\">Account</th><th>Last active</th>",
    sm.sessions.map(x => `<tr><td title="${esc(x.session)}"><code>${esc(x.session.slice(0, 8))}</code><div class="ufm">${esc(x.label)}</div></td><td class="lbl uo" title="${esc(x.project)}">${esc(x.label)}</td><td class="uo">${esc(x.acct)}</td><td>${ago(x.last)}</td>${td(x)}</tr>`).join(""), "usess"));
  const sc = sm.scan || {}, f = sc.first;
  const lg = sm.ledger;
  h += `<div class="small unote">${lg && lg.days ? `Lifetime, per-day, per-model and per-account figures: the daily ledger (${lg.days} days recorded, ${esc(lg.first)} to ${esc(lg.last)}; kept when transcripts are deleted) plus what it doesn't hold yet. Folders and sessions: transcripts scanned so far. ` : ""}${sm.messages.toLocaleString()} distinct messages in ${(sc.files || 0).toLocaleString()} transcript files${
    f ? ` · first full scan: ${(f.bytes / 1e9).toFixed(1)} GB in ${Math.round(f.secs)} s` : ""} · updated ${ago(sm.generated)} · duplicate copies across files counted once (message id + request id).</div>`;
  return `<section id="usage">${h}</section>`;
}
