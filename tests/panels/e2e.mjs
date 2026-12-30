// baton's panel tiles in a real browser, against a TEST instance only. Run by tests/panels/e2e.sh, which starts the
// instance and tests/panels/ctl.py next to it, then runs this (headless Chromium) on the test runner:
//   node tests/panels/e2e.mjs http://<host>:<port>/?t=<token> [--shots <dir>]
// A copilot answer is played into the page as a stream (fetch to /api/copilot is replaced; no copilot turn runs).
import {spawn} from "node:child_process";
import {existsSync, mkdirSync, mkdtempSync, readdirSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2];
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton (:7461/:7465)"); process.exit(2); }
// PT_W: the scratch folder's path on the instance's machine; PT_CTL / PT_CTL_SECRET: tests/panels/ctl.py there
const {PT_W: WD, PT_CTL: CTL, PT_CTL_SECRET: SECRET, PT_HOME_DIR: HOME_R} = process.env;
if (!WD || !CTL || !SECRET || !HOME_R) { console.error("run it through tests/panels/e2e.sh"); process.exit(2); }
const ctl = (path, body = {}) => fetch(CTL + path, {method: "POST", headers: {"X-Ctl": SECRET}, body: JSON.stringify(body)}).then(async r => { const t = await r.text(); if (!r.ok) throw new Error(path + ": " + t); return t; });
const arg = (k, d) => process.argv.includes(k) ? process.argv[process.argv.indexOf(k) + 1] : d;
const SHOTS = arg("--shots", "");
const tilde = p => p.startsWith(HOME_R + "/") ? "~" + p.slice(HOME_R.length) : p;
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-panels-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1500,950", ...(process.env.CHROME_FLAGS || "").split(" ").filter(Boolean), "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}, sessionId) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params, ...(sessionId ? {sessionId} : {})}));
  setTimeout(() => { if (pend[id]) { delete pend[id]; rej(new Error("no answer to " + method)); } }, 30000); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
