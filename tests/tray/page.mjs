// the Decisions tray in a real browser, against a TEST instance only (never :7461/:7465/:7471 or live).
//   CFG='{"I":[..3 panes],"ask":pane}' BATON_TEST_TOKEN=.. node tests/tray/page.mjs http://<host>:<test port>
// Started by tests/tray/page.sh (seeded copilot log, questions, stand-in sessions, stand-in copilot).
import {launch, checker, sleep} from "./lib.mjs";
import {SEL, ITEM} from "./sel.mjs";
const base = process.argv[2], cfg = JSON.parse(process.env.CFG || "{}");
const {check, ok} = checker();
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 1440, height: 900, tag: "traypage"});
const {ev, until, shot, requests} = b;
const Q = JSON.stringify;
const count = sel => ev(`document.querySelectorAll(${Q(sel)}).length`);
const exists = sel => ev(`!!document.querySelector(${Q(sel)})`);
const visible = sel => ev(`(() => { const e = document.querySelector(${Q(sel)}); if (!e) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; })()`);
const click = sel => ev(`(() => { const e = document.querySelector(${Q(sel)}); if (!e) return false; e.click(); return true; })()`);
// Consecutive deliberate actions must be outside the tray's double-tap guard.
const nextAction = async sel => {
  if (!await until("Date.now() >= (DEC.hold || 0)", 2000, 25)) throw Error("tray action guard did not clear");
  return click(sel);
};
const gone = (id, ms = 8000) => until(`!document.querySelector(${Q(ITEM(id))}) || document.querySelector(${Q(ITEM(id))}).classList.contains("later")`, ms, 50);
const reqs = (re) => requests.filter(r => re.test(r));
const apiDec = () => ev(`fetch("/api/decisions").then(r => r.json())`);
const ids = {};   // filled from the tray itself
try {
  await b.goto();
  await ev(`(WAIT.open = true), localStorage.setItem("baton.waitopen", "true"), copToggle(true), 1`);
  await until(`document.querySelectorAll(${Q(SEL.item)}).length >= 8`, 20000, 100);
  const d0 = await apiDec();
  for (const i of d0.items) { if (i.kind === "question") ids[i.q] = i.id; else if (i.kind === "approval") ids[i.card.do + ":" + (i.card.to || "")] = i.id; else ids.session = i.id; }

  // 1. structure
  check("tray section at the top of the copilot panel", await ev(`(() => { const t = document.querySelector(${Q(SEL.tray)}); const l = document.getElementById("coplog"); return !!t && !!l && t.compareDocumentPosition(l) & Node.DOCUMENT_POSITION_FOLLOWING; })()`));
  const kinds = await ev(`[...document.querySelectorAll(${Q(SEL.group)})].map(g => g.dataset.kind)`);
  check("groups for questions, approvals and sessions", ["question", "approval", "session"].every(k => kinds.includes(k)), kinds);
  check("8 items shown", await count(SEL.item) === 8, await count(SEL.item));
  check("each item has its data-id and data-kind", await ev(`[...document.querySelectorAll(${Q(SEL.item)})].every(e => e.dataset.id && e.dataset.kind)`));
  check("header badge shows the count (8)", (await ev(`document.querySelector(${Q(SEL.badgeN)})?.textContent.trim()`)) === "8");
  check("recommended option is marked on q1 only", await ev(`document.querySelectorAll(${Q(ITEM(ids.q1) + " " + SEL.rec)}).length === 1 && !document.querySelector(${Q(ITEM(ids.q2) + " " + SEL.rec)})`));
  check("Approve all recommended button with a count", /Approve all recommended · \d+/.test(await ev(`document.querySelector(${Q(SEL.b("all"))})?.textContent || ""`)));
  await shot("tray-desktop");

  // 2. opening the tray: click to rendered, under 50 ms
  const times = [];
  for (let k = 0; k < 5; k++) {
    await ev(`localStorage.setItem("baton.waitopen", "false")`);
    if (await visible(ITEM(ids.q1))) await click(SEL.fold);
    await until(`!(${`(() => { const e = document.querySelector(${Q(ITEM(ids.q1))}); if (!e) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; })()`})`, 3000, 30);
    await sleep(150);
    times.push(await ev(`new Promise(res => { const f = document.querySelector(${Q(SEL.fold)}); const t0 = performance.now();
      const q = ${Q(ITEM(ids.q1))}; const vis = () => { const e = document.querySelector(q); if (!e) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
      f.click(); const step = () => vis() ? res(performance.now() - t0) : requestAnimationFrame(step); step(); })`));
    await sleep(100);
  }
  times.sort((x, y) => x - y);
  console.log(`   open-tray times ms: ${times.map(x => x.toFixed(1)).join(" ")}`);
  check("opening the tray: click to rendered under 50 ms (median of 5)", times[2] < 50, times);
  if (!await visible(ITEM(ids.q1))) await click(SEL.fold);
  await until(`!!document.querySelector(${Q(ITEM(ids.q1))})`, 3000);

  // 3. a decisions tile
  await ev(`ptOpen("decisions", "tray"), 1`);
  check("a decisions tile opens with the items", await until(`document.querySelectorAll(${Q(SEL.tileBody + " " + SEL.item)}).length >= 8`, 8000));
  await shot("tile-desktop");
  await ev(`(() => { const t = document.querySelector('[id="@decisions:tray"], [data-id="@decisions:tray"]'); const x = t && t.querySelector('[data-act="close"], .tclose, [title="close"]'); if (x) x.click(); return 1; })()`);

  // 4. phone
  await b.viewport(390, 844, true); await b.goto();
  await until(`!!document.querySelector(${Q(SEL.badge)})`, 15000);
  check("phone: the header badge is there with the count", (await ev(`document.querySelector(${Q(SEL.badgeN)})?.textContent.trim()`)) === "8");
  await click(SEL.badge);
  check("phone: the badge opens the sheet with the items", await until(`document.querySelectorAll(${Q(SEL.sheetBody + " " + SEL.item)}).length >= 8`, 5000));
  check("phone: the sheet fits the screen width", await ev(`(() => { const r = document.querySelector(${Q(SEL.sheet)}).getBoundingClientRect(); return r.width <= 390.5 && r.left >= -0.5; })()`));
  await shot("tray-phone");
  await click(SEL.b("close"));
  check("phone: close shuts the sheet", await until(`!(${`(() => { const e = document.querySelector(${Q(SEL.sheet)}); if (!e) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== "hidden"; })()`})`, 3000));
  await click(SEL.badge); await sleep(300);
  await ev(`document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true})), 1`);
  await ev(`window.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true})), 1`);
  check("phone: Esc closes the sheet", await until(`!(${`(() => { const e = document.querySelector(${Q(SEL.sheet)}); if (!e) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== "hidden"; })()`})`, 3000));

  // 5. back to the desktop: actions
  await b.viewport(1440, 900, false); await b.goto();
  await ev(`(WAIT.open = true), localStorage.setItem("baton.waitopen", "true"), copToggle(true), 1`);
  await until(`document.querySelectorAll(${Q(SEL.item)}).length >= 8`, 15000, 100);
  requests.length = 0;

  // one-click answer on a question without a recommendation (q2), by option
  await click(`${ITEM(ids.q2)} ${SEL.b("answer")}[data-o="0"]`);
  check("one click on an option answers the question and it leaves the tray", await gone(ids.q2));
  check("the click made one POST /api/copilot/question", reqs(/POST \/api\/copilot\/question/).length === 1, requests);
  check("the badge count dropped to 7", await until(`document.querySelector(${Q(SEL.badgeN)})?.textContent.trim() === "7"`, 5000));
  const qs = await ev(`fetch("/api/copilot/questions").then(r => r.json())`).catch(() => null);

  // approve one card (label) -> a batch request
  requests.length = 0;
  await nextAction(`${ITEM(ids["label:" + cfg.I[1]])} ${SEL.b("approve")}`);
  check("Approve on a card removes it", await gone(ids["label:" + cfg.I[1]]));
  check("Approve went through /api/copilot/batch", reqs(/POST \/api\/copilot\/batch/).length >= 1, requests);
  check("the session got its label", await until(`byId(${Q(cfg.I[1])})?.label === "Billing fix"`, 8000));

  // dismiss the layout card
  requests.length = 0;
  await nextAction(`${ITEM(ids["layout:"])} ${SEL.b("dismiss")}`);
  check("Dismiss removes the card", await gone(ids["layout:"]));
  check("Dismiss posted to /api/decisions", reqs(/POST \/api\/decisions/).length === 1, requests);

  // snooze the send to I3 for an hour
  const sid = ids["send:" + cfg.I[2]];
  const sn = `${ITEM(sid)} ${SEL.b("snooze")}`;
  await click(sn); await sleep(200);
  if (await exists(`${ITEM(sid)} ${SEL.b("snooze")}[data-until="1h"]`)) await click(`${ITEM(sid)} ${SEL.b("snooze")}[data-until="1h"]`);
  check("Snooze 1 h moves the card out of the open list", await gone(sid));
  const dd = await apiDec();
  check("and it is in later on the server with an until", dd.later.some(x => x.id === sid && x.until > Date.now() / 1000 + 3000), dd.later.map(x => x.id));
  check("the later row shows", await until(`!!document.querySelector(${Q(SEL.later)})`, 4000));
  await shot("tray-after-actions");
  await click(SEL.later); await sleep(300);
  check("expanding later lists the snoozed card, with Unsnooze", await until(`!!document.querySelector(${Q(ITEM(sid) + " " + SEL.b("unsnooze"))})`, 4000));
  await click(`${ITEM(sid)} ${SEL.b("unsnooze")}`);
  check("Unsnooze brings it back", await until(`(() => { const e = document.querySelector(${Q(ITEM(sid))}); return !!e && !e.classList.contains("later"); })()`, 6000));

  // click an item: scroll to its origin (a question: the pending-questions block / its chat card, highlighted)
  await click(`${ITEM(ids.q1)} ${SEL.b("go")}`);
  check("go on a question highlights where it came from", await until(`!!document.querySelector(${Q(SEL.hl)})`, 5000));
  // a session item opens that session
  await click(`${ITEM(ids.session)} ${SEL.b("go")}`);
  check("go on a session item opens the session", await until(`!!document.querySelector('.panel[data-key=' + JSON.stringify(${Q(cfg.ask)}) + ']')`, 5000));
  await ev(`copToggle(true), 1`);
  await until(`!!document.querySelector(${Q(ITEM(ids.q1))})`, 5000);

  // approve all recommended: ONE batch request, q1 (recommended) answered
  requests.length = 0;
  const txt = await ev(`document.querySelector(${Q(SEL.b("all"))})?.textContent || ""`);
  console.log("   " + txt.trim());
  await click(SEL.b("all"));
  check("Approve all recommended: the recommended question q1 is answered", await gone(ids.q1, 15000));
  await sleep(1500);
  check("Approve all sent exactly one /api/copilot/batch request", reqs(/POST \/api\/copilot\/batch/).length === 1, requests);
  check("no per-card /api/key or /api/send requests", !reqs(/POST \/api\/(key|send)\b/).length, requests);
  check("the approvals are gone (send I1, send I3, key)", await until(`!document.querySelector(${Q(SEL.item + '[data-kind="approval"]')})`, 15000));
  await shot("tray-after-all");
} catch (e) { check("page run", false, String(e && e.stack || e)); }
b.close();
process.exit(ok() ? 0 : 1);
