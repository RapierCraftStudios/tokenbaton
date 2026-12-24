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
check("nothing sideways", await B.ev(`document.documentElement.scrollWidth <= innerWidth`));

check("no error on the page", !errs.length, errs);
end(ok() ? 0 : 1);
