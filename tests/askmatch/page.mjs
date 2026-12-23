// own-words answers in a real browser, against a TEST instance only (never :7461/:7465/:7471 or live).
//   CFG='{"I":[..],"ask":pane}' BATON_TEST_TOKEN=.. node tests/askmatch/page.mjs http://<host>:<test port>
// Started by tests/askmatch/page.sh (seeded by tests/askmatch/seed.py).
import {launch, checker, sleep, b64} from "../tray/lib.mjs";
const base = process.argv[2], cfg = JSON.parse(process.env.CFG || "{}");
const {check, ok} = checker();
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 1440, height: 900, tag: "askmatch"});
const {ev, until, shot} = b;
const Q = JSON.stringify;
const ids = {};
const item = (q, box) => `${box} .deci[data-id="${ids[q]}"]`;
// type like a keyboard: one character per input event (inputType insertText)
const type = (sel, text) => ev(`(() => { const t = document.querySelector(${Q(sel)}); if (!t) return false; t.focus(); t.value = "";
  for (const ch of ${Q(text)}) { t.value += ch; t.dispatchEvent(new InputEvent("input", {inputType: "insertText", data: ch, bubbles: true})); } return true; })()`);
// baton's own dictation: the words land at once, with a plain input event (bin/voice/voice.js insertAt)
const dictate = (sel, text) => ev(`(() => { const t = document.querySelector(${Q(sel)}); if (!t) return false; t.focus(); t.value = "";
  t.setRangeText(${Q(text)}, 0, 0, "end"); t.dispatchEvent(new Event("input", {bubbles: true})); return true; })()`);
// click → the confirm block painted: ms from the click to the first frame that shows it
const timeTo = (btn, want) => ev(`new Promise(res => { const x = document.querySelector(${Q(btn)}); if (!x) return res(-1); const t0 = performance.now();
  x.click(); const vis = () => { const e = document.querySelector(${Q(want)}); if (!e) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const step = () => vis() ? res(performance.now() - t0) : performance.now() - t0 > 2000 ? res(9999) : requestAnimationFrame(step); requestAnimationFrame(step); })`);
const text = sel => ev(`document.querySelector(${Q(sel)})?.textContent.replace(/\\s+/g, " ").trim() || ""`);
const calls = () => ev(`window.__q.slice()`);
const spy = () => ev(`(() => { window.__q = []; window.__log = []; const o = api; api = (u, body) => { if (u === "/api/copilot/question") window.__q.push(body);
  if (u === "/api/copilot/log") window.__log.push(body.ev + ":" + (body.card?.q || "")); return o(u, body); }; return 1; })()`);
