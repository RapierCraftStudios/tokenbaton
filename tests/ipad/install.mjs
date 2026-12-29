// baton as a home-screen app (iPad, phone) and the microphone over HTTPS, against the TEST instance only, started with
// `tokenbaton-board-test start --https` (http :7462, https :7464). Never the real baton (:7461 / :7465).
//   BATON_TEST_TOKEN=… node tests/ipad/install.mjs https://<machine>.ts.net:7464 http://100.105.62.23:7462
// Checks: the manifest (name, start_url, display standalone, PNG icons) and the icons themselves, served before sign-in;
// the page's head (apple-touch-icon PNG, apple-mobile-web-app-*, status bar, theme-color, viewport-fit=cover);
// at iPad sizes, 390 px and desktop: no sideways overflow, first paint within budget, and with notch / home-bar insets
// (DevTools' safe-area override, as in standalone mode) the header, sides and the big talk button keep clear of them;
// over HTTPS getUserMedia works; over http the mic says why and names the HTTPS address.
// Headless Chromium over the DevTools protocol, as tests/voice/e2e.mjs (run it on the test runner: tests/on-runner, nice 19).
import {spawn} from "node:child_process";
import {mkdtempSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const [https, http] = process.argv.slice(2);
const bad = u => !u || /:(7461|7465)\b/.test(u);
if (bad(https) || bad(http) || !https.startsWith("https:") || !http.startsWith("http:")) {
  console.error("give the test instance's https and http addresses (:7464, :7462), never the real baton"); process.exit(2);
}
const token = process.env.BATON_TEST_TOKEN || "";
const FCP_BUDGET = +(process.env.FCP_BUDGET || 2500);
const chrome = process.env.CHROME || `${process.env.HOME}/.cache/ms-playwright/chromium-1234/chrome-linux64/chrome`;
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-install-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`,
  `--host-resolver-rules=MAP ${new URL(https).hostname} ${new URL(http).hostname}`, "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
  "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params})); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true});
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 250) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined ? "  · " + (typeof info === "string" ? info : JSON.stringify(info)) : ""}`); };
const pngSize = b => b.subarray(0, 8).toString("hex") === "89504e470d0a1a0a" ? [b.readUInt32BE(16), b.readUInt32BE(20)] : null;

const IPAD_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15";
const PHONE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Mobile/15E148 Safari/604.1";
const SIZES = [["ipad", 1180, 820], ["ipad", 820, 1180], ["ipad", 1024, 768], ["ipad", 1366, 1024], ["phone", 390, 844], ["desktop", 1440, 900]];

