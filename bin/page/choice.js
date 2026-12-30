// The owner tapped an option of a session's choice in the tray: it goes to that session as their reply (POST /api/choice), and
// the item leaves the tray. Loaded with the first tap, or to draw a choice that asks several questions (asks). A module that uses
// the page's globals; say() redraws the item: {i} while the answer is on its way, {note} when nothing went.
export async function pick(x, i, say) {
  if ((drafts[x.to] || "").trim() || draftBoxes(x.to).some(t => t.value.trim())) return say({note: "Nothing was sent: you have an unsent reply to this session. Open it to send or clear that first."});
  let j;
  const a = x.qs ? DEC.pick[x.id].a : i;
  try { j = await api("/api/choice", {id: x.id, i: a}); }
  catch (e) { return say({note: e instanceof TypeError ? "baton didn't answer. Tap it again: it is never sent twice." : e.message}); }
  const [k, l] = x.qs ? ["", x.qs.map((q, n) => (q.k || n + 1) + ". " + q.options[a[n]][1]).join("; ")] : x.options[i];
  if (j.decisions) D.decisions = j.decisions;
  delete DEC.pick[x.id]; decGone(x.id); decDraw();
  toast(`Sent to ${decAt(x)}: ${decTr((k ? k + ". " : "") + named(l), 70)}`);
  setTimeout(poll, 300);
}
// several questions: a block each. A tap only marks an answer; they go together, since the first reply sets the session to work
const all = (x, a) => x.qs.every((q, n) => a?.[n] >= 0);
export const asks = (x, P) => x.qs.map((q, n) => {
  const off = P.i >= 0 ? " disabled" : "", side = q.options.every(o => o[1].length < 13) ? ` style="grid-template-columns:repeat(${q.options.length},1fr)"` : "";
  return `<div role="group" aria-label="${esc(named(q.q))}" data-ask="${n}" style="display:grid;gap:4px;margin-top:6px"><div class="decw"><b>${q.k ? esc(q.k) + ". " : ""}${esc(named(q.q))}</b></div>`
    + (q.say ? `<div class="decc" style="display:block">${esc(named(q.say))}</div>` : "")
    + `<div class="decol"${side}>${q.options.map(([, l], i) => `<button class="decb${l === q.rec ? " rec" : ""}" data-dec="qpick" data-q="${n}" data-o="${i}" aria-pressed="${P.a?.[n] === i}"${off}><span class="dbl"><span>${esc(named(l))}${l === q.rec ? ` <span class="decrb">Recommended</span>` : ""}</span></span></button>`).join("")}</div></div>`;
}).join("") + `<div class="deca"><button class="btn${all(x, P.a) ? " pri" : ""}" data-dec="picks" title="Send all answers to that session as one reply"${P.i >= 0 || !all(x, P.a) ? ` disabled style="opacity:.5"` : ""}>Send answers</button>${all(x, P.a) ? "" : `<span class="decc">Answer each question first</span>`}</div>`;
export function tap(x, b) {
  const a = [...(DEC.pick[x.id]?.a || [])], {q, o} = b.dataset, el = b.closest(".decbox,.decsheet"), had = document.activeElement === b;
  a[q] = +o;
  DEC.pick[x.id] = {a}; DEC.v++; decDraw();
  if (had) el?.querySelector(`.deci[data-id="${CSS.escape(x.id)}"] [data-q="${q}"][data-o="${o}"]`)?.focus({preventScroll: true});
}
