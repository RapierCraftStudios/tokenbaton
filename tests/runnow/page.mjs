// Run now on cards that count down, in a real browser against a TEST instance only (tests/winboard.py, test_exit, starts it and
// lays out the cards: sends to one session, on the server's timer).   BATON_TEST_TOKEN=.. PANE=%N node tests/runnow/page.mjs http://127.0.0.1:<test port>
// In the panel's tray, on a phone, clicked twice, and with Approve all; Undo as before. What was typed, how often, and what the
// store says is checked by test_exit; the click right as the timer ends by tests/run-now.py and tests/copcards/unit.mjs.
// First an exit card, stored as blocked before 2026-12-30, for a session with work left in its folder: the line and Approve.
import {writeFileSync} from "node:fs";
import {launch, checker, sleep} from "../tray/lib.mjs";
const {check, ok} = checker(), Q = JSON.stringify;
const B = await launch(process.argv[2], process.env.BATON_TEST_TOKEN || "", {width: 1440, height: 1000, tag: "runnow"}), {ev, until} = B;
const shot = async n => { if (process.env.SHOTS) writeFileSync(`${process.env.SHOTS}/${n}.png`, Buffer.from((await B.cdp("Page.captureScreenshot", {format: "png"})).data, "base64")); };
const card = (box, t) => `[...document.querySelectorAll(${Q(box)} + " .deci.local")].find(e => e.querySelector(".cbody")?.value === ${Q(t)})`;
const now = (box, t) => `${card(box, t)}?.querySelector('[data-cx="now"]')`;
const act = t => `COP.items?.flatMap(i => i.acts || []).find(c => c.text === ${Q(t)} && c.wake)`;
const text = (box, t) => ev(`(${card(box, t)}?.innerText || "").replace(/\\s+/g, " ")`);
const sent = t => until(`/^sent/.test(${act(t)}?.done || "")`, 20000);
try {
  await B.cdp("Page.addScriptToEvaluateOnNewDocument", {source: `window.__errs = []; addEventListener("error", e => __errs.push(String(e.message)));`});
  await B.goto();
  await ev(`(WAIT.open = true), localStorage.setItem("baton.waitopen", "true"), copToggle(true), 1`);
  const D = "#copdec";
  const X = `document.querySelector('#copdec .deci[data-id="' + D.decisions.items.find(x => x.card?.do === "exit" && x.to === ${Q(process.env.EXIT)})?.id + '"]')`;
  check("exit card: what stays in the folder, in one line, with Approve", await until(`/3 commits not on GitHub, 2 files not committed; everything stays in the folder/.test(${X}?.innerText || "") && !!${X}.querySelector('[data-dec="approve"]') && !/blocked/i.test(${X}.innerText)`, 15000), await ev(`${X}?.innerText`));
  check("exit card: the line fits", await ev(`(() => { const e = ${X}; return e.scrollWidth <= e.clientWidth + 1; })()`));
  await shot("exit");
  await ev(`${X}.querySelector('[data-dec="dismiss"]').click(), 1`);
  check("panel: the countdown, Undo and Run now", await until(`!!${now(D, "panel")}`, 20000) && /runs (by itself )?in \d+ s ?Undo ?Run now/.test(await text(D, "panel")), await text(D, "panel"));
  await shot("panel");
  await ev(`${now(D, "panel")}.click(), 1`);
  check("panel: a click runs it at once", await sent("panel"), await ev(`JSON.stringify(${act("panel")})`));
  check("panel: its card is gone, and not called automatic", await until(`!${card(D, "panel")}`, 8000) && await ev(`${act("panel")}.auto !== "done"`));
  await ev(`(() => { const b = ${now(D, "twice")}; b.click(); b.click(); setTimeout(() => ${now(D, "twice")}?.click(), 5); return 1; })()`);
  check("a double click: sent", await sent("twice"));
  await ev(`${card(D, "undo me")}.querySelector('[data-cx="undo"]').click(), 1`);
  check("Undo as before", await until(`${act("undo me")}.auto === "undone"`, 8000));

  // a phone, a page that never opened the panel: the sheet has them, with buttons for a finger
  await B.viewport(390, 844, true); await ev(`localStorage.setItem("baton.cop", "false"), 1`); await B.goto();
  await ev(`COP.open && copToggle(false), COP.items = null, decSheet(true), 1`);
  const S = "#decsheetb";
  check("390 px: the sheet has the card with Run now", await until(`!!${now(S, "phone")}`, 20000), await ev(`document.querySelector("#decsheetb")?.innerText.slice(0, 400)`));
  const box = JSON.parse(await ev(`(() => { const e = ${card(S, "phone")}, b = ${now(S, "phone")}.getBoundingClientRect(), u = e.querySelector('[data-cx="undo"]').getBoundingClientRect(); return JSON.stringify({w: b.width, h: b.height, r: b.right, gap: b.left - u.right, over: e.scrollWidth - e.clientWidth, doc: document.documentElement.scrollWidth}); })()`));
  check("390 px: 44 px tall, on the screen, apart from Undo", box.h >= 44 && box.r <= 390 && box.gap >= 4 && box.over <= 1 && box.doc <= 390, box);
  await ev(`${now(S, "phone")}.scrollIntoView({block: "center"}), 1`); await shot("phone");
  await ev(`${now(S, "phone")}.click(), 1`);
  check("390 px: a tap runs it", await sent("phone"));

  // Approve all takes the ones still counting down
  await B.viewport(1440, 1000, false); await ev(`decSheet(false), 1`); await B.goto();
  await ev(`COP.open || copToggle(true), 1`);
  await until(`!!${now(D, "all one")} && !!${now(D, "all two")}`, 20000);
  const all = `document.querySelector('#copdec [data-dec="all"]')`;
  check("Approve all counts them", await until(`/Approve all recommended · 3/.test(${all}?.innerText || "")`, 8000), await ev(`${all}?.innerText`));
  await ev(`${all}.click(), 1`);
  check("Approve all runs them", await sent("all one") && await sent("all two") && await sent("all three"), await ev(`JSON.stringify([${act("all one")}, ${act("all two")}])`));
  check("nothing is counting down any more", await until(`!document.querySelector('#copdec [data-cx="now"]')`, 8000));
  check("no page errors", (await ev(`__errs`)).length === 0, await ev(`__errs`));
} catch (e) { check("no exception: " + e.message, false); } finally { B.close(); }
process.exit(ok() ? 0 : 1);
