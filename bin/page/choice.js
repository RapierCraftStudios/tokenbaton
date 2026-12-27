// The owner tapped an option of a session's choice in the tray: it goes to that session as their reply (POST /api/choice), and
// the item leaves the tray. Loaded with the first tap. A module that uses the page's globals; say() redraws the item: {i} while
// option i is on its way, {note} when nothing went.
export async function pick(x, i, say) {
  if ((drafts[x.to] || "").trim() || draftBoxes(x.to).some(t => t.value.trim())) return say({note: "Nothing was sent: you have an unsent reply to this session. Open it to send or clear that first."});
  let j;
  try { j = await api("/api/choice", {id: x.id, i}); }
  catch (e) { return say({note: e instanceof TypeError ? "baton didn't answer. Tap it again: it is never sent twice." : e.message}); }
  const [k, l] = x.options[i];
  if (j.decisions) D.decisions = j.decisions;
  delete DEC.pick[x.id]; decGone(x.id); decDraw();
  toast(`Sent to ${decAt(x)}: ${decTr((k ? k + ". " : "") + named(l), 70)}`);
  setTimeout(poll, 300);
}
