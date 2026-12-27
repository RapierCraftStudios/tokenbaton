// Topics on the page, on a TEST baton seeded by seed.py. Run by e2e.sh:
//   BATON_TEST_TOKEN=.. node tests/topics/page.mjs <base url> <desktop|phone>
import {launch, sleep, checker} from "../tray/lib.mjs";
const [base, kind] = process.argv.slice(2), TOK = process.env.BATON_TEST_TOKEN, phone = kind === "phone";
const {check, ok} = checker(); let B;
const end = code => { B?.close(); process.exit(code); };
for (const ev of ["uncaughtException", "unhandledRejection"]) process.on(ev, e => { console.log("FAIL  " + (e?.stack || e)); end(1); });
B = await launch(base, TOK, {width: phone ? 390 : 1440, height: phone ? 844 : 900, mobile: phone, tag: "topics"});
const errs = []; B.onEvent(j => { if (j.method === "Runtime.exceptionThrown") errs.push(j.params.exceptionDetails.exception?.description || j.params.exceptionDetails.text); });
const {userAgent} = await B.cdp("Browser.getVersion"); await B.cdp("Emulation.setUserAgentOverride", {userAgent: userAgent.replace("Headless", "")});
if (phone) await B.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
const blk = o => "\n```baton-action\n" + JSON.stringify(o) + "\n```\n";
const say = (msg, text) => B.ev(`copSend(${JSON.stringify(`${msg} [text:${Buffer.from(text).toString("base64")}]`)}), 1`);
const log = () => B.ev(`document.getElementById("coplog").innerText`);
const wakes = async () => { await B.ev(`localStorage.setItem("baton.autoseen", "1"), 1`); await open(); await B.ev(`AUTO.seq = 1, AUTO.known = null, copAutoSync(true).then(() => 1)`); await B.until(`COP.items.filter(i => i.k === "wake").length >= 3`, 15000); };    // the page has seen none of the seeded updates; asked again once the history is in, which replaces what came before it
const open = async () => { await B.goto(); await B.until(`booted`, 30000); await B.ev(`COP.open || copToggle(true), 1`); await B.until(`COP.open && !!COP.items && !COP.loading`, 15000); };
await open();

