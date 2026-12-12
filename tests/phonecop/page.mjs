// The copilot panel on a phone, against a TEST instance only. Started by tests/phonecop/e2e.sh (seeded state).
//   MODE=after|before BATON_TEST_TOKEN=.. node tests/phonecop/page.mjs http://<host>:<test port>
import {launch, checker, sleep} from "../tray/lib.mjs";
const base = process.argv[2], mode = process.env.MODE || "after";
const {check, ok} = checker();
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 390, height: 844, mobile: true, tag: "phonecop"});
const {ev, until, shot, cdp} = b;
const Q = JSON.stringify;
const BLK = ["dec", "track", "goals", "qs", "tasks", "watches"];
// what of the input box and the conversation is on screen (and not covered: elementFromPoint)
const VIEW = `(() => { const H = innerHeight, i = document.getElementById("copin"), l = document.getElementById("coplog"), top = document.getElementById("coptop");
  const ri = i.getBoundingClientRect(), rl = l.getBoundingClientRect(), hit = document.elementFromPoint(ri.left + ri.width / 2, ri.top + ri.height / 2);
  const vis = Math.max(0, Math.min(rl.bottom, H) - Math.max(rl.top, 0));
  const msgs = [...l.querySelectorAll(".cm")].filter(m => { const r = m.getBoundingClientRect(); return r.bottom > Math.max(rl.top, 0) + 4 && r.top < Math.min(rl.bottom, H) - 4; }).length;
  return {inTop: ri.top, inBottom: ri.bottom, H, inHit: hit === i || i.contains(hit), logVis: Math.round(vis), msgs, topH: top ? Math.round(top.getBoundingClientRect().height) : null,
    pageW: document.documentElement.scrollWidth, W: innerWidth,
    hitWas: hit ? hit.tagName + "#" + hit.id + "." + [...hit.classList].join(".") + " in " + (hit.closest("[id]")?.id || "") : "", logKids: [...l.children].slice(-4).map(c => c.className).join(","),
    open: [...document.querySelectorAll("#coptop .cblk.open")].map(w => w.dataset.blk).join(), topKids: top ? [...top.children].map(c => c.dataset.blk + ":" + Math.round(c.getBoundingClientRect().height)).join() : ""}; })()`;
const setup = async () => { await b.goto(); await ev(`copToggle(true), 1`); await until(`!!document.getElementById("coplog") && !COP.loading`, 15000);
  await until(`document.querySelectorAll("#copdec .deci").length >= 8 && !!document.querySelector("#coptrack *") && !!document.querySelector("#copgoals *") && !!document.querySelector("#coptasks *")`, 20000, 200); await sleep(600); };
