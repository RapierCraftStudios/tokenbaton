// baton desktop: the tokenbaton console in its own window, so terminal keys (Ctrl+W, Ctrl+T, Ctrl+N, Ctrl+R…)
// go to your sessions instead of closing or reloading a browser tab.
const {app, BrowserWindow, Menu, shell, session, Notification} = require("electron");
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const os = require("os");
const {spawn} = require("child_process");

app.setPath("userData", path.join(app.getPath("appData"), "baton"));   // stays %APPDATA%\baton whatever the display name
const CONF = path.join(app.getPath("userData"), "config.json");
const STATE = path.join(app.getPath("userData"), "window.json");
const read = (f, d) => { try { return Object.assign(d, JSON.parse(fs.readFileSync(f, "utf8"))); } catch (e) { return d; } };
// the baton address: config.json on this PC, else the one build.sh baked in (BATON_URL), else this machine
const conf = read(CONF, {url: require("./package.json").batonUrl || "http://localhost:7461/"});
if (!fs.existsSync(CONF)) { fs.mkdirSync(path.dirname(CONF), {recursive: true}); fs.writeFileSync(CONF, JSON.stringify(conf, null, 2)); }
// httpsUrl (only once you switch baton to HTTPS: "https://<machine>.ts.net:<port>/" in config.json): used first,
// with url as the fallback when it can't be reached. Not set, nothing changes.
const httpUrl = conf.url, start = conf.httpsUrl || conf.url;
const origin = new URL(start).origin, httpOrigin = new URL(httpUrl).origin;

// plain-HTTP baton over the tailnet: let that origin count as secure (system notifications, the microphone for voice)
app.commandLine.appendSwitch("unsafely-treat-insecure-origin-as-secure", httpOrigin);
// the *.ts.net name resolves to baton's tailnet IP here even where MagicDNS doesn't (the certificate needs the name)
if (conf.httpsUrl && /\.ts\.net$/.test(new URL(conf.httpsUrl).hostname) && /^100\./.test(new URL(httpUrl).hostname))
  app.commandLine.appendSwitch("host-resolver-rules", `MAP ${new URL(conf.httpsUrl).hostname} ${new URL(httpUrl).hostname}`);
// Windows assistive tech (Voice Access, a screen reader) makes Chromium mirror the page into an accessibility tree in this
// process, node by node, each one a Windows event sent from this thread: about 1 ms each on the owner's PC (2026-12-22), where
// that held it for seconds. The page keeps its terminals out of the tree (aria-hidden), which is ~98 % of the events; a big
// change of view still sends hundreds. config.json "accessibility": "off" leaves the web content out altogether: no events, no
// blocks, but Voice Access and screen readers then can't see baton's buttons. The default leaves it to Windows, as before.
if (conf.accessibility === "off") app.commandLine.appendSwitch("disable-renderer-accessibility");
app.setAppUserModelId("io.tokenbaton.baton");

if (!app.requestSingleInstanceLock()) app.quit();
let win, quitting = false;

