// Approve on an unwatch card in the Decisions tray, against a TEST instance only (started by tests/unwatch/page.sh):
// the card leaves in the click's frame and stays gone, after polls and after a reload, whether its watch still ran or had
// ended by then, for the main copilot's cards and a project copilot's (from an automatic update). Desktop 1440, phone 390.
import {launch, checker, sleep} from "../tray/lib.mjs";
const base = process.argv[2], {check, ok} = checker();
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 1440, height: 900, tag: "unwatch"});
const {ev, until} = b, Q = JSON.stringify;
const open = phone => phone ? ev(`decSheet(true), 1`) : ev(`(WAIT.open = true), localStorage.setItem("baton.waitopen", "true"), COP.open || copToggle(true), DEC.v++, decDraw(), 1`);
const box = phone => phone ? "#decsheetb" : "#copdec";
const row = (phone, why) => `[...document.querySelectorAll(${Q(box(phone) + " .deci")})].find(e => e.innerText.includes(${Q(why)}))`;
const inTray = why => ev(`fetch("/api/decisions").then(r => r.json()).then(d => d.items.some(x => (x.card?.why || "") === ${Q(why)}))`);
try {
  for (const [v, phone] of [[1, false], [2, true]]) {
    const at = phone ? "phone 390" : "desktop 1440";
    await b.viewport(phone ? 390 : 1440, phone ? 844 : 900, phone); await b.goto(); await open(phone);
    const cards = [[`w${v}1`, "main, watch running"], [`w${v}2`, "main, watch ends before the click", 1], [`w${v}3`, "project, watch running"], [`w${v}4`, "project, watch ends before the click", 1]];
    check(`${at}: the cards are in the tray`, await until(`${cards.map(([w]) => `!!${row(phone, "stop " + w)}`).join(" && ")}`, 20000));
    check(`${at}: the card whose watch had ended long ago isn't`, !await ev(`!!${row(phone, "stop w50")}`));
    if (process.env.SHOT) await b.shot(`before-${v}`);
    await ev(`window.TT = [], window.toast0 ||= toast, toast = (...a) => { TT.push(a); return toast0(...a); }, 1`);
    for (const [w, what, end] of cards) {
      const left = await ev(`(async () => {
        ${end ? `await fetch("/api/watch/result", {method: "POST", headers: {"Content-Type": "application/json", "X-Board": "1"}, body: ${Q(JSON.stringify({id: w, outcome: "info", text: "fired"}))}});` : ""}
        const e = ${row(phone, "stop " + w)}; if (!e) return -1; const t0 = performance.now(); e.querySelector('[data-dec="approve"]').click();
        await new Promise(r => requestAnimationFrame(r)); return ${row(phone, "stop " + w)} ? -2 : performance.now() - t0; })()`);
      check(`${at}: ${what}: Approve removes it in the next frame (< 100 ms)`, left >= 0 && left < 100, left);
      await sleep(1500);
      check("  …and it doesn't come back with the polls", !await ev(`!!${row(phone, "stop " + w)}`) && !await inTray("stop " + w));
    }
    check(`${at}: no error was shown`, (await ev(`TT.filter(a => a[1]).map(a => a[0])`)).length === 0, await ev(`TT`));
    // a tab that was closed meanwhile: the same
    await ev(`${row(phone, "close nosuch" + v)}?.querySelector('[data-dec="approve"]').click()`); await sleep(1500);
    check(`${at}: closing a tab that is gone settles its card`, !await ev(`!!${row(phone, "close nosuch" + v)}`) && !await inTray("close nosuch" + v), await ev(`TT`));
    await b.goto(); await open(phone); await sleep(2500);
    check(`${at}: after a reload none of them is back`, !await ev(`[${cards.map(([w]) => row(phone, "stop " + w)).join(", ")}, ${row(phone, "close nosuch" + v)}].some(Boolean)`),
      await ev(`({booted, live: !$("#live").classList.contains("off"), stateAge: Math.round(Date.now() / 1000 - D.now), polling: !!pollP, asked: performance.getEntriesByType("resource").filter(r => r.name.includes("/api/")).map(r => [r.name.split("/api/")[1].slice(0, 24), Math.round(r.startTime), Math.round(r.responseEnd), r.responseStatus]).slice(0, 12)})`));
    check(`${at}: nothing overflows the width`, await ev(`document.documentElement.scrollWidth <= innerWidth`));
    const ws = await ev(`Object.fromEntries((D.watches || []).map(w => [w.id, w.state]))`);
    check(`${at}: the running watches were stopped, the ended ones kept their end`, ws[`w${v}1`] === "cancelled" && ws[`w${v}3`] === "cancelled" && ws[`w${v}2`] === "done" && ws[`w${v}4`] === "done", ws);
    if (process.env.SHOT) await b.shot(`after-${v}`);
  }
} catch (e) { check("no exception", false, String(e.stack || e)); }
b.close(); process.exit(ok() ? 0 : 1);
