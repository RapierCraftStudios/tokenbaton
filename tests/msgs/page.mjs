// "Messages between sessions" (bin/page/messages.js) at 1440 and 390 px on a TEST baton seeded by seed.py. Run by e2e.sh:
//   BATON_TEST_TOKEN=.. node tests/msgs/page.mjs <base url> <desktop|phone>
import {launch, sleep, checker} from "../tray/lib.mjs";
const [base, kind] = process.argv.slice(2), TOK = process.env.BATON_TEST_TOKEN, phone = kind === "phone";
const {check, ok} = checker(); let B;
const end = code => { B?.close(); process.exit(code); };
for (const ev of ["uncaughtException", "unhandledRejection"]) process.on(ev, e => { console.log("FAIL  " + (e?.stack || e)); end(1); });
B = await launch(base, TOK, {width: phone ? 390 : 1440, height: phone ? 844 : 900, mobile: phone, tag: "msgs"});
const errs = []; B.onEvent(j => { if (j.method === "Runtime.exceptionThrown") errs.push(j.params.exceptionDetails.exception?.description || j.params.exceptionDetails.text); });
const {userAgent} = await B.cdp("Browser.getVersion"); await B.cdp("Emulation.setUserAgentOverride", {userAgent: userAgent.replace("Headless", "")});
if (phone) await B.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
await B.goto(); await B.until(`booted`, 30000); await sleep(1500);
const n = p => B.requests.filter(r => r.endsWith(p)).length;
check("nothing of it loads with the page", !n("/page/messages.js") && !n("/api/msgs"));

const Q = s => `document.querySelector(${JSON.stringify(s)})`, V = "#ov .dlg.pmv ";
const press = async (s, text = "") => {           // a real click or tap on what is really on top there
  const p = await B.ev(`(() => { const e = [...document.querySelectorAll(${JSON.stringify(s)})].find(e => e.offsetParent && (!${JSON.stringify(text)} || e.textContent.includes(${JSON.stringify(text)}))); if (!e) return null; e.scrollIntoView({block: "nearest"}); const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2; return e.contains(document.elementFromPoint(x, y)) ? {x, y} : null; })()`);
  if (!p) return false;
  if (phone) { await B.cdp("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [p]}); await B.cdp("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []}); }
  else for (const type of ["mousePressed", "mouseReleased"]) await B.cdp("Input.dispatchMouseEvent", {type, ...p, button: "left", clickCount: 1});
  await sleep(250); return true;
};
const text = s => B.ev(`${Q(V + s)}?.innerText || ""`);
const fits = () => B.ev(`(() => { const d = ${Q(V)}, r = d.getBoundingClientRect(), b = d.querySelector(".pmb"); return r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight && b.scrollWidth <= b.clientWidth && document.documentElement.scrollWidth <= innerWidth; })()`);