// ── watchdog: any block of this (the main) process over 200 ms goes to <userData>/diag/diag.jsonl with what was running ──
// Windows calls the app "not responding" when this thread stops taking messages, so the log has to come from another
// thread: this one stamps a shared clock every 50 ms, a worker reads it and writes the log (this thread never writes it).
// Inline, not a file of its own: the self-update of installed apps carries main.js, package.json and icon.png only.
//   {"e":"block"}  written while it is still going on (at 200 ms, then at 1, 3, 10 s): how long, which handler of ours, or native
//   {"e":"end"}    its full length, and the state right after: accessibility modes, each process's CPU, memory, windows
//   {"e":"stat"}   once a minute: memory, heap, blocks so far
// Ctrl+Shift+F10, or a block of 1 s and more (twice per run at most), records the next 20 s: a Chromium trace, a CPU profile
// of this process's JavaScript, and (key only: it stops this thread while it writes) a heap snapshot.
// config.json: "diag": false turns all of it off.
const DIAG_DIR = path.join(app.getPath("userData"), "diag");
const BLOCK_MS = 200, BEAT_MS = 50;
const WATCH_SRC = String.raw`
const {workerData: d, parentPort} = require("worker_threads"), fs = require("fs"), path = require("path");
const t = new Float64Array(d.sab, 0, 2), c = new Int32Array(d.sab, 16, 2), F = path.join(d.dir, "diag.jsonl");
const now = () => performance.timeOrigin + performance.now();
let out = [], busy = false;
const log = o => { out.push(JSON.stringify({t: new Date().toISOString(), pid: process.pid, ...o}) + "\n"); flush(); };
async function flush() {
  if (busy || !out.length) return; busy = true;
  try {
    await fs.promises.mkdir(d.dir, {recursive: true});
    const st = await fs.promises.stat(F).catch(() => null); if (st && st.size > 5e6) await fs.promises.rename(F, F + ".1").catch(() => {});
    const b = out; out = []; await fs.promises.appendFile(F, b.join(""));
  } catch (e) {} busy = false; if (out.length) setTimeout(flush, 200);
}
let at = 0, told = 0, n = 0, worst = 0, total = 0, last = now(), slept = 0; const STEPS = [d.block, 1000, 3000, 10000, 30000];
setInterval(() => {
  const n0 = now(), own = n0 - last; last = n0;
  if (own > 1000) slept = n0;                    // this thread stood still too: the PC slept or had no CPU to give, not a block of ours
  const beat = t[0], gap = n0 - beat;
  if (at && beat > at) { const ms = Math.round(beat - at); at = 0; told = 0;
    if (!slept || slept < beat - ms) { n++; total += ms; worst = Math.max(worst, ms); } }
  if (gap > d.block && n0 - slept > 2000) { at ||= beat; const was = told; while (told < STEPS.length && gap >= STEPS[told]) told++;
    if (told > was) log({e: "block", ms: Math.round(gap), in: d.names[c[0]] || "native", after: d.names[c[1]] || ""}); }
}, 25);
parentPort.on("message", m => log(m.e === "stat" ? {...m, blocks: n, worst, blocked: total} : m));
`;
const NAMES = ["", "timer", "app message", "console message", "key", "window opened", "navigation", "title", "load failed", "window state", "update check", "update", "pop-out", "startup", "capture", "permission"];
const sab = new SharedArrayBuffer(24), beatT = new Float64Array(sab, 0, 2), beatC = new Int32Array(sab, 16, 2);
const wall = () => performance.timeOrigin + performance.now();
// tr(what, fn): fn, with "what" on record as the thing running while it runs
const tr = (what, fn) => { const i = Math.max(0, NAMES.indexOf(what)); return (...a) => { const p = beatC[0]; beatC[0] = i; try { return fn(...a); } finally { beatC[0] = p; beatC[1] = i; } }; };
let watcher = null, captures = 0, capturing = false;
const say = o => { try { watcher?.postMessage(o); } catch (e) {} };
function diagState() {
  const o = {}, mb = kb => Math.round(kb / 1024);
  try { o.ax = app.getAccessibilitySupportFeatures(); } catch (e) {}
  try { o.procs = app.getAppMetrics().map(m => ({type: m.type, pid: m.pid, cpu: +m.cpu.percentCPUUsage.toFixed(1), priv: mb(m.memory.privateBytes || 0), ws: mb(m.memory.workingSetSize)})); } catch (e) {}
  try { const m = process.memoryUsage(); o.rss = Math.round(m.rss / 1048576); o.heap = Math.round(m.heapUsed / 1048576); o.ext = Math.round(m.external / 1048576); } catch (e) {}
  try { o.wins = BrowserWindow.getAllWindows().map(w => (w === win ? "main" : "pop") + (w.isFocused() ? "*" : "") + (w.isMinimized() ? "-" : "")).join(" "); } catch (e) {}
  return o;
}
function watchdog() {
  if (conf.diag === false || watcher) return;
  const {Worker} = require("worker_threads");
  beatT[0] = wall();
  try { watcher = new Worker(WATCH_SRC, {eval: true, workerData: {sab, dir: DIAG_DIR, block: BLOCK_MS, names: NAMES}}); } catch (e) { watcher = null; return; }
  watcher.on("error", () => { watcher = null; }); watcher.unref();
  setInterval(() => {
    const n = wall(), gap = n - beatT[0]; beatT[0] = n;
    if (gap <= BLOCK_MS + BEAT_MS || gap > 600000) return;
    say({e: "end", ms: Math.round(gap - BEAT_MS), ...diagState()});
    if (gap > 1000 && captures < 2 && NAMES[beatC[1]] !== "capture") { captures++; capture(false); }
  }, BEAT_MS);
  const stat = () => say({e: "stat", up: Math.round(process.uptime()), ...diagState()});
  say({e: "start", ver: app.getVersion(), electron: process.versions.electron, args: process.argv.slice(1)});
  setTimeout(stat, 15000); setInterval(stat, 60000);
  for (const m of String(process.env.BATON_DIAG_HEAP || "").split(",").filter(Boolean)) setTimeout(() => {     // tests: heap snapshots at these minutes
    const f = path.join(DIAG_DIR, "heap-" + m + "min.heapsnapshot"); fs.mkdirSync(DIAG_DIR, {recursive: true});
    tr("capture", () => require("v8").writeHeapSnapshot(f))(); say({e: "capture", files: [f]});
  }, +m * 60000);
  app.on("accessibility-support-changed", (e, on) => say({e: "accessibility", on, ...diagState()}));
  app.on("child-process-gone", (e, d) => say({e: "gone", type: d.type, reason: d.reason, code: d.exitCode}));
}
async function capture(heap, secs = 20) {
  if (capturing) return; capturing = true;
  const id = new Date().toISOString().replace(/[:.]/g, "-"), f = x => path.join(DIAG_DIR, id + x), files = [];
  try {
    await fs.promises.mkdir(DIAG_DIR, {recursive: true});
    const old = (await fs.promises.readdir(DIAG_DIR)).filter(n => /^\d{4}-.*\.(json|cpuprofile|heapsnapshot)$/.test(n)).sort();
    for (const n of old.slice(0, -9)) await fs.promises.unlink(path.join(DIAG_DIR, n)).catch(() => {});    // the last few captures are enough
    const {contentTracing} = require("electron"), ins = new (require("inspector").Session)(); ins.connect();
    const post = (m, p) => new Promise((ok, no) => ins.post(m, p, (e, r) => (e ? no(e) : ok(r))));
    await contentTracing.startRecording({recording_mode: "record-until-full", trace_buffer_size_in_kb: 60000, included_categories: ["toplevel", "accessibility", "ui", "views", "browser", "mojom", "IndexedDB", "gpu"], excluded_categories: ["*"]});
    await post("Profiler.enable"); await post("Profiler.start");
    await new Promise(r => setTimeout(r, secs * 1000));
    const {profile} = await post("Profiler.stop"); ins.disconnect();
    await fs.promises.writeFile(f(".cpuprofile"), JSON.stringify(profile)); files.push(f(".cpuprofile"));
    files.push(await contentTracing.stopRecording(f(".json")));
    if (heap) { tr("capture", () => require("v8").writeHeapSnapshot(f(".heapsnapshot")))(); files.push(f(".heapsnapshot")); }
    say({e: "capture", files});
  } catch (e) { say({e: "capture", error: String(e && e.message || e), files}); }
  capturing = false;
}
const focusWin = w => { if (w && !w.isDestroyed()) { if (w.isMinimized()) w.restore(); w.show(); w.focus(); } };
app.on("second-instance", () => focusWin(win));
app.on("before-quit", () => { quitting = true; });

