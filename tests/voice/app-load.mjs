// baton voice in the real desktop app: attach to a running baton.exe (started with --remote-debugging-port, its own
// profile, pointed at a TEST instance), time how long the default speech model takes to be ready after the page opens,
// then dictate the fake-mic clip once.   node tests/voice/app-load.mjs <devtools port> [--setup] [--dictate]
//   --setup    first run on a fresh profile: turn voice on (model auto, English) and reload
//   --dictate  hold Right Ctrl ~10 s and check the clip's words arrive
const port = +process.argv[2];
const setup = process.argv.includes("--setup"), dictate = process.argv.includes("--dictate");
const sleep = ms => new Promise(r => setTimeout(r, ms));
let list;
for (let i = 0; i < 80 && !list?.some(t => t.type === "page" && /^https?:/.test(t.url)); i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
const page = list.find(t => t.type === "page" && /^https?:/.test(t.url));
if (!page) { console.error("no baton page in the app"); process.exit(2); }
if (/:(7461|7465)\b/.test(page.url)) { console.error("the app is on the real baton: refusing"); process.exit(2); }
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let seq = 0; const pend = {};
ws.onmessage = m => { const d = JSON.parse(m.data);
  if (d.method === "Runtime.consoleAPICalled" && /warn|error/.test(d.params.type)) console.log(`  [console.${d.params.type}]`, d.params.args.map(a => a.value ?? a.description ?? "").join(" ").slice(0, 400));
  if (d.method === "Runtime.exceptionThrown") console.log("  [exception]", (d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text || "").slice(0, 400));
  if (d.id && pend[d.id]) { d.error ? pend[d.id].rej(new Error(d.error.message)) : pend[d.id].res(d.result); delete pend[d.id]; } };
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params})); });
const ev = async e => { const r = await cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.text); return r.result.value; };
let ok = true;
const check = (n, c, info) => { if (!c) ok = false; console.log(`${c ? "PASS" : "FAIL"}  ${n}${info ? "  · " + info : ""}`); };

await cdp("Runtime.enable");
await cdp("Target.setAutoAttach", {autoAttach: true, waitForDebuggerOnStart: false, flatten: true}).catch(() => {});
console.log("app:", await ev("navigator.userAgent.match(/baton-app\\/[\\d.]+/)?.[0]"), "· WebGPU adapter:", await ev("navigator.gpu ? navigator.gpu.requestAdapter().then(a => a ? 'yes' + (a.features.has('shader-f16') ? ' (f16)' : '') : 'none') : 'no navigator.gpu'"));
if (setup) await ev(`localStorage.setItem("baton.voice", JSON.stringify({enabled: true, model: "auto", language: "en", target: "session"})); true`);
const t0 = Date.now();
await cdp("Page.reload", {ignoreCache: false});
await sleep(300);
let st = null, last = "";
while (Date.now() - t0 < 10 * 60000) {
  st = await ev("window.batonVoiceState && window.batonVoiceState()").catch(() => null);
  const pill = await ev("document.getElementById('vmodelpill')?.textContent || ''").catch(() => "");
  if (pill && pill !== last) { last = pill; if (/0%|5\d%|9\d%|failed/.test(pill)) console.log(`  ${Date.now() - t0} ms  ${pill}`); }
  if (st && (st.ready || st.err)) break;
  await sleep(100);
}
console.log(`ready: ${st?.key} on ${st?.device} · page open → ready ${Date.now() - t0} ms · in the worker ${st?.ms} ms${st?.err ? " · ERROR " + st.err : ""}`);
check("the default model is ready", st?.ready && /^tiny/.test(st.key), st?.err);
const cache = await ev("caches.open('transformers-cache').then(c => c.keys()).then(k => k.length)");
console.log(`Cache Storage "transformers-cache": ${cache} files`);

if (dictate) {
  const RCTRL = {key: "Control", code: "ControlRight", windowsVirtualKeyCode: 17, location: 2};
  await ev("document.body.focus(); true");
  await cdp("Input.dispatchKeyEvent", {type: "rawKeyDown", ...RCTRL});
  await sleep(10500);
  await cdp("Input.dispatchKeyEvent", {type: "keyUp", ...RCTRL});
  let text = "";
  for (let i = 0; i < 300 && !text; i++) {
    text = await ev("[...document.querySelectorAll('.veditor textarea, .cmp textarea, #copin')].map(t => t.value).find(v => /country/i.test(v)) || ''").catch(() => "");
    if (!text) await sleep(200);
  }
  check("dictation in the app: the clip's words arrive", /country/i.test(text), text.slice(0, 90) || await ev("document.getElementById('toast')?.textContent || ''"));
  await ev("document.querySelector('.veditor [data-vx]')?.click(); document.querySelectorAll('.cmp textarea').forEach(t => { t.value = ''; t.dispatchEvent(new Event('input', {bubbles: true})); }); true");
}
ws.close();
console.log(ok ? "ALL PASS" : "SOME FAILED");
process.exit(ok ? 0 : 1);
