// a copilot card that opens something in a full tab, in a real browser at 1500 px and 390 px, against a TEST instance
// only. Run by tests/tabs/e2e.sh (ONLY=full):   node tests/tabs/full.mjs http://<host>:<port>/?t=<token>
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2];
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton (:7461/:7465)"); process.exit(2); }
const {PT_W: WD, PT_CTL: CTL, PT_CTL_SECRET: SECRET, PT_HOME_DIR: HOME_R} = process.env;
if (!WD || !CTL || !SECRET || !HOME_R) { console.error("run it through tests/tabs/e2e.sh"); process.exit(2); }
const ctl = (path, body = {}) => fetch(CTL + path, {method: "POST", headers: {"X-Ctl": SECRET}, body: JSON.stringify(body)}).then(async r => { const t = await r.text(); if (!r.ok) throw new Error(path + ": " + t); return t; });
const tilde = p => p.startsWith(HOME_R + "/") ? "~" + p.slice(HOME_R.length) : p;
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-tabs-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1500,950", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params}));
  setTimeout(() => { if (pend[id]) { delete pend[id]; rej(new Error("no answer to " + method)); } }, 30000); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 150) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 500) : ""}`); };
const fake = dir => ctl("/fake", {text: "working", dir});
const pins = name => ev(`(ws.tabs.find(t => t.name === ${JSON.stringify(name)})?.slots || []).map(sl => sl.pin)`);
const onTab = () => ev(`curTab().name`);

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej : pend[j.id].res)(j.result || j.error); delete pend[j.id]; } };
  await new Promise(r => ws.onopen = r);
  await cdp("Page.enable"); await cdp("Runtime.enable");
  ws.addEventListener("message", m => { const j = JSON.parse(m.data); if (j.method === "Page.javascriptDialogOpening") cdp("Page.handleJavaScriptDialog", {accept: true}).catch(() => {}); });
  await cdp("Page.navigate", {url: base});
  await until(`typeof COP === "object" && typeof D === "object" && !!D.sessions && booted`, 20000, 250); await sleep(500);
  await ev(`copToggle(true); true`); await until(`!!COP.items && !COP.loading`, 15000);
  const page = n => tilde(WD + "/reports/demo/") + "?n=" + n;
  // the card's own path, as the owner's Approve runs it; the card's outcome comes back
  const run = card => ev(`(async () => { COP.items.push({k: "ai", t: "", acts: [${JSON.stringify(card)}]}); copDraw(); await copApprove(COP.items.length - 1, 0); const c = COP.items[COP.items.length - 1].acts[0]; return {done: c.done || "", stale: c.stale || ""}; })()`);
  const order = () => ev(`ws.tabs.map(t => t.name).join()`);
  await ev(`(() => { for (let i = 0; i < 12; i++) ptOpen("web", ${JSON.stringify(page("f"))} + i, {tab: "Full", focus: false}); addTab({name: "After"}); return true; })()`);
  check("a tab with 12 tiles", (await pins("Full")).length === 12, await pins("Full"));
  const x = await fake("proj");
  await until(`!!byId("${x}")`, 20000);

  // 1. a page into the full tab, named by the card
  let r = await run({do: "open", kind: "web", target: page("a"), title: "Report A", tab: "Full", why: "e2e"});
  check("a page for a full tab opens in a new tab, and the card says so", r.done === "opened in a new tab Full 2: Full is full" && !r.stale, r);
  check("…the tab next to the full one, on screen, with the page in it", await onTab() === "Full 2" && /Full,Full 2,After/.test(await order()) && (await pins("Full 2")).length === 1, await order());
  check("…the full one as it was", (await pins("Full")).length === 12);
  // 2. the next goes to the same tab; one the full tab already shows stays there
  r = await run({do: "open", kind: "web", target: page("b"), title: "Report B", tab: "Full", why: "e2e"});
  check("the next one uses that tab", r.done === "opened in tab Full 2: Full is full" && (await pins("Full 2")).length === 2, [r, await order()]);
  r = await run({do: "open", kind: "web", target: page("f3"), tab: "Full", why: "e2e"});
  check("one the full tab already shows opens there", r.done === "opened in tab Full" && await onTab() === "Full", r);
  // 3. a session, with the full tab on screen
  r = await run({do: "open", to: x, why: "e2e"});
  check("a session opened from the full tab lands next to it too", /^opened in tab Full 2: Full is full/.test(r.done) && await onTab() === "Full 2" && (await pins("Full 2")).includes(x), [r, await pins("Full 2")]);
  await ev(`switchTab(tabByName("After").id); true`);
  r = await run({do: "open", to: x, why: "e2e"});
  check("with room nothing changes: the tab on screen", /^opened( \(|$)/.test(r.done) && await onTab() === "After" && (await pins("After")).includes(x), r);
  // a "move to tab" card: the same; the view stays where it was
  // the card's label in the chat: its text, and whether all of it can be read inside the screen
  const shown = () => ev(`(() => { const e = [...document.querySelectorAll(".clab .cls")].pop(); if (!e) return null; e.scrollIntoView({block: "center"}); const r = e.getBoundingClientRect(); return {t: e.textContent, fits: r.height > 8 && r.left >= 0 && r.right <= innerWidth + 1 && e.scrollWidth <= e.clientWidth + 1}; })()`);
  r = await run({do: "tab", op: "move", id: x, tab: "Full", why: "e2e"});
  check("a session moved to the full tab goes to the one next to it, and the card says so", r.done === "moved to tab Full 2: Full is full" && !r.stale && (l => l?.t === r.done && l.fits)(await shown()), [r, await shown()]);
  check("…it is there, out of its old tab, and the full one is as it was", (await pins("Full 2")).includes(x) && !(await pins("After")).includes(x) && (await pins("Full")).length === 12, [await pins("Full 2"), await pins("After")]);
  check("…the view stays", await onTab() === "After", await onTab());
  r = await run({do: "tab", op: "move", id: x, tab: "After", why: "e2e"});
  check("a move to a tab with room: as before", r.done === "moved" && (await pins("After")).includes(x) && !(await pins("Full 2")).includes(x), r);
  // terminals are at their last line in the first frame after a tab or view comes back, whether or not its text changes
  const long = Array.from({length: 90}, (_, i) => "line " + (i + 1)).join("\n"), two = [await ctl("/fake", {text: long, dir: "proj"}), await ctl("/fake", {text: long, dir: "proj"})];
  await until(`${JSON.stringify(two)}.every(byId)`, 20000);
  await ev(`(() => { for (const t of ws.tabs) for (const id of ${JSON.stringify(two)}) tabDrop(t, id); addTab({name: "Ends", slots: ${JSON.stringify(two)}.map(id => ({pin: id, cur: id}))}); render(true); return true; })()`);
  const GAPS = `[...document.querySelectorAll("#ws .scrwrap")].filter(w => w.offsetHeight).map(w => Math.round(w.scrollHeight - w.scrollTop - w.clientHeight))`;
  const scrolls = `(l => l.length === 2 && l.every(w => w.scrollHeight > w.clientHeight + 300))([...document.querySelectorAll("#ws .scrwrap")])`;
  await until(scrolls, 20000); await sleep(1200);
  const there = async (away, back) => { await ev(away + ", true"); await sleep(700); return ev(`(async () => { ${back}; await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); return ${GAPS}; })()`); };
  const END = `switchTab(tabByName("Ends").id)`, ends = {tab: await there(`switchTab(tabByName("After").id)`, END), waiting: await there(`setMode("inbox")`, `setMode("term")`), overview: await there(`setMode("overview")`, `setMode("term")`)};
  check("terminals are at their last line in the first frame after a tab or view comes back", Object.values(ends).every(l => l.length === 2 && l.every(g => g <= 2)), ends);
  await ev(`document.querySelector("#ws").style.marginBottom = "120px", true`); await sleep(100); const lower = await ev(GAPS); await ev(`document.querySelector("#ws").style.marginBottom = "", true`); await sleep(600);
  check("…and when the tiles get lower", lower.length === 2 && lower.every(g => g <= 2), lower);
  await ev(`document.querySelector("#ws .scrwrap").scrollTop = 200, true`); await sleep(400); const read = await ev(`document.querySelector("#ws .scrwrap").scrollTop`);
  await there(`switchTab(tabByName("After").id)`, END); await sleep(900); const now = await ev(`[...document.querySelectorAll("#ws .scrwrap")].map(w => w.scrollTop)`);
  check("…one you scrolled up is where you left it", read === 200 && Math.abs(now[0] - 200) <= 2 && now[1] > 300, [read, now]);
  await ev(`(() => { switchTab(tabByName("After").id); ws.tabs = ws.tabs.filter(t => t.name !== "Ends"); saveWs(); render(true); return true; })()`);
  await sleep(1500);                              // the layout is saved
  // 4. a phone
  await cdp("Emulation.setDeviceMetricsOverride", {width: 390, height: 844, deviceScaleFactor: 2, mobile: true});
  await cdp("Page.navigate", {url: base});
  await until(`typeof COP === "object" && typeof D === "object" && !!D.sessions && booted && phone()`, 20000, 250); await sleep(500);
  check("@390: the tabs came back after a reload", /Full,Full 2,After/.test(await order()) && (await pins("Full")).length === 12, await order());
  await ev(`copToggle(true); true`); await until(`!!COP.items && !COP.loading`, 15000);
  r = await run({do: "open", kind: "web", target: page("p"), title: "Report P", tab: "Full", why: "e2e"});
  check("@390: a page for the full tab opens, not refused", r.done === "opened in tab Full 2: Full is full" && !r.stale, r);
  check("@390: …over everything, as any page on a phone", !!await until(`document.querySelector(".webfull")`, 5000).catch(() => null));
  r = await run({do: "open", to: x, why: "e2e"});
  check("@390: a session opens as before", /^opened( \(|$)/.test(r.done), r);
  await ev(`(() => { const t = tabByName("Full 2"); while (t.slots.length < 12) { const n = t.slots.length, id = "@web:x" + n; ws.panels[id] = {kind: "web", target: ${JSON.stringify(page("y"))} + n}; t.slots.push({pin: id, cur: id}); } saveWs(); return true; })()`);
  r = await run({do: "tab", op: "move", id: x, tab: "Full", why: "e2e"});
  check("@390: a move with both tabs full makes a third next to them, and the card says so", r.done === "moved to a new tab Full 3: Full is full" && !r.stale && /Full,Full 2,Full 3,After/.test(await order()) && (await pins("Full 3")).includes(x), [r, await order()]);
  check("@390: …all of it readable on the card's label", (l => l?.t === r.done && l.fits)(await shown()), await shown());
} catch (e) { ok = false; console.log("FAIL  " + e.message); }
finally { try { ws?.close(); } catch (e) {} proc.kill(); await sleep(1000); try { rmSync(prof, {recursive: true, force: true, maxRetries: 5}); } catch (e) {} }
console.log(ok ? "\nall passed" : "\nFAILED"); process.exit(ok ? 0 : 1);
