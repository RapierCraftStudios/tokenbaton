// GitHub tiles in a real browser, against a TEST instance only (tests/ghtiles/e2e.sh starts it and its control server):
//   node tests/ghtiles/e2e.mjs http://<host>:<port>/?t=<token> [--shots <dir>]
// Desktop 1440×900: a run tile (graph, edges, steps, the running job), live updates to failed (failures and tests up
// top, the log tail), one fetch per interval and none once finished, maximise and restore, a PR tile (required first,
// a check opens its run with its job selected), github.com links anywhere open baton's view (ctrl-click doesn't), the
// copilot's open card, auto-open into the tab of the linked project. Phone 390×844: full screen, a 44 px close, stages
// as a list of 44 px rows, a check opens its run in the sheet and ‹ comes back, nothing wider than the screen.
import {spawn} from "node:child_process";
import {existsSync, mkdirSync, mkdtempSync, readdirSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2];
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton"); process.exit(2); }
const {GHT_CTL: CTL, GHT_CTL_SECRET: SECRET, GHT_RUN: RUN, GHT_PR: PR, SHOTS_ONLY} = process.env;   // (+ GHT_ISSUE for screenshots)
const ctl = (path, body = {}) => fetch(CTL + path, {method: "POST", headers: {"X-Ctl": SECRET}, body: JSON.stringify(body)}).then(async r => { const t = await r.text(); if (!r.ok) throw new Error(path + ": " + t); return t; });
const arg = (k, d) => process.argv.includes(k) ? process.argv[process.argv.indexOf(k) + 1] : d;
const SHOTS = arg("--shots", "");
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-ght-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1440,900", ...(process.env.CHROME_FLAGS || "").split(" ").filter(Boolean), "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}, sessionId) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params, ...(sessionId ? {sessionId} : {})}));
  setTimeout(() => { if (pend[id]) { delete pend[id]; rej(new Error("no answer to " + method)); } }, 30000); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 150) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
