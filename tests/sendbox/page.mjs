// Send cards approved in a real browser to sessions whose input box holds an old paste, TEST instance only:
//   CFG='{"good": pane, "lost": pane}' BATON_TEST_TOKEN=.. node tests/sendbox/page.mjs http://<host>:<test port>
// Started by tests/sendbox/e2e.sh, which checks what the sessions got.
import {launch, checker, sleep} from "../tray/lib.mjs";
const cfg = JSON.parse(process.env.CFG), {check, ok} = checker();
const b = await launch(process.argv[2], process.env.BATON_TEST_TOKEN || "", {width: 1400, height: 900, tag: "sendbox"});
const {ev, until, viewport} = b, Q = JSON.stringify;
const items = () => ev(`fetch("/api/decisions").then(r => r.json()).then(d => d.items)`);
const card = async to => (await items()).find(x => x.kind === "approval" && x.to === to);
const sel = id => `.deci[data-id="${id}"]`;
const click = id => ev(`(() => { const e = document.querySelector(${Q(sel(id) + ' [data-dec="approve"]')}); e?.click(); return !!e; })()`);
try {
  await b.goto();
  await ev(`(WAIT.open = true), localStorage.setItem("baton.waitopen", "true"), copToggle(true), 1`);
  const good = await card(cfg.good), lost = await card(cfg.lost);
  check("both send cards are in the tray", good && lost && await until(`!!document.querySelector(${Q(sel(good.id))}) && !!document.querySelector(${Q(sel(lost.id))})`, 15000));
  check("both approved", await click(good.id) && await click(lost.id));
  let g, l;
  for (let i = 0; i < 80 && !(l?.failed && !g); i++) { await sleep(500); g = await card(cfg.good); l = await card(cfg.lost); }
  check("the card whose text went in leaves the tray", !g, g);
  check("the card whose text stayed is failed, with the reason", /^text stayed in the input box/.test(l?.failed || ""), l);
  const shown = `(() => { const e = [...document.querySelectorAll(${Q(sel(lost.id) + " .decfailed")})].find(e => e.getBoundingClientRect().height > 0); return e ? e.textContent : ""; })()`;
  const t = await until(shown, 10000);
  check("the tray shows it at 1400 px", /failed: text stayed in the input box/.test(t || ""), t);
  check("…with Send again, and outside Approve all", await ev(`document.querySelector(${Q(sel(lost.id) + ' [data-dec="approve"]')})?.textContent === "Send again" && decRecN(decItems()) === 0`));
  await viewport(390, 844, true); await b.goto(); await sleep(500);
  await ev(`decSheet(true), 1`);
  const p = await until(shown, 10000);
  check("…and at 390 px, within the screen", /failed: text stayed in the input box/.test(p || "")
    && await ev(`[...document.querySelectorAll(${Q(sel(lost.id) + " .decfailed")})].some(e => { const r = e.getBoundingClientRect(); return r.height > 0 && r.left >= 0 && r.right <= 391; })`), p);
  // the session takes Enter again: Send again sends it (the shell side sets the stand-in right when it sees this line)
  console.log("READY-FOR-RETRY");
  await sleep(6000);
  check("Send again pressed", await click(lost.id));
  for (let i = 0; i < 40 && await card(cfg.lost); i++) await sleep(500);
  check("sent this time: the card leaves the tray", !(await card(cfg.lost)));
} catch (e) { check("the page ran: " + (e.stack || e), false); } finally { b.close(); }
process.exit(ok() ? 0 : 1);
