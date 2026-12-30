// The flow on the page, on a TEST baton seeded by seed.py, in Chromium or WebKit (Playwright). Run by e2e.sh:
//   BATON_TEST_TOKEN=.. node tests/flow/page.mjs <base url> <desktop|phone> <chromium|webkit> <shot dir>
import {mkdirSync} from "node:fs";
const PW = process.env.PW || `${process.env.HOME}/ux/node_modules/playwright-core/index.mjs`;
const pw = (await import(PW)).default ?? await import(PW);
const [base, kind, engine, out] = process.argv.slice(2), phone = kind === "phone", ipad = kind === "ipad", TOK = process.env.BATON_TEST_TOKEN, sleep = ms => new Promise(r => setTimeout(r, ms));
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton"); process.exit(2); }
mkdirSync(out, {recursive: true});
let bad = 0; const t0 = Date.now();
const check = (name, cond, info) => { if (!cond) bad++; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${!cond && info !== undefined ? "  · " + JSON.stringify(info).slice(0, 600) : ""}`); return !!cond; };
const browser = await pw[engine].launch(), eyeB = engine === "chromium" ? browser : await pw.chromium.launch();
const ctx = await browser.newContext(ipad ? {viewport: {width: 1024, height: 768}, isMobile: true, hasTouch: true, userAgent: "Mozilla/5.0 (iPad; CPU OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"} : {viewport: phone ? {width: 390, height: 844} : {width: 1440, height: 900}, ...(phone ? {isMobile: true, hasTouch: true} : {})});
const p = await ctx.newPage(), errs = [], reqs = [];
p.setDefaultTimeout(9000);
p.on("pageerror", e => /due to access control checks/.test(e) || errs.push(String(e)));      // how WebKit words a request that a reload cut short
p.on("request", r => reqs.push(new URL(r.url()).pathname));
const ev = (f, a) => p.evaluate(f, a), until = (f, ms = 10000) => p.waitForFunction(f, null, {timeout: ms}).then(() => true, () => false);
const F = "#coptopics .flw ", loc = (s, text) => (text ? p.locator(s).filter({hasText: text}) : p.locator(s)).first();
const tap = async (s, text) => { try { await loc(s, text)[phone || ipad ? "tap" : "click"](); await sleep(250); return true; } catch (e) { console.log("      no tap on " + s + " " + (text || "") + ": " + String(e.message).split("\n")[0]); return false; } };
const text = s => ev(s => document.querySelector(s)?.innerText || "", s), has = (s, t, ms) => p.waitForFunction(([s, t]) => (document.querySelector(s)?.innerText || "").includes(t), [s, t], {timeout: ms || 10000}).then(() => true, () => false);
const shot = n => p.screenshot({path: `${out}/${n}-${kind}-${engine}.png`});
const boot = async () => { await p.goto(`${base}/?t=${TOK}`); await until(`typeof booted !== "undefined" && booted && !!D.topics`, 30000); };
const cop = () => ev(`COP.open || copToggle(true), 1`).then(() => until(`COP.open && !!COP.items && !COP.loading`, 15000));
const over = () => ev(`(() => { const p = document.querySelector("#coptopics"), r = p.getBoundingClientRect(), w = document.documentElement.scrollWidth; return [...(w > innerWidth ? [["page", w, innerWidth]] : []), ...(r.left < 0 || r.right > innerWidth + 1 || r.bottom > innerHeight + 1 ? [["panel", r.left, r.right, r.bottom, innerHeight]] : []), ...[p, ...p.querySelectorAll(".sc,.tpb,.ft,.fb,.foc,.line")].filter(e => e.offsetParent && e.scrollWidth > e.clientWidth + 1).map(e => [e.className, e.scrollWidth, e.clientWidth])]; })()`);
const fits = async name => { const o = await over(); check(name, !o.length, o); };
// on a phone everything a finger presses in the panel: at least 44 px high (a heading's reach counts)
const small = () => ev(`[...document.querySelectorAll("#coptopics :is(button,input,textarea,.fr)")].map(e => e.closest(".cmp") && !e.matches("button") ? e.closest(".cmp") : e).filter(e => e.offsetParent && (e.getBoundingClientRect().height < 43.5 || e.getBoundingClientRect().width < 43.5)).map(e => [e.className, e.textContent.slice(0, 24), Math.round(e.offsetWidth), Math.round(e.offsetHeight)])`);
const finger = async w => { if (phone || ipad) { const s = await small(); check(`…${w}: everything is at least 44 px for a finger`, !s.length, s); } };
const names = s => ev(s => [...document.querySelectorAll(s)].filter(e => e.offsetParent).map(e => e.innerText.trim()), s);
const point = k => `${F}.fg[data-g="${k}"] `;
const last = b => b.innerText;

// ── iPad, across: the side panel as it comes, dragged as wide as it goes, and full screen ──
if (ipad) {
  try {
    await boot(); await ev(`api("/api/topic", {op: "flow", on: true}).then(() => 1)`); await until(`D.topics.flow != null`);
    for (const [w, h] of [[1024, 768], [1180, 820]]) {
      await p.setViewportSize({width: w, height: h}); await boot(); await cop(); await ev(`setTheme("black"), 1`);
      if (!await ev(`!!document.querySelector("#cop.tpon")`)) await tap("#coptopicsb");
      await has(F, "Core focus");
      const n = () => ev(`[document.querySelector("#coptopics").clientWidth, document.querySelectorAll(".flw .cols>.line").length]`);
      for (const [name, set, least] of [["as it comes", `document.documentElement.style.setProperty("--copw", "420px"), 1`, 0], ["dragged widest", `document.documentElement.style.setProperty("--copw", innerWidth * .6 + "px"), 1`, 2], ["full screen", `$("#copfocus").click(), 1`, 2]]) {
        await ev(set); await sleep(500); const [pw_, c] = await n();
        check(`${w} px, ${name}: ${pw_} px of panel, ${c || 1} column${c > 1 ? "s" : ""}`, least ? c >= least : c === 0, [pw_, c]);
        await fits("…it fits"); await finger(name); await p.screenshot({path: `${out}/ipad-${w}-${name.replace(/ /g, "-")}-${engine}.png`});
      }
      await tap(point("run") + ".tp", "Search latency"); check("…full screen, a topic opens beside the flow", await has("#coptopics .tpn", "Waits for") && await ev(`!!document.querySelector("#coptopics .flw").offsetParent`)); await fits("…both fit"); await finger("both");
      await tap("#coptopics [data-back]"); await ev(`$("#copfocus").click(), 1`); await sleep(300);
    }
    check("no error on the page", !errs.length, errs);
  } catch (e) { bad++; console.log("FAIL  the run itself: " + String(e?.stack || e).slice(0, 700)); await shot("stopped").catch(() => {}); }
  await browser.close(); await eyeB.close().catch(() => {}); process.exit(bad ? 1 : 0);
}
try {
  // ── off: as it was ──
  await boot(); await cop(); await ev(`setTheme("black"), 1`);
  check("off: the button says Topics, and nothing of the flow loads", await text("#coptopicsb") === "Topics" && !reqs.some(r => /flow/.test(r)), reqs.filter(r => /flow/.test(r)));
  await tap("#coptopicsb"); check("…and Topics is the list", await has("#coptopics .tpb", "Search latency") && !await ev(`!!document.querySelector(".flw")`)); await shot("before-list");

  // ── on, filmed: the black theme never shows white ──
  const frames = []; await p.screencast.start({onFrame: f => { frames.push(f.data); }, size: phone ? {width: 390, height: 844} : {width: 1440, height: 900}, quality: 70});
  check("the switch is at the end of the list", await tap("#coptopics [data-flowon]", "Show the flow") && await has(F, "Core focus, 3 of 5"), await text("#coptopics"));
  await sleep(500); await p.screencast.stop();
  const eye = await (await eyeB.newContext()).newPage(), white = [];
  for (const d of frames) white.push(await eye.evaluate(async d => { const i = await createImageBitmap(await (await fetch("data:image/jpeg;base64," + d)).blob()), c = new OffscreenCanvas(i.width, i.height), x = c.getContext("2d"); x.drawImage(i, 0, 0); const a = x.getImageData(0, 0, i.width, i.height).data; let w = 0; for (let j = 0; j < a.length; j += 16) if (a[j] > 235 && a[j + 1] > 235 && a[j + 2] > 235) w++; return w * 16 / a.length; }, d.toString("base64")));
  check(`no white flash while it loads (${frames.length} frames, at most ${(Math.max(0, ...white) * 100).toFixed(1)}% white)`, frames.length && Math.max(...white) < .06, white.map(w => +w.toFixed(3)));
  check("the button says Flow, with how many are new", await until(`/^Flow · \\d+$/.test(document.querySelector("#coptopicsb").textContent)`), await text("#coptopicsb"));

  // ── what is on it ──
  const gates = (await names(F + ".fh h3"));
  check("the line: you, finished, what has to happen, in order, then the small ones that wait, and running last", JSON.stringify(gates.slice(0, 3)) === '["You","Finished","Release 4"]' && gates.length === 8 && JSON.stringify(gates.slice(-3)) === `["legal's answer","Waiting","Running"]`, gates);
  check("the release says when, and that its time moved", (await text(point("topic:k1"))).includes("about ") && (await text(point("topic:k1"))).includes("It was 10:00"), await text(point("topic:k1")));
  check("three show behind it, the rest is a count", (await names(point("topic:k1") + ".tp")).length === 3 && (await text(point("topic:k1"))).includes("3 more, no change"), await text(point("topic:k1")));
  check("core focus: one line each, what needs you first", /^Newsletter sign-up/.test((await names(F + ".fr"))[0]) && (await names(F + ".fr"))[0].includes("needs you") && (await names(F + ".fr")).length === 3, await names(F + ".fr"));
  check("a personal topic is nowhere on it", !(await text(F)).includes("Exam prep"));
  check("news shows its line, the rest what is going on", (await text(point("run"))).includes("Holds at 240 ms on the new index.") && (await text(point("done"))).includes("No rollback"), await text(point("run")));
  // ── whatever they asked for is on it ──
  const req = i => `${F}.tp[data-id="ask:${i}"]`, one = i => ev(s => { const e = document.querySelector(s); return e && {h: e.offsetHeight, lines: e.querySelectorAll("p").length, small: e.matches(".fsm"), t: e.innerText, bg: getComputedStyle(e).backgroundColor}; }, req(i));
  const a4 = await one("a4"), a6 = await one("a6"), a5 = await one("a5");
  check("a small request is one line: its words, what it waits for, who has it", a4?.small && !a4.lines && a4.h <= (phone ? 46 : 34) && /ask the host about the second IP/.test(a4.t) && /until the host replies · Main/.test(a4.t), a4);
  check("one that needs you is a card, among what needs you", a6 && !a6.small && a6.lines === 1 && await ev(s => !!document.querySelector(s).closest('[data-g="you"]'), req("a6")), a6);
  check("a finished one is marked new", a5?.small && /done/.test(a5.t) && await ev(s => document.querySelector(s).matches('.new') && !!document.querySelector(s).closest('[data-g="done"]'), req("a5")), a5);
  check("what a copilot filed, a go-ahead, and one its topic stands for are not lines of their own", !(await one("a8")) && !(await one("a9")) && !(await one("a7")) && !(await one("a11")));
  await tap(point("run") + "[data-fold]"); check("the old ones are all there: none left by the clock", (await one("a1"))?.small && (await one("a2"))?.small && (await one("a17"))?.small, await names(point("run") + ".tp"));
  await tap(req("a1")); const a1 = await one("a1"); check("pressed, it opens to the whole of it", !a1.small && a1.t.includes("I will forget") && a1.t.includes("Raw port 9100") && a1.t.includes("You asked") && await ev(s => document.querySelector(s).getAttribute("aria-expanded") === "true", req("a1")), a1);
  await fits("...inside the panel"); await shot("request"); await tap(req("a1")); check("...and closes", (await one("a1")).small);
  check("7 days waiting for you: keep or drop", (await text(point("you"))).includes("Still want it?"));
  const clash = await ev(`(() => { const out = new Set(), els = [...document.querySelectorAll(".flw, .flw *")], walk = rs => { for (const r of rs) { if (r.cssRules?.length && !r.selectorText) walk(r.cssRules); const q = r.selectorText; if (!q || /flw|#coptopics/.test(q)) continue;
    for (const e of els) for (const c of e.classList) if (new RegExp("\\\\." + c + "(?![\\\\w-])").test(q) && e.matches(q)) out.add(c + ": " + q.slice(0, 60)); } }; for (const s of document.styleSheets) walk(s.cssRules); return [...out]; })()`);
  check("no style of the rest of the page reaches into the flow by a shared class name", !clash.length, clash);
  await fits("it fits, nothing sideways"); await finger("the flow"); await shot("flow");

  // ── a focus line scrolls the flow, and only the flow ──
  await ev(`(() => { window.S0 = () => [scrollY, document.body.scrollTop, ...(() => { const a = []; for (let e = document.querySelector("#coptopics .flw .sc").parentElement; e; e = e.parentElement) a.push(e.scrollTop); return a; })()].join(); })(), 1`);
  const s0 = await ev(`S0()`);
  await tap(F + ".fr", "Release 4");
  check("a focus line goes to its place, and only the flow scrolls", await ev(`S0()`) === s0 && await ev(`(() => { const r = document.activeElement.getBoundingClientRect(), b = document.querySelector("#coptopics .flw .sc").getBoundingClientRect(); return document.activeElement.matches(".fh") && r.top >= b.top - 1 && r.bottom <= b.bottom + 1; })()`), [s0, await ev(`S0()`), await ev(`document.activeElement.outerHTML.slice(0, 90)`)]);
  await tap(point("topic:k1") + "[data-fold]"); check("the count opens to all of them, the request that waits for it too", (await names(point("topic:k1") + ".tp")).length === 6 && (await one("a10"))?.small, await names(point("topic:k1") + ".tp"));

  // ── quiet, said once, left ──
  await tap(F + '.fold[data-fold="quiet"]'); check("quiet: dimmed, with the day it leaves", await has(F, "Glossary pages") && /leaves \d|leaves \w+ \d/.test(await text(F)), (await text(F)).slice(-500));
  await tap(F + '.fold[data-fold="said"]'); check("said once: there, not a topic yet", await has(F, "Make a podcast"));
  await tap(F + '.fold[data-fold="gone"]'); check("left: why, and Bring back", await has(F, "No news or word from you since") && await tap(F + '.in [data-still="k13"]') && await has(F + ".say", "Old importer stays.") && (await names(point("run") + ".tp")).length >= 3, await text(F + ".say"));
  await finger("the folds"); await tap(F + '.fold[data-fold="said"]'); await tap(F + '.fold[data-fold="quiet"]');
  await tap(F + "[data-hush]");

  // ── core focus by a tap and by a sentence ──
  await tap(F + "[data-edit]"); await finger("while choosing"); await shot("choose");
  check("a tap puts a topic in core focus", await tap(F + '.tp[data-id="k17"]') && await has(F + ".say", "Load test is core focus.") && await has(F, "Core focus, 4 of 5"), await text(F + ".say"));
  check("Undo takes it out again", await tap(F + "[data-undo]") && await has(F, "Core focus, 3 of 5")); await tap(F + "[data-edit]");
  const say = async s => { await loc(F + "input").fill(s); return tap(F + "[data-tell]"); };
  check("a sentence does it too", await say("load test is my main focus") && await has(F + ".say", "Load test is core focus.") && await has(F, "Core focus, 4 of 5"), await text(F + ".say"));
  await say("load test is not my focus"); check("…and takes it out", await has(F, "Core focus, 3 of 5"));
  // a button held down while news comes in and changes what is around it: the press still counts, and the news shows after it
  const focus = on => ev(on => api("/api/topic", {op: "focus", id: "k17", on}).then(() => 1), on);
  await loc(F + "[data-edit]").scrollIntoViewIfNeeded(); const eb = await loc(F + "[data-edit]").boundingBox();
  await p.mouse.move(eb.x + eb.width / 2, eb.y + eb.height / 2); await p.mouse.down(); await focus(true); await sleep(2500);
  const during = await text(F + ".foc"); await p.mouse.up();
  check("a press counts though news came in under it", await until(`document.querySelector("#coptopics .flw [data-edit]").getAttribute("aria-pressed") === "true"`, 3000), during);
  check("…and the news shows right after", during.includes("3 of 5") && await has(F, "Core focus, 4 of 5", 3000), during);
  await tap(F + "[data-edit]"); await focus(false); await has(F, "Core focus, 3 of 5");
  const reply = "Search is the slow part. [[t:k3]] It is at 240 ms.";
  check("anything else goes to the copilot, and its answer shows there", await say(`why is it slow? [text:${Buffer.from(reply).toString("base64")}]`) && await has(F + ".say", "Search is the slow part.", 25000) && !(await text(F + ".say")).includes("[["), await text(F + ".say"));
  await until(`!!document.querySelector("#coptopics [data-chat]")`, 10000); await finger("the answer"); await tap(F + "[data-hush]");

  // ── search ──
  await loc(F + "input").fill("ab testing"); await tap(F + "[data-find]");
  check("search finds your own words and where they went", await has(F, "what happened to that ab testing thing") && (await text(F)).includes("Onboarding A/B test"), (await text(F)).slice(0, 300));
  await finger("the search"); await shot("search"); await tap(F + "[data-find]");
  await loc(F + "input").fill("video"); await tap(F + "[data-find]"); check("…also what never became a topic", await has(F, "never became a topic")); await tap(F + "[data-find]");
  await loc(F + "input").fill("raw port printer"); await tap(F + "[data-find]"); check("search reads the notes on a request", await has(F, "Raw port 9100 answers.") && (await text(F)).includes("Show in the flow"), (await text(F)).slice(0, 300)); await fits("…it fits"); await finger("a found request"); await shot("search-request");
  await tap(F + "[data-go]"); check("…and leads to its place in the flow, open", await ev(s => { const e = document.querySelector(s), r = e?.getBoundingClientRect(), b = document.querySelector("#coptopics .flw .sc").getBoundingClientRect(); return !!e && e.matches(".fop") && document.activeElement === e && r.top >= b.top - 1 && r.bottom <= b.bottom + 1; }, req("a1")), await one("a1")); await tap(req("a1"));
  await loc(F + "input").fill("that label printer gadget"); await tap(F + "[data-find]"); check("half remembered is enough", await has(F, "What you said, 1 found") && (await text(F)).includes("printer label thing")); await tap(F + "[data-find]");

  // ── a topic ──
  const sc0 = await ev(`(() => { const s = document.querySelector("#coptopics .flw .sc"); s.scrollTop = 120; return s.scrollTop; })()`);
  await ev(`document.querySelector('#coptopics .fh[data-id="k1"]').click(), 1`);
  check("a point opens its thread: news, what waits behind it, why it is core focus", await has("#coptopics .tpn", "Behind it: ") && (await text("#coptopics .tpn")).includes("New since you looked: Now 11:00") && (await text("#coptopics .tpn")).includes("baton picked it") && await has("#coptopics .tpb", "eta release?"), await text("#coptopics .tpn"));
  await tap("#coptopics [data-info]");
  const dates = await ev(`[...document.querySelectorAll("#coptopics .tpw small")].map(e => [e.innerText, e.getClientRects().length, Math.round(e.offsetHeight), parseFloat(getComputedStyle(e).fontSize)])`);
  check("decision dates stay on one line", dates.length === 2 && dates.every(d => d[1] <= 1 && d[2] < d[3] * 2), dates);
  await fits("the thread fits"); await finger("the thread"); await shot("topic"); await tap("#coptopics [data-info]");
  await (phone ? ev(`history.back(), 1`) : tap("#coptopics [data-back]")); await sleep(400);
  check("Back returns to the same place in the flow", await ev(`Math.abs(document.querySelector("#coptopics .flw .sc").scrollTop - ${sc0}) < 60 && !document.querySelector("#coptopics .tph").offsetParent`), [sc0, await ev(`document.querySelector("#coptopics .flw .sc").scrollTop`)]);
  check("…and it isn't new any more", await until(`!document.querySelector('#coptopics .fh[data-id="k1"]').matches(".new")`));
  await tap(point("run") + ".tp", "Billing export"); await tap('#coptopics [data-fl="park"]');
  check("Not now takes a topic out, and back to the flow", await has(F + ".say", "Billing export left the flow.") && await until(`!document.querySelector('#coptopics .line .tp[data-id="k19"]')`), await text(F)); await tap(F + "[data-undo]");
  check("Seen clears the marks and the count", await tap(F + "[data-seen]") && await has(F + ".ft", "Nothing new") && await ev(s => !!document.querySelector(s) && !document.querySelector(s).matches(".new"), req("a5")) && await until(`document.querySelector("#coptopicsb").textContent === "Flow"`), await text(F + ".ft"));

  // ── the copilot moves it, live ──
  const act = o => "\n```baton-action\n" + JSON.stringify(o) + "\n```\n";
  await ev(([m]) => fetch("/api/copilot", {method: "POST", headers: BH(), body: JSON.stringify({msg: m})}).then(r => r.text()), [`news? [text:${Buffer.from("[[t:k17]] It passed." + act({do: "topic", id: "k17", wait: "k1", news: "All five runs passed"})).toString("base64")}]`]);
  check("what the copilot says moves a topic while you look", await has(point("topic:k1"), "All five runs passed", 20000), await text(point("topic:k1")));

  // ── wide: columns ──
  if (!phone) {
    await ev(`$("#copfocus").click(), 1`); await sleep(500);
    const cols = () => ev(`(() => { const l = [...document.querySelectorAll("#coptopics .cols>.line")].map(e => Math.round([...e.children].at(-1).getBoundingClientRect().bottom - e.getBoundingClientRect().top)); return {n: l.length, fill: +(Math.min(...l) / Math.max(...l)).toFixed(2), l}; })()`);
    const c = await cols(); check("wide: the line goes on in the next column, and none is left half empty", c.n >= 2 && c.fill > .55, c);
    check("…in the same order", JSON.stringify((await names(F + ".fh h3")).slice(0, 2)) === '["You","Finished"]' || (await names(F + ".fh h3"))[0] === "You", await names(F + ".fh h3"));
    await fits("…it fits"); await shot("wide");
    await tap(point("run") + ".tp", "Search latency"); check("a topic opens beside the flow", await has("#coptopics .tpn", "Waits for") && await ev(`(() => { const r = s => document.querySelector("#coptopics " + s).getBoundingClientRect(), a = r(".flw"), b = r(".tpb"), h = r(".tph"); return a.width > 400 && b.width > 400 && b.left >= a.right - 1 && h.left >= a.right - 1 && Math.abs(h.top - a.top) < 2 && b.height > 200; })()`)); await fits("…and both fit"); await shot("split");
    await tap("#coptopics [data-back]"); await ev(`$("#copfocus").click(), 1`); await sleep(400);
  }

  // ── every theme ──
  for (const t of ["graphite", "midnight", "light", "amber", "black"]) { await ev(t => { setTheme(t); }, t); await sleep(300);     // a card's own colour change takes 120 ms
    const c = await ev(`(() => { const g = s => getComputedStyle(document.querySelector(s)); return [g(".flw").backgroundColor === g("#coptopics .flw .sc").backgroundColor || g(".flw").backgroundColor, g(".flw").backgroundColor !== g(".flw .fr b").color, g(".flw").backgroundColor !== "rgba(0, 0, 0, 0)"]; })()`);
    check(`${t}: its own colours`, c[1] && c[2], c);
    // every piece of text on the background it stands on, and a card's also on the hovered card: 4.5 to 1
    const faint = await ev(`(() => { const x = new OffscreenCanvas(1, 1).getContext("2d", {willReadFrequently: true}), px = c => { x.clearRect(0, 0, 1, 1); x.fillStyle = c; x.fillRect(0, 0, 1, 1); return [...x.getImageData(0, 0, 1, 1).data]; };
      const lum = c => { const f = v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); }, out = {}, root = document.querySelector(".flw");
      const ratio = (a, b) => { const [h, l] = [lum(px(a)), lum(px(b))].sort((m, n) => n - m); return (h + .05) / (l + .05); }, hover = getComputedStyle(document.documentElement).getPropertyValue("--hover"); let n = 0;
      for (const e of root.querySelectorAll("*")) { if (!e.offsetParent || ![...e.childNodes].some(k => k.nodeType === 3 && k.data.trim())) continue; n++;
        let b = e; while (px(getComputedStyle(b).backgroundColor)[3] < 255) b = b.parentElement; const col = getComputedStyle(e).color, bgs = [getComputedStyle(b).backgroundColor, ...(e.closest(".tp,.fr,.fold") ? [hover] : [])];
        for (const g of bgs) { const r = ratio(col, g); if (r < 4.5) out[(e.className || e.tagName) + " in " + (e.parentElement.className || e.parentElement.tagName)] = +r.toFixed(2); } }
      return n > 20 ? out : {measured: n}; })()`);
    check(`${t}: all text reads at 4.5 to 1 or better`, !Object.keys(faint).length, faint); if (t === "light") await shot("light"); }

  // ── the list is still there ──
  check("all topics as a list, one tap further", await tap(F + "[data-list]") && await has("#coptopics .tpb", "Not filed") && await has("#coptopics .tpb", "Use the list instead")); await tap("#coptopics [data-flow]"); check("…and back", await has(F, "Core focus"));
  await tap("#copchat"); check("Chat is one tap away", await ev(`!!document.querySelector("#coplog").offsetParent`));

  // ── away: it opens by itself ──
  const away = h => ev(h => fetch("/api/topic", {method: "POST", headers: BH(), body: JSON.stringify({op: "testaway", h})}).then(r => r.json()), h);
  check("(the test can pretend an absence)", (await away(12)).ok);
  await ev(`localStorage.setItem("baton.cop", "false"), 1`); await boot();
  if (phone && engine === "webkit") {      // this WebKit downloads the page again at each load, which is the line's case (below): here, back to a page left open
    await until(`!!document.querySelector("#flowback")`); await away(12); await ev(`performance.now = () => 7e4, backT = 0, flowBack(), 1`); }
  check("back after 12 h: the flow is open by itself", await has(F + ".ft", "You were away 12 h", 15000), await text("#cop"));
  console.log("      loaded for it: " + await ev(`Math.round(performance.getEntriesByType("resource").filter(r => /page\\/(flow|topics)|api\\/(flow|topic)/.test(r.name)).reduce((s, r) => s + (r.transferSize || r.encodedBodySize), 0) / 1024)`) + " KB, on top of the page"); await shot("back");
  check("…with nothing to type into popping up", await ev(`!document.activeElement.matches("textarea,input")`)); await tap("#copchat"); check("…and the chat one tap away", await ev(`!!document.querySelector("#coplog").offsetParent`));
  if (phone) {             // the same on a phone that has nothing stored: the flow's files wait for a tap
    await away(12); const c2 = await browser.newContext({viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true}), q = await c2.newPage(), got = []; q.on("request", r => got.push(r.url()));
    await q.goto(`${base}/?t=${TOK}`); const line = await q.waitForFunction(`document.querySelector("#flowback")?.innerText`, null, {timeout: 20000}).then(h => h.jsonValue(), () => "");
    check("nothing stored on the phone: a line says so, and the flow's files are not loaded", line === "You were away 12 h. Open the flow" && !got.some(u => /page\/(flow|topics)|api\/flow/.test(u)), [line, got.filter(u => /flow|topics/.test(u))]);
    const r = await q.evaluate(`(() => { const r = document.querySelector("#flowback").getBoundingClientRect(); return [r.height, r.left, r.right]; })()`); check("…big enough for a finger, inside the screen", r[0] >= 43.5 && r[1] >= 0 && r[2] <= 390, r);
    await q.screenshot({path: `${out}/cold-phone-${engine}.png`}); await q.tap("#flowback");
    check("…one tap opens it, and the line goes", await q.waitForFunction(`document.querySelector("#coptopics .flw .ft")?.innerText.includes("You were away 12 h") && !document.querySelector("#flowback")`, null, {timeout: 15000}).then(() => true, () => false)); await c2.close();
  }
  await boot(); await sleep(2500); check("only once", !await ev(`!!document.querySelector("#cop.tpon")`));
  await away(2); await boot(); await sleep(2500); check("2 hours away: it doesn't", !await ev(`!!document.querySelector("#cop.tpon")`));
  await cop(); await away(12); await ev(`(() => { const t = document.querySelector("#copin"); t.focus(); t.value = "half a sentence"; backT = 0; flowBack(); })(), 1`); await sleep(1500);
  check("never over something being written", !await ev(`!!document.querySelector("#cop.tpon")`)); await ev(`document.querySelector("#copin").value = "", document.activeElement.blur(), 1`);
  await tap("#coptopicsb"); await tap(F + "[data-list]"); await tap("#coptopics [data-flowon]", "Use the list instead");
  check("switched off: the list again, and the button", await until(`document.querySelector("#coptopicsb").textContent === "Topics"`) && await has("#coptopics .tpb", "Search latency"), await text("#coptopicsb"));
  await away(12); await boot(); await sleep(2500); check("…and it never opens by itself", !await ev(`!!document.querySelector("#cop.tpon")`));
  check("no error on the page", !errs.length, errs);
} catch (e) { bad++; console.log("FAIL  the run itself: " + String(e?.stack || e).slice(0, 700)); await shot("stopped").catch(() => {}); }
console.log(`      ${Math.round((Date.now() - t0) / 1000)} s`); await browser.close(); await eyeB.close().catch(() => {});
process.exit(bad ? 1 : 0);
