// The copilot panel on a phone, one thumb, real touch events, against a TEST instance only (started by tests/phonecop/e2e.sh).
//   CFG='{"I":[panes],"ask":pane}' MODE=after|before BATON_TEST_TOKEN=.. node tests/phonecop/ux.mjs http://<host>:<test port>
// 1 cards and ask options (in the Decisions sheet since the chat labels of 2026-12-13; the chat has a 44 px label each):
//   44 px targets, instant feedback, one send per card however often it is tapped
// 2 the on-screen keyboard (visualViewport): the input box, send and mic stay on screen
// 3 the Decisions tray: a bottom sheet with a count, closed by a tap outside or a swipe down; approving keeps every scroll
// 4 nothing sideways at 390 and 360; code, URLs and JSON stay in their own box; text at least 15 px
// 5 sketches and web tiles: full screen with a close button
// 6 the first load on a slow phone connection: bytes and first paint (printed, with budgets)
import {launch, checker, sleep, b64} from "../tray/lib.mjs";
const base = process.argv[2], mode = process.env.MODE || "after", cfg = JSON.parse(process.env.CFG || "{}"), P = cfg.I || [];
const {check: check0, ok} = checker();
const before = mode === "before", facts = {};
const check = (n, c, i) => before ? (console.log(`${c ? "ok  " : "no  "}  ${n}${!c && i !== undefined ? "  · " + JSON.stringify(i).slice(0, 400) : ""}`), !!c) : check0(n, c, i);
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 390, height: 844, mobile: true, tag: "phoneux"});
const {ev, until, shot, cdp, requests} = b;
const Q = JSON.stringify;
const touch = async (x, y) => { await cdp("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [{x, y}]}); await cdp("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []}); };
const at = sel => ev(`(() => { const e = ${sel}; if (!e || !e.getClientRects().length) return null; e.scrollIntoView({block: "nearest"}); const r = e.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height}; })()`);      // nothing on screen: no tap (not one at 0,0)
const tap = async sel => { const r = await at(sel); if (!r) return false; await touch(r.x, r.y); return true; };
const nreq = re => requests.filter(r => re.test(r)).length;
const VIEW = `(() => { const H = (window.visualViewport ? visualViewport.height : innerHeight), i = document.getElementById("copin"), l = document.getElementById("coplog");
  const ri = i.getBoundingClientRect(), rl = l.getBoundingClientRect(), hit = document.elementFromPoint(ri.left + ri.width / 2, ri.top + ri.height / 2);
  const btn = id => { const e = document.querySelector(id), r = e?.getBoundingClientRect(); if (!r) return null; const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return {top: r.top, bottom: r.bottom, w: r.width, h: r.height, hit: !!h && (h === e || e.contains(h))}; };
  return {H, inTop: ri.top, inBottom: ri.bottom, inHit: hit === i || i.contains(hit), logVis: Math.round(Math.max(0, Math.min(rl.bottom, H) - Math.max(rl.top, 0))),
    send: btn("#copgo"), mic: btn("#cop [data-mic]"), scrollY, pageW: document.documentElement.scrollWidth, W: innerWidth}; })()`;
const LONG = "Deploy notes for the release:\n\n```json\n" + JSON.stringify({release: "2026.12.12-rc3", services: ["api", "worker", "scheduler", "billing-reconciler"], env: {REGION: "eu-central-1", FEATURE_FLAGS: "phone_copilot,bottom_sheet,fold_blocks,very_long_flag_name_that_does_not_break"}}) + "\n```\n\n"
  + "The run is at https://github.com/RapierCraftStudios/example/actions/runs/48571821198/job/136582310044?pr=44037&check_suite_focus=true and the log line was:\n\n```\n2026-12-12T10:57:03.112Z worker[4812] ERROR billing.reconcile: upstream returned 502 Bad Gateway after 3 retries (request id 7f3c9a1e-5b2d-4c8e-9f0a-1b2c3d4e5f60, region eu-central-1)\n```\n\nAn unbroken word: supercalifragilisticexpialidocious_and_then_some_more_characters_to_force_wrapping_here.";