const said = "Right? Uh yeah, we can probably cut. uh subs can remain off They will be turned on when the redesign is actually. live together so like it will feel like a bigger update. even though there's like other uh reasons";
try {
  await b.goto();
  await ev(`(WAIT.open = true), localStorage.setItem("baton.waitopen", "true"), copToggle(true), 1`);
  await until(`document.querySelectorAll("#copdec .deci").length >= 12`, 20000, 100);
  for (const i of (await ev(`fetch("/api/decisions").then(r => r.json())`)).items) if (i.kind === "question") ids[i.q] = i.id;
  check("seeded asks in the tray (qa, qb, qd, qe, q2)", ["qa", "qb", "qd", "qe", "q2"].every(q => ids[q]), ids);
  await spy();
  const D = "#copdec";

  // 1. desktop, typed: the q89 words name "Cut now, subs off" → Run "<option>"? in place, under 100 ms, nothing sent yet
  await type(item("qa", D) + " [data-dec-txt]", said);
  const t1 = await timeTo(item("qa", D) + ' [data-dec="send"]', item("qa", D) + " .aqc");
  console.log(`   desktop: Send → confirm ${t1.toFixed(1)} ms`);
  check("desktop: the confirm shows within 100 ms of Send", t1 >= 0 && t1 < 100, t1);
  check("desktop: it asks Run “Cut now, subs off”?", /Run “Cut now, subs off”\?/.test(await text(item("qa", D) + " .aqc")), await text(item("qa", D) + " .aqc"));
  check("desktop: Run / Just send my text / Edit", (await ev(`[...document.querySelectorAll(${Q(item("qa", D) + " .aqc button")})].map(x => x.textContent.trim()).join("|")`)) === "Run|Just send my text|Edit");
  check("desktop: nothing was sent before the tap", (await calls()).length === 0, await calls());
  check("desktop: typed text is not marked dictated", !(await text(item("qa", D) + " .aqc")).includes("dictated"));
  await shot("desktop-confirm");
  await sleep(1200);                                       // a poll and redraw in between: the confirm stays
  check("desktop: the confirm survives a redraw", !!(await ev(`!!document.querySelector(${Q(item("qa", D) + " .aqc")})`)));
  // Edit: back to the box with the words
  await ev(`document.querySelector(${Q(item("qa", D) + ' [data-aqc="edit"]')}).click(), 1`);
  check("desktop: Edit puts the words back in the box", (await until(`document.querySelector(${Q(item("qa", D) + " [data-dec-txt]")})?.value === ${Q(said)}`, 3000, 30)) === true);
  check("desktop: …and still nothing sent", (await calls()).length === 0);
  // Send again → confirm → Run: the option is picked, with the words passed on
  await timeTo(item("qa", D) + ' [data-dec="send"]', item("qa", D) + " .aqc");
  await sleep(600);                                       // past the double-tap hold on Send
  await ev(`document.querySelector(${Q(item("qa", D) + ' [data-aqc="run"]')}).click(), 1`);
  await until(`window.__q.length >= 1`, 8000, 50);
  const c1 = (await calls())[0] || {};
  check("desktop: Run answers with the option (its cards run)", c1.op === "answer" && c1.text === "Cut now, subs off", c1);
  check("desktop: qa leaves the tray", await until(`!document.querySelector(${Q(item("qa", D))})`, 8000, 50));

  // 2. desktop, typed: "Just send my text" sends the words, no option
  await type(item("qb", D) + " [data-dec-txt]", "yeah merge it now, squash first");
  await timeTo(item("qb", D) + ' [data-dec="send"]', item("qb", D) + " .aqc");
  check("desktop: qb asks Run “Merge #12 now”?", /Run “Merge #12 now”\?/.test(await text(item("qb", D) + " .aqc")), await text(item("qb", D) + " .aqc"));
  await sleep(600);                                       // past the double-tap hold on Send
  await ev(`document.querySelector(${Q(item("qb", D) + ' [data-aqc="text"]')}).click(), 1`);
  await until(`window.__q.length >= 2`, 8000, 50);
  const c2 = (await calls())[1] || {};
  check("desktop: Just send my text answers in the owner's words, no pick", c2.op === "answer" && c2.text === "yeah merge it now, squash first" && !c2.pick, c2);

  // 3. desktop: the chat's own ask (a fresh reply, its option cards on this page). Typed words that name no option go
  // at once, as before; the cards the page drops are logged "supersede", never "dismiss"
  const I3 = cfg.I?.[2] || "";
  const ask = {do: "ask", id: "ql", title: "Cut the local release?", options: ["Cut now, subs off", "Wait for the redesign"], recommend: "Cut now, subs off", to: I3,
    cards: [{do: "send", to: I3, text: "QCARD local cut", for: "Cut now, subs off", why: "local cut"}, {do: "send", to: I3, text: "QCARD local wait", for: "Wait for the redesign", why: "local wait"}]};
  await ev(`copSend(${Q("[sflow:" + b64([ask]) + "]")}), 1`);
  const lid = await until(`(decItems().find(x => x.q === "ql" && x.kind === "question") || {}).id`, 20000, 100);
  check("desktop: the chat's ask reaches the tray", !!lid, lid);
  const L = `${D} .deci[data-id="${lid}"]`;
  await type(L + " [data-dec-txt], " + L + " [data-qtxt]", "let us talk about it tomorrow morning");
  const n0 = (await calls()).length;
  await ev(`(document.querySelector(${Q(L + ' [data-dec="send"]')}) || document.querySelector(${Q(L + " [data-qsend]")})).click(), 1`);
  check("desktop: typed words that name no option go at once (no confirm)", await until(`window.__q.length > ${n0}`, 8000, 50) && !(await ev(`!!document.querySelector(${Q(L + " .aqc")})`)));
  const c5 = (await calls())[n0] || {};
  check("desktop: …as the owner's words", c5.op === "answer" && c5.text === "let us talk about it tomorrow morning" && !c5.pick, c5);
  const logs = await until(`window.__log.filter(x => x.endsWith(":ql")).length >= 2 && window.__log.filter(x => x.endsWith(":ql"))`, 8000, 50);
  check("desktop: the page logs its dropped option cards as supersede, never dismiss", Array.isArray(logs) && logs.every(x => x === "supersede:ql"), logs);

  // 3b. a CLICK on an option always runs that option's cards, whatever the free-text box holds (2026-12-16 q102-q104:
  // the server superseded a click's cards, so the page's run of them was refused). The chat's own ask (its cards on
  // this page, run by the page) and an ask shown from its record (qe: the server runs its cards)
  const askk = {do: "ask", id: "qk", title: "Template OK?", options: ["Template OK", "Changes needed"], to: I3,
    cards: [{do: "send", to: I3, text: "QCARD click local ok", for: "Template OK", why: "click ok"}, {do: "send", to: I3, text: "QCARD click local changes", for: "Changes needed", why: "click changes"}]};
  await ev(`copSend(${Q("[sflow:" + b64([askk]) + "]")}), 1`);
  // the server's item, not the page's own stand-in for it: that one's id goes when the server's arrives (a race, 2026-12-23)
  const kid = await until(`(decItems().find(x => x.q === "qk" && x.kind === "question" && !x.local) || {}).id`, 20000, 100);
  check("desktop: the chat's ask qk reaches the tray", !!kid, kid);
  for (const [k, q, words] of [[kid, "qk", "Changes needed: tighten the hero, I think the template is"], [ids.qe, "qe", "Template OK but uh"]]) {
    const K = `${D} .deci[data-id="${k}"]`;
    check(`desktop: ${q}'s box takes the words`, await type(K + " [data-dec-txt], " + K + " [data-qtxt]", words));               // words left in the box (dictation, a draft) …
    await sleep(600); const n1 = (await calls()).length;
    await ev(`(document.querySelector(${Q(K + ' [data-dec="answer"][data-o="0"]')}) || document.querySelector(${Q(K + ' [data-qo="0"]')})).click(), 1`);   // … then a click on "Template OK"
    await until(`window.__q.length > ${n1}`, 8000, 50);
    const c = (await calls())[n1] || {};
    check(`desktop: a click on ${q} with words in the box answers with the option (pick, words false)`,
      c.op === "answer" && c.text === "Template OK" && c.pick === "Template OK" && c.words === false, c);
    check(`desktop: no confirm for ${q}'s click`, !(await ev(`!!document.querySelector(${Q(K + " .aqc")})`)));
  }
  const kl = await until(`window.__log.filter(x => x.endsWith(":qk")).length >= 2 && window.__log.filter(x => x.endsWith(":qk"))`, 8000, 50);
  check("desktop: qk's clicked card is approved, the other dismissed, none superseded", Array.isArray(kl) && kl.includes("approve:qk") && kl.includes("dismiss:qk") && !kl.includes("supersede:qk"), kl);

  // 4. phone, 390 px: dictated, no match → Send / Edit, under 100 ms; then a typed match → Run
  await b.viewport(390, 844, true); await b.goto(); await spy();
  await until(`!!document.querySelector("#decbtn")`, 15000);
  await ev(`document.querySelector("#decbtn").click(), 1`);
  const P = "#decsheetb";
  await until(`document.querySelectorAll(${Q(P + " .deci")}).length >= 9`, 8000, 50);
  await dictate(item("q2", P) + " [data-dec-txt]", "use the one with the nightly quota, I think that's the newer account");
  const t2 = await timeTo(item("q2", P) + ' [data-dec="send"]', item("q2", P) + " .aqc");
  console.log(`   phone: Send → dictation confirm ${t2.toFixed(1)} ms`);
  check("phone: a dictated answer shows a confirm within 100 ms", t2 >= 0 && t2 < 100, t2);
  const t2s = await text(item("q2", P) + " .aqc");
  check("phone: it shows the words, marked dictated, 'Send this as your answer?'", /nightly quota/.test(t2s) && /dictated/.test(t2s) && /Send this as your answer\?/.test(t2s), t2s);
  check("phone: Send / Edit, no Run", (await ev(`[...document.querySelectorAll(${Q(item("q2", P) + " .aqc button")})].map(x => x.textContent.trim()).join("|")`)) === "Send|Edit");
  check("phone: the confirm fits 390 px", await ev(`(() => { const r = document.querySelector(${Q(item("q2", P) + " .aqc")}).getBoundingClientRect(); return r.left >= 0 && r.right <= 390.5; })()`));
  check("phone: the buttons are tappable (≥ 32 px high)", await ev(`[...document.querySelectorAll(${Q(item("q2", P) + " .aqc .btn")})].every(x => x.getBoundingClientRect().height >= 31.5)`));
  check("phone: nothing sent before the tap", (await calls()).length === 0);
  await shot("phone-dictated");
  await sleep(600);                                       // past the double-tap hold on Send
  await ev(`document.querySelector(${Q(item("q2", P) + ' [data-aqc="text"]')}).click(), 1`);
  await until(`window.__q.length >= 1`, 8000, 50);
  const c3 = (await calls())[0] || {};
  check("phone: one tap sends the dictated words", c3.op === "answer" && /nightly quota/.test(c3.text || "") && !c3.pick, c3);

  await type(item("qd", P) + " [data-dec-txt]", "yeah ship it");
  const t3 = await timeTo(item("qd", P) + ' [data-dec="send"]', item("qd", P) + " .aqc");
  console.log(`   phone: Send → confirm ${t3.toFixed(1)} ms`);
  check("phone: a typed match shows Run “Ship it”? within 100 ms", t3 >= 0 && t3 < 100 && /Run “Ship it”\?/.test(await text(item("qd", P) + " .aqc")), [t3, await text(item("qd", P) + " .aqc")]);
  check("phone: the match confirm fits 390 px", await ev(`(() => { const r = document.querySelector(${Q(item("qd", P) + " .aqc")}).getBoundingClientRect(); return r.left >= 0 && r.right <= 390.5; })()`));
  await shot("phone-confirm");
  await sleep(600);                                       // past the double-tap hold on Send
  await ev(`document.querySelector(${Q(item("qd", P) + ' [data-aqc="run"]')}).click(), 1`);
  await until(`window.__q.length >= 2`, 8000, 50);
  const c4 = (await calls())[1] || {};
  check("phone: Run answers with the option", c4.op === "answer" && c4.text === "Ship it", c4);
  await sleep(1500);
} catch (e) { check("no exception: " + e.message, false); }
b.close();
console.log(ok() ? "\nall passed" : "\nsome failed");
process.exit(ok() ? 0 : 1);
