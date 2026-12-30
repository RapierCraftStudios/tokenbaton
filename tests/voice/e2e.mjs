// baton voice end-to-end, against the TEST instance only (tokenbaton-board-test start --https). Never :7461.
//   node tests/voice/e2e.mjs https://<machine>.ts.net:7464 [--bench fast,fast-en | --bench live] [--bench-only]
//   (--bench live: the live engines only, streamed in real time: the GPU server when this machine has one, and in-browser)
//   BATON_VOICE_GPU=0: force the in-browser live model (no GPU speech server), as on every device but the test runner
//   BATON_VOICE_MAC=1: a Mac's user agent (and userAgentData), so hold-to-talk is Right ⌘: swallowed, ⌘C cancels talk
//   BATON_VOICE_IPAD=1: an iPad's (Safari's MacIntel + touch, no userAgentData), so hold-to-talk is Right ⌥: swallowed, ⌥A cancels talk
//   BATON_VOICE_SHOT=<dir>: screenshots of the Voice settings there
// A fresh headless Chromium profile whose fake microphone plays bin/voice/clips/jfk.wav, driven over the DevTools protocol.
import {spawn} from "node:child_process";
import {mkdtempSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join, dirname} from "node:path";
import {fileURLToPath} from "node:url";

const base = process.argv[2];
if (!base || /:(7461|7465)\b/.test(base) || !/:(746[2-46-9])\b/.test(base)) { console.error("give the test instance's address (:7462 / :7464), never the real baton"); process.exit(2); }
const benchArg = process.argv.includes("--bench") ? process.argv[process.argv.indexOf("--bench") + 1] : "";
const benchOnly = process.argv.includes("--bench-only");
const token = process.env.BATON_TEST_TOKEN || "";          // for devices baton doesn't let in by tailnet identity (Legion)
const extra = (process.env.CHROME_FLAGS || "").split(" ").filter(Boolean);
const here = dirname(fileURLToPath(import.meta.url));
const wav = join(here, "../../bin/voice/clips/jfk.wav");
const chrome = process.env.CHROME || `${process.env.HOME}/.cache/ms-playwright/chromium-1234/chrome-linux64/chrome`;
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-voice-e2e-"));
const host = new URL(base).hostname;
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`,
  `--host-resolver-rules=MAP ${host} 100.105.62.23`, "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
  `--use-file-for-fake-audio-capture=${wav}`, "--autoplay-policy=no-user-gesture-required", ...extra, "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params})); });
const ev = async (expr) => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 500) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
const key = (type, k) => cdp("Input.dispatchKeyEvent", {type, ...k});
const RCTRL = {key: "Control", code: "ControlRight", windowsVirtualKeyCode: 17, location: 2};
const RMETA = {key: "Meta", code: "MetaRight", windowsVirtualKeyCode: 92, location: 2, modifiers: 4};
const RALT = {key: "Alt", code: "AltRight", windowsVirtualKeyCode: 18, location: 2, modifiers: 1};
const IPAD = process.env.BATON_VOICE_IPAD === "1", MAC = !IPAD && process.env.BATON_VOICE_MAC === "1", shots = process.env.BATON_VOICE_SHOT || "";
const APPLE = MAC || IPAD;                       // the swallowed key (⌘ / ⌥): combinations cancel talk and go through
const RMOD = IPAD ? RALT : RMETA, RMOD_UP = {...RMOD, modifiers: 0}, MODS = IPAD ? 1 : 4, SYM = IPAD ? "⌥" : "⌘";
const COMBO = IPAD ? {key: "å", code: "KeyA", windowsVirtualKeyCode: 65, modifiers: MODS} : {key: "c", code: "KeyC", windowsVirtualKeyCode: 67, modifiers: MODS};
const PTT = APPLE ? RMOD : RCTRL, PTT_UP = APPLE ? RMOD_UP : RCTRL, PTT_NAME = IPAD ? "Right ⌥" : MAC ? "Right ⌘" : "Right Ctrl";
const IPAD_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15";
const MAC_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
const results = {};
let ok = true;
const check = (name, cond, info) => { results[name] = {pass: !!cond, info}; if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info ? "  · " + info : ""}`); };

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  const page = list.find(t => t.type === "page");
  ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise(r => ws.onopen = r);
  ws.onmessage = m => { const d = JSON.parse(m.data);
    if (d.method === "Runtime.exceptionThrown") console.log("  [page exception]", (d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text || "").slice(0, 300));
    if (d.method === "Runtime.consoleAPICalled" && /error|warn/.test(d.params.type)) console.log(`  [console.${d.params.type}]`, d.params.args.map(a => a.value ?? a.description ?? "").join(" ").slice(0, 300));
    if (d.method === "Log.entryAdded" && d.params.entry.level === "error") console.log("  [log]", d.params.entry.text.slice(0, 300), d.params.entry.url || "");
    if (d.id && pend[d.id]) { d.error ? pend[d.id].rej(new Error(d.error.message)) : pend[d.id].res(d.result); delete pend[d.id]; } };
  await cdp("Page.enable"); await cdp("Runtime.enable"); await cdp("Log.enable");
  await cdp("Target.setAutoAttach", {autoAttach: true, waitForDebuggerOnStart: false, flatten: true}).catch(() => {});
  if (MAC) await cdp("Emulation.setUserAgentOverride", {userAgent: MAC_UA, platform: "MacIntel", userAgentMetadata: {platform: "macOS", platformVersion: "14.5.0",
    architecture: "arm", model: "", mobile: false, brands: [{brand: "Chromium", version: "131"}]}});
  if (IPAD) { await cdp("Emulation.setUserAgentOverride", {userAgent: IPAD_UA, platform: "MacIntel"});
    await cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5}); }
  const go = async url => { await cdp("Page.navigate", {url}); await sleep(1500); await until("document.readyState === 'complete'", 30000); };

  if (token) await go(`${base}/?t=${encodeURIComponent(token)}`);   // sets the test instance's sign-in cookie
  if (benchArg) {
    // --bench live: only the live engines (GPU server, in-browser streaming); otherwise these Whisper models, then the live engines
    await go(`${base}/voice/bench.html?auto=1&${benchArg === "live" ? "live=1" : "models=" + benchArg}`);
    const b = await until("window.__bench", 8 * 60000, 2000).catch(async e => { console.log("  status:", await ev("document.getElementById('st').textContent").catch(() => "?")); throw e; });
    results.bench = b;
    console.log(`bench: gpu=${b.gpu} isolated=${b.isolated} cores=${b.cores}`);
    for (const r of b.results) console.log(r.error ? `  ${r.key}: ERROR ${r.error}` : `  ${r.key}: load ${r.loadMs} ms · 11 s clip in ${r.ms} ms (${(1 / r.rtf).toFixed(1)}x real time) · WER ${(r.wer * 100).toFixed(0)}% · "${r.text}"`);
    if (benchArg !== "live") check("bench ran every model", b.results.length && b.results.every(r => !r.error));
    check("bench ran the live engines", (b.live || []).some(r => r.engine === "wasm"), (b.live || []).map(r => r.engine).join(", "));
    for (const r of b.live || []) {
      console.log(`live ${r.engine}: ready ${r.ready} ms · first words ${r.first} ms after speech (${JSON.stringify(r.firstText || "")}) · final ${r.final} ms after the end · WER ${(r.wer * 100).toFixed(1)}%`);
      if (r.engine === "gpu") {      // the budget applies where the GPU server runs (Legion); in-browser is reported
        check("live (GPU server): first words within budget", r.first != null && r.first <= b.budget.first, `${r.first} ms`);
        check("live (GPU server): final within budget", r.final <= b.budget.final, `${r.final} ms`);
      }
      check(`live (${r.engine}): WER ≤ 10%`, r.wer <= 0.10, `${(r.wer * 100).toFixed(1)}%`);
    }
  }

  if (benchOnly) throw {done: true};
  await go(`${base}/`);
  check("secure context + isolated", await ev("isSecureContext && crossOriginIsolated"));
  // the default model loads by itself when the page opens, shows its progress, and is cached for the next time
  // BATON_VOICE_GPU=0: never the GPU speech server (the test runner), only the in-browser model every other device falls back to
  const noGpu = process.env.BATON_VOICE_GPU === "0";
  await ev(`localStorage.setItem("baton.voice", JSON.stringify({enabled: true, model: "auto", language: "en", target: "session"${noGpu ? ", localGpu: false" : ""}})); true`);
  for (const pass of ["first", "cached"]) {
    const t0 = Date.now();
    await go(`${base}/`);
    let sawPill = false;
    const st = await (async () => { const end = Date.now() + 6 * 60000; while (Date.now() < end) {
      sawPill = sawPill || await ev("!!document.getElementById('vmodelpill')").catch(() => false);
      const v = await ev("window.batonVoiceState && window.batonVoiceState()").catch(() => null);
      if (v && (v.ready || v.err)) return v; await sleep(100); } throw new Error("the voice model never got ready"); })();
    results[pass] = {...st, wallMs: Date.now() - t0};
    console.log(`model load (${pass}): ${st.key} on ${st.device} · worker ${st.ms} ms · page open → ready ${Date.now() - t0} ms${st.err ? " · ERROR " + st.err : ""}`);
    check(`default model loads in the background (${pass})`, st.ready && st.key === "live-en", st.err || st.key);
    if (noGpu) check(`in-browser engine, not the GPU server (${pass})`, st.device === "wasm-stream", `${st.device} · ${st.engine}`);
    if (pass === "first") check("its progress shows next to the mic", sawPill);
    check(`no progress pill once ready (${pass})`, !(await ev("!!document.getElementById('vmodelpill')")));
  }
  check("the cached load is quicker", results.cached.wallMs < results.first.wallMs, `${results.first.wallMs} → ${results.cached.wallMs} ms`);
  await until("!!document.body.classList.contains('voice')", 20000);
  check("voice on: mic buttons enabled", await ev("document.body.classList.contains('voice') && !!document.querySelector('[data-mic]')"));

  // the hold-to-talk key is this platform's default, by name in the settings and on the mic buttons
  console.log("platform:", await ev("JSON.stringify([navigator.userAgentData?.platform, navigator.platform])"));
  await ev("import('/voice/voice.js').then(m => m.default.openDrawer()).then(() => true)");
  const shown = await until("document.querySelector('.vkey[data-k=ptt]')?.textContent", 10000, 200);
  check(`settings show ${PTT_NAME} for hold to talk`, shown === PTT_NAME, shown);
  if (shots) { const {writeFileSync} = await import("node:fs"); const vw = await ev("innerWidth");
    writeFileSync(join(shots, `voice-settings-${IPAD ? "ipad" : MAC ? "mac" : "linux"}-${vw}.png`), Buffer.from((await cdp("Page.captureScreenshot")).data, "base64")); }
  check(`mic button titles name ${PTT_NAME}`, await ev(`[...document.querySelectorAll('[data-mic][title*="hold"], [data-pttt]')].every(b => (b.title + b.textContent).includes(${JSON.stringify(PTT_NAME)}))`));
  await ev("document.getElementById('vclose')?.click(); true");
  // what the page itself sees of the key (a listener after voice.js's: Right ⌘ must never reach it, ⌘C must)
  await ev(`window.__seen = []; for (const t of ["keydown", "keyup"]) addEventListener(t, e => __seen.push(t + ":" + e.code + (e.defaultPrevented ? ":prevented" : ""))); true`);

  // hold the key: talk for ~7 s, release
  await ev("document.body.focus(); true");
  await key("rawKeyDown", PTT);
  await until("document.getElementById('vstrip')", 15000, 200);
  check("hold-to-talk starts after the hold", true);
  let partial = "";
  try { partial = await until("(() => { const t = document.querySelector('#vstrip .vt')?.textContent || ''; return /fellow|americans|country|ask not/i.test(t) && t; })()", 90000, 300); } catch (e) {
    console.log("  strip shows:", await ev("document.querySelector('#vstrip')?.textContent || '(no strip)'").catch(() => "?"));
  }
  check("live partial text appears", !!partial, partial.slice(0, 80));
  await sleep(4000);
  await key("keyUp", PTT_UP);
  if (APPLE) check(`${PTT_NAME} never reaches the page (no stuck modifier, no shortcut)`, !(await ev(`__seen.some(s => s.includes(${JSON.stringify(RMOD.code)}))`)), await ev("__seen.join(' ')"));
  // with a reply box in view the text goes there (edit before send); with none, into the floating editor
  const text = await until("[...document.querySelectorAll('.veditor textarea, .cmp textarea, #copin')].map(t => t.value).find(v => /country/i.test(v))", 90000, 300)
    .catch(async e => { console.log("  after release · toast:", await ev("document.getElementById('toast')?.textContent").catch(() => "?"),
      "· strip:", await ev("document.getElementById('vstrip')?.textContent || '(none)'").catch(() => "?"), "· mode:", await ev("ws.mode").catch(() => "?")); throw e; });
  const w = text.toLowerCase();
  check("final text lands in a reply box or the editor, unsent", /not what your country/.test(w), text);   // the tiny model may hear "asked not"
  check("nothing was sent (edit before send)", !(await ev("!!document.querySelector('.vpill')")));
  await ev("document.querySelector('.veditor [data-vx]')?.click(); document.querySelectorAll('.cmp textarea').forEach(t => { t.value = ''; t.dispatchEvent(new Event('input', {bubbles: true})); }); true");

  if (APPLE) {
    // ⌘C / ⌥A while talking: talk is cancelled (nothing kept) and the key reaches the page; macOS sends no keyup for C under ⌘
    await ev("__seen = []; true");
    await key("rawKeyDown", RMOD);
    await until("document.getElementById('vstrip')", 15000, 200);
    await sleep(1500);
    await key("rawKeyDown", COMBO);
    await sleep(800);
    check(`${SYM}${COMBO.code.slice(3)} while holding ${PTT_NAME} cancels talk`, !(await ev("!!document.getElementById('vstrip')")));
    check(`${SYM}${COMBO.code.slice(3)} goes through to the page`, await ev(`__seen.includes("keydown:${COMBO.code}")`), await ev("__seen.join(' ')"));
    await key("keyUp", RMOD_UP); await sleep(1500);
    check(`${SYM}${COMBO.code.slice(3)}: nothing inserted, no restart`, !(await ev("!!document.getElementById('vstrip') || !!document.querySelector('.veditor') || [...document.querySelectorAll('.cmp textarea')].some(t => /country/i.test(t.value))")));
    // ⌘ / ⌥ + a key before talk starts: never starts
    await key("rawKeyDown", RMOD); await key("rawKeyDown", COMBO);
    await sleep(600); await key("keyUp", RMOD_UP);
    check(`${SYM}${COMBO.code.slice(3)} (quick) does not start dictation`, !(await ev("!!document.getElementById('vstrip')")));
    // focus lost mid-hold: talk ends, the text is kept, never sent
    await key("rawKeyDown", RMOD);
    await until("document.getElementById('vstrip')", 15000, 200);
    await sleep(1000);
    await ev("dispatchEvent(new Event('blur')); true");
    await until("!document.getElementById('vstrip')", 30000, 200).then(() => check("blur ends talk", true)).catch(() => check("blur ends talk", false));
    await key("keyUp", RMOD_UP); await sleep(500);
    await ev("document.querySelector('.veditor [data-vx]')?.click(); document.querySelectorAll('.cmp textarea').forEach(t => { t.value = ''; t.dispatchEvent(new Event('input', {bubbles: true})); }); true");
  } else {
    // a Ctrl combination must not start talking
    await key("rawKeyDown", RCTRL); await key("rawKeyDown", {key: "w", code: "KeyW", windowsVirtualKeyCode: 87, modifiers: 2});
    await key("keyUp", {key: "w", code: "KeyW", windowsVirtualKeyCode: 87, modifiers: 2}); await sleep(600); await key("keyUp", RCTRL);
    check("Ctrl+W does not start dictation", !(await ev("!!document.getElementById('vstrip')")));
  }

  // toggle with Alt+Shift+V, then Esc cancels: nothing inserted
  const V = {key: "V", code: "KeyV", windowsVirtualKeyCode: 86, modifiers: 1 | 8};
  await key("rawKeyDown", V); await key("keyUp", V);
  await until("document.getElementById('vstrip')", 15000, 200);
  await sleep(2500);
  await key("rawKeyDown", {key: "Escape", code: "Escape", windowsVirtualKeyCode: 27}); await key("keyUp", {key: "Escape", code: "Escape", windowsVirtualKeyCode: 27});
  await sleep(4000);
  check("Esc cancels: no strip, no text", !(await ev("!!document.getElementById('vstrip') || !!document.querySelector('.veditor') || [...document.querySelectorAll('.cmp textarea')].some(t => /country/i.test(t.value))")));
  check("mic released after use", !(await ev("document.getElementById('micbtn').classList.contains('rec')")));

  // the worker that holds audio can't reach anything but baton
  const leak = await ev(`new Promise(r => { const w = new Worker(URL.createObjectURL(new Blob(["fetch('https://example.com').then(()=>postMessage('reached'),()=>postMessage('blocked'))"], {type: "text/javascript"}))); w.onmessage = e => r(e.data); setTimeout(() => r('timeout'), 8000); })`).catch(e => "err " + e.message);
  console.log(`(info) a blob worker on this page reaching example.com: ${leak}. The STT worker itself is served with connect-src 'self'.`);
  const sttCsp = await ev(`fetch('/voice/stt-worker.js').then(r => r.headers.get('content-security-policy'))`);
  check("speech worker is limited to baton (CSP)", sttCsp === "connect-src 'self'", sttCsp);
} catch (e) {
  if (!e.done) { ok = false; console.log("ERROR", e.message); }
} finally {
  try { ws?.close(); } catch (e) {}
  proc.kill("SIGTERM"); await sleep(500); try { proc.kill("SIGKILL"); } catch (e) {}
  rmSync(prof, {recursive: true, force: true});
}
console.log(ok ? "ALL PASS" : "SOME FAILED");
process.exit(ok ? 0 : 1);
