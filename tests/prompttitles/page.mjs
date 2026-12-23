// Prompts in Decisions at 1440 and 390 px: each starts at the start of its question, with its command or file right under it,
// and an answer goes to its own session. Run by tests/prompttitles/e2e.sh against a TEST baton seeded by seed.py:
//   CFG=<seed.py's JSON> BATON_TEST_TOKEN=.. node tests/prompttitles/page.mjs <base url> [before]      before: only the screenshots
import {launch, sleep, checker} from "../tray/lib.mjs";
import {SEL, ITEM} from "../tray/sel.mjs";
const [base, only] = process.argv.slice(2), before = only === "before", tag = before ? "before" : "after", P = JSON.parse(process.env.CFG);
const {check, ok} = checker(), open = [];
const end = code => { open.forEach(B => B.close()); process.exit(code); };
process.on("uncaughtException", e => { console.log("FAIL  " + (e?.stack || e)); end(1); });
const Q = JSON.stringify, ids = Object.values(P).map(p => p.id);

const answers = [];
for (const [w, h, mobile, answer, key] of [[1440, 900, false, "bash", "1"], [390, 844, true, "edit", "3"]]) {
  const B = await launch(base, process.env.BATON_TEST_TOKEN, {width: w, height: h, mobile, tag: "prompttitles"}); open.push(B);
  await B.goto();
  const items = `D.decisions.items.filter(x => x.kind === "session")`, want = ids.length;
  check(`@${w}: every prompt is in Decisions`, await B.until(`${items}.length >= ${want}`, 30000), await B.ev(`${items}.map(x => x.to)`));
  const at = await B.ev(`Object.fromEntries(${items}.map(x => [x.to, x.id]))`);
  await B.ev(`copToggle(${!mobile}), 1`); await sleep(500);
  if (mobile) await B.ev(`decSheet(true), 1`);
  else if (!await B.ev(`!!document.querySelector(${Q(SEL.item)})?.offsetHeight`)) await B.ev(`document.querySelector(${Q(SEL.fold)}).click(), 1`);
  const box = mobile ? SEL.sheetBody : SEL.tray;
  await B.until(`document.querySelectorAll(${Q(`${box} ${SEL.item}[data-kind="session"]`)}).length >= ${want}`, 15000); await sleep(600);
  await B.shot(`${tag}-${mobile ? "phone" : "desktop"}-${w}`);
  if (before) continue;

  const seen = `(id => { const e = document.querySelector(${Q(box)} + " .deci[data-id=" + JSON.stringify(id) + "]"), r = x => { const b = x.getBoundingClientRect(); return {l: b.left, r: b.right, t: b.top, b: b.bottom}; };
    const c = e.querySelector("code.decx"), o = e.querySelector(".decb"), t = e.querySelector(".dectt");
    return {title: t.textContent, about: c ? c.textContent : "", card: r(e), t: r(t), c: c && r(c), o: r(o), cut: !!c && (c.scrollHeight > c.clientHeight + 1 || c.scrollWidth > c.clientWidth + 1), h: innerHeight}; })`;
  const first = await B.ev(`${seen}(${items}.sort((a, b) => b.t - a.t)[0].id)`);
  check(`@${w}: the first prompt's command and options show without scrolling`, first.c && first.c.t >= 0 && first.o.b <= first.h && !first.cut, first);
  for (const [name, p] of Object.entries(P)) {
    const s = await B.ev(`${seen}(${Q(at[p.id])})`);
    check(`@${w} ${name}: the whole question is the title`, s.title === p.title, s.title);
    check(`@${w} ${name}: ${p.about ? "its command or file is right under it, whole, above the options" : "nothing under a question that has no command"}`,
      s.about === p.about && (!p.about || !s.cut && s.c.t >= s.t.b - 1 && s.c.b <= s.o.t && Math.abs(s.c.l - s.o.l) <= 1 && Math.abs(s.c.l - s.t.l) <= 1 && s.c.r <= s.card.r), s);
  }
  check(`@${w}: nothing goes past the edge`, await B.ev(`document.documentElement.scrollWidth <= innerWidth && document.querySelector(${Q(box)}).scrollWidth <= document.querySelector(${Q(box)}).clientWidth`));
  const next = await B.ev(`decNext()`);
  check(`@${w}: the one-line "waiting on you" names the command or file too`, next === "Release PR: " + first.about.split("\n")[0], next);

  answers.push(async () => {                       // an answer: a real click on that prompt's option
  const btn = `${box} ${ITEM(at[P[answer].id])} .decb[data-k="${key}"]`;
  await B.ev(`document.querySelector(${Q(btn)}).scrollIntoView({block: "center"}), 1`); await sleep(300);
  const pt = await B.ev(`(() => { const e = document.querySelector(${Q(btn)}), r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2; return e.contains(document.elementFromPoint(x, y)) ? {x, y} : null; })()`);
  check(`@${w}: the option can be clicked`, !!pt);
  if (pt) for (const type of ["mousePressed", "mouseReleased"]) await B.cdp("Input.dispatchMouseEvent", {type, ...pt, button: "left", clickCount: 1});
  check(`@${w}: the answered prompt leaves the list`, await B.until(`!document.querySelector(${Q(`${box} ${ITEM(at[P[answer].id])}`)})`, 8000));
  });
}
for (const a of answers) await a();
await sleep(1500);
console.log(ok() ? "\npage: all passed" : "\npage: failed");
end(ok() ? 0 : 1);
