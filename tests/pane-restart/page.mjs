// Started by tests/pane-restart/e2e.sh, against its TEST instance only: a computer and a phone page open while tmux restarts.
import {launch, checker, sleep} from "../tray/lib.mjs";
const base = process.argv[2], OLD = process.env.OLD, Q = JSON.stringify, {check, ok} = checker(), V = [];
try {
  for (const [name, o] of [["desktop", {width: 1440, height: 900}], ["390 px", {width: 390, height: 844, mobile: true}]]) {
    const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {...o, tag: "panerestart"}); V.push([name, b]);
    await b.cdp("Page.addScriptToEvaluateOnNewDocument", {source: `window.__errs = []; addEventListener("error", e => __errs.push(String(e.message)));`});
    await b.goto();
    if (!check(`${name}: the page loads`, await b.until(`typeof drafts === "object" && typeof SRV === "string"`, 15000), await b.ev(`({url: location.href.split("?")[0], title: document.title, text: (document.body?.innerText || "").slice(0, 200), errs: window.__errs})`))) throw new Error("no page");
    await b.ev(`api("/api/topic", {op: "old", on: true}).then(() => poll()), 1`); await b.until(`oldV()`, 8000);     // hidden unless asked for
    check(`${name}: the session, its ledger line and tracker are there before`, await b.until(`byId(${Q(OLD)}) && nm(byId(${Q(OLD)})) === "old one" && (COP.open || (copToggle(true), 1)) && (statOpen() || 1)`, 20000));
    // the session open in a tile (full screen on the phone), with a draft not sent
    if (o.mobile) await b.ev(`ws.mode = "inbox", place(${Q(OLD)}), 1`);
    const type = o.mobile ? `(() => { const t = document.querySelector('.panel[data-key="${OLD}"] textarea:not(.kin)'); if (!t) return 0; t.value = "for the old one"; t.dispatchEvent(new Event("input", {bubbles: true})); return drafts[${Q(OLD)}] === "for the old one"; })()`
      : `place(${Q(OLD)}), drafts[${Q(OLD)}] = "for the old one", saveDrafts(), 1`;            // a computer's tile is a terminal: its draft is kept from the inbox
    check(`${name}: a draft for it, not sent`, await b.until(type, 15000, 300));
    await b.ev(`window.__srv0 = SRV, 1`);
    check(`${name}: it knows the tmux server`, /^\d+:\d+$/.test(await b.ev(`SRV`)));
  }
  console.log("READY-RESTART");
  for (const [name, b] of V) {
    check(`${name}: the page learns of the new server and shows the new session`, await b.until(`SRV !== __srv0 && byId(${Q(OLD)}) && nm(byId(${Q(OLD)})) === "new one"`, 60000, 250), await b.ev(`[SRV, __srv0]`));
    await sleep(1500);
    const ta = await b.ev(`[...document.querySelectorAll(".panel")].map(p => [p.dataset.key, p.querySelector("textarea:not(.kin)")?.value || ""])`);
    await b.shot(name.replace(/\W+/g, "") + "-tile");
    if (name === "390 px") { await b.ev(`mobId && history.back(), 1`); await sleep(600); }
    await b.ev(`COP.open || copToggle(true), 1`);
    await b.until(`!!document.getElementById("coplog")`, 10000);
    if (name === "390 px") await b.until(`(document.querySelector('#copbar [data-sheet="status"]')?.click(), statOpen())`, 10000, 500);
    else await b.ev(`statOpen() || (WAIT.stat = true, statDraw(), copWaitSync()), 1`);
    await b.until(`syHas("asks") && syHas("trackers") && !!D.trackers?.[0]?.links && !!D.asks?.lines?.[0]?.holder`, 15000, 250);
    await b.ev(`AK.all = true, AK.x.add(D.asks.lines[0].id), TK.open = true, TK.x.add("k1"), asksDraw(), trackDraw(), 1`);
    const d = await b.ev(`(() => { const k = D.trackers[0], x = D.asks.lines[0], T = document.getElementById("coptrack")?.textContent || "";
      return {x, k, row: document.querySelector('[data-ak="' + x.id + '"]')?.textContent || "", T, old: named(${Q(OLD)} + "@1700000000"), drafts}; })()`);
    d.ta = ta;
    check(`${name}: the ledger line says its session "old one" is gone, and never names the new one`, /old one/.test(d.row) && /gone/.test(d.row) && !/new one/.test(d.row) && d.x.holder !== OLD, d);
    check(`${name}: the tracker links the gone session, its note says so`, d.k.links.sessions.every(p => p.startsWith(OLD + "@")) && /is gone/.test(d.T) && !/new one/.test(d.T), [d.k, d.T]);
    check(`${name}: text that already says "gone" is never given the new one's name`, await b.ev(`named("held by ${OLD} (gone)")`) === `held by ${OLD} (gone)`);
    check(`${name}: no notice is left that opens the new session for the old one`, !/old one/.test(await b.ev(`document.getElementById("notes").textContent`)));
    check(`${name}: an old id is shown as gone, not as the new session`, d.old === `${OLD} (gone)`, d.old);
    check(`${name}: the unsent draft stays with the old session`, !d.drafts[OLD] && Object.entries(d.drafts).some(([k, v]) => k.startsWith(OLD + "@") && v === "for the old one") && !d.ta.some(([k, v]) => k === OLD && v), [d.drafts, d.ta]);
    await sleep(500); await b.shot(name.replace(/\W+/g, ""));
    check(`${name}: nothing sideways, no script errors`, await b.ev(`document.documentElement.scrollWidth <= innerWidth && !(window.__errs || []).length`), await b.ev(`window.__errs`));
  }
} catch (e) { check("the page test ran through", false, String(e.stack || e)); }
for (const [, b] of V) b.close();
process.exit(ok() ? 0 : 1);
