// dictation into a terminal tile, in headless Chromium, against a TEST instance only. Run by tests/voice/term.sh.
//   node tests/voice/term.mjs http://<host>:<port>/?t=<token> 1500|390 <idle pane> <pane on a permission prompt>
// The speech worker is scripted: window.__say is what it "hears". Everything else (mic, key, voice.js, server) is real.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const [url, width, idle, ask] = process.argv.slice(2), W = +width, phone = W === 390;
if (!url || /:(7461|7465|7471)\b/.test(url) || !/^%\d+$/.test(ask || "")) { console.error("give a test instance's address, never the real baton"); process.exit(2); }
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-vterm-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`,
  "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--unsafely-treat-insecure-origin-as-secure=${new URL(url).origin}`,
  "--window-size=1500,950", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {}, errs = [];
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params}));
  setTimeout(() => { if (pend[id]) { delete pend[id]; rej(new Error("no answer to " + method)); } }, 30000); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 50) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr.slice(0, 200)); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  @${W}: ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 500) : ""}`); };
const shot = async n => { if (process.env.SHOT) console.log(`SHOTB64:${n}-${W}:${(await cdp("Page.captureScreenshot", {format: "png"})).data}`); };

const STUB = `(() => { const Real = window.Worker;
  window.Worker = function (u, o) {
    if (!/stream-worker/.test(u)) return new Real(u, o);
    const w = {terminate() {}, postMessage(m) {
      const say = d => setTimeout(() => w.onmessage && w.onmessage({data: d}), 20);
      if (m.t === "load") say({t: "ready", key: m.key, device: "gpu-local", engine: "scripted", ms: 1, threads: 1});
      if (m.t === "start") setTimeout(() => say({t: "partial", id: m.id, text: window.__say.split(" ").slice(0, 2).join(" "), ms: 1}), 150);
      if (m.t === "end") say({t: "final", id: m.id, text: window.__say, ms: 1, src: "gpu"});
    }};
    return w;
  }; })()`;
// Claude's box on the session's screen, as the page gets it (wrapped rows joined)
const box = id => `(() => { const L = (screens[${JSON.stringify(id)}]?.text || "").replace(/\\x1b\\[[0-9;:?]*[A-Za-z]/g, "").split("\\n"); let i = L.length - 1; while (i >= 0 && !L[i].startsWith("❯")) i--;
  if (i < 0) return null; let s = L[i].slice(2); for (let j = i + 1; j < L.length && !/^─{8}/.test(L[j]); j++) s += L[j]; return s.trimEnd(); })()`;
const ED = `[...document.querySelectorAll(".veditor textarea")].map(t => t.value)`;
const CTRL = {key: "Control", code: "ControlRight", windowsVirtualKeyCode: 17, location: 2};
// one dictation, as the owner does it: hold Right Ctrl (a phone: hold the Talk button), speak, let go
async function talk(text) {
  await ev(`window.__say = ${JSON.stringify(text)}; true`);
  if (phone) await ev(`document.getElementById("talk").dispatchEvent(new PointerEvent("pointerdown", {bubbles: true, cancelable: true, button: 0})); true`);
  else await cdp("Input.dispatchKeyEvent", {type: "rawKeyDown", ...CTRL});
  // the first words show while you talk: in the strip, or in the box they go into (the copilot's, an open editor)
  const w2 = JSON.stringify(text.split(" ").slice(0, 2).join(" "));
  await until(`!!document.getElementById("vstrip") && [document.querySelector("#vstrip .vt")?.textContent || "", document.getElementById("copin")?.value || "", ...${ED}].some(t => t.includes(${w2}))`, 8000);
  await sleep(450);
  if (phone) await ev(`document.getElementById("talk").dispatchEvent(new PointerEvent("pointerup", {bubbles: true, button: 0})); true`);
  else await cdp("Input.dispatchKeyEvent", {type: "keyUp", ...CTRL});
  await until(`!document.getElementById("vstrip")`, 8000);
  await sleep(700);
}
// the prompt once it reads as wanted (the screen comes a moment after the keys), else as it is after 5 s
const prompt = async (id, want) => { await until(`(${box(id)} || "").replace(/\\s/g, "") === ${JSON.stringify(want.replace(/\s/g, ""))}`, 5000).catch(() => {}); return ev(box(id)); };
// (a row that wraps loses its space; the exact text is checked where it is submitted, term.sh)
const same = (a, b) => (a || "").replace(/\s/g, "") === b.replace(/\s/g, "");
async function show(id) {
  const q = JSON.stringify(id);
  await ev(phone ? `COP.open && copToggle(false); setMode("term"); openMobile(${q}); true` : `setMode("term"); place(${q}, W().focus); true`);
  await until(`!!screens[${q}] && [...document.querySelectorAll('.panel[data-key=${JSON.stringify(q).slice(1, -1)}] .kin')].length`, 10000);
  await ev(`document.querySelector('.panel[data-key=${JSON.stringify(q).slice(1, -1)}] .kin').focus(); true`);
}
const enter = async () => { await cdp("Input.dispatchKeyEvent", {type: "rawKeyDown", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13}); await cdp("Input.dispatchKeyEvent", {type: "keyUp", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13}); };
const held = id => ev(`fetch("/api/sessions").then(r => r.json()).then(d => (d.sessions.find(s => s.id === ${JSON.stringify(id)})?.sendq || []).map(q => q.why))`);

try {
  let list;
  for (let i = 0; i < 60 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.method === "Runtime.exceptionThrown") errs.push(j.params.exceptionDetails?.exception?.description || j.params.exceptionDetails?.text);
    if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej : pend[j.id].res)(j.result || j.error); delete pend[j.id]; } };
  await new Promise(r => ws.onopen = r);
  await cdp("Page.enable"); await cdp("Runtime.enable");
  if (phone) { await cdp("Emulation.setDeviceMetricsOverride", {width: 390, height: 844, deviceScaleFactor: 2, mobile: true}); await cdp("Emulation.setTouchEmulationEnabled", {enabled: true}); }
  await cdp("Page.addScriptToEvaluateOnNewDocument", {source: STUB + `; try { localStorage.setItem("baton.voice", JSON.stringify({enabled: true})); } catch (e) {}`});
  await cdp("Page.navigate", {url});
  await until(`typeof D === "object" && !!D.sessions && typeof booted !== "undefined" && booted && D.sessions.some(s => s.id === ${JSON.stringify(ask)}) && window.batonVoiceState?.().ready`, 30000, 250);

  await show(idle);
  await talk("first press; it stops here.");
  await shot("first");
  check("the words are in the session's own prompt", same(await prompt(idle, "first press; it stops here."), "first press; it stops here."), {prompt: await ev(box(idle)), editor: await ev(ED)});
  await talk("second press, going on;");
  await shot("second");
  const both = "first press; it stops here. second press, going on;";
  check("a second press goes on after the first", same(await prompt(idle, both), both), {prompt: await ev(box(idle)), editor: await ev(ED)});
  check("nothing left in an editor, nothing held", !(await ev(ED)).length && !(await held(idle)).length, [await ev(ED), await held(idle)]);
  await ev(`document.activeElement?.closest(".veditor") || document.querySelector('.panel .kin').focus(); true`);
  await enter(); await sleep(1500);

  // text typed by hand is in the prompt: the old way (the editor's Enter) held the dictation as QUEUED, "its input box has text"
  await show(idle);
  await cdp("Input.insertText", {text: "typed by hand"}); await sleep(600);
  await talk("then said aloud");
  if (await ev(`!!document.activeElement?.closest(".veditor")`)) { await enter(); await sleep(1200); }
  check("words after hand-typed text land behind it, never queued", same(await prompt(idle, "typed by hand then said aloud"), "typed by hand then said aloud") && !(await held(idle)).length, {prompt: await ev(box(idle)), queued: await held(idle)});
  await show(idle); await enter(); await sleep(1500);

  const long = Array.from({length: 260}, (_, i) => "word" + i).join(" ");
  await talk(long);
  const got = await prompt(idle, long);
  check(`a long dictation (${long.length} characters) arrives whole`, (got || "").replace(/\s/g, "") === long.replace(/\s/g, ""), (got || "").slice(-80));

  await ev(`document.querySelectorAll(".veditor").forEach(e => e.remove()); true`);
  await show(ask);
  await talk("not for the prompt");
  await talk("and some more");
  await shot("ask");
  check("a permission prompt: an editor keeps the words, a second press goes on in it", JSON.stringify(await ev(ED)) === JSON.stringify(["not for the prompt and some more"]), await ev(ED));
  const why = await ev(`document.querySelector(".veditor .vn")?.textContent || ""`);
  check("…it says why, and can still send", /showing a prompt/.test(why) && await ev(`!!document.querySelector(".veditor [data-vsend]")`), why);
  const r = await ev(`(() => { const r = document.querySelector(".veditor").getBoundingClientRect(); return {l: r.left, r: r.right, vw: innerWidth}; })()`);
  check("…and fits the screen", r.l >= 0 && r.r <= r.vw, r);
  await ev(`document.querySelectorAll(".veditor").forEach(e => e.remove()); true`);

  await ev(`COP.open || copToggle(true); true`); await sleep(400); await ev(`document.getElementById("copin").focus(); true`);
  await talk("copilot one"); await talk("copilot two");
  check("the copilot panel still goes on after the last word", (await ev(`document.getElementById("copin").value`)) === "copilot one copilot two", await ev(`document.getElementById("copin").value`));
  check("no page errors", !errs.length, errs);
} catch (e) { ok = false; console.log("FAIL  " + (e.stack || e)); await shot("error").catch(() => {}); }
finally { try { ws?.close(); } catch {} proc.kill("SIGKILL"); await sleep(300); try { rmSync(prof, {recursive: true, force: true}); } catch {} }
console.log(ok ? "page: all passed" : "page: FAILED");
process.exit(ok ? 0 : 1);
