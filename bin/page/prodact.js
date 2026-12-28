// The production approval card (owner, 2026-12-27), at the top of the list of what waits on you; loaded when that list is on screen.
// What it says comes checked from the server (bin/prodact.py), which leaves a link out unless everything agrees. Nothing is approved
// from here: a press copies the comment and opens GitHub, where you post and approve as yourself. Dismiss is only on a card that nothing can approve. A module that uses the page's globals.
const css = document.createElement("style");
css.textContent = `
.pra{margin:8px 12px 0;padding:10px 12px 12px;border:1px solid var(--line2);background:var(--panel);color:var(--body);line-height:1.45;overflow-wrap:anywhere;--soft:color-mix(in oklab,var(--dim) 72%,var(--text))}
.pra p,.pra dl,.pra dd,.pra ol{margin:0;padding:0} .pra b{color:var(--text)}
.pra .pt{display:flex;flex-wrap:wrap;gap:0 10px;align-items:baseline} .pra .pt span{color:var(--soft)}
.pra .pw{margin-top:10px} .pra .pw small,.pra .ps,.pra dt{color:var(--soft)} .pra .pw small{display:block} .pra .pw p{color:var(--text)} .pra .pw.ag p{color:var(--body)}
.pra dl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:3px 14px;margin-top:10px} .pra dd.m{font-family:var(--mono)!important;font-size:12px!important}
.pra ol{list-style:none;margin-top:12px;border-top:1px solid var(--line)} .pra li{padding:9px 0 0} .pra li.no{color:var(--soft)}
.pra .bad{margin-top:8px;color:var(--text)} .pra ul{margin:6px 0 0;padding-left:18px;color:var(--text)}
.pra :is(a,button).btn{display:flex;width:fit-content;max-width:100%;box-sizing:border-box;align-items:center;margin-top:8px;height:auto;min-height:var(--ctap);padding:4px 14px;border:1px solid var(--text);background:var(--text)!important;color:var(--bg)!important;text-decoration:none}
.pra button.btn{border-color:var(--line2);background:none!important;color:var(--text)!important} .pra button.btn:focus-visible{outline:2px solid var(--focus);outline-offset:2px}
.pra a:not(.btn){color:var(--text);text-decoration:underline;text-underline-offset:2px} .pra a:focus-visible{outline:2px solid var(--focus);outline-offset:2px}
.pra textarea{display:block;width:100%;box-sizing:border-box;margin-top:8px;padding:8px;border:1px solid var(--line2);border-radius:0;background:var(--field);color:var(--text);font-family:var(--mono)!important;font-size:12px!important;resize:none}
@media (max-width:820px),(pointer:coarse){.pra dd.m{font-size:13px!important} .pra textarea{font-size:16px!important} .pra .btn{width:100%!important;justify-content:center} .pra a:not(.btn){display:inline-block;padding:13px 0;margin:-13px 0}}`;
document.head.append(css);

let V = null, bad = "", skew = 0, timer = 0, busy = false, turn = 0;      // turn: an answer asked for before a dismissal is not shown after it
const nodrop = new Map();                                // run → why it couldn't be dismissed
const copied = new Map(), boxes = new Set();             // run → {t: when its comment was copied, exp, text: shown when copying failed}
const clock = () => Date.now() / 1000 + skew;             // the server's: a phone's own clock may be off
const day = t => new Date(t * 1000).toDateString(), at = t => ghm(t) + (day(t) === day(clock()) ? "" : day(t) === day(clock() + 86400) ? " tomorrow" : ", " + new Date(t * 1000).toLocaleDateString([], {day: "numeric", month: "short"}));
const out = (url, text, cls = "", more = "") => `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer" data-ghout${cls ? ` class="${cls}"` : ""}${more}>${text}</a>`;
const HEAD = {blocked: "can't be approved here", comment: "needs your comment", review: "ready for your review", expired: "expired"};

