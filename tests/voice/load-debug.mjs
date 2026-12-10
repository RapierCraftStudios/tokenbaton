// print where the live model's load is, every 2 s, on the TEST instance (debug aid): node tests/voice/load-debug.mjs <base> [model]
import {spawn} from "node:child_process"; import {mkdtempSync, rmSync} from "node:fs"; import {tmpdir} from "node:os"; import {join} from "node:path";
const base = process.argv[2], model = process.argv[3] || "auto";
if (!/:(746[2-46-9])\b/.test(base || "") || /:(7461|7465)\b/.test(base)) process.exit(2);
const prof = mkdtempSync(join(tmpdir(), "baton-voice-dbg-")), port = 9300 + Math.floor(Math.random() * 600), host = new URL(base).hostname;
const proc = spawn(process.env.CHROME || `${process.env.HOME}/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome`, ["--headless=new", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, `--host-resolver-rules=MAP ${host} 100.105.62.23`, "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let list; for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let seq = 0; const pend = {};
ws.onmessage = m => { const d = JSON.parse(m.data); if (d.method === "Runtime.consoleAPICalled") console.log(`  [${d.sessionId ? "worker " : ""}console.${d.params.type}]`, d.params.args.map(a => a.value ?? a.description ?? "").join(" ").slice(0, 300));
  if (d.method === "Runtime.exceptionThrown") console.log("  [exception]", d.params.exceptionDetails.exception?.description?.slice(0, 400) || d.params.exceptionDetails.text);
  if (d.method === "Target.attachedToTarget") { const sid = d.params.sessionId; ws.send(JSON.stringify({id: ++seq, sessionId: sid, method: "Runtime.enable"})); ws.send(JSON.stringify({id: ++seq, sessionId: sid, method: "Runtime.runIfWaitingForDebugger"})); console.log("  attached", d.params.targetInfo.type, d.params.targetInfo.url); }
  if (d.id && pend[d.id]) { pend[d.id](d.result); delete pend[d.id]; } };
const cdp = (method, params = {}) => new Promise(res => { const id = ++seq; pend[id] = res; ws.send(JSON.stringify({id, method, params})); });
const ev = async e => (await cdp("Runtime.evaluate", {expression: e, returnByValue: true, awaitPromise: true}))?.result?.value;
await cdp("Runtime.enable"); await cdp("Target.setAutoAttach", {autoAttach: true, waitForDebuggerOnStart: false, flatten: true});
if (process.env.BATON_TEST_TOKEN) { await cdp("Page.navigate", {url: `${base}/?t=${process.env.BATON_TEST_TOKEN}`}); await sleep(2000); }
await ev(`localStorage.setItem("baton.voice", JSON.stringify({enabled: true, model: "${model}", language: "en"})); true`);
const t0 = Date.now(); await cdp("Page.navigate", {url: base + "/"});
for (let i = 0; i < 120; i++) { await sleep(2000); const st = await ev("JSON.stringify([location.href.slice(0,60), document.title, typeof window.batonVoiceHost, window.batonVoiceState?.(), window.batonVoicePhases, document.getElementById('vmodelpill')?.textContent])"); console.log(((Date.now() - t0) / 1000).toFixed(0) + "s", st); if (/"ready":true|"err":"[^"]/.test(st || "")) break; }
ws.close(); proc.kill("SIGKILL"); rmSync(prof, {recursive: true, force: true});