try {
  await cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await b.viewport(390, 844, true);
  await b.goto(); await ev(`localStorage.clear(), 1`);
  await setup();
  for (const m of ["how is the release going", "and the invoices?"]) { const n0 = await ev(`COP.items.length`); await ev(`copSend(${Q(m)}), 1`);
    await until(`COP.items.length > ${n0} && !COP.busy && !COP.items.at(-1).live`, 30000, 200); }
  if (process.env.DBG) console.log("items: " + JSON.stringify(await ev(`(COP.items || []).map(i => i.k + ":" + (i.err || "") + (i.t || "").slice(0, 40))`)));
  await sleep(500); console.log("toast: " + await ev(`document.getElementById("toast")?.textContent || ""`));
  await ev(`(() => { const t = document.getElementById("toast"); if (t) t.classList.add("hidden"); const l = document.getElementById("coplog"); l.scrollTop = l.scrollHeight; return 1; })()`); await sleep(300);
  await shot("phone-390x844");
  if (mode === "before") { console.log("before: " + JSON.stringify(await ev(VIEW))); process.exit(0); }
  let v = await ev(VIEW);
  check("the input box is fully on screen and not covered", v.inTop >= 0 && v.inBottom <= v.H && v.inHit, v);
  check("at least 150 px of the conversation shows, with a message in it", v.logVis >= 150 && v.msgs >= 1, v);
  check("the top area is at most 40% of the screen", v.topH <= Math.ceil(v.H * 0.4) + 1, v);
  check("no sideways scrolling", v.pageW <= v.W, v);
  const st = await ev(`${Q(BLK)}.map(k => { const w = document.querySelector('#coptop .cblk[data-blk="' + k + '"]'), h = w?.querySelector(".cbh"), r = h?.getBoundingClientRect();
    return {k, shown: !!w && getComputedStyle(w).display !== "none", open: !!w?.classList.contains("open"), hot: !!w?.classList.contains("hot"), h: r ? Math.round(r.height) : 0, text: h?.textContent.replace(/\\s+/g, " ").trim()}; })`);
  for (const s of st) check(`${s.k}: shown with a header "Title · n" at least 44 px tall (${s.text}, ${s.h} px)`, s.shown && s.h >= 44 && /^[▸▾] \w+ · \d+/.test(s.text), s);
  check("by default only what needs the owner now is open (questions, a session asking)", st.every(s => s.open === s.hot), st);
  check("decisions header counts them", /Decisions · ([89]|1\d)/.test(st.find(s => s.k === "dec").text), st[0]);
  // every block folds and unfolds on a tap (a real touch at the header's centre)
  const tap = async k => { const r = await ev(`(() => { const h = document.querySelector('#coptop .cblk[data-blk="${k}"] .cbh'); h.scrollIntoView({block: "nearest"}); const r = h.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2}; })()`);
    if (process.env.DBG) console.log("tap " + k + " hits " + await ev(`(() => { const e = document.elementFromPoint(${r.x}, ${r.y}); return e ? e.tagName + "." + e.className + " in " + (e.closest("[id]")?.id || "") : "none"; })()`));
    await cdp("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [{x: r.x, y: r.y}]}); await cdp("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []}); await sleep(250); };
  const state = k => ev(`(() => { const w = document.querySelector('#coptop .cblk[data-blk="${k}"]'), c = w.querySelector(".coptasks"); return {open: w.classList.contains("open"), body: c.getBoundingClientRect().height, aria: w.querySelector(".cbh").getAttribute("aria-expanded")}; })()`);
  for (const k of BLK) {
    const s0 = await state(k); await tap(k); const s1 = await state(k); await tap(k); const s2 = await state(k);
    const shut = x => x.open ? x.body > 0 : x.body === 0;
    check(`${k}: a tap ${s0.open ? "folds" : "unfolds"} it, a second tap puts it back`, s1.open !== s0.open && s2.open === s0.open && shut(s0) && shut(s1) && shut(s2) && s1.aria === String(s1.open), [s0, s1, s2]);
  }
  // all open at once: still capped, the input box and the conversation still show
  for (const k of BLK) if (!(await state(k)).open) await tap(k);
  v = await ev(VIEW);
  check("everything open: the top area is still capped at 40% and scrolls inside itself", v.topH <= Math.ceil(v.H * 0.4) + 1 && await ev(`(() => { const t = document.getElementById("coptop"); return t.scrollHeight > t.clientHeight && getComputedStyle(t).overflowY === "auto"; })()`), v);
  check("everything open: the input box and the conversation still show", v.inTop >= 0 && v.inBottom <= v.H && v.inHit && v.logVis >= 150 && v.msgs >= 1, v);
  await ev(`document.getElementById("coptop").scrollTop = 0, 1`); await shot("phone-all-open");
  // fold decisions and trackers, reload: kept
  await tap("dec"); await tap("track");
  await setup();
  const after = await ev(`${Q(BLK)}.map(k => document.querySelector('#coptop .cblk[data-blk="' + k + '"]').classList.contains("open"))`);
  check("after a reload each block keeps its state (decisions and trackers folded, the rest open)", Q(after) === Q([false, false, true, true, true, true]), after);
  for (const k of BLK) if ((await state(k)).open) await tap(k);
  await ev(`document.getElementById("coptop").scrollTop = 0, 1`); await shot("phone-all-folded");
  v = await ev(VIEW);
  check("all folded: one line each, the conversation gets the screen", v.topH <= 6 * 46 && v.logVis >= 300, v);
  // 360 wide too
  await b.viewport(360, 780, true); await sleep(500); v = await ev(VIEW);
  check("360x780: the input box and the conversation show, nothing sideways", v.inTop >= 0 && v.inBottom <= v.H && v.inHit && v.logVis >= 150 && v.pageW <= v.W, v);
  // desktop: unchanged (no fold headers, the blocks in the panel as before)
  await b.viewport(1440, 900, false); await sleep(500);
  check("desktop: no fold headers, the top-area wrapper takes no box", await ev(`[...document.querySelectorAll(".cbh")].every(h => getComputedStyle(h).display === "none") && getComputedStyle(document.getElementById("coptop")).display === "contents"`));
  check("desktop: the decisions show as before (their own fold)", await ev(`document.querySelectorAll("#copdec .deci").length >= 8 || !!document.querySelector("#copdec [data-dec=fold]")`));
} catch (e) { check("no error: " + e.message, false); }
finally { b.close(); }
console.log(ok() ? "all passed" : "FAILED");
process.exit(ok() ? 0 : 1);