// ── filing: a reply's markers are never on the page ──
await B.ev(`(() => { window.SEEN = []; const el = document.getElementById("coplog"); new MutationObserver(() => { const t = el.innerText.replace(/\\[text:[^\\]]*\\]?/g, ""); if (/\\[\\[t|\\[\\[$|t:k\\d/.test(t)) SEEN.push(t.slice(-200)); }).observe(el, {childList: true, subtree: true, characterData: true}); })(), 1`);
await say("where are we?", "[[t:k1]] The new checkout is on staging.\n\n[[t:k2]]\nSearch is at 240 ms, and [x] marks stay.\n" + blk({do: "ask", id: "q1", title: "Ship the cache tonight?", options: ["Yes", "Tomorrow"], recommend: "Yes"}) + blk({do: "topic", id: "k2", now: "240 ms at the 95th percentile", open: "when the cache ships"}) + "\n[[t:none]] Anything else can wait.");
check("a reply filed under two topics arrives whole", await B.until(`!COP.busy && document.getElementById("coplog").innerText.includes("Anything else can wait.")`, 30000), (await log()).slice(-400));
const t = await log();
check("…with every paragraph, and brackets that are no marker", t.includes("The new checkout is on staging.") && t.includes("Search is at 240 ms, and [x] marks stay."), t.slice(-400));
check("no marker, whole or half, was on the page at any moment", !(await B.ev(`SEEN.length`)), await B.ev(`SEEN.slice(0, 3)`));
check("the brief block makes no card, the question still does", !t.includes("240 ms at the 95th") && await B.until(`decItems().some(x => x.kind === "question" && /Ship the cache/.test(x.title))`, 15000), await B.ev(`decItems().map(x => [x.kind, x.title])`));
await open();
check("after a reload the reply is there without markers", await B.until(`document.getElementById("coplog").innerText.includes("Search is at 240 ms")`, 15000) && !/\[\[t:/.test((await log()).replace(/\[text:[^\]]*\]/g, "")), (await log()).slice(-300));

// ── the list and a thread ──
const n = p => B.requests.filter(r => r.endsWith(p)).length, Q = s => `document.querySelector(${JSON.stringify(s)})`, V = "#coptopics ";
const tap = async (s, text = "") => {            // a real click or tap on what is really on top there
  const at = `[...document.querySelectorAll(${JSON.stringify(s)})].find(e => e.offsetParent && !e.disabled && (!${JSON.stringify(text)} || e.textContent.includes(${JSON.stringify(text)})))`;
  if (!await B.until(`!!${at}`, 8000)) return false;
  const p = await B.ev(`(() => { const e = ${at}; if (!e) return null; e.scrollIntoView({block: "nearest"}); const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2; return e.contains(document.elementFromPoint(x, y)) ? {x, y} : null; })()`);
  if (!p) return false;
  if (phone) { await B.cdp("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [p]}); await B.cdp("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []}); }
  else for (const type of ["mousePressed", "mouseReleased"]) await B.cdp("Input.dispatchMouseEvent", {type, ...p, button: "left", clickCount: 1});
  await sleep(250); return true;
};
const text = (s = "") => B.ev(`${Q(V + s)}?.innerText || ""`), has = (s, t, ms = 10000) => B.until(`(${Q(V + s)}?.innerText || "").includes(${JSON.stringify(t)})`, ms);
const type = async t => { await B.ev(`${Q(V + "textarea")}.focus(), 1`); await B.cdp("Input.insertText", {text: t}); };
const reply = t => `[text:${Buffer.from(t).toString("base64")}]`;
const fits = () => B.ev(`(() => { const p = ${Q("#coptopics")}, r = p.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth + 1 && r.bottom <= innerHeight && p.scrollWidth <= p.clientWidth && ${Q(V + ".tpb")}.scrollWidth <= ${Q(V + ".tpb")}.clientWidth && document.documentElement.scrollWidth <= innerWidth; })()`);
const big = () => B.ev(`[...document.querySelectorAll("#coptopics button, .roomnav button")].filter(e => e.offsetParent && (e.offsetHeight < 40 || e.offsetWidth < 40)).map(e => [e.textContent.slice(0, 20), e.offsetWidth, e.offsetHeight])`);
check("nothing of Topics loads with the page", !n("/page/topics.js") && !n("/api/topics"));
await B.ev(`${Q("#coplog")}.scrollTop = 0, 1`); await sleep(200);
const chatTop = await B.ev(`[${Q("#coplog")}.scrollTop, COP.stick]`), wide = await B.ev(`${Q("#cop")}.offsetWidth`);
check("Topics opens the list in the chat's place", await tap("#coptopicsb") && await has(".tpb", "Checkout redesign") && !await B.ev(`!!${Q("#coplog")}.offsetParent`), await text());
check("…the panel keeps its width", wide === await B.ev(`${Q("#cop")}.offsetWidth`));
check("what waits on you is first, and says so", /^Search latency/.test(await text(".tpr")) && (await text(".tpr")).includes("waiting on you"), await text(".tpb"));
check("a row has the brief's line, and what is new", (await text(".tpr")).includes("240 ms at the 95th percentile") && (await text(".tpr")).includes("new"), await text(".tpr"));
check("what isn't filed has its own row", (await text(".tpb")).includes("Not filed") && (await text(".tpb")).includes("Anything else can wait."));
check("the list fits", await fits());
if (phone) check("…and everything a finger presses is big enough", !(await big()).length, await big());
await B.shot(`list-${kind}`);
check("a topic opens its thread", await tap(V + ".tpr", "Search latency") && await has(".tpb", "Search is at 240 ms"), await text());
check("…only what is about it", !(await text(".tpb")).includes("on staging") && (await text(".tpb")).includes("where are we?"), await text(".tpb"));
check("…its brief on top", (await text(".tpn")).includes("Now: 240 ms") && (await text(".tpn")).includes("Open: when the cache ships"), await text(".tpn"));
check("…and its question, with the options", (await text(".tpq")).includes("Ship the cache tonight?") && (await text(".tpq")).includes("Tomorrow"), await text(".tpq"));
check("the thread fits", await fits());
if (phone) check("…big enough for a finger", !(await big()).length, await big());
await B.shot(`thread-${kind}`);
await tap(V + "[data-info]"); check("Details has the tracker", await has(".tpd", "tracking started") && (await text(".tpd")).includes("Stop tracking") && await fits(), await text(".tpd"));
await B.shot(`details-${kind}`); await tap(V + "[data-info]");
await type(`and at night? ${reply("At night it is 180 ms.\n\n[[t:k1]] Checkout is unchanged.")}`);
check("what you write is kept if you leave", await tap(V + "[data-back]") && await tap(V + ".tpr", "Search latency") && await B.until(`${Q(V + "textarea")}.value.startsWith("and at night?")`, 5000));
check("sent, it is answered there", await tap(V + "[data-send]") && await has(".tpb", "At night it is 180 ms.", 20000) && await B.ev(`!${Q(V + "textarea")}.value`), await text(".tpb"));
check("…once it is filed, only the part about this topic", await B.until(`!COP.busy && !${Q(V + ".tpb")}.innerText.includes("Checkout is unchanged") && ${Q(V + ".tpb")}.innerText.split("At night it is").length === 2`, 15000), await text(".tpb"));
check("the main chat's own draft is untouched", await B.ev(`!${Q("#copin")}.value`));
check("a question is answered in place", await tap(V + ".tpq button", "Tomorrow") && await has(".tpb", "You decided: Tomorrow", 20000), await text(".tpb"));
await B.until(`!COP.busy`, 20000);
// a message in the wrong place
await tap(V + "[data-back]"); check("Not filed opens", await tap(V + ".tpr", "Not filed") && await has(".tpb", "Anything else can wait."));
const lost = await B.ev(`[...document.querySelectorAll("#coptopics .tpm")].find(e => e.innerText.includes("Anything else can wait.")).dataset.mid`);
check("Move offers the topics", await tap(`${V}[data-move="${lost}"]`) && await B.until(`${Q("#ov")}.innerText.includes("Invoice emails")`, 8000), await B.ev(`${Q("#ov")}?.innerText`));
await tap("#ov [data-to]", "Invoice emails"); check("…and it goes there", await B.until(`!${Q(V + ".tpb")}.innerText.includes("Anything else can wait.")`, 8000), await text(".tpb"));
await tap(V + "[data-back]"); check("…to stay", await tap(V + ".tpr", "Invoice emails") && await has(".tpb", "Anything else can wait."), await text(".tpb"));
// news while it is open
await B.ev(`fetch("/api/copilot", {method: "POST", headers: BH(), body: JSON.stringify({msg: ${JSON.stringify("news? " + reply("[[t:k3]] The invoice template is in review."))}})}).then(r => r.text()), 1`);
check("news shows by itself while the thread is open", await has(".tpb", "The invoice template is in review.", 25000), await text(".tpb"));
// a project's own copilot
const pc = await B.ev(`api("/api/copilot/project", {op: "open", rule: "~/Projects", name: "Garden"}).then(j => { D.copilots = j.copilots; return j.copilot.key; })`);
await B.ev(`fetch("/api/copilot", {method: "POST", headers: BH(), body: JSON.stringify({cop: ${JSON.stringify(pc)}, msg: ${JSON.stringify("track it " + reply("Tracking." + blk({do: "track", id: "k1", title: "Water pump"})))}})}).then(r => r.text())`);
await tap(V + "[data-back]"); check("a project copilot's topic is under its project", await has(".tpb", "Water pump", 20000) && (await text(".tpb")).includes("Garden"), await text(".tpb"));
check("its thread says who it goes to", await tap(V + ".tpr", "Water pump") && await B.until(`${Q(V + ".tpc")}.innerText.includes("Goes to the Garden copilot")`, 8000), await text(".tpc"));
await type(`is it on? ${reply("The pump is on.")}`); await tap(V + "[data-send]");
check("…and is answered there without leaving Main's chat", await has(".tpb", "The pump is on.", 25000) && await B.ev(`COP.cur === "" && !COP.items.some(i => (i.t || "").includes("The pump is on."))`), await text(".tpb"));
await B.until(`!${Q(V + ".tpb")}.innerText.includes("thinking")`, 5000); await sleep(600);
check("…once", (await text(".tpb")).split("The pump is on.").length === 2, await text(".tpb"));
// the copilot's grouping, and yours
await B.ev(`fetch("/api/copilot", {method: "POST", headers: BH(), body: JSON.stringify({msg: ${JSON.stringify("tidy up " + reply("[[t:k3]] Invoices belong to the checkout." + blk({do: "topic", id: "k3", into: "k1"})))}})}).then(r => r.text())`);
await tap(V + "[data-back]"); check("a topic the copilot grouped is inside the other", await B.until(`!!${Q(V + ".tpr")}?.offsetParent && !${Q(V + ".tpb")}.innerText.includes("Invoice emails")`, 15000), await text(".tpb"));
check("…which says so, with Undo", await tap(V + ".tpr", "Checkout redesign") && await has(".tpn", "The copilot put “Invoice emails” in this topic.") && (await text(".tpb")).includes("The invoice template is in review.") && await fits(), await text());
if (phone) check("…big enough for a finger", !(await big()).length, await big());
await B.shot(`grouped-${kind}`);
check("Undo takes it out", await tap(V + "[data-apart]") && await B.until(`!${Q(V + ".tpb")}.innerText.includes("The invoice template is in review.") && !${Q(V + ".tpn")}.innerText.includes("The copilot put")`, 8000), await text());
await tap(V + "[data-info]"); check("Pin", await tap(V + "[data-pin]", "Pin") && await B.until(`${Q(V + "[data-pin]")}.textContent === "Unpin"`, 8000));
await tap(V + "[data-back]"); check("…and the list says so", await has(".tpb", "pinned"), await text(".tpb"));
await tap(V + ".tpr", "Invoice emails"); await tap(V + "[data-info]"); await tap(V + "[data-merge]");
check("Merge into another", await B.until(`${Q("#ov")}.innerText.includes("Checkout redesign")`, 8000) && await tap("#ov [data-to]", "Checkout redesign") && await B.until(`${Q(V + ".tph")}.innerText.includes("Checkout redesign") && ${Q(V + ".tpb")}.innerText.includes("The invoice template is in review.")`, 10000), await text());
await tap(V + "[data-info]"); check("…and out again", await has(".tpd", "Topics in this one") && await fits() && await tap(V + ".tpd [data-apart]") && await B.until(`!${Q(V + ".tpd")}.innerText.includes("Topics in this one")`, 8000), await text(".tpd"));
await tap(V + "[data-info]");

