// The New session dialog: pick a project (fuzzy, ranked by what you're working on) or paste a conversation's ID, write the prompt (with
// / completion), go. A module that uses the page's globals; the page (bin/tokenbaton-board-web.html, newSession) imports it.
let PROJ = null;
export function open(preset) {
  overlay(`<div class="launch">
    <div class="lh" title="claude-go in a new tmux window · opens as a tile · tokenbaton picks the account"><b>new session</b></div>
    <div class="lq"><span>project ›</span><input id="lq" placeholder="Search projects" title="↑↓ pick project · Tab to prompt · Esc cancel" autocomplete="off" spellcheck="false" autofocus></div>
    <div class="lbody"><div class="llist" id="llist"><div class="small" style="padding:10px">loading projects…</div></div>
      <div class="lside" id="lside"></div></div>
    <div class="lp"><div class="lpl"><span id="lpdir">~/Projects</span></div>
      <input id="nre" placeholder="Or reopen a saved conversation: paste its ID" title="A Claude Code conversation ID, e.g. 01234567-89ab-cdef-0123-456789abcdef. It opens in its own folder, on an account with room" aria-label="Conversation ID to reopen" autocomplete="off" spellcheck="false">
      <div class="small" id="nrs" role="status"></div>
      <div class="cmp"><textarea id="lpr" rows="3" placeholder="Prompt (optional)" title="/ for commands · ↵ start · ⇧↵ new line"></textarea></div>
      <div class="lhar" id="lhar"></div>
      <div class="lchips" id="lchips"></div>
      <details class="lmore"><summary>name, group, tags, tmux session, model</summary>
        <div class="r2"><div class="fld"><label>Name</label><input id="nn" placeholder="auto"></div>
          <div class="fld"><label>Group</label><input id="ng" list="dl2" placeholder="auto">${dl("dl2", D.groups)}</div>
          <div class="fld"><label>Tags</label><input id="nt" placeholder="a, b"></div>
          <div class="fld" style="flex:.6"><label>tmux</label><select id="nx">${D.tmux.map(t => `<option>${esc(t)}</option>`).join("")}</select></div></div>
        <div class="r2"><div class="fld"><label>Model</label><input id="nmo" placeholder="the harness's default" spellcheck="false" autocomplete="off"></div></div></details>
      <div class="acts"><span style="margin-right:auto"></span><button class="btn" data-x="1">Cancel</button><button class="btn pri" id="ngo">Start ↵</button></div></div></div>`, "wide",
    async e => {
      const b = e.target.closest("button, .lrow"); if (!b) return;
      if (b.dataset.x) closeOv();
      if (b.classList.contains("lrow")) { L.sel = +b.dataset.k; drawL(); $("#lpr").focus(); }
      if (b.dataset.chip) { const t = $("#lpr"); t.value = b.dataset.chip; t.focus(); t.selectionStart = t.selectionEnd = t.value.length; }
      if (b.dataset.har) { HX.h = b.dataset.har; try { localStorage.newHarness = HX.h; } catch (x) {} drawH(); side(); }
      if (b.dataset.acc !== undefined) { HX.a[HX.h] = b.dataset.acc; try { localStorage["newAcct:" + HX.h] = b.dataset.acc; } catch (x) {} drawH(); }
      if (b.id === "ngo") start();
      if (b.dataset.show) { closeOv(); openAs(b.dataset.show); }
    });
  const L = {sel: 0, list: [], detail: {}};
  const pick = () => L.list[L.sel];
  // harness and account: from the snapshot the page already has (D.harnesses); remembered per browser
  const HS = D.harnesses || [{name: "claude", label: "Claude Code", accounts: []}];
  const HX = {h: "claude", a: {}};
  try { if (HS.some(h => h.name === localStorage.newHarness)) HX.h = localStorage.newHarness;
        for (const h of HS) { const v = localStorage["newAcct:" + h.name]; if (v && h.accounts.some(a => a.id === v)) HX.a[h.name] = v; } } catch (x) {}
  const hq = () => (HX.h === "claude" ? "" : "&harness=" + HX.h);
  function drawH() {
    const h = HS.find(x => x.name === HX.h) || HS[0], cur = HX.a[h.name] || "";
    const m = a => [a.p5, a.p7].every(v => v === null || v === undefined) ? "" : ` <span class="small">${a.p5 ?? "-"}% · ${a.p7 ?? "-"}%</span>`;
    $("#lhar").innerHTML = (HS.length > 1 ? `<span class="small">harness</span>` + HS.map(x => `<button data-har="${esc(x.name)}" class="${x.name === h.name ? "on" : ""}">${esc(x.label)}</button>`).join("") + `<span class="lsep"></span>` : "")
      + `<span class="small">account</span><button data-acc="" class="${cur ? "" : "on"}" title="the account with the most room right now">auto</button>`
      + h.accounts.map(a => `<button data-acc="${esc(a.id)}" class="${a.id === cur ? "on" : ""}${a.usable ? "" : " full"}" title="${esc(a.label)}${a.usable ? "" : " · at its limit"} · 5-hour · weekly">${esc(a.id)}${m(a)}</button>`).join("");
  }
  async function load() { if (!PROJ) PROJ = (await api("/api/projects")).projects; setTimeout(() => PROJ = null, 30000); drawL(); }
  function filter() {
    const q = $("#lq").value.trim().toLowerCase(), now = Date.now() / 1000;
    let xs = PROJ || [];
    if (q) xs = xs.map(p => { const n = p.name.toLowerCase(); let sc = n === q ? 0 : n.startsWith(q) ? 1 : n.split(/[\/_-]/).some(w => w.startsWith(q)) ? 2 : n.includes(q) ? 3 : 9;
      if (sc === 9) { let i = 0; for (const ch of n) if (ch === q[i]) i++; if (i === q.length) sc = 5; } return [sc, p]; }).filter(x => x[0] < 9).sort((a, b) => a[0] - b[0] || a[1].worktree - b[1].worktree || b[1].active - a[1].active).map(x => x[1]);
    return xs.slice(0, 60);
  }
  function drawL() {
    L.list = filter(); L.sel = Math.max(0, Math.min(L.sel, L.list.length - 1));
    const now = Date.now() / 1000;
    $("#llist").innerHTML = L.list.map((p, k) => `<div class="lrow ${k === L.sel ? "on" : ""}" data-k="${k}">
      <span class="ln">${esc(p.name)}</span><span class="lb">${p.worktree ? "⎇ " : ""}${esc(p.branch)}</span>
      <span class="la">${p.sessions ? `<i class="d busy"></i>${p.sessions}` : ""} ${dur(now - p.active)}</span></div>`).join("") || `<div class="small" style="padding:10px">No match · ↵ uses it as a folder path</div>`;
    $(`.lrow[data-k="${L.sel}"]`)?.scrollIntoView({block: "nearest"});
    side();
  }
  async function side() {
    if ($("#nre").value.trim()) return;                // a conversation has its own folder (reopen)
    const p = pick(); const dir = p ? p.dir : ($("#lq").value.trim() || "~/Projects");
    $("#lpdir").textContent = dir; cmdsFor("dir=" + encodeURIComponent(dir) + hq()).then(chips);
    if (!p) { $("#lside").innerHTML = ""; return; }
    const here = D.sessions.filter(s => inProj(p.dir, s.cwd));
    $("#lside").innerHTML = `<div class="ls1"><b>${esc(p.name)}</b> ${p.claude ? `<span class="tag">CLAUDE.md</span>` : ""}</div><div class="small">${esc(p.dir)}</div>
      <div class="ls2" id="lgit">${L.detail[p.dir] ? gitHTML(L.detail[p.dir]) : "…"}</div>
      ${here.length ? `<div class="ls3">already here:${here.map(s => `<div><i class="d ${s.state}"></i> ${esc(nm(s))} <span class="small">${s.state === "busy" ? "working" : age(s.since)}</span></div>`).join("")}</div>` : ""}`;
    if (!L.detail[p.dir]) { try { L.detail[p.dir] = await api("/api/project?dir=" + encodeURIComponent(p.dir)); if (pick() === p) $("#lgit").innerHTML = gitHTML(L.detail[p.dir]); } catch (e) {} }
  }
  const gitHTML = d => `<div>⎇ ${esc(d.head || "?")} ${d.dirty ? `<span style="color:var(--idle)">· ${d.dirty} changed</span>` : `<span style="color:var(--busy)">· clean</span>`}</div>`
    + (d.log || []).filter(Boolean).map(l => { const [h, m, w] = l.split("\x1f"); return `<div class="lg"><span>${esc(h)}</span> ${esc(m)} <span class="small">${esc(w)}</span></div>`; }).join("");
  function chips(cmds) {
    const proj = cmds.filter(c => c.kind === "project").slice(0, 4), pref = ["work-on", "prod-sweep", "review"].map(n => cmds.find(c => c.name === n)).filter(Boolean);
    const xs = [...proj, ...pref.filter(c => !proj.includes(c))].slice(0, 6);
    $("#lchips").innerHTML = [`<button data-chip="continue where the last session here left off: read the git log and open PRs first">↻ pick up where it left off</button>`,
      ...xs.map(c => `<button data-chip="/${esc(c.name)} " title="${esc(c.desc)}">/${esc(c.name)}</button>`)].join("");
  }
  // a server started before this page knows nothing of "resume", and would start an empty session instead: it never gets one
  const lookup = async id => { try { return await api("/api/conversation?id=" + encodeURIComponent(id)); }
    catch (e) { return {error: e.message === "not found" ? "This board has to be restarted before it can reopen conversations" : e.message}; } };
  // a pasted conversation ID: what it is, where it goes, or why it can't be reopened, before Start
  async function reopen() {
    const id = $("#nre").value.trim(), st = $("#nrs"), b = $("#ngo");
    b.textContent = id ? "Reopen ↵" : "Start ↵"; st.className = "small"; st.textContent = "";
    if (!id) return side();
    const j = await lookup(id);
    if (!st.isConnected || $("#nre").value.trim() !== id) return;
    if (j.error) { st.className = "small bad"; st.innerHTML = esc(j.error) + (j.show ? ` <button class="btn" data-show="${esc(j.show)}">Show it</button>` : ""); return; }
    st.innerHTML = `${j.first ? `<b>“${esc(j.first)}”</b> · ` : ""}last active ${esc(ageAgo(j.at))}`; $("#lpdir").textContent = j.dir;
  }
  async function start() {
    if ($("#nre").value.trim()) return startResume();
    const b = $("#ngo"), p = pick(), dir = p ? p.dir : ($("#lq").value.trim() || "~/Projects");
    b.disabled = true; b.textContent = "starting…";
    try {
      const body = {dir, prompt: $("#lpr").value, name: $("#nn").value, group: $("#ng").value, tags: $("#nt").value, tmux: $("#nx").value};
      if (HX.h !== "claude") body.harness = HX.h;
      if (HX.a[HX.h]) body.account = HX.a[HX.h];
      if ($("#nmo").value.trim()) body.model = $("#nmo").value.trim();
      const j = await api("/api/new", body);
      closeOv(); toast("Started in " + dir.replace(/^~\/Projects\//, "")); pendingNew.push(j.id); if (ws.mode !== "term") setMode("term"); setTimeout(poll, 600); setTimeout(poll, 2200);
    } catch (err) { toast(err.message, true); b.disabled = false; b.textContent = "Start ↵"; }
  }
  async function startResume() {
    const b = $("#ngo"); b.disabled = true; b.textContent = "starting…";
    try {
      const c = await lookup($("#nre").value.trim()); if (c.error) throw Object.assign(new Error(c.error), {show: c.show});
      const body = {resume: $("#nre").value.trim(), prompt: $("#lpr").value, name: $("#nn").value, group: $("#ng").value, tags: $("#nt").value, tmux: $("#nx").value};
      if (HX.h === "claude" && HX.a.claude) body.account = HX.a.claude;
      const j = await api("/api/new", body);
      closeOv(); toast("Reopened in " + j.dir); pendingNew.push(j.id); if (ws.mode !== "term") setMode("term"); setTimeout(poll, 600); setTimeout(poll, 2200);
    } catch (err) {
      if (err.show) { closeOv(); return toastShow(err.message, err.show); }
      toast(err.message, true, 6000); b.disabled = false; b.textContent = "Reopen ↵";
    }
  }
  $("#nre").addEventListener("input", reopen);
  $("#nre").addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); start(); } });
  $("#lq").addEventListener("input", () => { L.sel = 0; drawL(); });
  $("#lq").addEventListener("keydown", e => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); L.sel = Math.max(0, Math.min(L.list.length - 1, L.sel + (e.key === "ArrowDown" ? 1 : -1))); drawL(); }
    else if (e.key === "Enter" || e.key === "Tab") { e.preventDefault(); $("#lpr").focus(); }
  });
  const pr = $("#lpr");
  pr.addEventListener("input", () => AC.attach(pr, "dir=" + encodeURIComponent($("#lpdir").textContent) + hq()));
  pr.addEventListener("keydown", e => {
    if (AC.key(e)) return;
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); start(); }
    else if (e.key === "Tab" && e.shiftKey) { e.preventDefault(); $("#lq").focus(); }
  });
  pr.addEventListener("blur", () => setTimeout(() => { if (document.activeElement !== pr) AC.close(); }, 120));
  if (preset) { $("#lq").value = preset; }
  drawH();
  load();
}