const what = (k, v) => v ? `<dt>${k}</dt><dd>${v}</dd>` : "";
function facts(c) {
  const b = c.blast || {}, ends = c.said ? `your comment is good until ${at(c.said.expires)}` : c.expires ? at(c.expires) : c.comment ? "23 hours after you copy the comment" : "";
  return `<div class="pw"><small>What the executor will do</small><p>${c.plan ? esc(c.plan) : c.state === "blocked" ? "Not known for certain." : "This run doesn't publish the executor's plan yet. It is in the run's summary on GitHub: read it there before you approve."}</p></div>`
    + (c.agent ? `<div class="pw ag"><small>The agent's own words, not checked</small><p>${esc(c.agent)}</p>${b.wrong ? `<p>If it goes wrong: ${esc(b.wrong)}</p>` : ""}</div>` : "")
    + `<dl>${what("Repo", esc(c.repo))}${what("Issue", c.issue ? `#${c.issue}${c.title ? " " + esc(c.title) : ""}` : "")}${what("Size", esc(b.scale || ""))}${b.recoverable == null ? "" : what("Undo", b.recoverable ? esc(b.recovery || "possible") : "not possible")}${c.mode === "retry_rollback" ? what("Mode", "retries a rollback") : ""}${what("Expires", ends)}`
    + `<dt>Action</dt><dd class="m">${esc(c.action || "not known for certain")}</dd>${c.digest ? `<dt>Digest</dt><dd class="m">${esc(c.digest)}</dd>` : ""}<dt>Run</dt><dd class="m">${esc(c.id)}</dd></dl>`;
}
const slips = c => (c.bad || []).map(x => `<p class="bad">Your comment${x.t ? " of " + at(x.t) : ""} doesn't count: ${esc(x.why)}. ${out(x.url, `See it on #${x.n}`)}</p>`).join("");
function steps(c) {
  const w = copied.get(c.id), n = "#" + c.issue;
  if (c.state === "review" && c.review_only) return `<ol><li>Check the plan and digest on GitHub against these, then press Review deployments and approve.${out(c.review, "Open the run to review it", "btn pri")}</li></ol>`;
  if (c.state === "review") return `<ol><li>1. Your comment on ${n} is valid. ${out(c.said.url, "See it")}</li><li>2. On the run, press Review deployments, tick ${esc("production-action-approval")} and approve.${out(c.review, "Open the run to review it", "btn pri")}</li></ol>`;
  if (!c.comment) return "";
  return `<ol><li>1. Paste the comment on ${n} and post it. It is written for you.${slips(c)}`
    + (w?.text ? `<p class="bad">This browser didn't let baton copy it. Select all of this and copy it, then open the issue.</p><textarea readonly rows="7" aria-label="The comment">${esc(w.text)}</textarea>${out(c.open, `Open ${n}`, "btn pri")}`
      : out(c.open, `Copy the comment and open ${n}`, "btn pri", ` data-pacopy="${c.id}"`) + (w ? `<p class="ps" role="status">Copied at ${ghm(w.t)}, good until ${at(w.exp)}. baton looks for it on ${n}.</p>` : ""))
    + `</li><li class="no">2. Approve the run. Its link comes here once your comment is on ${n} and valid.</li></ol>`;
}
const drop = c => c.drop ? `<button class="btn" data-padrop="${c.id}">Dismiss</button>${nodrop.has(c.id) ? `<p class="bad" role="status">Not dismissed: ${esc(nodrop.get(c.id))}</p>` : ""}` : "";
function card(c) {
  const head = `<div class="pt"><b>Production approval${c.issue ? `, #${c.issue}` : ""}</b><span>${HEAD[c.state] || ""}, waiting since ${at(c.since)}</span></div>`;
  if (c.state === "blocked") return `<div class="pra" data-run="${c.id}">${head}<div class="pw"><small>Why it can't be approved</small><ul>${c.why.map(w => `<li>${esc(w)}</li>`).join("")}</ul><p>GitHub still holds this run for you. If you don't want it, cancel run ${esc(c.id)} there.${c.drop ? " Dismiss only takes it off this list." : ""}</p>${drop(c)}</div>${facts(c)}</div>`;
  return `<div class="pra" data-run="${c.id}">${head}${facts(c)}${c.state === "expired" && !c.comment ? `<ol><li>The time to approve it has passed. It needs a new run.${drop(c)}</li></ol>` : steps(c)}</div>`;
}

// a comment being copied by hand keeps its selection, but only while posting it is still the step: an old card never stays
const copying = e => { const a = document.activeElement, id = e.contains(a) && a.matches("textarea") && +a.closest("[data-run]").dataset.run; return !!id && !!V?.cards.some(c => c.id === id && c.comment); };
function paint(e) {
  const h = !V ? `<div class="pra off"><p class="ps">${bad ? `The production approval didn't load: ${esc(bad)}. Trying again.` : "Loading the production approval…"}</p></div>`
    : V.cards.map(card).join("") + (V.err && V.cards.length ? `<p class="pra off ps">GitHub didn't answer just now: ${esc(V.err)}</p>` : "");
  if (e._h === h || copying(e)) return;
  const on = e.contains(document.activeElement) && document.activeElement.getAttribute("href");
  e._h = h; e.innerHTML = h;
  if (on) [...e.querySelectorAll("a")].find(a => a.getAttribute("href") === on)?.focus({preventScroll: true});
}
const shown = () => { for (const e of boxes) if (!e.isConnected) boxes.delete(e); return !document.hidden && [...boxes].some(e => e.offsetParent); };
async function load() {
  if (busy) return; busy = true; clearTimeout(timer);
  const n = turn;
  try { const v = await api("/api/prodact"); if (n === turn) V = v; skew = v.now - Date.now() / 1000; bad = ""; } catch (e) { bad = e.message; }
  busy = false; boxes.forEach(paint);
  if (V && V.cards.length !== prodN()) poll();              // the count over the cards is the page's: bring it up at once
  timer = setTimeout(() => shown() && load(), 5000);
}
document.addEventListener("visibilitychange", () => shown() && load());      // back from GitHub

// inside the press itself: a phone lets a page copy only then, and over plain http only this old way
function copy(text) {
  const t = document.createElement("textarea"), was = document.activeElement; let ok = false;
  t.value = text; t.readOnly = true; t.style.cssText = "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;font-size:16px";
  document.body.append(t); t.focus({preventScroll: true}); t.setSelectionRange(0, text.length);
  try { ok = document.execCommand("copy"); } catch (e) { }
  t.remove(); was?.focus?.({preventScroll: true}); return ok;
}
async function dismiss(b) {
  const id = +b.dataset.padrop; b.disabled = true; turn++;
  try { const v = await api("/api/prodact", {op: "dismiss", id}); V = v; D.prod = v.stamp; nodrop.delete(id); DEC.v++; decDraw(); }
  catch (e) { nodrop.set(id, e.message); b.disabled = false; }
  turn++; boxes.forEach(paint); poll();
}
function press(e) {
  const x = e.target.closest?.("[data-padrop]"); if (x) return e.button ? undefined : void dismiss(x);
  const a = e.target.closest?.("[data-pacopy]"), c = a && V?.cards.find(c => c.id === +a.dataset.pacopy);
  if (!a || e.button > 1) return;
  if (!c?.comment || a.getAttribute("href") !== c.open) { e.preventDefault(); document.activeElement?.blur?.(); return void setTimeout(() => boxes.forEach(paint)); }      // it changed under the press: show what it is now
  const t = Math.floor(clock()), exp = t + 23 * 3600, text = c.comment.head + new Date(exp * 1000).toISOString().replace(/\.\d+Z$/, "Z") + c.comment.tail, ok = copy(text);
  copied.set(c.id, {t, exp, text: ok ? "" : text});
  if (!ok) e.preventDefault();                            // never open the issue with something else on the clipboard
  setTimeout(() => boxes.forEach(paint));
}

export function draw(e) {
  if (!boxes.has(e)) { boxes.add(e); e.addEventListener("click", press); e.addEventListener("auxclick", press); }
  paint(e); load();
}