if (phone) { await B.ev(`COP.open && copToggle(false), 1`); await sleep(600); }     // a phone starts in the copilot's chat; More is in the sessions view's header
check("More opens", await press("#hmore") && await B.until(`!${Q("#hmenu")}.classList.contains("hidden")`, 3000));
check("…and has the entry, which opens the view", await B.until(`!!${Q('[data-hm="msgs"]')}`, 5000) && await press('[data-hm="msgs"]') && await B.until(`document.querySelectorAll("${V}.pmr").length === 4`, 8000), await B.ev(`${Q("#ov")}?.innerText.slice(0, 300)`));
check("the More menu is closed behind it", await B.ev(`${Q("#hmenu")}.classList.contains("hidden")`));
check("newest first, and the one that needs the owner says so", /^checkout plan and checkout review/.test(await text(".pmr")) && (await text(".pmr")).includes("a message needs you"), await text(".pmb"));
check("each row says where its thread stands", await B.ev(`(() => { const t = [...document.querySelectorAll("${V}.pmr")].map(e => e.innerText); return t[1].includes("full, 12 of 12") && t[2].includes("paused") && t[3].includes("closed"); })()`), await text(".pmb"));
check("the list fits the screen", await fits());
const shown = s => B.ev(`!!${Q(V + s)}?.offsetParent`), colour = s => B.ev(`getComputedStyle(${Q(V + s)}).color`);
check("the list has no Back and no footer", !await shown("[data-back]") && !await shown("footer"));
check("what needs the owner is in the attention colour", await colour(".pmr .bad") !== await colour(".pmr small:not(.bad)"));
await B.shot(`list-${kind}`);
check("a thread opens in full", await press(V + ".pmr") && await B.until(`document.querySelectorAll("${V}.pmm").length === 3`, 3000));
check("…with Back and its footer, whose buttons are in one row", await shown("[data-back]") && await B.ev(`new Set([...document.querySelectorAll("${V}footer .btn")].map(e => e.offsetTop)).size === 1`));
check("…a message's markup is shown as text", (await text(".pmb")).includes("<b>and</b>") && !await B.ev(`!!${Q(V + "pre b")}`));
check("…fits, long names and paths wrap", await fits());
check("…at its end, where the one to look at is", await B.ev(`(() => { const b = ${Q(V + ".pmb")}; return b.scrollTop + b.clientHeight >= b.scrollHeight - 8; })()`) && (await text(".pmb")).includes("both texts are in the box"));
if (phone) check("…its buttons are 44 px", await B.ev(`[...document.querySelectorAll("${V}.btn")].filter(e => e.offsetParent).every(e => e.offsetHeight >= 44 && e.offsetWidth >= 44)`));
await B.shot(`thread-${kind}`);
check("Leave it: no longer asks", await press(V + "[data-op=drop]") && await B.until(`!${Q(V + "[data-op=drop]")}`, 4000));
check("Pause, then Resume", await press(V + "[data-op=pause]") && await B.until(`!!${Q(V + "[data-op=resume]")}`, 4000) && (await text("footer")).includes("Paused") && await press(V + "[data-op=resume]") && await B.until(`!!${Q(V + "[data-op=pause]")}`, 4000), await text("footer"));
check("Close thread", await press(V + "[data-op=close]") && await B.until(`${Q(V + "footer")}.innerText.startsWith("Closed")`, 4000), await text("footer"));
check("Back to the list", await press(V + "[data-back]") && await B.until(`document.querySelectorAll("${V}.pmr").length === 4`, 3000));
check("a full thread offers 12 more", await press(V + ".pmr", "full, 12 of 12") && (await text("footer")).includes("All 12 messages are used"), await text("footer"));
await B.shot(`full-${kind}`);
check("…and gets them", await press(V + "[data-op=more]") && await B.until(`${Q(V + "footer")}.innerText.includes("12 of 24")`, 4000), await text("footer"));
const was = n("/api/msgs"); for (let i = 0; i < 60 && n("/api/msgs") <= was; i++) await sleep(250);      // it asks every 4 s; a loaded machine is late
check("it follows while open", n("/api/msgs") > was);
check("Done closes it", await press(V + "[data-x]") && await B.until(`!${Q(V)}`, 3000));
await sleep(500); const shut = n("/api/msgs"); await sleep(4600);
check("…and nothing is asked after that", n("/api/msgs") <= shut + 1 && (await sleep(4200), n("/api/msgs") <= shut + 1), [shut, n("/api/msgs")]);
// what a refusal tells the owner to press: any session's menu has it, not only a fullscreen one's
await B.ev(`menu({id: "%901", label: "checkout plan", title: "", cwd: "/", tmux: "0", loc: "1", acct: "", group: "", tags: [], fullscreen: false, archived: false}, null), 1`);
check("a session's menu has Restart", (await B.ev(`${Q("#mrestart")}?.innerText || ""`)).includes("Restart"));
check("…the first press only asks", await press("#mrestart") && (await B.ev(`${Q("#mrestart")}?.innerText || ""`)).includes("again") && !n("/api/restart"));
await B.shot(`restart-${kind}`);
check("…the second one restarts", await press("#mrestart") && n("/api/restart") === 1 && !await B.ev(`!!${Q("#mrestart")}`));
check("no error on the page", !errs.length, errs);
end(ok() ? 0 : 1);
