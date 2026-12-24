// Real presses on the Decisions tray while it changes under them; started by press-e2e.sh against its TEST instance only.
//   BATON_TEST_TOKEN=.. node tests/decisions/press-page.mjs <base> <pane,pane,..> <desktop|phone>
import {launch, checker, sleep, b64} from "../tray/lib.mjs";
const [base, list, kind] = process.argv.slice(2), P = list.split(","), phone = kind === "phone", Q = JSON.stringify, {check, ok} = checker();
const B = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: phone ? 390 : 1440, height: phone ? 844 : 900, mobile: phone, tag: "press"}), {ev, until, cdp} = B;
const BOX = phone ? "#decsheetb" : "#copdec", btn = (id, a) => `${BOX} .deci[data-id="${id}"] [data-dec="${a}"]`;
const errs = []; B.onEvent(j => { if (j.method === "Runtime.exceptionThrown") errs.push(j.params.exceptionDetails.exception?.description || j.params.exceptionDetails.text); });
let sent = 0, n = 0;
const turn = async cards => { const n0 = await ev(`COP.items.length`); await ev(`copSend(${Q(`go ${n0} [sflow:${b64(cards)}]`)}), 1`); await until(`COP.items.length >= ${n0 + 2} && !COP.busy`, 20000); };
const sends = k => Array.from({length: k}, () => ({do: "send", to: P[n % P.length], text: `PRESS card ${++n}`, why: `reason ${n}`}));
const shown = async () => { await ev(phone ? `DEC.sheet || decSheet(true), 1` : `WAIT.open = true, DEC.v++, decDraw(), copWaitSync(), 1`); };
// what the server says next, as a push brings it: the tray with an item more on top, or one changed
const NEWS = `(f => adopt({...D, events: [], decisions: f({...D.decisions})}, new Set(["decisions"])))`;
const EXTRA = `${NEWS}(d => ({...d, items: [{id: "c:extra" + Math.random(), kind: "approval", t: now + 5, batch: true, title: "news", what: "UNSEEN", card: {do: "send", to: ${Q(P[0])}, text: "UNSEEN", why: "news"}, to: ${Q(P[0])}}, ...d.items]})), 1`;
const DURING = {still: "1", redraw: `DEC.v++, decDraw(), 1`, news: EXTRA, moved: `document.querySelector(${Q(BOX)}).style.marginTop = "60px", 1`};
async function press(sel, during, {hold = 90, away = false} = {}) {
  const r = await ev(`(() => { const e = document.querySelector(${Q(sel)}); if (!e) return null; e.scrollIntoView({block: "center"}); const b = e.getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2; const o = document.elementFromPoint(x, y); return e.contains(o) ? {x, y} : {over: (o?.id || "") + "." + (o?.className || o?.tagName), x, y, h: b.height}; })()`);
  if (!r || r.over) { console.log(`   no press on ${sel}: ${r ? "covered by " + JSON.stringify(r) : "not there"}`); return null; }
  const to = away ? {x: r.x, y: Math.max(5, r.y - 200)} : r;
  if (phone) await cdp("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [r]}); else await cdp("Input.dispatchMouseEvent", {type: "mousePressed", ...r, button: "left", clickCount: 1});
  const lit = await ev(`!!document.querySelector(${Q(sel)})?.classList.contains("tap")`);
  await sleep(hold / 2); await ev(during); await sleep(hold / 2);
  if (phone) { if (away) await cdp("Input.dispatchTouchEvent", {type: "touchMove", touchPoints: [to]}); await cdp("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []}); }
  else { if (away) await cdp("Input.dispatchMouseEvent", {type: "mouseMoved", ...to, button: "left", buttons: 1}); await cdp("Input.dispatchMouseEvent", {type: "mouseReleased", ...to, button: "left", clickCount: 1}); }
  return {lit};
}
const clean = () => ev(`${NEWS}(d => ({...d, items: d.items.filter(x => !x.id.startsWith("c:extra"))})), document.querySelector(${Q(BOX)}).style.marginTop = "", 1`);
try {
  if (phone) await cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await B.goto(); await ev(`COP.open || copToggle(true), 1`);
  await until(`Array.isArray(COP.items) && !COP.loading && ${Q(P)}.every(p => byId(p))`, 30000);
  await ev(`api("/api/copilot/aa/settings", {on: false}).then(() => 1)`);          // no auto mode: only presses approve here
  // ── one Approve after another ──
  const tally = {still: [0, 0], redraw: [0, 0], news: [0, 0], moved: [0, 0]}, kinds = Object.keys(tally); let lit = 0, all = 0;
  for (let round = 0; round < 3; round++) {
    const cs = sends(8); await turn(cs); await shown();
    for (const [i, c] of cs.entries()) {
      const id = await until(`(D.decisions?.items || []).find(x => x.card?.text === ${Q(c.text)})?.id`, 10000), sel = btn(id, "approve"), k = kinds[i % 4];
      await until(`!!document.querySelector(${Q(sel)})`, 5000); await sleep(520);      // past the double-tap guard
      const r = await press(sel, DURING[k], {hold: !phone && round === 2 ? 900 : 90}); all++; tally[k][1]++; if (r?.lit) lit++;
      if (await until(`DEC.gone.has(${Q(id)}) || !D.decisions.items.some(x => x.id === ${Q(id)})`, 1200)) { tally[k][0]++; sent++; } else console.log(`   not approved (${k}, lit ${r?.lit}): ${c.text}; toast: ${await ev(`document.querySelector("#toast")?.textContent`)}`);
      await clean();
    }
  }
  console.log(`approved of pressed: ${kinds.map(k => `${k} ${tally[k].join("/")}`).join(", ")}`);
  check(`${kind}: nothing changing: every press counts`, tally.still[0] === tally.still[1], tally);
  check(`${kind}: the tray redrawn during the press: every press counts`, tally.redraw[0] === tally.redraw[1], tally);
  check(`${kind}: a new item on top during the press: every press counts`, tally.news[0] === tally.news[1], tally);
  check(`${kind}: the button moved during the press: every press counts`, tally.moved[0] === tally.moved[1], tally);
  check(`${kind}: the button shows the press at once, every time`, lit === all, [lit, all]);
  await ev(`decItems().filter(x => !x.retired).forEach(x => decOp(x, "dismiss")), 1`); await until(`!decLive().length`, 10000); await sleep(600);
  // ── Approve all recommended ──
  const six = sends(6); await turn(six); await shown();
  await until(`/· 6$/.test(document.querySelector(${Q(BOX + ' [data-dec="all"]')})?.textContent || "") && ${Q(six.map(c => c.text))}.every(t => D.decisions.items.some(x => x.card?.text === t))`, 10000); await sleep(520);
  const a = await press(BOX + ' [data-dec="all"]', EXTRA);
  const went = await until(`${Q(six.map(c => c.text))}.every(t => !decItems().some(x => x.card?.text === t))`, 1500);
  check(`${kind}: Approve all, with news during the press, approves all six`, went, await ev(`decItems().map(x => x.what)`)); if (went) sent += 6;
  check(`${kind}: …shows the press at once`, a?.lit);
  check(`${kind}: …and leaves the one that wasn't there yet`, await ev(`decItems().some(x => x.what === "UNSEEN" && !DEC.gone.has(x.id))`));
  check(`${kind}: …which is on show right after`, await until(`document.querySelector(${Q(BOX)}).innerText.includes("UNSEEN")`, 1500)); await clean();
  // ── a session's notification arrives as Approve all is pressed ──
  const NOTE = (i, to = "ask") => `onEvent({t: now, id: ${Q(P)}[${i}], label: "x", from: "busy", to: ${Q(to)}}), 1`, noNotes = () => ev(`document.querySelector("#notes").textContent = "", 1`);
  // every tray button on the screen that something else lies on
  const covered = box => ev(`(() => { const V = e => { const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2; for (let p = e.parentElement; p; p = p.parentElement) { const q = p.getBoundingClientRect(), o = getComputedStyle(p).overflowY; if (o !== "visible" && (y < q.top || y > q.bottom)) return null; } return y > 0 && y < innerHeight ? document.elementFromPoint(x, y) : null; };
    return [...document.querySelectorAll(${Q(box)} + " button")].filter(e => { const o = V(e); const r = e.getBoundingClientRect(); return o && (o.closest(".note") || [...document.querySelectorAll("#notes .note")].some(k => { const q = k.getBoundingClientRect(); return !k.closest(".decsheet") && !document.querySelector(".decsheet:not(.hidden)") && q.left < r.right && r.left < q.right && q.top < r.bottom && r.top < q.bottom; })); }).map(e => e.textContent.slice(0, 40)); })()`);
  const inView = () => ev(`[...document.querySelectorAll("#notes .note")].map(e => e.getBoundingClientRect()).every(r => r.width > 100 && r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight)`);
  await until(`${Q(six.map(c => c.text))}.every(t => COP.items.some(it => (it.acts || []).some(c => c.text === t && c.done === "sent")))`, 20000);
  check(`${kind}: …and none of them failed`, await ev(`!decItems().some(x => x.failed)`), await ev(`decItems().filter(x => x.failed).map(x => [x.what, x.failed])`));
  let nall = 0; const T = [0, 40, 150, 400];                 // ms between the notification and the press: while it slides in, and after
  for (const gap of T) {
    await noNotes(); const three = sends(3); await turn(three); await shown();
    await until(`/· 3$/.test(document.querySelector(${Q(BOX + ' [data-dec="all"]')})?.textContent || "") && ${Q(three.map(c => c.text))}.every(t => D.decisions.items.some(x => x.card?.text === t))`, 10000); await sleep(520);
    await noNotes();
    const at = await ev(`(e => { e.scrollIntoView({block: "center"}); const r = e.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2}; })(document.querySelector(${Q(BOX + ' [data-dec="all"]')}))`);
    await ev(NOTE(3)); await ev(NOTE(1)); if (gap) await sleep(gap);          // two: tall enough to reach the button
    if (phone) { await cdp("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [at]}); await sleep(60); await ev(NOTE(2, "idle")); await sleep(30); await cdp("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []}); }
    else { await cdp("Input.dispatchMouseEvent", {type: "mousePressed", ...at, button: "left", clickCount: 1}); await sleep(60); await ev(NOTE(2, "idle")); await sleep(30); await cdp("Input.dispatchMouseEvent", {type: "mouseReleased", ...at, button: "left", clickCount: 1}); }
    if (await until(`${Q(three.map(c => c.text))}.every(t => !decItems().some(x => x.card?.text === t))`, 1500)) { nall++; sent += 3; }
    else { await noNotes(); await ev(`decItems().filter(x => !x.retired).forEach(x => decOp(x, "dismiss")), 1`); await until(`!decLive().length`, 10000); await sleep(600); }
  }
  check(`${kind}: Approve all pressed as a notification arrives counts, every time`, nall === T.length, `${nall}/${T.length}`);
  await noNotes(); await turn(sends(3)); await shown(); await until(`document.querySelectorAll(${Q(BOX + ' [data-dec="approve"]')}).length >= 3`, 10000);
  for (let i = 0; i < 4; i++) await ev(NOTE(i));
  await sleep(300); check(`${kind}: four notifications: none on a button of the tray`, await ev(`document.querySelectorAll("#notes .note").length === 4`) && !(await covered(BOX)).length, await covered(BOX));
  check(`${kind}: …and all four are on the screen`, await inView()); await B.shot(`note-${kind}`);
  if (!phone) {
    await noNotes(); await ev(`WAIT.open = false, DEC.v++, decDraw(), copWaitSync(), COP.open && copToggle(false), 1`); await sleep(300); for (const i of [0, 1, 2]) await ev(NOTE(i)); await ev(`copToggle(true), WAIT.open = true, DEC.v++, decDraw(), copWaitSync(), 1`); await sleep(400);
    check("desktop: the tray opens under a notification: it steps aside", await ev(`document.querySelectorAll("#notes .note").length === 3`) && !(await covered(BOX)).length && await inView(), await covered(BOX));
    await noNotes(); await ev(`ptOpen("decisions", "tray"), copToggle(false), 1`); await until(`document.querySelectorAll('.decbox[data-dectile] [data-dec="approve"]').length >= 3`, 8000);
    for (let i = 0; i < 4; i++) await ev(NOTE(i)); await sleep(300);
    check("desktop: the tray as a tile: none on its buttons either", await ev(`document.querySelectorAll('.decbox[data-dectile] button').length > 5`) && !(await covered(".decbox[data-dectile]")).length, await covered(".decbox[data-dectile]"));
    await B.shot("note-tile"); await ev(`copToggle(true), 1`);
  }
  await noNotes(); await shown(); await ev(`decItems().filter(x => !x.retired).forEach(x => decOp(x, "dismiss")), 1`); await until(`!decLive().length`, 10000); await sleep(600);
  // ── a card the tray shows from the chat until the server's copy arrives: it arrives during the press ──
  const [own] = sends(1); await turn([own]); await shown();
  await until(`(D.decisions?.items || []).some(x => x.card?.text === ${Q(own.text)})`, 10000);
  const lsel = BOX + ' .deci.local [data-cx="ok"]'; await sleep(520);
  for (let i = 0; i < 20; i++)          // a real push may bring it back before the press: once more, then
    if (await ev(`window.__full = D.decisions, ${NEWS}(d => ({...d, items: d.items.filter(x => x.card?.text !== ${Q(own.text)})})), !!document.querySelector(${Q(lsel)})`)) break; else await sleep(100);
  await press(lsel, `${NEWS}(() => __full), 1`);
  const lgot = await until(`COP.items.some(it => (it.acts || []).some(c => c.text === ${Q(own.text)} && c.done))`, 5000);
  check(`${kind}: a card whose server copy arrives during the press: the press counts`, lgot); if (lgot) sent++;
  await sleep(600);
  // ── a press that must not count ──
  await turn([{do: "ask", id: "q1", title: "Which one?", options: ["Blue", "Green"], recommend: "Blue"}, ...sends(1)]); await shown(); n--;
  const card = await until(`(D.decisions?.items || []).find(x => x.card?.text === "PRESS card ${n + 1}")?.id`, 10000);
  await until(`!!document.querySelector(${Q(btn("q:q1", "answer"))}) && !!document.querySelector(${Q(btn(card, "approve"))})`, 5000); await sleep(520);
  await press(btn("q:q1", "answer"), `${NEWS}(d => ({...d, items: d.items.map(x => x.id === "q:q1" ? {...x, options: ["Red", "Green"]} : x)})), 1`); await sleep(300);
  check(`${kind}: an option that changed during the press isn't answered, and it says so`, await ev(`!DEC.gone.has("q:q1") && document.querySelector("#toast").textContent.includes("changed while you pressed")`), await ev(`document.querySelector("#toast").textContent`));
  check(`${kind}: …the new options show`, await until(`document.querySelector(${Q(BOX)}).innerText.includes("Red")`, 1500));
  await sleep(300); await press(btn(card, "approve"), EXTRA, {away: true}); await sleep(200);
  check(`${kind}: let go somewhere else: not approved`, await ev(`!DEC.gone.has(${Q(card)})`));
  check(`${kind}: …and the tray catches up`, await until(`document.querySelector(${Q(BOX)}).innerText.includes("UNSEEN")`, 1500));
  check(`${kind}: no page errors`, !errs.length, errs);
  console.log("WANT " + sent);
} catch (e) { check("ran without an exception", false, String(e.stack || e)); }
B.close(); process.exit(ok() ? 0 : 1);
