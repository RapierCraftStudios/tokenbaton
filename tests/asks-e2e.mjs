// the owner-asks ledger in a real browser, against a TEST instance only (started and seeded by tests/asks-e2e.sh).
//   BATON_TEST_TOKEN=.. node tests/asks-e2e.mjs http://<host>:<test port>
// Desktop: the status line counts asks (need you, changed); open, the Asks block shows only what needs the owner and
// what changed since they last looked, the rest folded under "all N other lines"; a row opens to its history; "Not an
// ask" changes the line on the server. Phone (390x844, touch) and iPad (1024x1366, touch): the Status badge carries the
// count, the sheet holds the Asks block, rows are at least 44 px, nothing scrolls sideways.
import {launch, checker, sleep} from "./tray/lib.mjs";
const base = process.argv[2];
const {check, ok} = checker();
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 1440, height: 900, tag: "asks"});
const {ev, until, shot, cdp, viewport, goto} = b;
try {
  await goto();
  await ev(`(COP.open || copToggle(true), true)`);
  await until(`(D.asks?.lines || []).length > 10`, 15000);
  await ev(`api("/api/topic", {op: "old", on: true}).then(() => poll()), 1`); await until(`oldV()`, 8000);     // hidden unless asked for
  const M = await ev(`akMeta()`);
  check("the page gets the ledger", M.open > 5 && M.need > 0 && M.chg > 0, M);
  const line = await until(`(() => { const t = document.querySelector("#copstat .csbar")?.textContent || ""; return /asks/.test(t) && t; })()`, 8000);
  check("desktop status line counts asks, need you and changed", line && /need you/.test(line) && /changed/.test(line), line);
  await ev(`(WAIT.stat || document.querySelector("#copstat .csbar").click(), true)`);
  await until(`document.querySelectorAll("#copasks .ak").length > 0`, 8000);
  const shown = await ev(`[...document.querySelectorAll("#copasks .ak")].map(e => e.className)`);
  check("only needs-you and changed lines are shown; the rest is folded", shown.length === M.need + M.chg && shown.every(c => /s-needs|stale|chg/.test(c)), shown);
  check("the fold says how many others", await ev(`/all \\d+ other lines/.test(document.querySelector("#copasks .akall")?.textContent || "")`));
  await shot("desktop");
  await ev(`document.querySelector("#copasks .akall").click()`);
  const all = await ev(`document.querySelectorAll("#copasks .ak").length`);
  check("unfolding shows every line, grouped", all >= (await ev(`D.asks.lines.length`)) - 1 && await ev(`document.querySelectorAll("#copasks .akgrp").length >= 2`), all);
  const id = await ev(`document.querySelector("#copasks .ak.s-needs").dataset.ak`);
  await ev(`document.querySelector('#copasks .ak[data-ak="${id}"] .akh').click()`);
  check("a row opens to its history and its buttons", await until(`!!document.querySelector('#copasks .ak.open [data-akop="noask"]')`, 3000));
  check("its words are the owner's, verbatim", await ev(`(() => { const x = D.asks.lines.find(x => x.id === "${id}"); return document.querySelector('#copasks .ak.open .akw').textContent === x.words; })()`));
  await shot("desktop-open");
  const lp = await ev(`(() => { const d = document.createElement("div"), sha = "0123456789abcdef0123456789abcdef01234567";
    const row = url => { d.innerHTML = akRow({...D.asks.lines[0], proof: [{url, status: "ok", why: "x"}]}); return {a: d.querySelectorAll("a").length, t: d.textContent}; };
    return {local: row("local:/home/dev/notes@" + sha), pr: row("https://github.com/Org/app/pull/5")}; })()`);
  check("a local commit's proof is plain text marked local; a PR's stays a link", lp.local.a === 0 && lp.local.t.includes("✓ notes@0123456 (local)") && lp.pr.a === 1, lp);
  await ev(`document.querySelector('#copasks .ak.open [data-akop="noask"]').click()`);
  check("'Not an ask' changes the line on the server", await until(`D.asks.lines.find(x => x.id === "${id}")?.state === "noask"`, 8000));
  check("the server marked the owner's look", await ev(`D.asks.seen > Date.now() / 1000 - 120`));
  for (const [w, h, name] of [[390, 844, "phone"], [1024, 1366, "ipad"]]) {
    await viewport(w, h, true);
    await cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
    await goto();
    await ev(`(COP.open || copToggle(true), true)`);
    await until(`(D.asks?.lines || []).length > 10`, 15000);
    if (name === "phone") {
      const badge = await until(`document.querySelector('#copbar [data-sheet="status"]')?.textContent`, 8000);
      check("phone: the Status badge carries a count", badge && /\d/.test(badge), badge);
      await ev(`document.querySelector('#copbar [data-sheet="status"]').click()`);
    } else {
      await ev(`(WAIT.stat || document.querySelector("#copstat .csbar").click(), true)`);
    }
    await until(`document.querySelectorAll("#copasks .ak").length > 0`, 8000);
    await sleep(300);
    const r = await ev(`(() => { const rows = [...document.querySelectorAll("#copasks .ak, #copasks .akall")]; return {min: Math.min(...rows.map(e => e.getBoundingClientRect().height)), n: rows.length,
      W: innerWidth, pageW: document.documentElement.scrollWidth, wide: rows.filter(e => e.getBoundingClientRect().right > innerWidth + 1).length}; })()`);
    check(`${name}: rows are at least 44 px`, r.min >= 44, r);
    check(`${name}: nothing sideways`, r.pageW <= r.W && r.wide === 0, r);
    await ev(`document.querySelector("#copasks .ak .akh").click()`);
    await sleep(200);
    const bt = await ev(`Math.min(...[...document.querySelectorAll("#copasks .ak.open .akbtn .btn")].map(e => e.getBoundingClientRect().height))`);
    check(`${name}: buttons are 44 px targets`, bt >= 44, bt);
    await shot(name);
  }
} catch (e) { check("no exception", false, String(e.stack || e)); }
b.close();
console.log(ok() ? "asks e2e: all passed" : "asks e2e: failed");
process.exit(ok() ? 0 : 1);
