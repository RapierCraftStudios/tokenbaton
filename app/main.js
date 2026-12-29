// baton desktop: the tokenbaton console in its own window, so terminal keys (Ctrl+W, Ctrl+T, Ctrl+N, Ctrl+R…)
// go to your sessions instead of closing or reloading a browser tab.
const {app, BrowserWindow, Menu, nativeImage, shell, session, Notification} = require("electron");
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const os = require("os");
const {spawn} = require("child_process");

// --instance=NAME: a second baton next to the first, for another machine's board: its own settings, window and taskbar button
const INST = ((process.argv.find(a => a.startsWith("--instance=")) || "").slice(11).toLowerCase().match(/^[a-z0-9-]{1,32}$/) || [""])[0];
app.setPath("userData", path.join(app.getPath("appData"), INST ? "baton-" + INST : "baton"));   // stays %APPDATA%\baton whatever the display name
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
const APP_ID = "io.tokenbaton.baton" + (INST ? "." + INST : "");
app.setAppUserModelId(APP_ID);
const NAME = (typeof conf.name === "string" && conf.name.slice(0, 24)) || "", LOCAL = /^(localhost|127\.0\.0\.1)$/.test(new URL(start).hostname);

if (!app.requestSingleInstanceLock()) app.quit();
let win, quitting = false;
const focusWin = w => { if (w && !w.isDestroyed()) { if (w.isMinimized()) w.restore(); w.show(); w.focus(); } };
app.on("second-instance", () => focusWin(win));
app.on("before-quit", () => { quitting = true; });

