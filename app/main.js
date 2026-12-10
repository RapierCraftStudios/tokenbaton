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
app.setAppUserModelId("io.tokenbaton.baton");

if (!app.requestSingleInstanceLock()) app.quit();
let win;
app.on("second-instance", () => { if (win) { if (win.isMinimized()) win.restore(); win.focus(); } });

function create() {
  const st = read(STATE, {width: 1500, height: 920});
  win = new BrowserWindow({
    x: st.x, y: st.y, width: st.width, height: st.height, minWidth: 600, minHeight: 400,
    backgroundColor: "#0a0a0a", title: "RapierCraft TokenBaton", autoHideMenuBar: true,
    icon: path.join(__dirname, "icon.png"),
    webPreferences: {spellcheck: false, contextIsolation: true, sandbox: true},
  });
  if (st.max) win.maximize();
  const ua = win.webContents.getUserAgent() + " baton-app/" + app.getVersion();
  win.webContents.setUserAgent(ua);
  win.loadURL(start);

  const save = () => { if (!win.isMinimized()) fs.writeFileSync(STATE, JSON.stringify({...(win.isMaximized() ? read(STATE, {}) : win.getBounds()), max: win.isMaximized()})); };
  win.on("close", save);

  // only app-level keys are taken here; everything else (Ctrl+W, Ctrl+T, Ctrl+R, …) reaches the page
  win.webContents.on("before-input-event", (e, i) => {
    if (i.type !== "keyDown") return;
    const c = i.control || i.meta, k = i.key.toLowerCase();
    if (k === "f5" || (c && i.shift && k === "r")) { win.webContents.reloadIgnoringCache(); e.preventDefault(); }
    else if (k === "f11") { win.setFullScreen(!win.isFullScreen()); e.preventDefault(); }
    else if (k === "f12" || (c && i.shift && k === "i")) { win.webContents.toggleDevTools(); e.preventDefault(); }
    else if (c && (k === "=" || k === "+")) { win.webContents.setZoomLevel(win.webContents.getZoomLevel() + 0.5); e.preventDefault(); }
    else if (c && k === "-") { win.webContents.setZoomLevel(win.webContents.getZoomLevel() - 0.5); e.preventDefault(); }
    else if (c && k === "0") { win.webContents.setZoomLevel(0); e.preventDefault(); }
  });

  // links to anywhere else (GitHub, docs) open in your normal browser
  const ours = url => { try { return [origin, httpOrigin].includes(new URL(url).origin); } catch (e) { return false; } };
  const outside = url => { if (/^https?:\/\//i.test(url)) shell.openExternal(url); };   // web links only: never file:, ms-…: or other handlers
  win.webContents.setWindowOpenHandler(({url}) => { if (!ours(url)) outside(url); return {action: "deny"}; });
  win.webContents.on("will-navigate", (e, url) => {
    if (!ours(url)) { e.preventDefault(); outside(url); }
  });
  win.webContents.on("console-message", (e, ...a) => {        // the update popup's buttons talk back this way
    const m = typeof e.message === "string" ? e.message : a[1];
    if (m === "baton-app:install") install();
    else if (m === "baton-app:dismiss") { dismissedAt = Date.now(); hideBanner(); }
  });
  win.webContents.on("did-finish-load", () => { if (offer && !installing && Date.now() - dismissedAt > REOFFER) showBanner(); });
  win.webContents.on("page-title-updated", (e, t) => {          // "(3) baton" → taskbar flash when something needs you
    const n = +((/^\((\d+)\)/.exec(t) || [])[1] || 0);
    if (n && !win.isFocused()) win.flashFrame(true);
    if (process.platform === "darwin") app.setBadgeCount(n);
  });
  win.on("focus", () => win.flashFrame(false));
  // can't reach the server (tailnet down, box asleep): say so and retry
  win.webContents.on("did-fail-load", (e, code, desc, url, main) => {
    if (!main || code === -3) return;
    if (conf.httpsUrl && url.startsWith(origin) && origin !== httpOrigin) { win.loadURL(httpUrl); return; }   // HTTPS not reachable: plain address
    win.loadURL("data:text/html," + encodeURIComponent(`<body style="background:#0a0a0a;color:#ddd;font:14px ui-monospace,monospace;padding:2em">
      <h3>baton can't reach ${origin}</h3><p>${desc}. Is Tailscale up on this computer? Retrying every 5 seconds…</p>
      <p style="color:#777">The address lives in ${CONF.replace(/\\/g, "/")}</p>
      <script>setTimeout(() => location.replace(${JSON.stringify(start)}), 5000)</script>`));
  });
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
app.whenReady().then(() => {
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
});
app.on("window-all-closed", () => app.quit());
