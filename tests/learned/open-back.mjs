// the card tests/learned/open-back.sh brought back, in the tray of a real browser (test instance only)
import {launch, checker} from "../tray/lib.mjs";
import {SEL} from "../tray/sel.mjs";
const {check, ok} = checker();
const b = await launch(process.argv[2], process.env.BATON_TEST_TOKEN || "", {width: 1440, height: 900, tag: "openback"});
const {ev, until} = b;
try {
  for (const w of [1440, 390]) {
    await b.viewport(w, w === 390 ? 844 : 900, w === 390); await b.goto();
    const box = w === 390 ? SEL.sheet : SEL.tray;
    await ev(w === 390 ? `document.querySelector("#decbtn").click(), 1` : `(WAIT.open = true, copToggle(true)), 1`);
    const it = await until(`(() => { const e = document.querySelector('${box} .deci[data-kind="approval"]'), h = e?.querySelector(".decheld"), a = e?.querySelector('[data-dec="approve"]'); if (!h || !a) return null;
      const r = h.getBoundingClientRect(); return {t: h.textContent, h: r.height, right: r.right, over: h.scrollWidth - h.clientWidth, vw: innerWidth}; })()`, 15000);
    check(`@${w}: the card is in the tray and can be approved, with why it didn't run`, it?.t === "didn't run by itself: no panel was open to run it", it);
    check(`@${w}: …readable, inside the screen`, it && it.h > 8 && it.right <= it.vw + 1 && it.over <= 1, it);
  }
  await b.viewport(1440, 900, false); await b.goto(); await ev(`(WAIT.open = true, copToggle(true)), 1`);
  await until(`document.querySelector('${SEL.tray} [data-dec="approve"]')`, 15000);
  await ev(`document.querySelector('${SEL.tray} [data-dec="approve"]').click(), 1`);
  check("approved by hand, it opens", !!await until(`curTab().slots.some(s => /^@web:/.test(s.pin || ""))`, 10000));
  check("…and leaves the tray", !!await until(`!document.querySelector('${SEL.tray} .deci:not(.retired)')`, 10000));
} catch (e) { check("no error: " + (e.stack || e), false); }
b.close(); process.exit(ok() ? 0 : 1);