const WEBPREFS = {spellcheck: false, contextIsolation: true, sandbox: true};
const ICON_F = path.join(__dirname, "icon.png");
// the icon, with a dot in this instance's colour ("color": "#rrggbb" in config.json), so two batons differ in the taskbar
function dotIcon(color) {
  const img = nativeImage.createFromPath(ICON_F), {width: w, height: h} = img.getSize(), px = img.toBitmap();
  const [r, g, b] = [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16)), R = w * 0.25, cx = w - R - 1, cy = h - R - 1;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const d = Math.hypot(x - cx, y - cy), i = (y * w + x) * 4;
    if (d <= R) { const c = d > R * 0.8 ? [10, 10, 10] : [b, g, r]; px[i] = c[0]; px[i + 1] = c[1]; px[i + 2] = c[2]; px[i + 3] = 255; }
  }
  return nativeImage.createFromBitmap(px, {width: w, height: h});
}
const COLOR = /^#[0-9a-f]{6}$/i.test(conf.color || "") ? conf.color : "";
const ICON = COLOR ? dotIcon(COLOR) : ICON_F;
const ICO = path.join(app.getPath("userData"), "icon.ico");      // the same picture for shortcuts and the pinned button
if (COLOR && process.platform === "win32") try {
  const png = ICON.resize({width: 256, height: 256}).toPNG(), h = Buffer.alloc(22);
  h.writeUInt16LE(1, 2); h.writeUInt16LE(1, 4); h.writeUInt16LE(1, 10); h.writeUInt16LE(32, 12); h.writeUInt32LE(png.length, 14); h.writeUInt32LE(22, 18);
  fs.writeFileSync(ICO, Buffer.concat([h, png]));
} catch (e) {}
// a board on this computer ("start": the command and its arguments in config.json): started with the app; does nothing when it runs
function startBoard() {
  if (!LOCAL || !Array.isArray(conf.start) || !conf.start.length || !conf.start.every(a => typeof a === "string")) return;
  spawn(conf.start[0], conf.start.slice(1), {detached: true, stdio: "ignore", windowsHide: true}).on("error", () => {}).unref();
}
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
const popSoon = () => { if (!popSaveT) popSaveT = setTimeout(popFlush, 500); };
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
  wc.on("before-input-event", (e, i) => {
    if (i.type !== "keyDown") return;
    const c = i.control || i.meta, k = i.key.toLowerCase();
    if (k === "f5" || (c && i.shift && k === "r")) { wc.reloadIgnoringCache(); e.preventDefault(); }
    else if (k === "f11") { w.setFullScreen(!w.isFullScreen()); e.preventDefault(); }
    else if (k === "f12" || (c && i.shift && k === "i")) { wc.toggleDevTools(); e.preventDefault(); }
    else if (c && (k === "=" || k === "+")) { wc.setZoomLevel(wc.getZoomLevel() + 0.5); e.preventDefault(); }
    else if (c && k === "-") { wc.setZoomLevel(wc.getZoomLevel() - 0.5); e.preventDefault(); }
    else if (c && k === "0") { wc.setZoomLevel(0); e.preventDefault(); }
  });
  // links to anywhere else (GitHub, docs) open in your normal browser; our own ?view= pages open as pop-outs
  wc.setWindowOpenHandler(({url}) => {
    const r = report(url);
    if (r) outside(r);
    else if (!ours(url)) outside(url);
    else { const v = viewOf(url); if (v) openPop(v, {}); }
    return {action: "deny"};
  });
  wc.on("will-navigate", (e, url) => {
    if (!ours(url)) { e.preventDefault(); outside(url); }
  });
  wc.on("console-message", (e, ...a) => {        // the update popup's buttons and the pop-out commands talk back this way
    onAppMessage(typeof e.message === "string" ? e.message : a[1], w);
  });
  wc.on("page-title-updated", (e, t) => {          // "(3) baton" → taskbar flash when something needs you
    const n = +((/^\((\d+)\)/.exec(t) || [])[1] || 0);
    if (n && !w.isFocused()) w.flashFrame(true);
    if (w === win && process.platform === "darwin") app.setBadgeCount(n);
  });
  w.on("focus", () => w.flashFrame(false));
  // can't reach the server (tailnet down, box asleep): say so and retry
  wc.on("did-fail-load", (e, code, desc, url, main) => {
    if (!main || code === -3) return;
    if (conf.httpsUrl && url.startsWith(origin) && origin !== httpOrigin) { w.loadURL(home.replace(origin, httpOrigin)); return; }   // HTTPS not reachable: plain address
    w.loadURL("data:text/html," + encodeURIComponent(`<body style="background:#0a0a0a;color:#ddd;font:14px ui-monospace,monospace;padding:2em">
      <h3>${LOCAL ? "Starting this computer's board…" : `baton can't reach ${origin}`}</h3><p>${LOCAL ? "If this stays, run: tokenbaton board" : `${desc}. Is Tailscale up on this computer?`} Retrying every ${LOCAL ? "second" : "5 seconds"}…</p>
      <p style="color:#777">The address lives in ${CONF.replace(/\\/g, "/")}</p>
      <script>setTimeout(() => location.replace(${JSON.stringify(home)}), ${LOCAL ? 1000 : 5000})</script>`));
  });
}

function create() {
  const st = read(STATE, {width: 1500, height: 920});
  win = new BrowserWindow({
    x: st.x, y: st.y, width: st.width, height: st.height, minWidth: 600, minHeight: 400,
    backgroundColor: "#0a0a0a", title: NAME ? NAME + " · TokenBaton" : "RapierCraft TokenBaton", autoHideMenuBar: true,
    icon: ICON, webPreferences: WEBPREFS,
  });
  if (st.max) win.maximize();
  if (INST && process.platform === "win32")        // pinned to the taskbar, it starts as this instance again
    win.setAppDetails({appId: APP_ID, relaunchCommand: `"${process.execPath}" --instance=${INST}`, relaunchDisplayName: `TokenBaton ${NAME || INST}`, ...(COLOR ? {appIconPath: ICO, appIconIndex: 0} : {})});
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
    `start "" "${process.execPath}"${INST ? " --instance=" + INST : ""}`, `rmdir /s /q "${tmp}\\x"`, ""].join("\r\n"));
  spawn("cmd.exe", ["/c", cmd], {detached: true, stdio: "ignore", windowsHide: true}).unref();
  app.exit(0);
}

Menu.setApplicationMenu(null);           // no menu, so no Ctrl+W "close window" accelerator
app.whenReady().then(() => {
  const fromBaton = u => { try { return [origin, httpOrigin].includes(new URL(u).origin); } catch (e) { return false; } };
  session.defaultSession.setPermissionRequestHandler((wc, perm, cb, d) => {
    if (perm === "media")                  // voice dictation: the microphone only (never the camera), and only for baton
      return cb(fromBaton(d.requestingUrl) && (d.mediaTypes || []).length > 0 && d.mediaTypes.every(t => t === "audio"));
    cb(["notifications", "clipboard-read", "clipboard-sanitized-write"].includes(perm));
  });
  session.defaultSession.setPermissionCheckHandler((wc, perm, org, d) =>
    perm === "media" ? fromBaton(org) && (!d.mediaType || d.mediaType === "audio") : ["notifications", "clipboard-read", "clipboard-sanitized-write"].includes(perm));
  startBoard();
  create();
  setTimeout(checkUpdate, 10 * 1000);
  setInterval(checkUpdate, 15 * 60 * 1000);
});
app.on("window-all-closed", () => app.quit());

if (process.env.BATON_APP_TEST) module.exports = {placePop, isView, viewOf, popUrl, onAppMessage, openPop, popStore, pops};   // for tests only