try {
  // ── the server: manifest and icons, before sign-in (iOS fetches them without the page's cookie) ──
  const man = await fetch(`${http}/manifest.json`).then(r => r.ok ? r.json() : null).catch(() => null);
  check("manifest served without sign-in", !!man);
  check("manifest: name, short_name, start_url, display standalone", man && man.name && man.short_name && man.start_url === "/" && man.display === "standalone", man && {name: man.name, start_url: man.start_url, display: man.display});
  for (const want of ["192x192", "512x512"]) {
    const ic = (man?.icons || []).find(i => i.sizes === want && i.type === "image/png");
    const b = ic && Buffer.from(await fetch(new URL(ic.src, http)).then(r => r.ok ? r.arrayBuffer() : new ArrayBuffer(0)));
    check(`manifest icon ${want} is a PNG of that size`, b && pngSize(b)?.join("x") === want, b ? pngSize(b) : "missing");
  }
  const r180 = await fetch(`${http}/icon-180.png`);
  check("/icon-180.png: a 180x180 PNG, cacheable, no sign-in", r180.ok && pngSize(Buffer.from(await r180.arrayBuffer()))?.join("x") === "180x180" && /max-age/.test(r180.headers.get("cache-control") || ""), r180.headers.get("cache-control"));

  // ── the browser ──
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise(r => ws.onopen = r);
  ws.onmessage = m => { const d = JSON.parse(m.data);
    if (d.method === "Runtime.exceptionThrown") console.log("  [page exception]", (d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text || "").slice(0, 300));
    if (d.id && pend[d.id]) { d.error ? pend[d.id].rej(new Error(d.error.message)) : pend[d.id].res(d.result); delete pend[d.id]; } };
  await cdp("Page.enable"); await cdp("Runtime.enable");
  const go = async url => { await cdp("Page.navigate", {url}); await sleep(800); await until("document.readyState === 'complete'", 30000); };
  for (const b of [https, http]) if (token) await go(`${b}/?t=${encodeURIComponent(token)}`);       // each origin's sign-in cookie

  async function as(device, w, h) {
    const phone = device === "phone", touch = device !== "desktop";
    await cdp("Emulation.setDeviceMetricsOverride", {width: w, height: h, deviceScaleFactor: 2, mobile: phone, screenWidth: w, screenHeight: h});
    await cdp("Emulation.setTouchEmulationEnabled", touch ? {enabled: true, maxTouchPoints: 5} : {enabled: false});
    await cdp("Emulation.setUserAgentOverride", device === "ipad" ? {userAgent: IPAD_UA, platform: "MacIntel"} : phone ? {userAgent: PHONE_UA, platform: "iPhone"}
      : {userAgent: (await cdp("Browser.getVersion")).userAgent.replace("HeadlessChrome", "Chrome")});
  }
  // the page's head: what Add to Home Screen reads
  await as("ipad", 1180, 820); await go(`${https}/`);
  const head = await ev(`(() => { const m = n => document.querySelector('meta[name="' + n + '"]')?.content || "";
    const ti = document.querySelector('link[rel="apple-touch-icon"]');
    return {touch: ti?.getAttribute("href"), touchSizes: ti?.getAttribute("sizes"), manifest: document.querySelector('link[rel="manifest"]')?.getAttribute("href"),
      capable: m("apple-mobile-web-app-capable"), status: m("apple-mobile-web-app-status-bar-style"), title: m("apple-mobile-web-app-title"),
      theme: m("theme-color"), themeOk: CSS.supports("color", m("theme-color")), viewport: m("viewport")}; })()`);
  check("apple-touch-icon is the 180 px PNG", head.touch === "/icon-180.png" && head.touchSizes === "180x180", head.touch);
  check("manifest linked", head.manifest === "/manifest.json");
  check("apple-mobile-web-app-capable, status bar, title", head.capable === "yes" && head.status === "black-translucent" && head.title === "baton", head);
  check("theme-color is a real colour", head.themeOk, head.theme);
  check("viewport-fit=cover (draws under the insets, which the page pads)", /viewport-fit=cover/.test(head.viewport), head.viewport);

  // sizes: no sideways overflow, first paint within budget; then with safe-area insets as in standalone mode
  let insetsOk = true;
  for (const [device, w, h] of SIZES) {
    const tag = `${device} ${w}x${h}`;
    await as(device, w, h);
    await cdp("Emulation.setSafeAreaInsetsOverride", {insets: {}}).catch(() => { insetsOk = false; });
    await go(`${https}/`);
    await until("document.querySelector('header.top, .top')", 15000);
    const fcp = await until("performance.getEntriesByName('first-contentful-paint')[0]?.startTime", 10000, 100).catch(() => null);
    check(`${tag}: first paint within ${FCP_BUDGET} ms`, fcp != null && fcp <= FCP_BUDGET, fcp == null ? "none" : `${Math.round(fcp)} ms`);
    check(`${tag}: no sideways overflow`, await ev("document.documentElement.scrollWidth <= innerWidth + 1"), await ev("[document.documentElement.scrollWidth, innerWidth]"));
    check(`${tag}: tablet mode only on the iPad`, (await ev("document.documentElement.classList.contains('tablet')")) === (device === "ipad"));
    if (!insetsOk) { console.log(`  (this Chromium has no Emulation.setSafeAreaInsetsOverride: inset checks skipped)`); continue; }
    const ins = device === "phone" ? {top: 0, left: 47, right: 47, bottom: 21} : device === "ipad" ? {top: 24, left: 0, right: 0, bottom: 20} : {top: 0, left: 0, right: 0, bottom: 0};
    if (device === "phone") await as("phone", 844, 390);              // the phone on its side: the notch is on the left
    await cdp("Emulation.setSafeAreaInsetsOverride", {insets: ins});
    await go(`${https}/`); await until("document.querySelector('header.top, .top')", 15000); await sleep(400);
    const g = await ev(`(() => { const t = document.querySelector('header.top') || document.querySelector('.top'), cs = getComputedStyle(document.body);
      const k = document.querySelector('.talk'), kr = k && getComputedStyle(k).display !== 'none' ? k.getBoundingClientRect() : null;
      return {headPad: parseFloat(getComputedStyle(t).paddingTop), padL: parseFloat(cs.paddingLeft), padR: parseFloat(cs.paddingRight),
        talk: kr && {left: kr.left, bottom: innerHeight - kr.bottom}, over: document.documentElement.scrollWidth - innerWidth}; })()`);
    check(`${tag} + insets ${JSON.stringify(ins)}: header clears the status bar`, g.headPad >= ins.top, g.headPad);
    check(`${tag} + insets: sides clear the notch`, g.padL >= ins.left && g.padR >= ins.right && g.over <= 1, g);
    if (device === "ipad") check(`${tag} + insets: the talk button clears the home bar`, g.talk && g.talk.bottom >= ins.bottom && g.talk.left >= ins.left, g.talk);
    await cdp("Emulation.setSafeAreaInsetsOverride", {insets: {}});
  }

  // ── the microphone: HTTPS works; http says why and where to go ──
  await as("ipad", 1180, 820);
  await go(`${https}/`);
  check("HTTPS: a secure page", await ev("isSecureContext"));
  const gum = await ev("navigator.mediaDevices.getUserMedia({audio: true}).then(s => { s.getTracks().forEach(t => t.stop()); return 'ok'; }, e => e.name)");
  check("HTTPS: getUserMedia gives the microphone", gum === "ok", gum);
  await go(`${http}/`);
  await ev(`localStorage.setItem("baton.voice", JSON.stringify({enabled: true})); true`); await go(`${http}/`);   // voice on, as the owner has it
  check("http: not a secure page", (await ev("isSecureContext")) === false);
  const httpsUrl = await until("window.batonVoiceHost?.httpsUrl?.()", 15000);
  check("http: baton knows its HTTPS address", /^https:\/\/.+:\d+\/$/.test(httpsUrl), httpsUrl);
  await ev("document.getElementById('talk').click(); true");          // the big talk button (a tap): voice loads, says why, opens its settings
  const toast = await until("(() => { const t = document.getElementById('toast')?.textContent || ''; return /HTTPS/.test(t) && t; })()", 20000);
  check("http: tapping the mic says it needs HTTPS and names the address", toast.includes(httpsUrl), toast);
  const link = await until("document.querySelector('.vwarn a')?.href", 10000).catch(() => "");
  check("http: the Voice settings link to the HTTPS address", link === httpsUrl, link);
} catch (e) {
  ok = false; console.log("ERROR", e.message);
} finally {
  try { ws?.close(); } catch (e) {}
  proc.kill("SIGTERM"); await sleep(500); try { proc.kill("SIGKILL"); } catch (e) {}
  try { rmSync(prof, {recursive: true, force: true, maxRetries: 10, retryDelay: 300}); } catch (e) {}
}
console.log(ok ? "ALL PASS" : "SOME FAILED");
process.exit(ok ? 0 : 1);
