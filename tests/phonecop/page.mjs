// The copilot on a phone, chat first, against a TEST instance only. Started by tests/phonecop/e2e.sh.
//   STAGE=empty|full MODE=after|before BATON_TEST_TOKEN=.. node tests/phonecop/page.mjs http://<host>:<test port>
// At 390x844 and 360x780 with touch: the phone opens into the chat; a bar of at most 44 px on top, nothing above the
// conversation, which gets at least 70% of the screen; copilot mode (2026-12-13): two targets over the input box, "waiting
// on you" (its count and the next item) and "Status" (trackers, goals, tasks, watches), each opening a bottom sheet closed by
// a tap above it, a swipe down or ✕; "waiting on you" stands out when a session or a question needs the owner; the
// views and session filters are in a menu, not tabs; a toast covers neither the input box nor the conversation's last
// line. On a computer nothing of this shows.
import {launch, checker, sleep} from "../tray/lib.mjs";
const base = process.argv[2], mode = process.env.MODE || "after", stage = process.env.STAGE || "full", before = mode === "before";
const {check: check0, ok} = checker();
const check = (n, c, i) => before ? (console.log(`${c ? "ok  " : "no  "}  ${n}${!c && i !== undefined ? "  · " + JSON.stringify(i).slice(0, 300) : ""}`), !!c) : check0(`[${stage}] ${n}`, c, i);
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 390, height: 844, mobile: true, tag: "phonecop"});
const {ev, until, shot, cdp} = b;
const Q = JSON.stringify;
const touch = async (x, y) => { await cdp("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [{x, y}]}); await cdp("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []}); await sleep(250); };
const tap = async sel => { const r = await ev(`(() => { const e = ${sel}; if (!e || !e.getClientRects().length) return null; e.scrollIntoView({block: "nearest", inline: "nearest"}); const r = e.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2}; })()`); if (!r) return false; await touch(r.x, r.y); return true; };
const swipe = async sel => { const r = await ev(`(() => { const r = ${sel}.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2}; })()`);
  await cdp("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [r]});
  for (let k = 1; k <= 8; k++) { await cdp("Input.dispatchTouchEvent", {type: "touchMove", touchPoints: [{x: r.x, y: r.y + k * 30}]}); await sleep(16); }
  await cdp("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []}); await sleep(450); };
const VIEW = `(() => { const H = innerHeight, i = document.getElementById("copin"), l = document.getElementById("coplog"), h = document.querySelector("#cop .coph");
  const ri = i.getBoundingClientRect(), rl = l.getBoundingClientRect(), rh = h.getBoundingClientRect(), hit = document.elementFromPoint(ri.left + ri.width / 2, ri.top + ri.height / 2);
  return {H, W: innerWidth, bar: Math.round(rh.height), logTop: Math.round(rl.top), barBottom: Math.round(rh.bottom), log: Math.round(Math.max(0, Math.min(rl.bottom, H) - Math.max(rl.top, 0))),
    inBottom: Math.round(ri.bottom), inHit: hit === i || i.contains(hit), pageW: document.documentElement.scrollWidth,
    top: getComputedStyle(document.getElementById("coptop")).display, badges: [...document.querySelectorAll("#copbar [data-sheet]")].map(e => e.dataset.sheet + (e.classList.contains("hot") ? "*" : "") + ":" + e.querySelector("b")?.textContent)}; })()`;
const SHEET = `(() => { const s = document.getElementById("bsheet")?.classList.contains("hidden") === false ? document.getElementById("bsheet") : document.getElementById("decsheet")?.classList.contains("hidden") === false ? document.getElementById("decsheet") : null;
  if (!s) return null; const p = s.querySelector(".dspanel").getBoundingClientRect(), body = s.querySelector(".bsb, .decbox");
  return {id: s.id, top: Math.round(p.top), bottom: Math.round(p.bottom), H: innerHeight, title: s.querySelector(".dst")?.textContent, items: body ? body.querySelectorAll(".tk, .gcard, .g, .tr, .dq, .deci, .bsmenu button").length : 0, text: (body?.textContent || "").trim().length}; })()`;
const closed = `!document.querySelector("#bsheet:not(.hidden), #decsheet:not(.hidden)")`;
try {
  await cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await b.goto(); await ev(`localStorage.clear(), 1`); await b.goto();
  if (before) { await ev(`COP.open || copToggle(true), 1`); await until(`!!document.getElementById("coplog") && !COP.loading`, 15000); }
  check("a phone opens into the chat", await until(`COP.open && !!document.getElementById("coplog") && !COP.loading`, 15000));
  if (stage === "full") await until(`decItems().length >= 20 && (D.trackers || []).filter(k => !tkClosed(k)).length >= 10 && goalList().length >= 1`, 30000, 250);
  if (stage === "empty") { await until(`Array.isArray(D.sessions) && !!D.decisions`, 15000); await sleep(500);
    check("an empty tray, nothing said yet: no badges", await ev(`!document.querySelector("#copbar [data-sheet]")`), await ev(`document.getElementById("copbar").innerHTML`)); }
  for (const m of ["how is the release going", "and the invoices?"]) { const n0 = await ev(`COP.items.length`); await ev(`copSend(${Q(m)}), 1`);
    await until(`COP.items.length > ${n0} + 1 && !COP.busy && !COP.items.at(-1).live`, 30000, 200); }
  await ev(`(() => { document.getElementById("toast")?.classList.add("hidden"); const l = document.getElementById("coplog"); l.scrollTop = l.scrollHeight; return 1; })()`); await sleep(500);
  if (stage === "full") console.log("tray: " + JSON.stringify(await ev(`({decisions: decItems().length, trackers: (D.trackers || []).filter(k => !tkClosed(k)).length, goals: goalList().length, questions: decLive().filter(x => x.kind === "question").length, tasks: ctList().length})`)));
  for (const [w, h] of [[390, 844], [360, 780]]) {
    await b.viewport(w, h, true); await sleep(600);
    const v = await ev(VIEW);
    if (w === 390) { await shot(`chat-${stage}-${w}`); console.log(`view ${w}x${h}: ` + JSON.stringify(v)); }
    check(`${w}x${h}: the top bar is at most 44 px and the conversation starts right under it`, v.bar <= 44 && v.logTop - v.barBottom <= 1 && v.top === "none", v);
    check(`${w}x${h}: the conversation gets at least 70% of the screen (${Math.round(100 * v.log / v.H)}%)`, v.log >= 0.7 * v.H, v);
    check(`${w}x${h}: the input box is on screen and not covered, nothing sideways`, v.inBottom <= v.H && v.inHit && v.pageW <= v.W, v);
  }
  await b.viewport(390, 844, true); await sleep(400);
  let v = await ev(VIEW);
  if (stage === "empty") {      // the two messages are on the asks ledger (b727c3c): Status, and nothing waits on the owner
    await until(`(D.asks?.lines || []).length === 2 && !!document.querySelector('#copbar [data-sheet="status"]')`, 10000);
    v = await ev(VIEW);
    check("an empty tray after two messages: only Status, for the asks they made; nothing waits on you", v.badges.length === 1 && v.badges[0].startsWith("status") && await ev(`foldMeta().dec.n === 0 && (s => s.asks === 2 && !s.trk && !s.tasks && !s.goals && !s.watches)(statMeta())`), [v.badges, await ev(`foldMeta()`)]);
  }
  else {
    check("a full tray: two targets, waiting on you (with its count) and status", v.badges.length === 2 && /^dec\*?:\d+$/.test(v.badges[0]) && v.badges[1].startsWith("status"), v.badges);
    check("waiting on you stands out (a session asking, open questions) and names the next item", v.badges[0].startsWith("dec*") && await ev(`document.querySelector('#copbar [data-sheet="dec"] span').textContent.length > 5`), v.badges);
    check("nothing opened by itself over the chat", await ev(closed));
    check("the chat's bar has no second Decisions button (the badge is it)", await ev(`!document.getElementById("copdecb").getClientRects().length`));
    for (const w of [390, 360]) { await b.viewport(w, w === 390 ? 844 : 780, true); await sleep(300);
      check(`${w} px: both targets fit in the bar, none cut off, none scrolled away`, await ev(`(() => { const b = document.getElementById("copbar"), R = b.getBoundingClientRect(); return b.scrollWidth <= b.clientWidth + 1 && [...b.children].every(c => { const r = c.getBoundingClientRect(); return r.left >= R.left - 1 && r.right <= R.right + 1 && r.width >= 44; }); })()`)); }
    await b.viewport(390, 844, true); await sleep(300);
    const sz = await ev(`[...document.querySelectorAll("#copbar [data-sheet]")].map(e => { const r = e.getBoundingClientRect(); return Math.min(r.width, r.height); })`);
    check("every badge is at least 44 px", sz.length && sz.every(x => x >= 44), sz);
    const ways = ["tap", "swipe", "x"]; let i = 0;
    for (const k of ["dec", "status", "dec", "status"]) {
      await tap(`document.querySelector('#copbar [data-sheet="${k}"]')`); await until(SHEET, 3000, 50); await sleep(300);
      const s = await ev(SHEET);
      check(`${k}: its target opens a bottom sheet with its title and its items`, s && Math.abs(s.bottom - s.H) <= 1 && s.top >= 40 && (k === "dec" ? /\w+ · \d+/.test(s.title || "") : s.title === "Status") && (s.items > 0 || s.text > 20), s);
      if (k === "status" && i < 2) await shot("sheet-status");
      const how = ways[i++ % 3];
      if (how === "tap") await touch(195, 12);
      else if (how === "swipe") await swipe(`document.querySelector("#bsheet:not(.hidden) .dsh, #decsheet:not(.hidden) .dsh")`);
      else await tap(`document.querySelector("#bsheet:not(.hidden) [data-bsx], #decsheet:not(.hidden) [data-dec=close]")`);
      check(`${k}: the sheet closes with a ${how === "x" ? "tap on ✕" : how === "tap" ? "tap above it" : "swipe down"}`, await until(closed, 2000, 100));
    }
    const back = await ev(`({blocks: ["coptrack", "copgoals", "coptasks", "copwatches"].every(id => document.getElementById(id)?.closest("#coptop")?.closest("#copstat")), bars: document.querySelectorAll("#copbar [data-sheet]").length})`);
    check("the status blocks went back to their place after the sheet closed", back.blocks && back.bars === 2, back);
  }
  if (before) { await ev(`copToggle(false), 1`); await sleep(1200); await shot(`sessions-${stage}`); throw new Error("before: shots only"); }
  // a toast: not over the input box, nor over the conversation's last line
  await ev(`toast("Saved to the tray"), 1`); await sleep(150);
  const t = await ev(`(() => { const t = document.getElementById("toast").getBoundingClientRect(), i = document.getElementById("copin").getBoundingClientRect(), l = document.getElementById("coplog").getBoundingClientRect();
    const last = {top: Math.min(l.bottom, innerHeight) - 28, bottom: Math.min(l.bottom, innerHeight)}, over = (a, b) => a.top < b.bottom && b.top < a.bottom;
    return {toast: [t.top, t.bottom].map(Math.round), input: !!t.height && over(t, i), last: !!t.height && over(t, last), shown: t.height > 0}; })()`);
  check("a toast covers neither the input box nor the conversation's last line", t.shown && !t.input && !t.last, t);
  await shot(`toast-${stage}`);
  // a session's note ("finished · your move", "needs you"): it takes taps, so it covers none of the chat's own buttons
  if (stage === "full") for (const [w, h] of [[390, 844], [360, 780]]) {
    await b.viewport(w, h, true); await sleep(300);
    await ev(`(() => { document.getElementById("toast").classList.add("hidden"); document.getElementById("notes").innerHTML = ""; const s = D.sessions; pop({id: s[0].id, to: "idle"}); pop({id: s[1].id, to: "ask"}); return 1; })()`); await sleep(400);
    const nt = await ev(`(() => { const N = [...document.querySelectorAll("#notes .note")].map(e => e.getBoundingClientRect()), l = document.getElementById("coplog").getBoundingClientRect();
      const free = e => { const r = e.getBoundingClientRect(), h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!h && e.contains(h); };
      return {n: N.length, on: N.every(r => r.height > 0 && r.top >= 0 && r.left >= 0 && r.right <= innerWidth), covered: [...document.querySelectorAll("#copbar [data-sheet], #copin, #copgo, #copmenu")].filter(e => e.getClientRects().length && !free(e)).map(e => e.dataset.sheet || e.id),
        last: N.some(r => r.bottom > Math.min(l.bottom, innerHeight) - 28), at: N.map(r => [r.top, r.bottom].map(Math.round))}; })()`);
    check(`${w}x${h}: a session's note covers no button of the chat, nor its input box or last line`, nt.n === 2 && nt.on && !nt.covered.length && !nt.last, nt);
    if (w === 390) await shot("note-full");
  }
  await b.viewport(390, 844, true); await sleep(300); await ev(`document.getElementById("notes").innerHTML = "", 1`);
  // the menu: the views and the session filters (no tab rows on a phone)
  await ev(`document.getElementById("toast").classList.add("hidden"), 1`);
  await tap(`document.getElementById("copmenu")`); await sleep(300);
  let s = await ev(SHEET);
  check("☰ in the chat's bar opens the menu as a bottom sheet", s && s.id === "bsheet" && s.title === "Menu" && s.items >= 6, s);
  await shot(`menu-${stage}`);
  await tap(`document.querySelector('#bsheet [data-menu="rail"][data-v="all"]')`); await sleep(700);
  const home = await ev(`({cop: COP.open, mode: ws.mode, rail: railView, tabs: [...document.querySelectorAll(".mtabs, .rtabs, #tabs, #subtabs")].filter(e => e.getClientRects().length && e.getBoundingClientRect().height > 0).map(e => e.className),
    menu: (() => { const r = document.getElementById("menubtn").getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; })()})`);
  check("the menu's 'All sessions' shows the session list, with no tab rows on screen", !home.cop && home.mode === "term" && home.rail === "all" && home.tabs.length === 0, home);
  check("the app's top bar has the menu button (44 px)", home.menu[0] >= 44 && home.menu[1] >= 44, home.menu);
  await shot(`sessions-${stage}`);
  await tap(`document.getElementById("menubtn")`); await sleep(300);
  await tap(`document.querySelector('#bsheet [data-menu="view"][data-v="chat"]')`); await sleep(600);
  check("…and its 'Copilot chat' brings the chat back", await ev(`COP.open && ${closed}`));
  // a computer: none of this
  await b.viewport(1440, 900, false); await sleep(600);
  const d = await ev(`({bar: getComputedStyle(document.getElementById("copbar")).display, menu: getComputedStyle(document.getElementById("copmenu")).display, mb: getComputedStyle(document.getElementById("menubtn")).display, top: getComputedStyle(document.getElementById("coptop")).display})`);
  check("a computer: no badge bar, no menu buttons; the status behind its line (folded)", d.bar === "none" && d.menu === "none" && d.mb === "none" && d.top === "none", d);
} catch (e) { check("no error: " + e.message, false); }
finally { b.close(); }
console.log(before || ok() ? "all passed" : "FAILED");
process.exit(before || ok() ? 0 : 1);