// updates in the chat: whole, then one line each
await tap("#copchat"); await wakes();
check("off by default: an automatic update shows whole", (await log()).includes("Latency holds at 240 ms.") && (await log()).includes("a session finished"), await log());
await tap("#coptopicsb"); check("the switch is in Topics", await tap(V + "[data-short]", "Show one line each") && await has(".tpb", "as one line that opens their topic"), await text(".tpb"));
await tap("#copchat");
const lines = () => B.ev(`[...document.querySelectorAll("#coplog .copup [data-topgo]")].map(b => b.innerText)`);
check("on: a line for each topic", await B.until(`document.querySelectorAll("#coplog .copup [data-topgo]").length === 3`, 10000), await lines());
check("…with its first words, no markup, and the events gone", (await lines())[0] === "Checkout redesign Staging passed its checks." && !(await log()).includes("10:05"), [await lines(), await log()]);
check("a question in an update keeps its label", (await log()).includes("ask: Which colour?"), await log());
check("an update not filed whole still shows whole", (await log()).includes("And the printer is out of paper.") && (await log()).includes("The old page is gone."));
check("each line is one line, inside the panel", await B.ev(`[...document.querySelectorAll("#coplog .copup [data-topgo]")].every(b => b.offsetHeight < 50 && b.getBoundingClientRect().right <= innerWidth) && ${Q("#coplog")}.scrollWidth <= ${Q("#coplog")}.clientWidth`));
if (phone) check("…and big enough for a finger", await B.ev(`[...document.querySelectorAll("#coplog .copup [data-topgo]")].every(b => b.offsetHeight >= 44)`));
await B.ev(`copWakeEvent({t: "start", wake: 99, turn: 99, lines: ["- 10:09 x"], at: now}); copWakeEvent({t: "delta", turn: 99, text: "Half a sen"}); 1`); await sleep(400);
check("one being written says only that", (await log()).includes("an update is being written") && !(await log()).includes("Half a sen"), await log());
await B.ev(`COP.items.splice(COP.items.findIndex(i => i.id === 99), 2), LIVE.a = null, copDraw(), 1`);
await B.ev(`${Q("#coplog .copup [data-topgo]")}.scrollIntoView({block: "center"}), 1`); await B.shot(`short-${kind}`);
const pops = async w => { await B.ev(`$("#notes").innerHTML = "", AUTO.known.delete(${w}), copAutoSync(true)`); return B.ev(`${Q("#notes")}.children.length`); };
check("only what needs you pops up", await pops(5) === 0 && await pops(6) === 1, await B.ev(`${Q("#notes")}.innerText`)); await B.ev(`$("#notes").innerHTML = "", 1`);
check("a line opens its topic", await tap("#coplog .copup [data-topgo]", "Search latency") && await has(".tph", "Search latency") && await has(".tpb", "Latency holds at 240 ms."), await text());
await tap(V + "[data-back]"); check("off again", await tap(V + "[data-short]", "Show them in full") && await has(".tpb", "in the chat in full")); await tap("#copchat");
check("…and whole again", await B.until(`${Q("#coplog")}.innerText.includes("a session finished") && !document.querySelector("#coplog .copup")`, 10000), await log());
await B.ev(`${Q("#coplog")}.scrollTop = 0, 1`); await sleep(200); chatTop[0] = 0;
await tap("#coptopicsb"); await tap(V + ".tpr"); await B.until(`!!${Q(V + ".tpm")}`, 8000);

