// The copilot on a phone keeps itself, against a TEST instance only (tests/mobcop/e2e.sh starts it).
//   CFG='{"p":"%N","rules":[ssb,tax]}' BATON_TEST_TOKEN=.. node tests/mobcop/page.mjs http://<host>:<test port>
// 390x844, touch, a mobile UA: reload, background-and-resume (hidden, frozen, pagehide + bfcache back), a turn that
// arrives while the page is away, a terminal tab switch, opening a session and back, switching copilots; then 1440 desktop.
import {launch, checker, sleep, b64} from "../tray/lib.mjs";
const base = process.argv[2], cfg = JSON.parse(process.env.CFG || "{}"), before = (process.env.MODE || "after") === "before";
const {check: check0, ok} = checker();
const check = (n, c, i) => before ? (console.log(`${c ? "ok  " : "no  "}  ${n}${!c && i !== undefined ? "  · " + JSON.stringify(i).slice(0, 300) : ""}`), !!c) : check0(n, c, i);
const UA = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36";
const B = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 390, height: 844, mobile: true, tag: "mobcop"});
const {ev, until, shot, cdp, goto} = B, Q = JSON.stringify;
await cdp("Emulation.setUserAgentOverride", {userAgent: UA, platform: "Linux armv8l"});
await cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
await cdp("Page.addScriptToEvaluateOnNewDocument", {source: `window.__errs = []; addEventListener("error", e => __errs.push(String(e.message)));`});
const TOK = process.env.BATON_TEST_TOKEN || "";
const ready = `typeof D === "object" && typeof COP === "object" && !!D.sessions`;
const reload = async () => { await cdp("Page.reload", {ignoreCache: false}); await sleep(300); await until(ready, 30000, 200); };
const settled = (ms = 10000) => until(`!COP.open || (!!COP.items && !COP.loading && !COP.busy)`, ms);
const texts = () => ev(`(COP.items || []).map(it => it.k + ":" + String(it.t || "").slice(0, 40))`);
const state = () => ev(`({open: COP.open, copon: document.querySelector("#bodyel").classList.contains("copon"), cur: COP.cur, n: (COP.items || []).length,
  draft: document.querySelector("#copin")?.value || "", top: Math.round(document.querySelector("#coplog")?.scrollTop || 0), mob: mobId, tab: ws.tab, mtab: mTab,
  visible: (r => r.width > 0 && r.height > 0)(document.querySelector("#cop").getBoundingClientRect()), errs: window.__errs})`);
const send = async (msg) => { const n0 = await ev(`(COP.items || []).length`); await ev(`copSend(${Q(msg)}), 1`); return until(`COP.items.length >= ${n0 + 2} && !COP.busy`, 30000); };
// a turn sent by another device (the owner's computer) while this page is away
const sendElsewhere = (cop, msg) => fetch(base.replace(/\/$/, "") + "/api/copilot", {method: "POST", headers: {"Cookie": "bt=" + TOK, "X-Board": "1", "Content-Type": "application/json"},
  body: JSON.stringify({msg, text: msg, cop})}).then(r => r.text()).catch(e => String(e));
const type = async t => { await ev(`(ta => { ta.focus(); ta.value = ${Q(t)}; ta.dispatchEvent(new Event("input", {bubbles: true})); ta.blur(); })(document.querySelector("#copin")), 1`); };
const has = t => ev(`(COP.items || []).some(it => String(it.t || "").includes(${Q(t)}))`);

