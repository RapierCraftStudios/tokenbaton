// where a session that just started lands, in a real browser, against a TEST instance only. Run by tests/tabs/e2e.sh:
//   node tests/tabs/e2e.mjs http://<host>:<port>/?t=<token>
// Starting a session is stood in for: /api/new and /api/goal/act are answered in the page with the pane id of a
// stand-in session (tests/panels/fake-session.py), so the page's real path from the approved card on is what runs.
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
// answer /api/new and /api/goal/act in the page with a stand-in's pane id (the session itself already runs)
const STUB = `(() => { const real = window.fetch; window.fetch = (u, o) => {
  if (u === "/api/new" && window.__next) { const id = window.__next; window.__next = ""; return Promise.resolve(new Response(JSON.stringify({ok: true, id}), {status: 200})); }
  if (u === "/api/goal/act" && window.__next) { const id = window.__next; window.__next = ""; return Promise.resolve(new Response(JSON.stringify({ok: true, done: "started " + id}), {status: 200})); }
  return real(u, o); }; return true; })()`;
const approve = (card, id) => ev(`(() => { window.__next = ${JSON.stringify(id)}; COP.items.push({k: "ai", t: "", acts: [${JSON.stringify(card)}]}); copDraw(); copApprove(COP.items.length - 1, 0); return true; })()`);
// the review tab: a manual tab made for an artifact (a web tile), on screen
const REVIEW = `(() => { ptOpen("web", ${JSON.stringify(tilde(WD + "/reports/demo/"))}, {tab: "review", tabSpec: {art: 1}}); switchTab(tabByName("review").id); return curTab().name; })()`;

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
  await ev(STUB);
  const proj = tilde(WD + "/proj");
  await ev(`addTab({name: "Proj", kind: "project", rule: ${JSON.stringify(proj)}}); true`);
  check("an artifact tab is on screen", await ev(REVIEW) === "review");

  // 1. a copilot "new" card for a session in the project: only the project tab gets it, and the view goes there
  const a = await fake("proj");
  await approve({do: "new", dir: proj, prompt: "e2e", why: "e2e"}, a);
  await until(`curTab().name === "Proj" && curTab().slots.some(sl => sl.pin === "${a}")`, 20000).catch(() => null);
  check("a new session whose folder a project tab takes lands there and the view follows", await onTab() === "Proj" && (await pins("Proj")).includes(a), {tab: await onTab(), proj: await pins("Proj")});
  check("and not in the artifact tab that was on screen", !(await pins("review")).includes(a), await pins("review"));
  await sleep(3000);
  check("…still not after a few polls", !(await pins("review")).includes(a) && (await pins("Proj")).includes(a), {review: await pins("review"), proj: await pins("Proj")});

  // 2. a goal spawn, same rule
  await ev(REVIEW);
  const b = await fake("proj");
  await approve({do: "spawn", goal: "g1", task: "s1", dir: proj, prompt: "e2e", why: "e2e"}, b);
  await until(`curTab().name === "Proj" && curTab().slots.some(sl => sl.pin === "${b}")`, 20000).catch(() => null);
  check("a goal spawn goes to the project tab too, not the artifact tab", await onTab() === "Proj" && !(await pins("review")).includes(b), {tab: await onTab(), review: await pins("review")});

  // 3. no tab's rule takes it: never the artifact tab; a normal tab instead (made here: there is none)
  await ev(REVIEW);
  const c = await fake("other");
  await approve({do: "new", dir: tilde(WD + "/other"), prompt: "e2e", why: "e2e"}, c);
  await until(`curTab().name !== "review" && curTab().slots.some(sl => sl.pin === "${c}")`, 20000).catch(() => null);
  const home = await ev(`({name: curTab().name, kind: curTab().kind, art: !!curTab().art})`);
  check("with no matching tab it goes to a normal manual tab, not the artifact tab", home.kind === "manual" && !home.art && home.name !== "review" && !(await pins("review")).includes(c), home);
  const mt = home.name;

  // 4. with a normal manual tab on screen and no match: today's behaviour (that tab)
  const d = await fake("other");
  await approve({do: "new", dir: tilde(WD + "/other"), prompt: "e2e", why: "e2e"}, d);
  await until(`curTab().slots.some(sl => sl.pin === "${d}")`, 20000).catch(() => null);
  check("a normal manual tab on screen takes a session no rule takes", await onTab() === mt && (await pins(mt)).includes(d), {tab: await onTab(), pins: await pins(mt)});

  // 5. the tile's ×: out of the manual tab, still running
  const x = await until(`(() => { const b = document.querySelector('#ws > .panel[data-key="${d}"] .untile'); return b && !b.classList.contains("hidden") ? b.title : null; })()`, 5000).catch(() => null);
  check("a manual tab's tile has an × that says it removes from the tab", /^Remove from tab /.test(x || ""), x);
  await ev(`document.querySelector('#ws > .panel[data-key="${d}"] .untile').click(); true`); await sleep(400);
  check("the × takes it out of the tab", !(await pins(mt)).includes(d), await pins(mt));
  await sleep(3000);
  check("and the session keeps running", await ev(`!!byId("${d}") && D.sessions.some(s => s.id === "${d}")`));
  check("…and it stays out of the tab", !(await pins(mt)).includes(d), await pins(mt));

  // 6. the copilot's {"do": "tab", "op": "remove"} card
  await ev(`(() => { const t = tabByName("review"); t.slots.push({pin: "${c}", cur: "${c}"}); saveWs(); render(true); return true; })()`);
  await approve({do: "tab", op: "remove", id: c, tab: "review", why: "e2e"}, "");
  const done = await until(`COP.items[COP.items.length - 1].acts[0].done || COP.items[COP.items.length - 1].acts[0].stale`, 8000).catch(() => null);
  check("a tab remove card takes the session out of that tab", /^removed/.test(done || "") && !(await pins("review")).includes(c), {done, review: await pins("review")});
  check("the web tile stays in the review tab", (await pins("review")).some(p => /^@web:/.test(p || "")), await pins("review"));
  await sleep(2500);
  check("and the removed session keeps running", await ev(`D.sessions.some(s => s.id === "${c}")`));
  await approve({do: "tab", op: "remove", id: a, tab: "Proj", why: "e2e"}, "");
  const ref = await until(`COP.items[COP.items.length - 1].acts[0].stale`, 8000).catch(() => null);
  check("a project tab refuses a by-hand remove", /fills itself/.test(ref || ""), ref);
} catch (e) { ok = false; console.log("FAIL  " + e.message); }
finally { try { ws?.close(); } catch (e) {} proc.kill(); await sleep(1000); try { rmSync(prof, {recursive: true, force: true, maxRetries: 5}); } catch (e) {} }
console.log(ok ? "\nall passed" : "\nFAILED"); process.exit(ok ? 0 : 1);