// a frame's DOM from an isolated world: the frames forbid eval or are sandboxed, DevTools reads them anyway
async function fev(match, expr) {
  const walk = t => [t, ...(t.childFrames || []).flatMap(walk)];
  const fr = walk((await cdp("Page.getFrameTree")).frameTree).find(f => match(f.frame)); if (!fr) return null;
  const {executionContextId} = await cdp("Page.createIsolatedWorld", {frameId: fr.frame.id, worldName: "e2e"});
  const r = await cdp("Runtime.evaluate", {expression: expr, contextId: executionContextId, returnByValue: true, awaitPromise: true});
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
}
async function until(expr, ms, every = 150) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
// a sandboxed frame runs in a process of its own (an out-of-process iframe): evaluate in its own target
async function tev(match, expr) {
  const t = (await cdp("Target.getTargets")).targetInfos.filter(x => x.type === "iframe" && match(x)).pop(); if (!t) return null;
  const {sessionId} = await cdp("Target.attachToTarget", {targetId: t.targetId, flatten: true});
  try { const r = await cdp("Runtime.evaluate", {expression: expr, returnByValue: true}, sessionId); return r.exceptionDetails ? null : r.result.value; }
  finally { cdp("Target.detachFromTarget", {sessionId}).catch(() => {}); }
}
async function funtil(match, expr, ms) { const end = Date.now() + ms; while (Date.now() < end) { const v = await tev(match, expr).catch(() => null) ?? await fev(match, expr).catch(() => null); if (v) return v; await sleep(300); } return null; }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 500) : ""}`); };
async function shot(name) {
  if (!SHOTS) return; mkdirSync(SHOTS, {recursive: true});
  const {data} = await cdp("Page.captureScreenshot", {format: "png"});
  writeFileSync(join(SHOTS, name + ".png"), Buffer.from(data, "base64")); console.log("shot", name);
}
const INK = `(() => { const c = [...document.querySelectorAll("canvas")].find(c => c.classList.contains("static")) || document.querySelector("canvas"); if (!c) return 0;
  const x = c.getContext("2d"), d = x.getImageData(0, 0, c.width, c.height).data, bg = [d[0], d[1], d[2]]; let n = 0;
  for (let i = 0; i < d.length; i += 4 * 97) if (Math.abs(d[i] - bg[0]) + Math.abs(d[i + 1] - bg[1]) + Math.abs(d[i + 2] - bg[2]) > 60) n++; return n; })()`;
const P = id => `document.querySelector('#ws > .panel[data-key="${id}"]')`;
const rect = id => ev(`(() => { const p = ${P(id)}; if (!p || p.style.display === "none") return null; const r = p.getBoundingClientRect(); return {x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height)}; })()`);
const held = id => ev(`curTab().slots.filter(sl => sl.pin === "${id}").length`);
// the copilot's answer, played into the page: fetch to /api/copilot streams __evs, then done
const STREAM = `(() => {
  const real = window.fetch; window.__done = true;
  window.fetch = (u, o) => {
    if (u !== "/api/copilot") return real(u, o);
    const enc = new TextEncoder(), L = o => enc.encode(JSON.stringify(o) + "\\n");
    return Promise.resolve(new Response(new ReadableStream({ async start(c) {
      const w = ms => new Promise(r => setTimeout(r, ms));
      for (const e of window.__evs) { c.enqueue(L(e)); await w(120); }
      for (const t0 = Date.now(); window.__hold && Date.now() - t0 < 120000;) await w(100);   // the answer goes on until the test lets it end
      c.enqueue(L({t: "done", actions: [], memory: [], text: ""})); c.enqueue(L({t: "end"})); window.__done = true; c.close(); } }),
      {status: 200, headers: {"Content-Type": "application/x-ndjson"}}));
  };
  window.__play = evs => { window.__evs = evs; window.__done = false; window.__hold = true; COP.busy = false; copSend("e2e " + Math.random()); return true; };
  return true; })()`;
const BLOCK = id => '```baton-sketch\n{"id": "' + id + '", "title": "x", "elements": [{"type": "rectangle", "x": 0, "y": 0, "width": 10, "height": 10}]}\n```';
const playSketch = (id, v, title) => ev(`__play(${JSON.stringify([{t: "delta", text: "Here it is.\n\n"}, {t: "delta", text: BLOCK(id)}, {t: "sketch", id, v, title}])})`);
const fakeSession = text => ctl("/fake", {text});      // a stand-in session working in the project with a logo
async function boot() {
  await until(`typeof COP === "object" && typeof D === "object" && !!D.sessions && booted && !!ws.arts`, 20000, 250);
  await sleep(500);
}

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej : pend[j.id].res)(j.result || j.error); delete pend[j.id]; } };
  await new Promise(r => ws.onopen = r);
  await cdp("Page.enable"); await cdp("Runtime.enable");
  ws.addEventListener("message", m => { const j = JSON.parse(m.data); if (j.method === "Page.javascriptDialogOpening") cdp("Page.handleJavaScriptDialog", {accept: true}).catch(() => {}); });
  await cdp("Page.navigate", {url: base});
  await boot();
  const tab0 = await ev(`curTab().id`);
  await ev(`copToggle(true)`); await until(`!!COP.items && !COP.loading`, 15000);
  await ev(STREAM);

  // 1. a sketch in a reply opens as a tile in the tab on screen (not the Sketch panel), drawn while the answer streams
  await playSketch("concepts", 2, "Concepts");
  await until(`curTab().slots.some(sl => sl.pin === "@sketch:concepts")`, 8000);
  const sh1 = await until(`PT.shown["@sketch:concepts"]?.v === 2 ? PT.shown["@sketch:concepts"] : null`, 110000)   // first load of the bundle over the tailnet.catch(() => null);
  check("a sketch in a reply opens as a tile and is drawn while the answer streams", sh1 && !(await ev(`__done`)), sh1);
  await ev(`__hold = false`);
  check("Excalidraw drew it (3 labelled boxes = 6 elements)", sh1?.n === 6, sh1);
  check("the old Sketch panel stays closed", await ev(`document.querySelector("#skp").classList.contains("hidden")`));
  await sleep(600);
  const ink = await ev(`(doc_ => ${INK.replace(/document/g, "doc_")})(SKF.by.get("@sketch:concepts").contentDocument)`);
  check("the tile's canvas has ink on it", ink > 30, ink);
  await until(`__done`, 10000);
  check("the reply still links the sketch", !!(await until(`!COP.busy && !!document.querySelector('#coplog .skchip[data-sketch="concepts"]')`, 10000).catch(() => null)),
    await ev(`({busy: COP.busy, open: COP.open, chips: [...document.querySelectorAll("#coplog .skchip")].map(x => x.dataset.sketch), last: (COP.items.filter(i => i.k === "ai").pop()?.t || "").slice(0, 160)})`));
  await shot("1-sketch-tile");

  // 2. the same id again: redrawn in place, the same tile and frame, no second tile
  await ev(`SKF.by.get("@sketch:concepts").__mark = 1; true`);
  await ctl("/seed");
  await playSketch("concepts", 3, "Concepts, redrawn");
  const sh2 = await until(`PT.shown["@sketch:concepts"]?.v === 3 ? PT.shown["@sketch:concepts"] : null`, 15000).catch(() => null);
  await ev(`__hold = false`);
  check("a new version with the same id redraws the tile", sh2?.n === 8, sh2);
  check("in place: one tile, the same frame", (await held("@sketch:concepts")) === 1 && await ev(`SKF.by.get("@sketch:concepts").__mark === 1`));
  check("its versions are offered in the tile", await ev(`[...${P("@sketch:concepts")}.querySelectorAll(".ptsel option")].map(o => o.value).join()`) === "3,2,1");
  await ev(`(() => { const s = ${P("@sketch:concepts")}.querySelector(".ptsel"); s.value = "1"; s.dispatchEvent(new Event("change", {bubbles: true})); return true; })()`);
  check("an older version is drawn on request", !!(await until(`PT.shown["@sketch:concepts"]?.v === 1`, 8000).catch(() => null)));
  await until(`__done`, 10000);
  await ev(`copToggle(false)`); await sleep(400);

  // 3. drag and resize: a second tile, dropped on the left edge of the first, snaps into a split; dividers resize and stop at the minimum
  await ev(`ptOpen("sketch", "flow"); true`);
  await until(`PT.shown["@sketch:flow"]?.v === 1`, 15000);
  const before = [await rect("@sketch:concepts"), await rect("@sketch:flow")];
  const zone = await ev(`(() => {
    const src = ${P("@sketch:flow")}.querySelector(".ph"), r = ${P("@sketch:concepts")}.getBoundingClientRect(), dt = new DataTransfer();
    src.dispatchEvent(new DragEvent("dragstart", {bubbles: true, dataTransfer: dt}));
    const x = r.left + r.width * 0.06, y = r.top + r.height / 2, t = document.elementFromPoint(x, y);
    t.dispatchEvent(new DragEvent("dragover", {bubbles: true, cancelable: true, clientX: x, clientY: y, dataTransfer: dt}));
    const z = document.querySelector("#ws > .dzone")?.dataset.side;
    t.dispatchEvent(new DragEvent("drop", {bubbles: true, cancelable: true, clientX: x, clientY: y, dataTransfer: dt}));
    document.dispatchEvent(new DragEvent("dragend", {bubbles: true})); return z; })()`);
  await sleep(400);
  let [a, b] = [await rect("@sketch:concepts"), await rect("@sketch:flow")];
  check("dragging a tile over the frames shows the drop zone (left edge)", zone === "left", {zone});
  check("dropped on the left edge it snaps in to the left, same row and height", b.x < a.x && Math.abs(a.y - b.y) < 2 && Math.abs(a.h - b.h) < 2 && Math.abs(b.x + b.w + 4 - a.x) < 3, {before, a, b});
  const dv = await ev(`(() => { const r = document.querySelector("#ws > .tdiv.h").getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2}; })()`);
  const mouse = (type, x, y) => cdp("Input.dispatchMouseEvent", {type, x, y, button: "left", buttons: type === "mouseReleased" ? 0 : 1, clickCount: 1});
  await mouse("mousePressed", dv.x, dv.y); for (let k = 1; k <= 5; k++) { await mouse("mouseMoved", dv.x + k * 30, dv.y); await sleep(30); } await mouse("mouseReleased", dv.x + 150, dv.y);
  await sleep(300);
  const b2 = await rect("@sketch:flow");
  check("dragging the divider resizes the tiles", Math.abs(b2.w - (b.w + 150)) <= 6, {b, b2});
  const dv2 = await ev(`(() => { const r = document.querySelector("#ws > .tdiv.h").getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2}; })()`);
  await mouse("mousePressed", dv2.x, dv2.y); for (let k = 1; k <= 5; k++) { await mouse("mouseMoved", dv2.x + k * 600, dv2.y); await sleep(30); } await mouse("mouseReleased", dv2.x + 3000, dv2.y);
  await sleep(300);
  const a3 = await rect("@sketch:concepts"), b3 = await rect("@sketch:flow");
  check("and stops at the smallest tile size", Math.abs(a3.w - 240) <= 3 && b3.w > 500, {a3, b3});
  await shot("2-dragged");

  // 4. it all survives a reload: the tiles, their places and sizes, and the drawings
  await ev(`localStorage.setItem("baton.guard", "false"); setTimeout(() => location.reload(), 50); true`); await sleep(1500); await boot();
  const a4 = await rect("@sketch:concepts"), b4 = await rect("@sketch:flow");
  check("after a reload the tab holds the same tiles in the same places", a4 && b4 && Math.abs(a4.x - a3.x) <= 2 && Math.abs(a4.w - a3.w) <= 2 && Math.abs(b4.w - b3.w) <= 2, {a3, a4, b3, b4});
  check("and draws them again (the latest version)", !!(await until(`PT.shown["@sketch:concepts"]?.v === 3 && PT.shown["@sketch:flow"]?.v === 1`, 20000).catch(() => null)));

  // a sketch's frame lives over its tile: over it exactly, hidden in another tab, the same frame (no reload) when back
  const over = id => ev(`(() => { const f = SKF.by.get("${id}"), b = ${P("ID")}?.querySelector(".ptb"); if (!f || !b || f.style.display === "none") return false;
    const r = f.getBoundingClientRect(), q = b.getBoundingClientRect(); return Math.abs(r.left - q.left) + Math.abs(r.top - q.top) + Math.abs(r.width - q.width) + Math.abs(r.height - q.height) < 3; })()`.replace("ID", id));
  check("each sketch frame sits exactly over its tile", await over("@sketch:concepts") && await over("@sketch:flow"));
  await ev(`SKF.by.get("@sketch:flow").__mark = 2; addTab({name: "Other"}); true`); await sleep(400);
  check("in another tab the frames are hidden, not dropped", await ev(`SKF.by.get("@sketch:flow").style.display === "none" && SKF.by.get("@sketch:flow").isConnected`));
  await ev(`switchTab(ws.tabs[0].id); closeTab(ws.tabs.find(t => t.name === "Other").id); true`); await sleep(400);
  check("back again: the same frame, no reload, over its tile", await ev(`SKF.by.get("@sketch:flow").__mark === 2`) && await over("@sketch:flow"));
  check("one frame waits ready for the next sketch", await ev(`SKF.pool.length === 1`));

  // 5. "open in its own tab": a Board tab, made once, takes the tile
  await ev(`${P("@sketch:concepts")}.querySelector('[data-pact="board"]').click(); true`);
  await sleep(300);
  const bd = await ev(`({name: curTab().name, board: !!curTab().board, has: curTab().slots.some(sl => sl.pin === "@sketch:concepts"), left: ws.tabs.find(t => t.id === "${tab0}").slots.map(sl => sl.pin)})`);
  check("'open in its own tab' moves it into a Board tab and goes there", bd.name === "Board" && bd.board && bd.has && !bd.left.includes("@sketch:concepts"), bd);
  check("drawn there", !!(await until(`PT.shown["@sketch:concepts"] && !!document.querySelector('#ws > .panel[data-key="@sketch:concepts"]')`, 15000).catch(() => null)));
  await ev(`switchTab("${tab0}"); ptOpen("sketch", "concepts"); true`); await sleep(200);
  await ev(`${P("@sketch:concepts")}.querySelector('[data-pact="board"]').click(); true`); await sleep(200);
  check("a second time it reuses the same Board tab", await ev(`ws.tabs.filter(t => t.name === "Board").length === 1 && curTab().board`));
  await ev(`switchTab("${tab0}"); true`); await sleep(300);

  // 6. a session announces a page: its tab opens with a working web tile; the project's logo is on the tab
  const pane = await fakeSession(`Built the report.\n\nBATON: ARTIFACT: ${WD}/reports/demo/ | Demo report | tab: Reports`);
  const rt = await until(`ws.tabs.find(t => t.name === "Reports")?.id`, 25000).catch(() => null);
  check("a session's BATON: ARTIFACT line spawns its tab", !!rt);
  const tid = await ev(`ws.tabs.find(t => t.name === "Reports").slots[0]?.pin`);
  check("with a web tile in it, and the tab on screen stays where it was", /^@web:/.test(tid || "") && await ev(`curTab().id === "${tab0}"`), {tid});
  await ev(`document.querySelector('.tab[data-tab="${rt}"]').click(); true`);
  await until(`curTab().name === "Reports" && !!document.querySelector('#ws > .panel.ptile iframe.web')`, 5000);
  const isRep = f => /\/r\/[0-9a-f]{20}\/demo\//.test(f.url);
  const page1 = await funtil(isRep, `document.querySelector("#hello") && document.querySelector("#pic").complete ? {h: document.querySelector("#hello").textContent, ran: document.body.dataset.ran, img: document.querySelector("#pic").naturalWidth, origin: self.origin} : null`, 15000);
  check("the web tile shows the page, its script ran and its image loaded", page1?.h === "Panels e2e report v1" && page1.ran === "yes" && page1.img > 0, page1);
  check("sandboxed: the page has an opaque origin (no way into baton)", page1?.origin === "null", page1);
  const ico = await until(`(() => { const i = document.querySelector('.tab[data-tab="${rt}"] img.pic'); return i && i.complete && i.naturalWidth > 0 ? i.getAttribute("src") : null; })()`, 10000).catch(() => null);
  check("the tab shows the project's logo (.baton/icon.svg)", /projicon\.img\?root=.*proj/.test(ico || ""), ico);
  check("and so does the tile's title", await ev(`!!${P("TID").replace("TID", tid)}.querySelector(".ph img.pic")`));
  await shot("3-artifact");
  // the page is rewritten: a badge on the tile and a dot on its tab; clicking it reloads
  await ctl("/write", {path: "reports/demo/index.html", text: `<!doctype html><h1 id="hello">Panels e2e report v2</h1><img id="pic" src="pic.svg">`});
  const badge = await until(`!${P("TID").replace("TID", tid)}.querySelector(".ptupd").classList.contains("hidden") && !!document.querySelector('.tab[data-tab="${rt}"] .tupd')`, 25000).catch(() => null);
  check("a rewritten page puts an 'updated' badge on its tile and a dot on its tab", !!badge);
  await ev(`${P("TID").replace("TID", tid)}.querySelector(".ptupd").click(); true`);
  const page2 = await funtil(isRep, `document.querySelector("#hello")?.textContent === "Panels e2e report v2"`, 20000);
  check("clicking the badge reloads it and clears it", !!page2 && await ev(`${P("TID").replace("TID", tid)}.querySelector(".ptupd").classList.contains("hidden") && !document.querySelector('.tab[data-tab="${rt}"] .tupd')`));
  await ev(`window.__opened = []; window.open = u => { __opened.push(u); return null; }; ${P("TID").replace("TID", tid)}.querySelector('[data-pact="full"]').click(); __opened[0] || ""`).then(u =>
    check("'open full' opens the page itself, at an absolute address", /^https?:\/\/[^/]+\/r\/[0-9a-f]{20}\/demo\/$/.test(u), u));
  const nart = await ev(`ws.tabs.filter(t => t.name === "Reports").length`);
  await sleep(2500);
  check("it opens once, not on every poll", nart === 1 && await ev(`ws.tabs.filter(t => t.name === "Reports").length === 1 && ws.tabs.find(t => t.name === "Reports").slots.length === 1`));

  // 7. project tabs: the logo when there is one, else a coloured initial; the session's terminal tile has it too
  await ev(`addTab({name: "proj", kind: "project", rule: ${JSON.stringify(tilde(WD + "/proj"))}}); true`);
  const pimg = await until(`(() => { const i = document.querySelector(".tab.on img.pic"); return i && i.complete && i.naturalWidth > 0; })()`, 8000).catch(() => null);
  check("a project tab shows the project's logo", !!pimg);
  const term = await until(`!!document.querySelector('#ws > .panel.tile[data-key="${pane}"] .ph img.pic')`, 10000).catch(() => null);
  check("and the session working there shows it on its tile", !!term);
  await ev(`addTab({name: "plain", kind: "project", rule: ${JSON.stringify(tilde(WD + "/plain"))}}); true`);
  const ini = await until(`(() => { const i = document.querySelector(".tab.on .pic.ini"); return i ? {t: i.textContent, c: i.style.getPropertyValue("--pc")} : null; })()`, 8000).catch(() => null);
  check("one without a logo shows its initial on a colour of its own", ini?.t === "P" && /oklch/.test(ini.c), ini);
  await shot("4-icons");

  // 8. the copilot's open card: a panel tile, in the tab it names (made if missing)
  await ev(`copToggle(true); true`); await until(`!!COP.items && !COP.loading`, 15000);
  await ev(`COP.items.push({k: "ai", t: "", acts: [{do: "open", kind: "sketch", target: "flow", title: "Approve flow", tab: "Sketches", why: "e2e"}]}); copDraw(); copApprove(COP.items.length - 1, 0); true`);
  const op = await until(`curTab().name === "Sketches" && curTab().slots.some(sl => sl.pin === "@sketch:flow") ? COP.items[COP.items.length - 1].acts[0].done : null`, 8000).catch(() => null);
  check("an open card puts the tile in the tab it names", op === "opened in tab Sketches", op);
  const snap = await ev(`ws.tabs.map(t => ({name: t.name, panels: ptOf(t), art: !!t.art}))`);
  check("what the copilot is told lists panel tiles and artifact tabs", snap.some(t => t.name === "Reports" && t.art && t.panels[0]?.kind === "web") && snap.some(t => t.name === "Board" && t.panels[0]?.id === "concepts"), snap);
  await shot("5-open-card");
} catch (e) { ok = false; console.log("FAIL  " + e.message); }
finally { try { ws?.close(); } catch (e) {} proc.kill(); await sleep(1000); try { rmSync(prof, {recursive: true, force: true, maxRetries: 5}); } catch (e) {} }
console.log(ok ? "\nall passed" : "\nFAILED"); process.exit(ok ? 0 : 1);