await goto(); await settled();
let s = await state(); console.log("first load", Q(s));
check("phone: the copilot opens first", s.open && s.copon && s.visible, s);
// two project copilots
const keys = [];
for (const rule of cfg.rules) { const j = await ev(`api("/api/copilot/project", {op: "open", rule: ${Q(rule)}, name: ${Q(rule.split("/").pop())}})`); keys.push(j.copilot.key); }
await ev(`D.copilots = (await api("/api/copilots")).copilots, 1`).catch(() => ev(`api("/api/copilots").then(j => { D.copilots = j.copilots; return 1; })`));
console.log("project copilots", Q(keys));
check("main: a turn", await send("main one"));
await ev(`copSwitch(${Q(keys[0])}), 1`); await settled();
check("ssb: a turn", await send("ssb one"));
for (let i = 0; i < 6; i++) await send("ssb filler " + i + " " + "lorem ipsum ".repeat(40));
await ev(`(l => { l.scrollTop = 200; copScrolled(l); })(document.querySelector("#coplog")), 1`); await sleep(200);
await type("unsent ssb draft");
await sleep(800);
s = await state(); console.log("before reload", Q(s));

// 1. reload
await reload(); await settled(); await sleep(1500);
s = await state(); console.log("after reload", Q(s));
check("reload: the panel is still open", s.open && s.visible, s);
check("reload: still on the ssb copilot", s.cur === keys[0], s);
check("reload: the ssb conversation is back", await has("ssb one"), await texts());
check("reload: the draft is back", s.draft === "unsent ssb draft", s);
check("reload: scrolled where it was", Math.abs(s.top - 200) < 40, s);
await shot("reload");

// 2. background and resume: hidden, frozen, a turn arrives from the computer, active, visible. The panel never blanks
// while the conversation comes again from the server; one history request for it
// a backgrounded tab, as the page sees it: document.hidden/visibilityState then a visibilitychange (headless never hides)
const hidden = on => ev(`(() => { if (!window.__hidOn) { window.__hidOn = 1; Object.defineProperty(document, "hidden", {configurable: true, get: () => !!window.__hid});
  Object.defineProperty(document, "visibilityState", {configurable: true, get: () => window.__hid ? "hidden" : "visible"}); }
  window.__hid = ${on ? 1 : 0}; document.dispatchEvent(new Event("visibilitychange")); return 1; })()`);
const hist = () => B.requests.filter(r => r.endsWith("/api/copilot/history")).length;
await hidden(true);
await cdp("Page.setWebLifecycleState", {state: "frozen"});
await sendElsewhere(keys[0], "sent from the computer");
await sleep(400);
await cdp("Page.setWebLifecycleState", {state: "active"});
await ev(`window.__minN = 1e9; window.__mt = setInterval(() => { __minN = Math.min(__minN, document.querySelectorAll("#coplog .cm").length); }, 5), 1`);
const h0 = hist();
await hidden(false);
const got = await until(`(COP.items || []).some(it => String(it.t).includes("sent from the computer"))`, 15000);
await sleep(300);
s = await state(); const minN = await ev(`clearInterval(__mt), __minN`);
console.log("after resume", Q(s), "min shown", minN);
check("resume: the turn sent from the computer meanwhile shows", !!got, await texts());
check("resume: the conversation never blanks while it reloads", minN >= 14, minN);
check("resume: one history request for it", hist() - h0 === 1, hist() - h0);
check("resume: still open, same copilot, draft kept, scroll kept", s.open && s.cur === keys[0] && s.draft === "unsent ssb draft" && Math.abs(s.top - 200) < 40, s);
await shot("resume");
// idle and in view: no new polling of the copilot
const i0 = B.requests.length; await sleep(12000);
const extra = B.requests.slice(i0).filter(r => /\/api\/copilot\/(history|draft$)/.test(r) && !/POST/.test(r));
check("idle 12 s: no history fetches (no polling)", !extra.some(r => r.endsWith("/history")), extra);

// 3. pagehide + back (bfcache when the browser keeps it, else a fresh load): a turn sent meanwhile shows
await cdp("Page.navigate", {url: "about:blank"}); await sleep(500);
await sendElsewhere(keys[0], "while on another page");
let nh = await cdp("Page.getNavigationHistory"); await cdp("Page.navigateToHistoryEntry", {entryId: nh.entries[nh.currentIndex - 1].id});
await sleep(500); await until(ready, 30000, 200); await settled();
const got2 = await until(`(COP.items || []).some(it => String(it.t).includes("while on another page"))`, 15000);
s = await state(); console.log("after back", Q(s), "nav", await ev(`performance.getEntriesByType("navigation")[0]?.type`));
check("back: open, ssb, the turn sent meanwhile, draft", s.open && s.cur === keys[0] && !!got2 && s.draft === "unsent ssb draft", s);