async function say(text, cards) {
  const n0 = await ev(`COP.items.length`);
  await ev(`copSend(${Q(`[text:${Buffer.from(text).toString("base64")}]` + (cards ? `[sflow:${b64(cards)}]` : "") + " check")}), 1`);
  return until(`COP.items.length > ${n0} + 1 && !COP.busy && !COP.items.at(-1).live`, 30000, 200);
}
const hideToast = () => ev(`(() => { document.getElementById("toast")?.classList.add("hidden"); return 1; })()`);
try {
  await cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await b.goto(); await ev(`localStorage.clear(), localStorage.setItem("baton.pfold", ${Q(JSON.stringify({dec: {o: false, s: "x"}, qs: {o: false, s: "x"}}))}), 1`);
  await b.goto();
  await ev(`copToggle(true), 1`); await until(`!!document.getElementById("coplog") && !COP.loading`, 15000);
  await until(`D.sessions.some(s => s.id === ${Q(P[0])})`, 20000);
  ok || 0;
  check("a reply with cards and an ask arrived", await say(LONG, [
    {do: "send", to: P[0], text: "run the migration dry-run and paste the diff", why: "it said it was ready for the check"},
    {do: "send", to: P[2], text: "write the changelog entry for 2.4.1", why: "the release is close"},
    {do: "ask", id: "qphone", title: "Merge the login branch before the release cut?", context: "CI is green, one review comment is open.",
     options: [{label: "Merge now", desc: "squash into main"}, {label: "Wait for review", desc: "hold until the comment is resolved"}, {label: "Split the cookie change", desc: "merge the redirect fix first"}],
     recommend: "Split the cookie change", cards: []}]));
  await sleep(600); await hideToast();
  const LAST = `[...document.querySelectorAll("#coplog .cm.ai")].filter(x => x.querySelector(".clab")).at(-1)`;
  // the ask and the cards are in the Decisions sheet: the server's items, or this page's own until it holds them
  // (the seed has another "Merge the login…" question: this one by its id)
  const ASK = `[...document.querySelectorAll('#decsheetb .deci')].find(e => e.querySelector('.dq[data-qid="qphone"]') || decFind(e.dataset.id)?.q === "qphone")`;
  const OPTS = `${ASK}?.querySelectorAll(".decb, .dqb")`;
  await ev(`${LAST}?.scrollIntoView({block: "start"}), 1`); await sleep(300);
  await shot("ux-reply-390");

  // ── text size (while the ask is still open) ──
  const fs = await ev(`(() => { const px = s => { const e = document.querySelector(s); return e ? parseFloat(getComputedStyle(e).fontSize) : null; };
    return {msg: px("#coplog .cm.ai .ctext") ?? px("#coplog .cm.ai p"), you: px("#coplog .cm.you"), label: px("#coplog .clab"), input: px("#copin"), hdr: px("#coptop .cbh")}; })()`);
  await ev(`decSheet(true), 1`); await until(`!!(${ASK})`, 15000); await sleep(300);
  Object.assign(fs, await ev(`(() => { const px = s => { const e = document.querySelector(s); return e ? parseFloat(getComputedStyle(e).fontSize) : null; };
    return {opt: px("#decsheetb .decb, #decsheetb .dqb"), dec: px("#decsheetb .decw, #decsheetb .decx")}; })()`));
  const lowFs = Object.entries(fs).filter(([k, v]) => v !== null && v < 15);
  check("reading text, labels, options, the input box and the fold headers are at least 15 px", !lowFs.length, fs);
  facts.font = fs;
  // ── 1. one thumb ──
  const T = await ev(`[...document.querySelectorAll("#coplog .clab, #decsheetb .card .cacts button, #decsheetb .dq .dqb, #decsheetb .dq .dqt button, #decsheetb .deca button, #decsheetb .decb, #decsheetb .dech button")]
    .filter(e => e.getClientRects().length).map(e => { const r = e.getBoundingClientRect(); return {t: (e.textContent || "").trim().slice(0, 24), w: Math.round(r.width), h: Math.round(r.height)}; })`);
  const small = T.filter(t => t.h < 44 || t.w < 44);
  check(`every chat label, card button and ask option is at least 44x44 px (${T.length} measured)`, T.length >= 5 && !small.length, small.slice(0, 8));
  facts.targets = {n: T.length, small: small.length};
  // an option's tap shows at once and sends once: from the touch's end to the ask marked (this page's item: the option
  // selected, locked) or gone from the sheet (the server's item leaves in the frame of the tap), checked every frame
  await ev(`window.__fb = null; window.__t0 = null; document.addEventListener("touchend", () => { window.__t0 = performance.now();
    const chk = () => { const d = ${ASK}; if (!d || d.querySelector(".dqb.sel, .dqb.tap, .decb.tap") || d.querySelector(".dq.locked")) window.__fb = performance.now(); else if (performance.now() - __t0 < 1000) requestAnimationFrame(chk); };
    setTimeout(chk); }, {once: true, capture: true}), 1`);
  const nq0 = nreq(/POST \/api\/copilot\/question/);
  await ev(`(() => { const a0 = window.api; window.__qcalls = []; window.api = (p, b) => { if (p === "/api/copilot/question") __qcalls.push({t: b && b.text, srv: !!(b && b.server), id: b && b.id}); return a0(p, b); }; return 1; })()`);
  await tap(`${OPTS}?.[2]`); await until(`window.__fb != null`, 1500, 20);      // its own frame loop notes the time: read after it has
  const fb = await ev(`(() => { const d = ${ASK}; return {ms: window.__fb != null && window.__t0 != null ? Math.round(__fb - __t0) : null, gone: !d, sel: !!d?.querySelector(".dqb.sel, .dqb.tap, .decb.tap, .dq.locked")}; })()`);
  check("an option's tap shows at once (marked or answered within 100 ms)", fb.ms !== null && fb.ms < 100, fb);
  await tap(`${OPTS}?.[2]`); await tap(`${OPTS}?.[0]`);
  await sleep(2500);
  check("tapping the option again, and another one, sends one answer", nreq(/POST \/api\/copilot\/question/) - nq0 === 1, await ev(`__qcalls`));
  const ns0 = nreq(/POST \/api\/send/);
  const nb0 = nreq(/POST \/api\/copilot\/batch/);
  const CARD = `[...document.querySelectorAll('#decsheetb .deci')].find(e => /migration dry-run/.test(e.textContent))`;
  for (let k = 0; k < 3; k++) await tap(`${CARD}?.querySelector('[data-dec="approve"], [data-cx="ok"]')`);
  await sleep(2500);
  check("tapping a card's Approve three times sends once", nreq(/POST \/api\/send/) - ns0 + nreq(/POST \/api\/copilot\/batch/) - nb0 === 1, requests.filter(r => /send|batch/.test(r)));
  check("…and its chat label reads 'sent'", await until(`[...document.querySelectorAll("#coplog .clab")].some(e => e.title.startsWith("send → ") && / · sent$/.test(e.title))`, 8000));
  await ev(`decSheet(false), 1`); await sleep(300);
  await hideToast();
  let v = await ev(VIEW);
  check("after answering and approving: the input box and the conversation are still on screen", v.inTop >= 0 && v.inBottom <= v.H && v.inHit && v.logVis >= 150, v);

  // ── 2. the on-screen keyboard ──
  await tap(`document.getElementById("copin")`); await sleep(200);
  await ev(`(() => { const vv = window.visualViewport; Object.defineProperty(vv, "height", {configurable: true, get: () => 430}); Object.defineProperty(vv, "offsetTop", {configurable: true, get: () => 0});
    vv.dispatchEvent(new Event("resize")); return 1; })()`); await sleep(400);
  v = await ev(VIEW);
  check("keyboard open (430 px left): the input box is above it and not covered", v.inTop >= 0 && v.inBottom <= 430 && v.inHit, v);
  check("keyboard open: send and mic are above it and tappable", v.send && v.mic && v.send.bottom <= 430 && v.mic.bottom <= 430 && v.send.hit && v.mic.hit && v.send.h >= 44 && v.mic.h >= 44, {send: v.send, mic: v.mic});
  check("keyboard open: some of the conversation still shows", v.logVis >= 100, v);
  check("keyboard open: the page itself did not scroll", v.scrollY === 0, v);
  await shot("ux-keyboard-390");
  await ev(`(() => { const vv = window.visualViewport; delete vv.height; delete vv.offsetTop; vv.dispatchEvent(new Event("resize")); document.activeElement?.blur(); return 1; })()`); await sleep(300);
  v = await ev(VIEW);
  check("keyboard closed: the panel fills the screen again", Math.abs(v.inBottom - v.H) < 40 || v.inBottom > 700, v);

  // ── 3. the Decisions tray as a bottom sheet ──
  const nd = await ev(`D.decisions?.n || 0`);
  const DB = `[...document.querySelectorAll('#copbar [data-sheet="dec"], #copdecb, #decbtn')].find(e => { const r = e.getBoundingClientRect(); if (!r.width) return false; const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return h && e.contains(h); })`;
  const badge = await ev(`${DB}?.querySelector(".decn, b")?.textContent.trim()`);
  check("the Decisions button shows its count", +badge > 0 && +badge === (await ev(`decLive().length`)), {badge, nd, live: await ev(`decLive().length`), all: await ev(`decItems().length`)});
  await tap(DB); await sleep(400);
  const sh = await ev(`(() => { const s = document.getElementById("decsheet"), p = s?.querySelector(".dspanel") || s, r = p?.getBoundingClientRect(); return s && !s.classList.contains("hidden") ? {top: r.top, bottom: r.bottom, h: r.height, H: innerHeight, head: s.querySelector(".dsh")?.textContent.replace(/\\s+/g, " ").trim(), grip: !!s.querySelector(".dsgrip")} : null; })()`);
  check("the Decisions button opens a sheet from the bottom (not the whole screen)", sh && Math.abs(sh.bottom - sh.H) <= 1 && sh.top >= 40, sh);
  check("the sheet's header has its count and a grab handle", sh && /Decisions\D*\d+/.test(sh.head) && sh.grip, sh);
  const sw = await ev(`(() => { const b = document.getElementById("decsheetb"), R = b.getBoundingClientRect(), out = [...b.querySelectorAll("*")].filter(e => { const r = e.getBoundingClientRect(); return r.width && (r.right > R.right + 1 || r.left < R.left - 1); }).map(e => e.tagName + "." + e.className + " " + (e.textContent || "").trim().slice(0, 30));
    return {over: b.scrollWidth - b.clientWidth, out: out.slice(0, 4), n: out.length}; })()`);
  check("nothing in the sheet runs off its sides", sw.over <= 0 && sw.n === 0, sw);
  await shot("ux-sheet-390");
  await touch(195, 15); await sleep(400);
  check("a tap above the sheet closes it", await ev(`!document.getElementById("decsheet") || document.getElementById("decsheet").classList.contains("hidden")`));
  await tap(DB); await sleep(400);
  const g = await at(`document.querySelector("#decsheet .dsh")`);
  if (g) { await cdp("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [{x: g.x, y: g.y}]});
    for (let k = 1; k <= 8; k++) { await cdp("Input.dispatchTouchEvent", {type: "touchMove", touchPoints: [{x: g.x, y: g.y + k * 30}]}); await sleep(16); }
    await cdp("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []}); await sleep(500); }
  check("a swipe down on the sheet's header closes it", await ev(`!document.getElementById("decsheet") || document.getElementById("decsheet").classList.contains("hidden")`));
  await tap(DB); await sleep(400);
  await ev(`(() => { [...document.querySelectorAll('#decsheetb [data-dec="approve"]')].find(e => decFind(e.closest(".deci").dataset.id)?.card?.do === "send")?.scrollIntoView({block: "center"}); document.getElementById("coplog").scrollTop = 200; return 1; })()`); await sleep(300);
  const s0 = await ev(`({y: scrollY, se: document.scrollingElement.scrollTop, sb: document.getElementById("decsheetb").scrollTop, log: document.getElementById("coplog").scrollTop, n: document.querySelectorAll("#decsheetb .deci").length})`);
  const ap = `[...document.querySelectorAll('#decsheetb [data-dec="approve"]')].find(e => { const x = decFind(e.closest(".deci").dataset.id), r = e.getBoundingClientRect(); return x?.card?.do === "send" && r.top > 60 && r.bottom < innerHeight - 10; })`;
  const had = await ev(`!!(${ap})`);
  await tap(ap); await sleep(900);
  const s1 = await ev(`({y: scrollY, se: document.scrollingElement.scrollTop, sb: document.getElementById("decsheetb").scrollTop, max: document.getElementById("decsheetb").scrollHeight - document.getElementById("decsheetb").clientHeight, log: document.getElementById("coplog").scrollTop, n: document.querySelectorAll("#decsheetb .deci").length, open: !document.getElementById("decsheet").classList.contains("hidden")})`);
  check("approving from the sheet: the item goes, the sheet stays, nothing scrolls (page, conversation; the sheet only as far as the item's own height at its end)", had && s1.n < s0.n && s1.open && s1.y === s0.y && s1.se === s0.se && (Math.abs(s1.sb - s0.sb) <= 2 || s1.sb >= s1.max - 1) && s1.log === s0.log, {s0, s1, had});
  await tap(`document.querySelector('#decsheet [data-dec="close"]')`); await sleep(300);

  // ── 4. nothing sideways; long things in their own box; text size ──
  for (const [w, h] of [[390, 844], [360, 780]]) {
    await b.viewport(w, h, true); await sleep(500);
    await ev(`${LAST}?.scrollIntoView({block: "start"}), 1`);
    const m = await ev(`(() => { const cop = document.getElementById("cop"), R = cop.getBoundingClientRect(), bad = [];
      for (const el of cop.querySelectorAll("*")) { if (el.closest("pre") && el.tagName !== "PRE" || el.closest(".mdt") && !el.classList.contains("mdt") || el.closest(".hidden") || el.id === "copgrip") continue;
        const r = el.getBoundingClientRect(); if (!r.width && !r.height) continue; if (r.right > R.right + 1 || r.left < R.left - 1) bad.push(el.tagName + "." + el.className + " " + Math.round(r.right - R.right)); }
      const last = ${LAST}, pres = [...(last?.querySelectorAll("pre") || [])];
      return {pageW: document.documentElement.scrollWidth, W: innerWidth, bad: bad.slice(0, 5), nbad: bad.length, pres: pres.length,
        preOk: pres.every(p => { const s = getComputedStyle(p); return (s.overflowX === "auto" || s.overflowX === "scroll") && p.getBoundingClientRect().right <= R.right + 1 || s.whiteSpace.startsWith("pre-wrap"); }),
        logW: document.getElementById("coplog").scrollWidth - document.getElementById("coplog").clientWidth}; })()`);
    check(`${w}x${h}: no sideways scrolling (page, panel, conversation)`, m.pageW <= m.W && m.nbad === 0 && m.logW <= 0, m);
    check(`${w}x${h}: code and JSON blocks scroll or wrap inside their own box`, m.pres >= 2 && m.preOk, m);
  }
  await b.viewport(390, 844, true); await sleep(400);

  // ── 5. sketches and web tiles: full screen, a clear close ──
  await ev(`(SK.open = true, skDraw(), skHead && skHead(), 1)`); await sleep(500);
  const sk = await ev(`(() => { const p = document.getElementById("skp"), r = p.getBoundingClientRect(), x = document.getElementById("skx"), xr = x?.getBoundingClientRect();
    return {full: r.left <= 0 && r.top <= 0 && r.right >= innerWidth && r.bottom >= innerHeight, x: xr ? {w: Math.round(xr.width), h: Math.round(xr.height), vis: xr.top >= 0 && xr.right <= innerWidth} : null, front: document.elementFromPoint(innerWidth / 2, innerHeight / 2)?.closest("#skp") === p}; })()`);
  check("a sketch opens full screen, in front", sk.full && sk.front, sk);
  check("the sketch has a close button of at least 44 px", sk.x && sk.x.w >= 44 && sk.x.h >= 44 && sk.x.vis, sk);
  await shot("ux-sketch-390");
  await tap(`document.getElementById("skx")`); await sleep(300);
  check("its close button closes it", await ev(`document.getElementById("skp").classList.contains("hidden")`));
  const wt = await ev(`(() => { try { const r = ptOpen("web", location.origin + "/manifest.json", {tab: "phone web", init: {title: "a report"}}); render(true); return !!r; } catch (e) { return "error " + e.message; } })()`);
  if (wt !== true) console.log("ptOpen: " + JSON.stringify(wt));
  await sleep(1200);
  const web = await ev(`(() => { const f = document.querySelector(".webfull iframe") || [...document.querySelectorAll("iframe.ptf")].find(f => f.getClientRects().length && f.getBoundingClientRect().width > 0), host = f?.closest(".panel, .ptile, .webfull");
    if (!f) return {f: false, cop: document.getElementById("bodyel").classList.contains("copon")};
    const r = (host || f).getBoundingClientRect(), x = host?.querySelector("[data-webx], .webx"), xr = x?.getBoundingClientRect();
    return {f: true, full: r.left <= 1 && r.right >= innerWidth - 1 && r.height >= innerHeight * 0.85, front: document.elementFromPoint(innerWidth / 2, innerHeight / 2)?.closest(".panel, .ptile, .webfull") === host,
      x: xr ? {w: Math.round(xr.width), h: Math.round(xr.height), vis: xr.top >= 0 && xr.bottom <= innerHeight} : null, rect: [r.left, r.top, r.width, r.height].map(Math.round)}; })()`);
  check("a web tile opens full screen, in front", wt && web.f && web.full && web.front, web);
  check("the web tile has a close button of at least 44 px", web.x && web.x.w >= 44 && web.x.h >= 44 && web.x.vis, web);
  await shot("ux-web-390");
  if (web.x) { await tap(`document.querySelector(".webfull [data-webx], .panel [data-webx], .ptile [data-webx]")`); await sleep(400);
    check("its close button closes it and the copilot is back", await ev(`!document.querySelector(".webfull") && document.getElementById("bodyel").classList.contains("copon") && !!document.getElementById("copin").getClientRects().length`)); }
} catch (e) { check("no error: " + e.message, false); }
b.close();

// ── 6. the first load on a phone connection (Slow 4G: 150 ms, 1.6 Mbps down) ──
try {
  const c = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 390, height: 844, mobile: true, tag: "phoneload"});
  await c.cdp("Network.setCacheDisabled", {cacheDisabled: true});
  await c.cdp("Network.emulateNetworkConditions", {offline: false, latency: 150, downloadThroughput: 1.6e6 / 8, uploadThroughput: 750e3 / 8});
  const t0 = Date.now(); await c.goto(); await c.ev(`localStorage.setItem("baton.cop", "true"), 1`);
  for (let k = 0; k < 2; k++) {
    await c.cdp("Network.clearBrowserCache");
    await c.goto();
    await c.until(`COP.open && !!document.getElementById("coplog") && !COP.loading && !!document.getElementById("copin").getClientRects().length`, 30000, 50);
  }
  const L = await c.ev(`(() => { const nav = performance.getEntriesByType("navigation")[0], res = performance.getEntriesByType("resource"), fcp = performance.getEntriesByName("first-contentful-paint")[0];
    const by = {}; for (const r of res) { const k = new URL(r.name).pathname.replace(/\\?.*/, ""); by[k] = (by[k] || 0) + (r.transferSize || 0); }
    const top = Object.entries(by).sort((a, b) => b[1] - a[1]).slice(0, 6).map(([k, v]) => k + " " + Math.round(v / 1024) + " KB");
    return {html: Math.round((nav?.transferSize || 0) / 1024), htmlRaw: Math.round((nav?.decodedBodySize || 0) / 1024), total: Math.round(((nav?.transferSize || 0) + res.reduce((s, r) => s + (r.transferSize || 0), 0)) / 1024),
      fcp: Math.round(fcp?.startTime || -1), dcl: Math.round(nav?.domContentLoadedEventEnd || -1), n: res.length, top}; })()`);
  const ready = await c.ev(`Math.round(performance.now())`);
  await sleep(10000);          // what the page fetches by itself once idle (warm-ups), still on Slow 4G
  const idle = await c.ev(`(() => { const res = performance.getEntriesByType("resource"), nav = performance.getEntriesByType("navigation")[0]; const by = {};
    for (const r of res) { const k = new URL(r.name).pathname; by[k] = (by[k] || 0) + (r.transferSize || 0); }
    return {total: Math.round(((nav?.transferSize || 0) + res.reduce((s, r) => s + (r.transferSize || 0), 0)) / 1024), n: res.length, top: Object.entries(by).sort((a, b) => b[1] - a[1]).slice(0, 6).map(([k, v]) => k + " " + Math.round(v / 1024) + " KB")}; })()`);
  console.log("after 10 s idle: " + JSON.stringify(idle)); facts.idle = idle;
  check(`10 s after the load the page has fetched under 250 KB in all (${idle.total} KB)`, idle.total < 250, idle);
  console.log("load (Slow 4G, cold cache): " + JSON.stringify({...L, readyBy: ready}));
  facts.load = L;
  check(`first paint on Slow 4G under 2.5 s (${L.fcp} ms)`, L.fcp > 0 && L.fcp < 2500, L);
  check(`the first load moves under 350 KB (${L.total} KB; the page ${L.html} KB of ${L.htmlRaw} KB)`, L.total < 350, L);
  // the flow switched on and 12 h away: it would open by itself, and must not take the first load past the limit
  await c.ev(`api("/api/topic", {op: "flow", on: true}).then(() => api("/api/topic", {op: "testaway", h: 12})).then(() => 1)`);
  await c.cdp("Network.clearBrowserCache"); await c.goto();
  check("back after 12 h with nothing stored: the flow is offered in one line", await c.until(`!!document.getElementById("flowback")`, 30000, 100)); await sleep(10000);
  const fl = await c.ev(`Math.round(performance.getEntriesByType("navigation").concat(performance.getEntriesByType("resource")).reduce((s, r) => s + (r.transferSize || 0), 0) / 1024)`);
  check(`…and 10 s later the page has fetched under 250 KB in all (${fl} KB)`, fl < 250, fl);
  c.close();
} catch (e) { check("load measure: " + e.message, false); }
console.log("FACTS " + JSON.stringify(facts));
console.log(before || ok() ? "all passed" : "FAILED");
process.exit(before || ok() ? 0 : 1);