// a report frame is sandboxed (an opaque origin, its own process): read it through its own target, else an isolated world
async function tev(match, expr) {
  const t = (await cdp("Target.getTargets")).targetInfos.filter(x => x.type === "iframe" && match(x)).pop(); if (!t) return null;
  const {sessionId} = await cdp("Target.attachToTarget", {targetId: t.targetId, flatten: true});
  try { const r = await cdp("Runtime.evaluate", {expression: expr, returnByValue: true}, sessionId); return r.exceptionDetails ? null : r.result.value; }
  finally { cdp("Target.detachFromTarget", {sessionId}).catch(() => {}); }
}
async function fev(match, expr) {
  const walk = t => [t, ...(t.childFrames || []).flatMap(walk)];
  const fr = walk((await cdp("Page.getFrameTree")).frameTree).find(f => match(f.frame)); if (!fr) return null;
  const {executionContextId} = await cdp("Page.createIsolatedWorld", {frameId: fr.frame.id, worldName: "e2e"});
  const r = await cdp("Runtime.evaluate", {expression: expr, contextId: executionContextId, returnByValue: true, awaitPromise: true});
  return r.exceptionDetails ? null : r.result.value;
}
async function funtil(match, expr, ms) { const end = Date.now() + ms; while (Date.now() < end) { const v = await tev(match, expr).catch(() => null) ?? await fev(match, expr).catch(() => null); if (v) return v; await sleep(300); } return null; }
const isRep = f => /\/r\/[0-9a-f]{20}\/ghlinks\//.test(f.url);
// a real click (or tap) on a link inside the report frame: the link's box in the frame plus the frame's box on the page
async function repClick(frameSel, id, {mods = 0, touch = false} = {}) {
  const fr = await ev(`(() => { const r = document.querySelector(${JSON.stringify(frameSel)}).getBoundingClientRect(); return {x: r.left, y: r.top}; })()`);
  const lr = await funtil(isRep, `(() => { const e = document.getElementById(${JSON.stringify(id)}); e?.scrollIntoView({block: "center"}); const r = e?.getBoundingClientRect(); return r && r.width ? {x: r.left + 20, y: r.top + r.height / 2} : null; })()`, 10000);
  const x = fr.x + lr.x, y = fr.y + lr.y;
  if (touch) { await cdp("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [{x, y}]}); await cdp("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []}); }
  else for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", {type, x, y, button: "left", clickCount: 1, modifiers: mods});
}
let ok = true, MAIN = "";
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 600) : ""}`); };
async function shot(name) {
  if (!SHOTS) return; mkdirSync(SHOTS, {recursive: true});
  const {data} = await cdp("Page.captureScreenshot", {format: "png"});
  writeFileSync(join(SHOTS, name + ".png"), Buffer.from(data, "base64")); console.log("shot", name);
}
const key = t => "@gh:" + t.toLowerCase();
const P = t => `document.querySelector('#ws > .panel.ptile[data-key="${key(t)}"]')`;
const calls = clear => ctl("/calls", {clear}).then(JSON.parse);
async function boot() { await until(`typeof COP === "object" && typeof D === "object" && !!D.sessions && booted && !!ws.tabs`, 20000, 250); await sleep(400); }
async function desktop() {
  await cdp("Emulation.setDeviceMetricsOverride", {width: 1440, height: 900, deviceScaleFactor: 1, mobile: false});
  await cdp("Page.navigate", {url: base}); await boot();
  await ev(`ws.mode = "term"; addTab({name: "deploys"}); render(true); true`).catch(() => ev(`ws.mode = "term"; render(true); true`));
}
async function phoneView() {
  await cdp("Emulation.setDeviceMetricsOverride", {width: 390, height: 844, deviceScaleFactor: 2, mobile: true});
  await cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await cdp("Page.navigate", {url: base}); await boot();
}

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  MAIN = list.find(t => t.type === "page").id;
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej : pend[j.id].res)(j.result || j.error); delete pend[j.id]; } };
  await new Promise(r => ws.onopen = r);
  await cdp("Page.enable"); await cdp("Runtime.enable");
  // real clicks give the page a user activation, so baton's leave-page guard asks before a navigation: say yes
  ws.addEventListener("message", m => { const j = JSON.parse(m.data); if (j.method === "Page.javascriptDialogOpening" && !j.sessionId) cdp("Page.handleJavaScriptDialog", {accept: true}).catch(() => {}); });
  ws.addEventListener("message", m => { const j = JSON.parse(m.data); if (j.method === "Runtime.exceptionThrown") console.log("page error:", (j.params.exceptionDetails.exception?.description || j.params.exceptionDetails.text || "").slice(0, 400)); });

  if (SHOTS_ONLY) {               // screenshots of another set of recordings (a real repo's): run and PR, desktop maximised and phone
    await desktop();
    await ev(`ghOpen(${JSON.stringify(RUN)}); true`);
    await until(`${P(RUN)}?.querySelector(".ghn") && true`, 30000);
    await ev(`(() => { const p = ${P(RUN)}; p.querySelector('[data-pact="max"]').click(); return true; })()`); await sleep(1500);
    await shot("real-run-desktop");
    await ev(`(() => { const b = ${P(RUN)}.querySelector(".ghv"); b.scrollTop = b.querySelector(".ghjob")?.offsetTop - 10 || 0; return true; })()`); await sleep(800);
    await shot("real-run-desktop-job");
    await ev(`(() => { const p = ${P(RUN)}; p.querySelector('[data-pact="max"]').click(); return true; })()`);
    await ev(`ghOpen(${JSON.stringify(PR)}); true`);
    await until(`${P(PR)}?.querySelector(".ghmd") && true`, 30000);
    await ev(`(() => { const p = ${P(PR)}; p.querySelector('[data-pact="max"]').click(); return true; })()`); await sleep(2500);
    await shot("real-pr-conversation");
    await ev(`${P(PR)}.querySelector('[data-ghtab="files"]')?.click(); true`); await sleep(2500);
    await shot("real-pr-files");
    await ev(`${P(PR)}.querySelector('[data-ghtab="checks"]')?.click(); true`); await sleep(800);
    await shot("real-pr-desktop");
    for (const [i, u] of (process.env.GHT_MORE || "").split(" ").filter(Boolean).entries()) {     // more real pages: "url url ..." → real-more-<i>.png
      const g = await ev(`ghTarget(${JSON.stringify(u)})`);
      await ev(`ghOpen(${JSON.stringify(g[0])}, 0, {ghtab: ${JSON.stringify(g[2])}}); true`); await until(`${P(g[0])}?.querySelector(".ghh") && true`, 30000);
      await ev(`${P(g[0])}.querySelector('[data-pact="max"]').click(); true`); await sleep(2500);
      await shot(`real-more-${i}`);
      await ev(`${P(g[0])}.querySelector('[data-pact="max"]').click(); true`); await sleep(300);
    }
    if (process.env.GHT_ISSUE) {
      await ev(`ghOpen(${JSON.stringify(process.env.GHT_ISSUE)}); true`); await until(`${P(process.env.GHT_ISSUE)}?.querySelector(".ghmd") && true`, 30000);
      await ev(`${P(process.env.GHT_ISSUE)}.querySelector('[data-pact="max"]').click(); true`); await sleep(2500);
      await shot("real-issue-desktop");
    }
    await phoneView();
    await ev(`ghOpen(${JSON.stringify(RUN)}); true`); await until(`document.querySelector("#ghfull .ghn") && true`, 30000); await sleep(800);
    await shot("real-run-phone");
    await ev(`ghSheet(${JSON.stringify(PR)}); true`); await until(`document.querySelector("#ghfull .ghmd") && true`, 30000); await sleep(2500);
    await shot("real-pr-phone-conversation");
    await ev(`document.querySelector('#ghfull [data-ghtab="checks"]').click(); true`); await sleep(800);
    await shot("real-pr-phone");
    throw "done";
  }

  // ── desktop ──
  await desktop();
  await calls(true);
  await ev(`ghOpen(${JSON.stringify(RUN)}); true`);
  const g = await until(`(() => { const p = ${P(RUN)}; if (!p || !p.querySelector(".ghn")) return null;
    return {title: p.querySelector(".tl .x").textContent, icon: p.querySelector(".picw .ghi")?.className, nodes: p.querySelectorAll(".ghn").length,
      paths: p.querySelectorAll(".ghg path").length, sel: p.querySelector(".ghn.sel .ghnn")?.textContent, steps: [...p.querySelectorAll(".ghsteps li")].map(l => l.className),
      log: p.querySelector(".ghlogw")?.textContent, status: p.querySelector(".ghs")?.textContent, live: p.querySelectorAll(".ghv [data-since]").length}; })()`, 20000);
  check("a run tile opens in the tab on screen, titled by its workflow and number", g.title === "Deploy to Production (Blue-Green) #412" && /run/.test(g.icon), g);
  check("the job graph: 11 jobs as nodes, the needs as 16 lines", g.nodes === 11 && g.paths === 16, g);
  check("the running job is selected, its steps listed with states", g.sel === "Deploy to Production" && g.steps.join() === "ok,ok,run,wait,wait,wait,wait", g);
  check("a running job's log waits for the job to end", /when this job finishes/.test(g.log) && /running/.test(g.status) && g.live >= 2, g);
  const geo = await ev(`(() => { const ns = [...${P(RUN)}.querySelectorAll(".ghn")].map(n => n.getBoundingClientRect()); const cols = new Set(ns.map(r => Math.round(r.left)));
    let over = 0; for (let i = 0; i < ns.length; i++) for (let j = i + 1; j < ns.length; j++) { const a = ns[i], b = ns[j]; if (a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom) over++; } return {cols: cols.size, over}; })()`);
  check("six columns by needs, no two nodes overlap", geo.cols === 6 && geo.over === 0, geo);
  await shot("1-run-running");

  // live: the tile asks every 5 s, the server asks GitHub every 3 s (GHT_EVERY in this test) whatever the number of tiles
  await ev(`ptOpen("gh", ${JSON.stringify(RUN)}, {tab: "second"}); true`);   // the same target in a second tab
  await calls(true); await sleep(9500);
  const c1 = (await calls(true)).filter(c => c === RUN.replace("#run/", "/").replace(/^/, "repos/").replace(/\/(\d+)$/, "/actions/runs/$1"));
  check("one shared fetch per interval however many tiles: ≤ 4 run calls in 9.5 s at 3 s", c1.length >= 2 && c1.length <= 4, c1.length);
  await ctl("/state", {s: "failed"});
  const f = await until(`(() => { const p = ${P(RUN)}; const pr = p?.querySelector(".ghprob"); if (!pr) return null;
    return {status: p.querySelector(".ghs").textContent, icon: p.querySelector(".picw .ghi").className, job: pr.querySelector(".ghpj b").textContent, step: pr.querySelector(".ghpj span")?.textContent,
      notes: [...pr.querySelectorAll(".ghnote")].map(x => x.textContent), tests: [...pr.querySelectorAll(".ghtests li")].map(x => x.textContent), sel: p.querySelector(".ghn.sel .ghnn")?.textContent}; })()`, 20000);
  check("it follows the run to its end by itself: failed", /failed/.test(f.status) && /bad/.test(f.icon), f);
  check("the failing job and step up top, with its annotation", f.job === "Post-Deploy Smoke Tests" && f.step === "step: Run smoke suite" && f.notes.some(n => /Traffic stays on blue/.test(n)) && !f.notes.some(n => /exit code/.test(n)), f);
  check("the failing tests from its log", f.tests.some(t => /test_checkout_total_matches_cart/.test(t)) && f.tests.some(t => /test_login_redirects/.test(t)), f.tests);
  await ev(`${P(RUN)}.querySelector(".ghpj").click(); true`);
  const lg = await until(`(() => { const p = ${P(RUN)}, l = p.querySelector(".ghlog"); return l && {sel: p.querySelector(".ghn.sel .ghnn").textContent, err: l.querySelectorAll(".e").length, last: l.textContent.trim().split("\\n").pop(),
    bot: l.scrollHeight - l.scrollTop - l.clientHeight < 8, step: p.querySelector(".ghsteps li.bad .ghsn")?.textContent}; })()`, 10000);
  check("a click on the failure selects its job: steps with the failed one marked, the log tail scrolled to its end", lg.sel === "Post-Deploy Smoke Tests" && lg.step === "Run smoke suite" && lg.err === 2 && lg.bot, lg);
  await calls(true); await sleep(8000);
  const c2 = (await calls(true)).filter(c => /actions\/runs\/7001($|\/)/.test(c));
  check("finished: GitHub isn't asked again", c2.length === 0, c2);
  await shot("2-run-failed");
  // a node click selects that job
  await ev(`[...${P(RUN)}.querySelectorAll(".ghn")].find(n => n.textContent.includes("Build web")).click(); true`);
  const bw = await until(`(() => { const p = ${P(RUN)}; return p.querySelector(".ghjh b")?.textContent === "Build web" && {lit: p.querySelectorAll(".ghg path.on").length, ok: p.querySelectorAll(".ghsteps li.ok").length}; })()`, 6000);
  check("a node click shows that job; its lines light up", bw.lit === 2 && bw.ok === 5, bw);
  // maximise and restore
  const r0 = await ev(`(() => { const r = ${P(RUN)}.getBoundingClientRect(); return [r.width, r.height]; })()`);
  await ev(`${P(RUN)}.querySelector('[data-pact="max"]').click(); true`); await sleep(500);
  const r1 = await ev(`(() => { const p = ${P(RUN)}, r = p.getBoundingClientRect(), w = document.querySelector("#ws").getBoundingClientRect(); return {max: p.classList.contains("max"), w: r.width / w.width, h: r.height / w.height, two: p.querySelector(".ghjw") && getComputedStyle(p.querySelector(".ghjw")).gridTemplateColumns.split(" ").length}; })()`);
  check("maximise fills the work area; wide, steps and log sit side by side", r1.max && r1.w > 0.95 && r1.h > 0.9 && r1.two === 2, r1);
  await shot("3-run-max");
  await ev(`${P(RUN)}.querySelector('[data-pact="max"]').click(); true`); await sleep(400);
  const r2 = await ev(`(() => { const r = ${P(RUN)}.getBoundingClientRect(); return [r.width, r.height]; })()`);
  check("restore puts it back", Math.abs(r2[0] - r0[0]) < 3 && Math.abs(r2[1] - r0[1]) < 3, {r0, r2});

  // PR page (phase 2): the conversation first; GitHub's HTML sanitised again; files on demand
  await ev(`ghOpen(${JSON.stringify(PR)}); true`);
  const cv = await until(`(() => { const p = ${P(PR)}; const md = p?.querySelector(".ghmd"); if (!md) return null; const all = [...p.querySelectorAll(".ghmd *")];
    return {tab: p.querySelector(".ghtab.on")?.dataset.ghtab, strong: md.querySelector("strong")?.textContent, img: md.querySelector("img")?.getAttribute("src"), imgs: p.querySelectorAll(".ghmd img").length,
      bad: all.filter(e => /^(script|iframe|svg|style|object|embed)$/i.test(e.tagName)).length, attrs: all.flatMap(e => [...e.attributes].map(a => a.name)).filter(a => /^on|^style$/.test(a)),
      js: all.filter(e => e.tagName === "A" && /^javascript:/i.test(e.getAttribute("href") || "")).length, tracker: md.textContent.includes("[tracker]"), pwned: window.__pwned,
      box: !!md.querySelector('input[type="checkbox"][disabled][checked]'), table: !!md.querySelector("table th[align=left]"), rel: md.querySelector('a[href="https://github.com/acme/shop/pull/81"]')?.rel,
      tl: [...p.querySelectorAll(".ghtli")].length, rev: [...p.querySelectorAll(".ghcm .ghs")].map(x => x.className + ":" + x.textContent), meta: p.querySelector(".ghmeta").textContent,
      side: p.querySelector(".ghside")?.textContent}; })()`, 15000);
  check("a PR opens on its conversation: the description as GitHub renders it", cv.tab === "conv" && cv.strong === "2026-12-14" && /\+120/.test(cv.meta) && /3 files/.test(cv.meta), cv);
  check("sanitised: no script, iframe, svg or style, no on* or style attributes, no javascript: links, nothing ran", cv.bad === 0 && cv.attrs.length === 0 && cv.js === 0 && cv.pwned === undefined, cv);
  check("images: a repo image through baton's proxy; another host's dropped to its alt text", cv.imgs === 1 && /^\/api\/gh\/img\?u=https%3A%2F%2Fgithub\.com%2Facme%2Fshop%2Fblob%2Fdesign/.test(cv.img) && cv.tracker, cv);
  check("kept: task boxes (read-only), tables, links out (relative ones to github.com)", cv.box && cv.table && cv.rel === "noopener noreferrer", cv);
  check("timeline: the opening post, pushes, label, comment, reviews and a reference; reviewers summarised", cv.tl === 7 && cv.rev.some(r => /bad.*requested changes/.test(r)) && cv.rev.some(r => /ok.*approved/.test(r)) && /waiting on carol/.test(cv.side), cv);
  await shot("4a-pr-conversation");
  // phase 3: the issue the PR references opens as baton's issue tile (a link inside a GitHub view, too)
  await ev(`${P(PR)}.querySelector('.ghev a[href="https://github.com/acme/shop/issues/81"]').click(); true`);
  const iss = await until(`(() => { const p = ${P("acme/shop#issue/81")}; const md = p?.querySelector(".ghmd"); if (!md) return null;
    return {title: p.querySelector(".tl .x").textContent, st: p.querySelector(".ghs").textContent, b: md.querySelector("strong")?.textContent, start: md.querySelector("ol")?.getAttribute("start"),
      labs: [...p.querySelectorAll(".ghlab")].map(x => x.textContent), prs: [...p.querySelectorAll(".ghcl .ghc")].map(x => x.querySelector(".ghcw").textContent), side: p.querySelector(".ghside").textContent,
      tl: p.querySelectorAll(".ghtli").length, pwned: window.__pwned, scripts: p.querySelectorAll(".ghmd script").length, focus: curTab().slots[curTab().focus]?.pin}; })()`, 10000).catch(e => null);
  check("an issue link opens baton's issue tile: body, labels, milestone, assignees", iss && iss.title === "#81 Cart total rounding" && /open/.test(iss.st) && iss.b === "5 cents" && iss.start === "2"
    && iss.labs.join() === "bug,checkout" && /milestone December/.test(iss.side) && /assigned dev/.test(iss.side) && iss.focus === "@gh:acme/shop#issue/81", iss);
  check("its linked PRs (not other issues) and its timeline; nothing ran", iss && iss.prs.join() === "#88 · open" && iss.tl === 5 && iss.pwned === undefined && iss.scripts === 0, iss);
  await shot("4c-issue");
  await ev(`${P("acme/shop#issue/81")}.querySelector(".ghcl .ghc").click(); true`);
  check("a linked PR opens its PR tile", !!(await until(`curTab().slots[curTab().focus]?.pin === "${key(PR)}"`, 5000).catch(() => null)));
  // phase 4: a compare, a commit from it, a README (relative image and link), a folder, a file's #L lines
  const click = u => ev(`(() => { const a = document.createElement("a"); a.href = ${JSON.stringify(u)}; document.body.appendChild(a); a.dispatchEvent(new MouseEvent("click", {bubbles: true, cancelable: true, button: 0})); a.remove(); return true; })()`);
  const CMP = "acme/shop#compare/main...feature/x", COM = "acme/shop#commit/5be4c2d0a1f3e9b8c7d6e5f4a3b2c1d0e9f8a7b6";
  await click("https://github.com/acme/shop/compare/main...feature/x");
  const cp = await until(`(() => { const p = ${P(CMP)}; if (!p?.querySelector(".ghf")) return null; return {title: p.querySelector(".tl .x").textContent, meta: p.querySelector(".ghmeta").textContent,
    commits: [...p.querySelectorAll(".ghcl .ghc")].map(c => c.textContent), files: p.querySelectorAll(".ghf").length, open: p.querySelectorAll(".ghf.on").length}; })()`, 10000).catch(() => null);
  check("a compare link: ahead/behind, its commits newest first, its files (diffs drawn when open)", cp && cp.title === "main…feature/x" && /2 ahead, 0 behind/.test(cp.meta) && cp.commits.length === 2 && /^5be4c2d/.test(cp.commits[0]) && cp.files === 3 && cp.open === 2, cp);
  await ev(`${P(CMP)}.querySelector(".ghcl .ghc").click(); true`);
  const co = await until(`(() => { const p = ${P(COM)}; if (!p?.querySelector(".ghf")) return null; return {title: p.querySelector(".tl .x").textContent, msg: p.querySelector(".ghmsg")?.textContent, scripts: document.querySelectorAll(".ghv script").length,
    meta: p.querySelector(".ghmeta").textContent, files: p.querySelectorAll(".ghf").length, focus: curTab().slots[curTab().focus]?.pin}; })()`, 10000).catch(() => null);
  check("a commit in it opens the commit tile: message (as text), parent, its diffs", co && co.title === "5be4c2d fix: cart totals round to cents" && /window.__pwned=7/.test(co.msg) && co.scripts === 0 && /parent ccccccc/.test(co.meta) && co.files === 2 && co.focus === key(COM), co);
  await shot("4d-commit");
  const RD = "acme/shop#blob/main/docs/README.md";
  await click("https://github.com/acme/shop/blob/main/docs/README.md");
  const rd = await until(`(() => { const p = ${P(RD)}; const md = p?.querySelector(".ghreadme"); if (!md) return null; return {h1: md.querySelector("h1")?.textContent, img: md.querySelector("img")?.getAttribute("src"),
    a: md.querySelector("a")?.getAttribute("href"), scripts: md.querySelectorAll("script").length, pwned: window.__pwned}; })()`, 10000).catch(() => null);
  check("a README shows as GitHub renders it: a relative image through the proxy, a relative link resolved, nothing run", rd && rd.h1 === "Shop" && rd.img === "/api/gh/img?u=" + encodeURIComponent("https://github.com/acme/shop/blob/main/docs/arch.png")
    && rd.a === "https://github.com/acme/shop/blob/main/app/cart.py" && rd.scripts === 0 && rd.pwned === undefined, rd);
  await click("https://github.com/acme/shop/tree/main/app");
  const dr = await until(`(() => { const p = ${P("acme/shop#blob/main/app")}; if (!p?.querySelector(".ghcl")) return null; return [...p.querySelectorAll(".ghcl .ghc")].map(c => c.querySelector(".ghcn").textContent + "|" + c.getAttribute("href")); })()`, 10000).catch(() => null);
  check("a folder: folders first, each entry a link baton opens", dr && dr[0] === "templates/|https://github.com/acme/shop/tree/main/app/templates" && dr[1] === "auth.py|https://github.com/acme/shop/blob/main/app/auth.py", dr);
  await click("https://github.com/acme/shop/blob/main/app/cart.py#L30-L32");
  const fl3 = await until(`(() => { const p = ${P("acme/shop#blob/main/app/cart.py")}; const t = p?.querySelector(".ghcode"); if (!t) return null; const v = p.querySelector(".ghv"), mk = [...t.querySelectorAll("tr.mk")];
    const r = mk[0]?.getBoundingClientRect(), vr = v.getBoundingClientRect(); return {rows: t.querySelectorAll("tr").length, mk: mk.map(x => x.id), code: t.querySelector("#L3 td:last-child").textContent, inview: r && r.top >= vr.top && r.bottom <= vr.bottom}; })()`, 10000).catch(() => null);
  check("a file's #L30-L32 link: numbered lines, those three marked and in view, text shown as text", fl3 && fl3.rows === 40 && fl3.mk.join() === "L30,L31,L32" && fl3.inview && fl3.code === "line 3 <b>&amp;</b>", fl3);
  await shot("4e-file-lines");
  // a report shown in baton (a web tile: a sandboxed frame): a plain click on a GitHub link opens baton's tile here
  const RK = process.env.GHT_RKEY, RF = 'iframe.ptf[src*="/ghlinks/"]';
  await ev(`ptOpen("web", "/r/${RK}/ghlinks/", {title: "links"}); true`);
  check("a report tile shows the page", !!(await funtil(isRep, `document.getElementById("h")?.textContent`, 15000)));
  const focusWeb = () => ev(`(() => { const i = curTab().slots.findIndex(s => /^@web:/.test(s.pin || "")); focusSlot(i); return curTab().slots[curTab().focus].pin; })()`);
  await focusWeb();
  await repClick(RF, "iss");
  const ri = await until(`curTab().slots[curTab().focus]?.pin === ${JSON.stringify(key("acme/shop#issue/81"))} && ${P("acme/shop#issue/81")}?.querySelector(".ghmd") && true`, 8000).catch(() => null);
  check("a click on an issue link in the report opens baton's issue tile in this tab", !!ri);
  check("and the report stays where it was (not sent to github.com)", (await funtil(isRep, `document.getElementById("h") ? location.pathname : null`, 5000) || "").endsWith("/ghlinks/"));
  await focusWeb(); await repClick(RF, "job");
  check("a job link opens its run tile with that job selected", !!(await until(`curTab().slots[curTab().focus]?.pin === ${JSON.stringify(key(RUN))} && ${P(RUN)}.querySelector(".ghv").dataset.sel === "900003"`, 8000).catch(() => null)));
  const nsl = await ev(`ws.tabs.flatMap(t => t.slots).length`); await focusWeb();
  // ctrl/cmd-click: the page's script lets it through (a later listener sees it not prevented, then stops it so no tab opens)
  const cc = await funtil(isRep, `(() => { let seen = "none"; addEventListener("click", e => { seen = e.defaultPrevented ? "prevented" : "passed"; e.preventDefault(); }, {once: true});
    const a = document.getElementById("cmt"); for (const k of ["ctrlKey", "metaKey"]) { a.dispatchEvent(new MouseEvent("click", {bubbles: true, cancelable: true, button: 0, [k]: true})); if (seen !== "passed") return "x:" + seen; seen = "none"; addEventListener("click", e => { seen = e.defaultPrevented ? "prevented" : "passed"; e.preventDefault(); }, {once: true}); }
    a.dispatchEvent(new MouseEvent("click", {bubbles: true, cancelable: true, button: 1})); return seen; })()`, 5000);
  await sleep(500);
  check("ctrl/cmd and middle clicks are left to the browser (no tile)", cc === "passed" && await ev(`curTab().slots[curTab().focus]?.pin?.startsWith("@web:") && ws.tabs.flatMap(t => t.slots).length === ${nsl}`), cc);
  await focusWeb(); await sleep(500); await repClick(RF, "own");
  const own = await funtil(isRep, `document.body.dataset.own`, 5000);
  await repClick(RF, "root");
  const root = await funtil(isRep, `document.body.dataset.root`, 5000);
  check("a link the page handles itself, and a repo link baton has no view of, are left alone", own === "yes" && root === "stayed" && await ev(`curTab().slots[curTab().focus]?.pin?.startsWith("@web:")`), {own, root});
  await ev(`window.postMessage({src: "baton-report", t: "gh", url: "https://github.com/acme/shop/issues/81"}, "*"); true`); await sleep(300);
  check("a message that isn't from a report frame is ignored", await ev(`curTab().slots[curTab().focus]?.pin?.startsWith("@web:")`));
  await shot("4f-report-link");
  await ev(`${P(PR)}.querySelector('[data-ghtab="files"]').click(); true`);
  const fl = await until(`(() => { const p = ${P(PR)}; const fs = [...p.querySelectorAll(".ghf")]; if (fs.length < 3) return null;
    return {n: fs.length, open: fs.map(f => f.classList.contains("on")), add: fs[0].querySelectorAll("tr.a").length, del: fs[0].querySelectorAll("tr.d").length, ln: fs[0].querySelector("tr.a td:nth-child(2)")?.textContent,
      ren: fs[1].querySelector(".ghfn").textContent, bin: fs[2].textContent}; })()`, 10000);
  check("files: loaded when the tab opens; small diffs open, with line numbers", fl.n === 3 && fl.open.join() === "true,true,false" && fl.add === 3 && fl.del === 1 && fl.ln === "11", fl);
  check("a rename shows both names", fl.ren === "app/auth.py → app/login.py", fl);
  await ev(`[...${P(PR)}.querySelectorAll(".ghfh")][2].click(); [...${P(PR)}.querySelectorAll(".ghfh")][0].click(); true`);
  const fl2 = await ev(`[...${P(PR)}.querySelectorAll(".ghf")].map(f => f.classList.contains("on") + ":" + (f.querySelector(".ghlogn")?.textContent || ""))`);
  check("a file opens and closes on click; a binary says so and links to GitHub", fl2[0].startsWith("false") && /No diff to show/.test(fl2[2]) && fl2[2].startsWith("true"), fl2);
  await shot("4b-pr-files");
  await ev(`${P(PR)}.querySelector('[data-ghtab="checks"]').click(); true`);
  const pr = await until(`(() => { const p = ${P(PR)}; if (!p || !p.querySelector(".ghc")) return null; const secs = [...p.querySelectorAll(".ghsec")].map(s => s.textContent);
    return {title: p.querySelector(".tl .x").textContent, secs, first: p.querySelector(".ghcl .ghc .ghcn").textContent, firstBad: p.querySelector(".ghcl .ghc").classList.contains("bad"),
      second: [...p.querySelectorAll(".ghcl")][1]?.querySelector(".ghc .ghcn").textContent, out: !!p.querySelector('a.ghc[href^="https://ci.example.com"]'), status: p.querySelector(".ghs").textContent}; })()`, 15000);
  check("a PR tile: required checks first (red), then the rest, failing ones first", pr.title.startsWith("#88 Release") && /^required/i.test(pr.secs[0]) && pr.first === "CI" && pr.firstBad && pr.second === "Test API" && /checks failing/.test(pr.status), pr);
  check("a status context with no run links out", pr.out, pr);
  await shot("4-pr");
  await ev(`[...${P(PR)}.querySelectorAll(".ghc")].find(c => c.textContent.includes("Test Web")).click(); true`);
  const ci = await until(`(() => { const p = ${P("acme/shop#run/7002")}; return p && ptSpec(p.dataset.key)?.sel; })()`, 8000).catch(() => null);
  check("a check opens its run as a tile, its job selected", ci === 800007, ci);

  // links anywhere: baton's own view; ctrl-click goes to GitHub
  // (a listener last in line notes whether baton took the click, then stops the browser following the link)
  await ev(`window.__opened = []; window.open = u => { __opened.push(u); return null; }; addEventListener("click", e => { window.__dp = e.defaultPrevented; e.preventDefault(); }); true`);
  const lk = await ev(`(() => { const a = document.createElement("a"); a.href = "https://github.com/acme/shop/actions/runs/7001/job/900009"; a.target = "_blank"; a.textContent = "x"; a.id = "ghl";
    document.querySelector("#coplog, body").appendChild(a); const e = new MouseEvent("click", {bubbles: true, cancelable: true, button: 0}); window.__dp = "taken"; a.dispatchEvent(e); return window.__dp === "taken" && e.defaultPrevented; })()`);
  const lk2 = await ev(`(() => { const p = ${P(RUN)}; return {focus: curTab().slots[curTab().focus]?.pin, sel: p && +p.querySelector(".ghv").dataset.sel}; })()`);
  check("a github.com run link opens baton's tile (the job it names selected), not a new browser tab", lk && lk2.focus === key(RUN) && lk2.sel === 900009, {lk, lk2});
  const ck = await ev(`(() => { const e = new MouseEvent("click", {bubbles: true, cancelable: true, button: 0, ctrlKey: true}); document.querySelector("#ghl").dispatchEvent(e); return window.__dp; })()`);
  check("ctrl-click still goes to github.com", ck === false);
  await ev(`(() => { const a = document.createElement("a"); a.href = "https://github.com/acme/shop/pull/88/files"; document.body.appendChild(a); a.dispatchEvent(new MouseEvent("click", {bubbles: true, cancelable: true, button: 0})); a.remove(); return true; })()`);
  check("a PR's /files link opens its Files tab", !!(await until(`${P(PR)}?.querySelector(".ghtab.on")?.dataset.ghtab === "files"`, 5000).catch(() => null)));
  const oth = await ev(`(() => { const a = document.createElement("a"); a.href = "https://github.com/acme/shop/wiki/Home"; document.body.appendChild(a); const e = new MouseEvent("click", {bubbles: true, cancelable: true, button: 0}); a.dispatchEvent(e); a.remove(); return window.__dp; })()`);
  check("an unknown GitHub page stays a normal link", oth === false);
  await ev(`${P(RUN)}.querySelector('[data-pact="ghweb"]').click(); true`);
  check("the tile's ↗ opens the run on GitHub", (await ev(`__opened.pop()`)) === "https://github.com/acme/shop/actions/runs/7001");

  // the copilot's open card
  await ev(`untile(curTab().slots.findIndex(sl => sl.pin === "${key(PR)}")); true`);
  await ev(`copToggle(true); true`); await until(`!!COP.items && !COP.loading`, 15000);
  await ev(`COP.items.push({k: "ai", t: "", acts: [{do: "open", kind: "gh", target: ${JSON.stringify(PR)}, title: "release PR", why: "e2e"}]}); copDraw(); copApprove(COP.items.length - 1, 0); true`);
  const oc = await until(`curTab().slots.some(sl => sl.pin === "${key(PR)}") && COP.items[COP.items.length - 1].acts[0].done`, 8000).catch(() => null);
  check("the copilot's open card opens a GitHub tile", !!oc, oc);
  await ev(`copToggle(false); true`);

  // auto-open: the tracker poller's announcement lands in the project's tab, not the one on screen
  await ev(`addTab({name: "shop", kind: "project", rule: "~/Projects/shop"}); switchTab(ws.tabs.find(t => t.name === "deploys").id); true`).catch(e => console.log("tab", e.message));
  const here = await ev(`curTab().name`);
  await ctl("/announce", {target: "acme/shop#run/7009", why: "Deploy to Production started", dir: "~/Projects/shop", title: "Deploy to Production", once: "a1"});
  const ao = await until(`(() => { const t = ws.tabs.find(t => t.name === "shop"); return t && t.slots.some(sl => sl.pin === "@gh:acme/shop#run/7009") && curTab().name; })()`, 15000).catch(() => null);
  check("auto-open: a tile in the linked project's tab, without leaving the tab on screen", ao === here, {ao, here});
  await sleep(2500);
  check("it opens once", (await ev(`ws.tabs.flatMap(t => t.slots).filter(sl => sl.pin === "@gh:acme/shop#run/7009").length`)) === 1);

  // ── phone ──
  await ctl("/state", {s: "running"});
  await phoneView();
  await ev(`ghOpen(${JSON.stringify(RUN)}); true`);
  const ph = await until(`(() => { const s = document.querySelector("#ghfull"); if (!s || !s.querySelector(".ghn")) return null; const r = s.getBoundingClientRect(), x = s.querySelector("[data-ghx]").getBoundingClientRect();
    const rows = [...s.querySelectorAll(".ghstages .ghn")].map(n => Math.round(n.getBoundingClientRect().height)); const v = s.querySelector(".ghv");
    return {w: r.width, h: r.height, xw: Math.round(x.width), xh: Math.round(x.height), stages: s.querySelectorAll(".ghstage").length, rows: [...new Set(rows)], graph: !!s.querySelector(".ghg"),
      wide: v.scrollWidth - v.clientWidth, doc: document.documentElement.scrollWidth, ext: !!s.querySelector('a[data-ghout][href^="https://github.com/"]')}; })()`, 15000);
  check("phone: the view fills the screen", ph.w === 390 && ph.h === 844, ph);
  check("phone: a 44 px close, and Open on GitHub", ph.xw >= 44 && ph.xh >= 44 && ph.ext, ph);
  check("phone: stages as a list (6 stages, 44 px rows), not the wide graph", ph.stages === 6 && ph.rows.length === 1 && ph.rows[0] >= 44 && !ph.graph, ph);
  check("phone: nothing wider than the screen", ph.wide <= 0 && ph.doc <= 390, ph);
  await shot("5-phone-run");
  await ev(`ghSheet(${JSON.stringify(PR)}); true`);
  const pt = await until(`(() => { const s = document.querySelector("#ghfull"); const t = s?.querySelector(".ghtab"); if (!t || !s.querySelector(".ghmd")) return null; const v = s.querySelector(".ghv");
    return {h: Math.round(t.getBoundingClientRect().height), wide: v.scrollWidth - v.clientWidth, img: Math.round(s.querySelector(".ghmd img")?.getBoundingClientRect().width || 0)}; })()`, 10000);
  check("phone: the PR's tabs are 44 px, the conversation fits the screen", pt.h >= 44 && pt.wide <= 0 && pt.img <= 366, pt);
  await shot("6a-phone-pr-conv");
  await ev(`document.querySelector('#ghfull [data-ghtab="checks"]').click(); true`);
  await until(`document.querySelector("#ghfull .ghc") && true`, 10000);
  const rh = await ev(`Math.round(document.querySelector("#ghfull .ghc").getBoundingClientRect().height)`);
  check("phone: check rows are 44 px", rh >= 44, rh);
  await shot("6-phone-pr");
  await ev(`[...document.querySelectorAll("#ghfull .ghc")].find(c => c.textContent.includes("Test Web")).click(); true`);
  const ps = await until(`(() => { const s = document.querySelector("#ghfull"); return s.dataset.ght === "acme/shop#run/7002" && !!s.querySelector("[data-ghback]") && s.querySelector(".ghv").dataset.sel; })()`, 8000).catch(() => null);
  check("phone: a check opens its run in the sheet, with a back button", ps === "800007", ps);
  await ev(`document.querySelector("#ghfull [data-ghback]").click(); true`);
  check("phone: back returns to the PR", !!(await until(`document.querySelector("#ghfull").dataset.ght === ${JSON.stringify(PR)} && !document.querySelector("#ghfull [data-ghback]")`, 5000).catch(() => null)));
  await ev(`ghSheet("acme/shop#issue/81"); true`);
  const pi = await until(`(() => { const s = document.querySelector("#ghfull"); if (!s?.querySelector(".ghmd")) return null; const v = s.querySelector(".ghv"); return {wide: v.scrollWidth - v.clientWidth, h: Math.round(s.querySelector(".ghcl .ghc").getBoundingClientRect().height)}; })()`, 10000).catch(() => null);
  check("phone: an issue fits the screen, its linked PR rows are 44 px", pi && pi.wide <= 0 && pi.h >= 44, pi);
  await shot("6b-phone-issue");
  await ev(`document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true})); true`);
  check("phone: Escape closes it", await ev(`!document.querySelector("#ghfull")`));
  // phone: a report in the page sheet; a tap on a GitHub link opens baton's sheet over it, Escape goes back to the report
  await ev(`webSheet("/r/${process.env.GHT_RKEY}/ghlinks/", "links"); true`);
  await funtil(isRep, `document.getElementById("h")?.textContent`, 15000);
  await repClick("#webfull iframe", "iss", {touch: true});
  const rps = await until(`(() => { const g = document.querySelector("#ghfull"), w = document.querySelector("#webfull"); if (!g?.querySelector(".ghmd")) return null; const r = g.getBoundingClientRect(), x = g.querySelector("[data-ghx], .wfh .ib:last-child").getBoundingClientRect(), v = g.querySelector(".ghv");
    return {t: g.dataset.ght, full: r.left === 0 && r.top === 0 && r.width === innerWidth && r.height === innerHeight, top: document.elementFromPoint(innerWidth / 2, innerHeight / 2)?.closest("#ghfull") === g, under: !!w, x: Math.round(x.height), wide: v.scrollWidth - v.clientWidth}; })()`, 10000).catch(() => null);
  check("phone: a tap on a GitHub link in a report opens baton's sheet over it (full screen, 44 px close, fits 390 px)", rps && rps.t === "acme/shop#issue/81" && rps.full && rps.top && rps.under && rps.x >= 44 && rps.wide <= 0, rps);
  await shot("6c-phone-report-link");
  await ev(`document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true})); true`);
  check("phone: Escape closes the GitHub sheet and leaves the report open", await ev(`!document.querySelector("#ghfull") && !!document.querySelector("#webfull")`));
  await ev(`webSheet(null); true`);
  await ev(`addEventListener("click", e => { window.__dp = e.defaultPrevented; e.preventDefault(); }); true`);
  const tl = await ev(`(() => { const a = document.createElement("a"); a.href = "https://github.com/acme/shop/pull/88"; document.body.appendChild(a); const e = new MouseEvent("click", {bubbles: true, cancelable: true, button: 0}); window.__dp = "taken"; a.dispatchEvent(e); a.remove(); return window.__dp === "taken" && e.defaultPrevented && document.querySelector("#ghfull")?.dataset.ght; })()`);
  check("phone: a GitHub link opens the sheet", tl === PR, tl);
} catch (e) { if (e !== "done") { ok = false; console.log("FAIL  " + (e?.message || e)); } }
finally { try { ws?.close(); } catch (e) {} proc.kill(); await sleep(1000); try { rmSync(prof, {recursive: true, force: true, maxRetries: 5}); } catch (e) {} }
console.log(ok ? "\nall passed" : "\nFAILED"); process.exit(ok ? 0 : 1);
