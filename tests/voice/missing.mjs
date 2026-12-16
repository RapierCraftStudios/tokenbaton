// baton voice when baton itself lacks the speech files: the page names them and offers Retry, never a raw
// importScripts error. Against a TEST instance started with an empty BATON_STT_DIR and BATON_STT_AUTOFETCH=0:
//   BATON_STT_DIR=$(mktemp -d) BATON_STT_AUTOFETCH=0 tokenbaton-board-test start --https
//   node tests/voice/missing.mjs https://<machine>.ts.net:7464      (CHROME_FLAGS="--window-size=390,844" for a phone)
import {spawn} from "node:child_process";
import {mkdtempSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2];
if (!base || /:(7461|7465)\b/.test(base) || !/:(746[2-46-9])\b/.test(base)) { console.error("give the test instance's address (:7462 / :7464), never the real baton"); process.exit(2); }
const chrome = process.env.CHROME || `${process.env.HOME}/.cache/ms-playwright/chromium-1234/chrome-linux64/chrome`;
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-voice-missing-"));
const host = new URL(base).hostname, port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`,
  `--host-resolver-rules=MAP ${host} 100.105.62.23`, "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
  ...(process.env.CHROME_FLAGS || "").split(" ").filter(Boolean), "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0, ok = true; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params})); });
const ev = async e => { const r = await cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.text); return r.result.value; };
async function until(e, ms) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(e).catch(() => null); if (v) return v; await sleep(250); } throw new Error("timed out: " + e); }
const check = (n, c, info) => { if (!c) ok = false; console.log(`${c ? "PASS" : "FAIL"}  ${n}${info ? "  · " + info : ""}`); };
try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise(r => ws.onopen = r);
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id && pend[d.id]) { d.error ? pend[d.id].rej(new Error(d.error.message)) : pend[d.id].res(d.result); delete pend[d.id]; } };
  await cdp("Page.enable"); await cdp("Runtime.enable");
  const go = async url => { await cdp("Page.navigate", {url}); await sleep(1500); await until("document.readyState === 'complete'", 30000); };
  if (process.env.BATON_TEST_TOKEN) await go(`${base}/?t=${encodeURIComponent(process.env.BATON_TEST_TOKEN)}`);   // devices not let in by tailnet identity
  await go(`${base}/`);
  const st = await ev("fetch('/voice/missing').then(r => r.json())");
  check("/voice/missing lists the sherpa runtime", st.missing.includes("sherpa-onnx-asr.js") && !st.fetching, `${st.missing.length} missing`);
  await ev(`localStorage.setItem("baton.voice", JSON.stringify({enabled: true, model: "auto", language: "en", target: "session", localGpu: false})); true`);   // the in-browser model, as on every device but Legion
  await go(`${base}/`);
  const err = await until("window.batonVoiceState && /missing/.test(window.batonVoiceState().err) && window.batonVoiceState().err", 30000).catch(() => ev("window.batonVoiceState?.().err"));
  check("the error names the missing files", /baton is missing .*sherpa-onnx-asr\.js/.test(err || ""), err);
  check("no raw importScripts error", !/importScripts/.test(err || ""));
  const pill = await until("document.getElementById('vmodelpill')?.textContent", 5000).catch(() => "");
  check("the pill offers Retry", /Retry/.test(pill), pill);
  const toast = await ev("document.getElementById('toast')?.textContent || ''");
  check("the toast says which file, not importScripts", /missing/.test(toast) && !/importScripts/.test(toast), toast.slice(0, 160));
  await ev("document.getElementById('vmodelpill').click(); true"); await sleep(3000);
  check("Retry tries again and still names the files", /missing/.test(await ev("window.batonVoiceState().err")));
} catch (e) { ok = false; console.log("ERROR", e.message); }
finally { try { ws?.close(); } catch (e) {} proc.kill("SIGKILL"); await sleep(300); rmSync(prof, {recursive: true, force: true}); }
console.log(ok ? "ok" : "FAILED"); process.exit(ok ? 0 : 1);
