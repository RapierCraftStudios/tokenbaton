// tests/copmode/fixture.js: loaded by mock.py after the real page's script. Fills the copilot chat with the seeded
// conversation (tests/copmode/data.py "conv": cards of every type and state, asks, wakes, memory notes, a sketch link,
// an artifact link, a streaming turn), which /api/copilot/history can't carry. Sets window.COPMODE_READY when drawn.
(async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  for (let i = 0; i < 200 && !(typeof D === "object" && D.sessions && typeof COP === "object"); i++) await sleep(50);
  if (!COP.open) copToggle(true);
  for (let i = 0; i < 200 && (!Array.isArray(COP.items) || COP.loading); i++) await sleep(50);
  const F = await (await fetch("/__copmode/data.json")).json(), t0 = Date.now() / 1000;
  COP.items = F.conv.map(it => {
    const o = Object.assign({}, it, {acts: (it.acts || []).map(c => Object.assign({}, c))});
    if (o.k === "ai") { o.doneAt = it.doneAt ? Date.now() : 0; o.acts.forEach(c => { if (c.aauto === "queued") c.adue = t0 + 9; }); }
    return o;
  });
  COP.items.forEach((it, i) => { if (it.k === "ai" && COP.items[i + 1]?.corr) it.corrected = true; });
  COP.stick = true;
  copQsDraw(); copDraw(); decDraw(); trackDraw(); goalsDraw(); watchesDraw(); copTasks(); copFoldSync();
  window.COPMODE_READY = true;
})();