const WEBPREFS = {spellcheck: false, contextIsolation: true, sandbox: true};
const ICON = path.join(__dirname, "icon.png");
const ours = url => { try { return [origin, httpOrigin].includes(new URL(url).origin); } catch (e) { return false; } };
const outside = url => { if (/^https?:\/\//i.test(url)) shell.openExternal(url); };   // web links only: never file:, ms-…: or other handlers
// a report page (baton's /r/<key>/…: a web tile's "open full size") is a page to read, not part of baton: your browser
// opens it, at baton's plain address (the *.ts.net name may resolve only inside this app). The key in the path is its permission.
const report = url => { try { const u = new URL(url); return ours(url) && /^\/r\/[0-9a-f]{20}\//.test(u.pathname) ? httpOrigin + u.pathname + u.search : ""; } catch (e) { return ""; } };

// ── pop-out windows: one per view ("tab:…", "session:…", "tile:…"), their bounds remembered in popouts.json ──
const POPS = path.join(app.getPath("userData"), "popouts.json");
const VIEW_RE = /^(tab|session|tile):[^\s]{1,200}$/;
const isView = v => typeof v === "string" && VIEW_RE.test(v);
// pv (the page's version): the cached page every pop-out shares, with the view in the hash (see POPC.fastUrl in the page)
const popUrl = (view, base, pv) => new URL(/^[0-9a-f]{1,16}$/.test(pv || "") ? "/?pv=" + pv + "#view=" + encodeURIComponent(view) : "/?view=" + encodeURIComponent(view), base || start).href;
const viewOf = url => { try { const v = new URL(url).searchParams.get("view"); return isView(v) ? v : null; } catch (e) { return null; } };
const num = v => (typeof v === "number" && isFinite(v) ? Math.round(v) : undefined);
const ovl = (r, a) => Math.max(0, Math.min(r.x + r.width, a.x + a.width) - Math.max(r.x, a.x)) * Math.max(0, Math.min(r.y + r.height, a.y + a.height) - Math.max(r.y, a.y));
const DEF_W = 900, DEF_H = 640;
// where a pop-out goes: {x, y, width, height}, always inside a display that exists now
function placePop(saved, msg, cursor, displays, mainBounds) {
  saved = saved || {}; msg = msg || {};
  const wa = d => d.workArea || d.bounds || d;
  const ds = (displays && displays.length ? displays : [{workArea: {x: 0, y: 0, width: 1920, height: 1080}}]).map(wa);
  const sw = num(saved.width) > 0 && num(saved.height) > 0 ? {width: num(saved.width), height: num(saved.height)} : null;
  const mw = num(msg.w) > 0 && num(msg.h) > 0 ? {width: num(msg.w), height: num(msg.h)} : null;
  const size = sw || mw || {width: DEF_W, height: DEF_H};
  let x, y;
  if (msg.drop && cursor) { x = cursor.x - 40; y = cursor.y - 20; }
  else if (num(saved.x) !== undefined && num(saved.y) !== undefined) { x = saved.x; y = saved.y; }
  else if (num(msg.x) !== undefined && num(msg.y) !== undefined) { x = msg.x; y = msg.y; }
  else if (mainBounds) { x = mainBounds.x + 60; y = mainBounds.y + 60; }
  else { x = ds[0].x + 60; y = ds[0].y + 60; }
  const r = {x, y, ...size};
  let best = null, bo = 0;
  for (const a of ds) { const o = ovl(r, a); if (o > bo) { bo = o; best = a; } }
  if (!best && mainBounds) {            // the saved monitor is gone: use the one the main window is on
    const cx = mainBounds.x + mainBounds.width / 2, cy = mainBounds.y + mainBounds.height / 2;
    best = ds.find(a => cx >= a.x && cx < a.x + a.width && cy >= a.y && cy < a.y + a.height);
  }
  if (!best) best = ds[0];
  const width = Math.min(r.width, best.width), height = Math.min(r.height, best.height);
  return {
    x: Math.round(Math.max(best.x, Math.min(r.x, best.x + best.width - width))),
    y: Math.round(Math.max(best.y, Math.min(r.y, best.y + best.height - height))),
    width, height,
  };
}
const popStore = read(POPS, {});
const pops = new Map();                       // view -> BrowserWindow
let popSaveT = null;
const popFlush = () => { clearTimeout(popSaveT); popSaveT = null; try { fs.writeFileSync(POPS, JSON.stringify(popStore)); } catch (e) {} };
// while you move or resize one: written off this thread, whole or not at all; at close, popFlush writes it before the app goes
const popSave = async () => { popSaveT = null; try { await fs.promises.writeFile(POPS + ".new", JSON.stringify(popStore)); if (!quitting) await fs.promises.rename(POPS + ".new", POPS); } catch (e) {} };
const popSoon = () => { if (!popSaveT) popSaveT = setTimeout(popSave, 500); };
function popRemember(view, w, open) {
  if (!w.isDestroyed() && !w.isMinimized()) {
    const max = w.isMaximized(), b = w.getNormalBounds ? w.getNormalBounds() : w.getBounds();
    popStore[view] = {...popStore[view], x: b.x, y: b.y, width: b.width, height: b.height, max};
  }
  popStore[view] = {...popStore[view], open};
}
function openPop(view, msg) {
  if (!isView(view)) return null;
  const have = pops.get(view);
  if (have && !have.isDestroyed()) { focusWin(have); return have; }
  msg = msg || {};
  const saved = popStore[view];
  const scr = require("electron").screen;
  const b = placePop(saved, msg, msg.drop ? scr.getCursorScreenPoint() : null, scr.getAllDisplays(), win && !win.isDestroyed() ? win.getBounds() : null);
  const w = new BrowserWindow({
    ...b, minWidth: 300, minHeight: 200, backgroundColor: "#0a0a0a", title: typeof msg.title === "string" && msg.title ? msg.title.slice(0, 200) : "baton",
    autoHideMenuBar: true, icon: ICON, webPreferences: WEBPREFS,
  });
  pops.set(view, w);
  if (saved && saved.max && !msg.drop) w.maximize();
  popStore[view] = {...saved, ...b, max: !!(saved && saved.max && !msg.drop), open: true}; popSoon();
  wire(w, popUrl(view));
  w.loadURL(popUrl(view, null, msg.pv));
  const track = () => { if (!w.isDestroyed() && !w.isMinimized()) popRemember(view, w, true); popSoon(); };
  w.on("move", track); w.on("resize", track);
  w.on("close", () => { popRemember(view, w, quitting); popFlush(); });   // closed by you → not reopened; closed by quitting → reopened
  w.on("closed", () => { if (pops.get(view) === w) pops.delete(view); });
  return w;
}
function onAppMessage(m, from) {
  if (typeof m !== "string" || !m.startsWith("baton-app:")) return;
  if (m === "baton-app:install") return install();
  if (m === "baton-app:dismiss") { dismissedAt = Date.now(); hideBanner(); return; }
  const sp = m.indexOf(" ");
  if (sp < 0) return;
  let d; try { d = JSON.parse(m.slice(sp + 1)); } catch (e) { return; }
  if (!d || typeof d !== "object") return;
  const cmd = m.slice(0, sp);
  if (cmd === "baton-app:pop") {
    openPop(d.view, {x: num(d.x), y: num(d.y), w: num(d.w), h: num(d.h), drop: d.drop === true, title: d.title, pv: typeof d.pv === "string" ? d.pv : ""});
  } else if (cmd === "baton-app:dock") {
    const w = pops.get(d.view); if (w && !w.isDestroyed()) w.close();
  } else if (cmd === "baton-app:focus") {
    focusWin(d.view === "main" ? win : pops.get(d.view));
  }
}

// the look and behaviour every baton window shares: the main window and the pop-outs
function wire(w, home) {
  const wc = w.webContents;
  wc.setUserAgent(wc.getUserAgent() + " baton-app/" + app.getVersion());
  // only app-level keys are taken here; everything else (Ctrl+W, Ctrl+T, Ctrl+R, …) reaches the page
  wc.on("before-input-event", tr("key", (e, i) => {
    if (i.type !== "keyDown") return;
    const c = i.control || i.meta, k = i.key.toLowerCase();
    if (k === "f5" || (c && i.shift && k === "r")) { wc.reloadIgnoringCache(); e.preventDefault(); }
    else if (k === "f11") { w.setFullScreen(!w.isFullScreen()); e.preventDefault(); }
    else if (k === "f12" || (c && i.shift && k === "i")) { wc.toggleDevTools(); e.preventDefault(); }
    else if (c && (k === "=" || k === "+")) { wc.setZoomLevel(wc.getZoomLevel() + 0.5); e.preventDefault(); }
    else if (c && k === "-") { wc.setZoomLevel(wc.getZoomLevel() - 0.5); e.preventDefault(); }
    else if (c && k === "0") { wc.setZoomLevel(0); e.preventDefault(); }
    else if (c && i.shift && k === "f10") { capture(true); e.preventDefault(); }      // what baton is doing, for 20 s, into diag/
  }));
  // links to anywhere else (GitHub, docs) open in your normal browser; our own ?view= pages open as pop-outs
  wc.setWindowOpenHandler(tr("window opened", ({url}) => {
    const r = report(url);
    if (r) outside(r);
    else if (!ours(url)) outside(url);
    else { const v = viewOf(url); if (v) openPop(v, {}); }
    return {action: "deny"};
  }));
  wc.on("will-navigate", (e, url) => {
    if (!ours(url)) { e.preventDefault(); outside(url); }
  });
  wc.on("console-message", tr("console message", (e, ...a) => {        // the update popup's buttons and the pop-out commands talk back this way
    onAppMessage(typeof e.message === "string" ? e.message : a[1], w);
  }));
  wc.on("page-title-updated", tr("title", (e, t) => {          // "(3) baton" → taskbar flash when something needs you
    const n = +((/^\((\d+)\)/.exec(t) || [])[1] || 0);
    if (n && !w.isFocused()) w.flashFrame(true);
    if (w === win && process.platform === "darwin") app.setBadgeCount(n);
  }));
  w.on("focus", () => w.flashFrame(false));
  // can't reach the server (tailnet down, box asleep): say so and retry
  wc.on("did-fail-load", (e, code, desc, url, main) => {
    if (!main || code === -3) return;
    if (conf.httpsUrl && url.startsWith(origin) && origin !== httpOrigin) { w.loadURL(home.replace(origin, httpOrigin)); return; }   // HTTPS not reachable: plain address
    w.loadURL("data:text/html," + encodeURIComponent(`<body style="background:#0a0a0a;color:#ddd;font:14px ui-monospace,monospace;padding:2em">
      <h3>baton can't reach ${origin}</h3><p>${desc}. Is Tailscale up on this computer? Retrying every 5 seconds…</p>
      <p style="color:#777">The address lives in ${CONF.replace(/\\/g, "/")}</p>
      <script>setTimeout(() => location.replace(${JSON.stringify(home)}), 5000)</script>`));
  });
}

function create() {
  const st = read(STATE, {width: 1500, height: 920});
  win = new BrowserWindow({
    x: st.x, y: st.y, width: st.width, height: st.height, minWidth: 600, minHeight: 400,
    backgroundColor: "#0a0a0a", title: "RapierCraft TokenBaton", autoHideMenuBar: true,
    icon: ICON, webPreferences: WEBPREFS,
  });
  if (st.max) win.maximize();
  wire(win, start);
  win.loadURL(start);
  const save = () => { if (!win.isMinimized()) fs.writeFileSync(STATE, JSON.stringify({...(win.isMaximized() ? read(STATE, {}) : win.getBounds()), max: win.isMaximized()})); };
  win.on("close", () => { quitting = true; save(); });   // closing the main window quits; pop-outs stay remembered as open
  win.webContents.on("did-finish-load", () => { if (offer && !installing && Date.now() - dismissedAt > REOFFER) showBanner(); });
  win.on("closed", () => { app.quit(); });
  for (const [view, s] of Object.entries(popStore)) if (s && s.open === true && isView(view)) openPop(view, {});   // pop-outs left open last time
}

// ── self-update: baton's server carries this app's newest code. A closable popup offers it; nothing installs until you click ──
const newer = (a, b) => { const x = String(a).split(".").map(Number), y = String(b).split(".").map(Number); for (let i = 0; i < 3; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0); return false; };
let offer = null, dismissedAt = 0, installing = false;
const REOFFER = 4 * 3600 * 1000;           // closed popups come back after 4 hours (and on the next launch)
async function checkUpdate() {
  if (installing) return;
  try {
    const r = await session.defaultSession.fetch(origin + "/app/bundle.json", {cache: "no-store"});
    if (!r.ok) return;
    const b = await r.json();
    if (!b.version || !newer(b.version, app.getVersion())) { offer = null; hideBanner(); return; }
    const changed = !offer || offer.version !== b.version;
    offer = b;
    if (changed || Date.now() - dismissedAt > REOFFER) showBanner();
  } catch (e) {}                                                          // offline: try later
}
function bannerJS(html) {
  return `(() => { document.getElementById("baton-upd")?.remove(); ${html ? `const d = document.createElement("div"); d.id = "baton-upd"; d.innerHTML = ${JSON.stringify(html)}; document.body.appendChild(d);` : ""} })()`;
}
function showBanner(state) {
  if (!win || !offer) return;
  const big = offer.runtime && offer.runtime !== process.versions.electron;
  const msg = state === "working" ? (big ? "Downloading the new version (about 160 MB)…" : "Installing…")
    : state === "failed" ? "The update didn't install. It'll be offered again." : `RapierCraft TokenBaton ${offer.version} is available <span style="opacity:.6">(you have ${app.getVersion()})</span>`;
  const btns = state === "working" ? "" : `${state === "failed" ? "" : `<a href="#" onclick="console.info('baton-app:install');return false" style="background:oklch(0.86 0.16 85);color:#000;padding:5px 12px;text-decoration:none;font-weight:700">Install and restart</a>`}<a href="#" onclick="console.info('baton-app:dismiss');return false" title="Not now" style="color:#999;text-decoration:none;padding:4px 8px;font-size:16px">✕</a>`;
  win.webContents.executeJavaScript(bannerJS(`<div style="position:fixed;right:18px;bottom:44px;z-index:2147483647;display:flex;align-items:center;gap:12px;background:#151515;color:#eee;border:1px solid #444;border-left:3px solid oklch(0.86 0.16 85);padding:10px 10px 10px 14px;font:13px ui-monospace,Menlo,Consolas,monospace;box-shadow:0 8px 30px #000a"><span>↑ ${msg}</span>${btns}</div>`)).catch(() => {});
}
function hideBanner() { win?.webContents.executeJavaScript(bannerJS("")).catch(() => {}); }
async function install() {
  if (!offer || installing) return;
  installing = true; showBanner("working");
  try {
    const b = offer;
    if (b.runtime && b.runtime !== process.versions.electron) return await fullUpdate(b);
    const h = crypto.createHash("sha256"), files = {};
    for (const f of ["main.js", "package.json", "icon.png"]) { files[f] = Buffer.from(b.files[f] || "", "base64"); h.update(f + "\0"); h.update(files[f]); }
    if (h.digest("hex") !== b.sha256) throw new Error("damaged in transit");
    for (const [f, buf] of Object.entries(files)) fs.writeFileSync(path.join(__dirname, f + ".new"), buf);
    for (const f of Object.keys(files)) fs.renameSync(path.join(__dirname, f + ".new"), path.join(__dirname, f));
    app.relaunch(); app.exit(0);
  } catch (e) { installing = false; dismissedAt = Date.now(); showBanner("failed"); setTimeout(hideBanner, 8000); }
}
async function fullUpdate(b) {     // a new Electron runtime: fetch the whole app, swap it in once this one has quit, start the new one
  if (process.platform !== "win32" || !b.full) throw new Error("no full build");
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "baton-update-")), zip = path.join(tmp, "baton.zip");
  const u = new URL(b.full, origin);                 // only ever from baton itself
  if (u.origin !== origin || !b.fullSha256) throw new Error("bad update address");
  const r = await session.defaultSession.fetch(u.href, {cache: "no-store"}); if (!r.ok) throw new Error("download failed");
  const buf = Buffer.from(await r.arrayBuffer());
  if (crypto.createHash("sha256").update(buf).digest("hex") !== b.fullSha256) throw new Error("download damaged");
  fs.writeFileSync(zip, buf);
  const inst = path.dirname(process.execPath), cmd = path.join(tmp, "update.cmd");
  fs.writeFileSync(cmd, [
    "@echo off", `:wait`, `tasklist /FI "PID eq ${process.pid}" | find "${process.pid}" >nul && (timeout /t 1 >nul & goto wait)`,
    `powershell -NoProfile -Command "Expand-Archive -Force '${zip}' '${tmp}\\x'"`,
    `robocopy "${tmp}\\x\\baton-win32-x64" "${inst}" /E /NFL /NDL /NJH /NJS /NP >nul`,
    `start "" "${process.execPath}"`, `rmdir /s /q "${tmp}\\x"`, ""].join("\r\n"));
  spawn("cmd.exe", ["/c", cmd], {detached: true, stdio: "ignore", windowsHide: true}).unref();
  app.exit(0);
}

Menu.setApplicationMenu(null);           // no menu, so no Ctrl+W "close window" accelerator
app.whenReady().then(tr("startup", () => {
  watchdog();
  const fromBaton = u => { try { return [origin, httpOrigin].includes(new URL(u).origin); } catch (e) { return false; } };
  session.defaultSession.setPermissionRequestHandler((wc, perm, cb, d) => {
    if (perm === "media")                  // voice dictation: the microphone only (never the camera), and only for baton
      return cb(fromBaton(d.requestingUrl) && (d.mediaTypes || []).length > 0 && d.mediaTypes.every(t => t === "audio"));
    cb(["notifications", "clipboard-read", "clipboard-sanitized-write"].includes(perm));
  });
  session.defaultSession.setPermissionCheckHandler((wc, perm, org, d) =>
    perm === "media" ? fromBaton(org) && (!d.mediaType || d.mediaType === "audio") : ["notifications", "clipboard-read", "clipboard-sanitized-write"].includes(perm));
  create();
  setTimeout(checkUpdate, 10 * 1000);
  setInterval(checkUpdate, 15 * 60 * 1000);
}));
app.on("window-all-closed", () => app.quit());

if (process.env.BATON_APP_TEST) module.exports = {watchdog, DIAG_DIR, placePop, isView, viewOf, popUrl, onAppMessage, openPop, popStore, pops};   // for tests only