// back to the chat
if (phone) {
  const back = () => B.ev(`history.back(), 1`).then(() => sleep(400));
  await back(); check("the phone's Back goes to the list", await B.ev(`!!${Q(V + ".tpr")}?.offsetParent`));
  await back(); check("…and then to the chat", await B.ev(`!!${Q("#coplog")}.offsetParent && !${Q("#coptopics")}.offsetParent && COP.open`));
  await tap("#coptopicsb"); await tap(V + ".tpr"); await tap("#copchat"); await sleep(500);
  check("Chat closes both at once, and leaves no step behind", await B.ev(`!!${Q("#coplog")}.offsetParent && !(history.state?.m > 1)`), await B.ev(`history.state`));
} else {
  await B.ev(`${Q(V + "textarea")}.focus(), 1`); const esc = async () => { for (const type of ["keyDown", "keyUp"]) await B.cdp("Input.dispatchKeyEvent", {type, key: "Escape", code: "Escape", windowsVirtualKeyCode: 27}); await sleep(300); };
  await esc(); check("Esc goes to the list", await B.ev(`!!${Q(V + ".tpr")}?.offsetParent && COP.open`));
  await tap("#copchat"); check("Chat goes back to the chat", await B.ev(`!!${Q("#coplog")}.offsetParent && !${Q("#coptopics")}.offsetParent`));
}
check("…where it was", await B.ev(`COP.stick || ${Q("#coplog")}.scrollTop <= ${chatTop[0]} + 40`), [chatTop, await B.ev(`[${Q("#coplog")}.scrollTop, COP.stick]`)]);
check("no marker anywhere in Topics either", !/\[\[t:/.test((await text()).replace(/\[text:[^\]]*\]/g, "")));

// the old views, and Decisions' links
const bar = () => phone ? B.ev(`document.querySelector('#copbar [data-sheet="status"]')?.textContent || ""`) : B.ev(`${Q("#copstat")}.classList.contains("hidden") ? "" : ${Q("#copstat .csbar")}.innerText`);
const barIs = async on => { for (let i = 0; i < 40 && !!await bar() !== on; i++) await sleep(150); return !!await bar() === on; };
check("three trackers, and no Status line for them", await B.ev(`D.trackers.length >= 3`) && !await bar(), await bar());
await tap("#coptopicsb"); check("Topics can bring them back", await tap(V + "[data-old]", "Show them in Status") && await has(".tpb", "Status also shows trackers") && await fits(), await text(".tpb"));
if (phone) check("…big enough for a finger", !(await big()).length, await big());
await tap("#copchat"); check("Status is there", await barIs(true), await bar());
await B.ev(phone ? `bsOpen("status"), 1` : `WAIT.stat || ${Q("#copstat .csbar")}.click(), 1`);
check("…with the trackers", await B.until(`document.querySelectorAll("#coptrack .tk").length >= 3`, 8000)); if (phone) await B.ev(`bsClose(), 1`);
await tap("#coptopicsb"); await tap(V + "[data-old]", "Hide them"); await has(".tpb", "hidden from Status"); await tap("#copchat");
check("hidden again, the strip with it", await barIs(false) && await B.until(`!document.querySelector("#coptrack .tk")`, 5000), await bar());
await say("anything else?", "[[t:k2]] One more.\n" + blk({do: "ask", id: "q5", title: "Keep the old index?", options: ["Keep", "Drop"]}));
check("a question in Decisions names its topic", await B.until(`!COP.busy && decItems().some(x => x.q === "q5" && x.topic?.[1] === "Search latency")`, 25000), await B.ev(`decItems().map(x => [x.id, x.topic])`));
await B.ev(phone ? `decSheet(true), 1` : `WAIT.open || ${Q("#copwait .cwbar")}.click(), 1`); await sleep(300);
const box = phone ? "#decsheetb" : "#copdec", lnk = box + ' .deci[data-id="q:q5"] [data-topgo]';
if (phone) check("…big enough for a finger", await B.ev(`(e => e && e.offsetHeight >= 44)(${Q(lnk)})`)); await B.shot(`tray-${kind}`);
check("…and opens it", await tap(lnk, "Search latency") && await has(".tph", "Search latency") && await has(".tpb", "Keep the old index?") && await B.ev(`!DEC.sheet`), await text());
await tap("#copchat"); await sleep(500); await B.ev(`copToggle(false), 1`); await sleep(500); await B.ev(`decSheet(true), 1`); await sleep(300);
check("…also while the copilot is closed", await tap("#decsheetb " + '.deci[data-id="q:q5"] [data-topgo]', "Search latency") && await B.until(`COP.open`, 5000) && await has(".tph", "Search latency"), await text());

check("nothing sideways", await B.ev(`document.documentElement.scrollWidth <= innerWidth`));

check("no error on the page", !errs.length, errs);
end(ok() ? 0 : 1);