// 4. a terminal tab switch keeps the copilot as it was
await ev(`(() => { if (ws.tabs.length < 2) addTab({name: "Two"}); mTabSet(ws.tabs[ws.tabs.length - 1].id); })(), 1`); await sleep(800);
s = await state();
check("tab switch: open, ssb, conversation, draft", s.open && s.cur === keys[0] && s.n >= 14 && s.draft === "unsent ssb draft", s);
await ev(`mTabSet(ws.tabs[0].id), 1`); await sleep(300);

// 5. the owner leaves the chat for a session (the menu closes the copilot), the phone reloads the tab: the session comes
// back, not the chat over it; back from the session, the copilot opens with its conversation
await ev(`copToggle(false), openMobile(${Q(cfg.p)}), 1`); await sleep(800);
await reload(); await sleep(2500);
s = await state(); console.log("session, reloaded", Q(s));
check("session view reloaded: the session is back, the copilot stays closed", !s.open && s.mob === cfg.p, s);
await ev(`history.back(), 1`); await sleep(500);
await ev(`copToggle(true), 1`); await settled();
s = await state();
check("then the copilot opens: ssb, its conversation, the draft", s.open && s.cur === keys[0] && await has("ssb one") && s.draft === "unsent ssb draft", s);
// a closed panel goes stale in the background: opening it brings the turns from meanwhile
await ev(`copToggle(false), 1`); await hidden(true); await sendElsewhere(keys[0], "while closed"); await hidden(false); await sleep(300);
await ev(`copToggle(true), 1`);
check("closed panel, away, opened: the turn from meanwhile shows", !!await until(`(COP.items || []).some(it => String(it.t).includes("while closed"))`, 15000), await texts());

// 6. copilot switch: tax, reload; main, reload
await ev(`copSwitch(${Q(keys[1])}), 1`); await settled(); await send("tax one");
await reload(); await settled(); await sleep(1000);
s = await state();
check("copilot switch: tax kept over a reload, its conversation", s.cur === keys[1] && await has("tax one") && !(await has("ssb one")), s);
await ev(`copSwitch(""), 1`); await settled();
await hidden(true); await hidden(false); await settled();
s = await state();
check("copilot switch: main kept over a resume", s.cur === "" && await has("main one"), s);
await reload(); await settled(); await sleep(1000);
s = await state();
check("copilot switch: main kept over a reload", s.cur === "" && await has("main one"), s);
check("project copilots listed on the phone", await ev(`(D.copilots || []).map(c => c.key).sort().join()`) === [...keys].sort().join());
check("no page errors (phone)", !(s.errs || []).length, s.errs);

// 7. desktop 1440: unchanged (the panel's own saved state, the copilot on show, the history)
await B.viewport(1440, 900, false);
await cdp("Emulation.setTouchEmulationEnabled", {enabled: false});
await cdp("Emulation.setUserAgentOverride", {userAgent: ""});
await ev(`copToggle(false), 1`); await reload(); await sleep(1500);
s = await state();
check("desktop: a closed panel stays closed over a reload", !s.open && !s.copon, s);
await ev(`copToggle(true), copSwitch(${Q(keys[0])}), 1`); await settled();
await reload(); await settled(); await sleep(800);
s = await state(); s = await state();
check("desktop: open, ssb, its conversation over a reload", s.open && s.copon && s.cur === keys[0] && await has("ssb one") && await has("while closed"), s);
check("desktop: the switcher row shows Main and both projects", await ev(`[...document.querySelectorAll("#copsw .csw[data-csw]")].length`) === 3);
check("no page errors (desktop)", !(s.errs || []).length, s.errs);
await shot("desktop");
B.close();
process.exit(ok() || before ? 0 : 1);
