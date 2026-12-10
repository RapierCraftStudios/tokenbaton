// baton voice, measured: how fast dictation is, engine against engine, on the TEST instance only (never :7461/:7465).
//   node tests/voice/latency.mjs https://<machine>.ts.net:7464 [--engines tiny,auto] [--runs 3] [--json out.json]
// A fresh headless Chromium whose fake microphone plays bin/voice/clips/jfk.wav (11 s, JFK), driven over DevTools.
// For each engine ("tiny" = Whisper tiny, the old default; "auto" = live streaming) it opens baton, times the model
// load (first and cached), then dictates the clip into a text box with hold-to-talk, several times, and reports:
//   ready       page open → model ready
//   first       speech starts (first loud mic frame) → first words shown          target ≤ ~300 ms (reported: MET/MISS)
//   lag         how far the text shown runs behind the audio, median over the clip (each update: now − audio it covers)
//   final       release → final text in the box                                   target ≤ ~500 ms
//   WER         word error rate of the final text against the reference (case and punctuation ignored)
//   live in box the words appear in the box while you speak (not only after release)
// and checks the controls: Esc takes the words back out of the box; a quick tap on a box's mic chip starts, a second
// tap finishes; the level meter moves with the voice.
import {spawn} from "node:child_process";
import {mkdtempSync, rmSync, writeFileSync, readFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join, dirname} from "node:path";
import {fileURLToPath} from "node:url";

const base = process.argv[2];
if (!base || /:(7461|7465)\b/.test(base) || !/:(746[2-46-9])\b/.test(base)) { console.error("give the test instance's address (:7462 / :7464), never the real baton"); process.exit(2); }
const arg = (k, d) => process.argv.includes(k) ? process.argv[process.argv.indexOf(k) + 1] : d;
const engines = arg("--engines", "tiny,auto").split(",");
const runs = +arg("--runs", "3");
const token = process.env.BATON_TEST_TOKEN || "";
const here = dirname(fileURLToPath(import.meta.url));
const wav = join(here, "../../bin/voice/clips/jfk.wav");
const CLIP_MS = (() => { const b = readFileSync(wav); return (b.readUInt32LE(40) / b.readUInt32LE(28)) * 1000; })();   // data bytes / byte rate
const REF = "and so my fellow americans ask not what your country can do for you ask what you can do for your country";
const chrome = process.env.CHROME || `${process.env.HOME}/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome`;
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-voice-latency-"));
const host = new URL(base).hostname;
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`,
  `--host-resolver-rules=MAP ${host} 100.105.62.23`, "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
  `--use-file-for-fake-audio-capture=${wav}`, "--autoplay-policy=no-user-gesture-required", ...(process.env.CHROME_FLAGS || "").split(" ").filter(Boolean), "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params})); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 100) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
const key = (type, k) => cdp("Input.dispatchKeyEvent", {type, ...k});
const RCTRL = {key: "Control", code: "ControlRight", windowsVirtualKeyCode: 17, location: 2};
const ESC = {key: "Escape", code: "Escape", windowsVirtualKeyCode: 27};
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info ? "  · " + info : ""}`); };
const med = a => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.floor((s.length - 1) / 2)] : NaN; };
const words = s => s.toLowerCase().replace(/[^a-z0-9' ]+/g, " ").split(/\s+/).filter(Boolean);
function wer(hyp, ref = REF) {
  const h = words(hyp), r = words(ref), d = Array.from({length: r.length + 1}, (_, i) => [i, ...Array(h.length).fill(0)]);
  for (let j = 1; j <= h.length; j++) d[0][j] = j;
  for (let i = 1; i <= r.length; i++) for (let j = 1; j <= h.length; j++) d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (r[i - 1] === h[j - 1] ? 0 : 1));
  return d[r.length][h.length] / r.length;
}
// a plain text box of our own: dictation goes into whichever box has focus
const BOX = `(() => { let t = document.getElementById('vtestbox'); if (!t) { t = document.createElement('textarea'); t.id = 'vtestbox';
  t.placeholder = 'Test box'; t.style.cssText = 'position:fixed;left:40px;bottom:40px;width:520px;height:90px;z-index:99'; document.body.appendChild(t); }
  t.value = 'Draft: '; t.focus(); t.setSelectionRange(t.value.length, t.value.length); return true; })()`;

const out = {clipMs: CLIP_MS, engines: {}};
try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise(r => ws.onopen = r);
  ws.onmessage = m => { const d = JSON.parse(m.data);
    if (d.method === "Runtime.exceptionThrown") console.log("  [page exception]", (d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text || "").slice(0, 300));
    if (d.method === "Runtime.consoleAPICalled" && /error|warn/.test(d.params.type)) console.log(`  [console.${d.params.type}]`, d.params.args.map(a => a.value ?? a.description ?? "").join(" ").slice(0, 300));
    if (d.id && pend[d.id]) { d.error ? pend[d.id].rej(new Error(d.error.message)) : pend[d.id].res(d.result); delete pend[d.id]; } };
  await cdp("Page.enable"); await cdp("Runtime.enable");
  await cdp("Target.setAutoAttach", {autoAttach: true, waitForDebuggerOnStart: false, flatten: true}).catch(() => {});
  const go = async url => { await cdp("Page.navigate", {url}); await sleep(800); await until("document.readyState === 'complete'", 30000); };
  if (token) await go(`${base}/?t=${encodeURIComponent(token)}`);
  await go(`${base}/`);
  check("secure context + isolated", await ev("isSecureContext && crossOriginIsolated"));

  for (const engine of engines) {
    const R = out.engines[engine] = {ready: {}, runs: []};
    console.log(`\n── engine: ${engine} ──`);
    await ev(`localStorage.setItem("baton.voice", JSON.stringify({enabled: true, model: ${JSON.stringify(engine)}, language: "en", target: "auto"})); true`);
    for (const pass of ["first", "cached"]) {
      const t0 = Date.now();
      await go(`${base}/`);
      const st = await until("(() => { const v = window.batonVoiceState && window.batonVoiceState(); return v && (v.ready || v.err) && v; })()", 6 * 60000, 50);
      R.ready[pass] = Date.now() - t0;
      console.log(`model ready (${pass}): ${st.key} on ${st.device} · page open → ready ${R.ready[pass]} ms${st.err ? " · ERROR " + st.err : ""}`);
      check(`${engine}: model loads when the page opens (${pass})`, st.ready && !st.err, st.err || st.key);
    }
    for (let i = 0; i < runs; i++) {
      await ev(BOX);
      await sleep(300);
      const n0 = await ev("window.batonVoiceStats.clips.length");
      await key("rawKeyDown", RCTRL);
      // hold for the whole clip, counted from its first sample; sample the box while talking
      await until(`window.batonVoiceStats.clips.length > ${n0} && window.batonVoiceStats.clips.at(-1).audio0`, 20000, 20);
      const a0 = await ev("window.batonVoiceStats.clips.at(-1).audio0");
      let boxMid = "", levels = new Set();
      for (;;) {
        const [now, v, lv] = await ev("[performance.now(), document.getElementById('vtestbox').value, getComputedStyle(document.documentElement).getPropertyValue('--vlevel')]");
        levels.add(lv);
        if (now - a0 > CLIP_MS * 0.6 && !boxMid) boxMid = v;
        if (now - a0 >= CLIP_MS + 150) break;
        await sleep(100);
      }
      await key("keyUp", RCTRL);
      const c = await until("(() => { const c = window.batonVoiceStats.clips.at(-1); return c.final && c; })()", 120000, 20);
      const box = await ev("document.getElementById('vtestbox').value");
      // lag: each update's time minus the wall time of the audio it covers (its words are ~ that old) — measured as
      // update time − (audio0 + the clip position the text has reached, from the word count against the reference)
      const refW = words(REF), lag = [];
      for (const [t, text] of c.partials) { const n = Math.min(words(text).length, refW.length); if (n) lag.push(t - (c.voice + (n / refW.length) * (CLIP_MS - (c.voice - c.audio0)))); }
      const r = {first: c.first ? Math.round(c.first - c.voice) : null, lag: Math.round(med(lag)), updates: c.partials.length,
                 final: Math.round(c.final - c.stop), engineMs: c.engineMs, wer: +wer(c.text).toFixed(3), text: c.text,
                 liveInBox: words(boxMid).length > 3, box, micOpen: Math.round(c.listening - c.press), meterMoved: levels.size > 3};
      R.runs.push(r);
      console.log(`run ${i + 1}: first words ${r.first} ms after speech · lag ${r.lag} ms · ${r.updates} updates · final ${r.final} ms after release (engine ${r.engineMs} ms) · mic open ${r.micOpen} ms · WER ${(r.wer * 100).toFixed(1)}%`);
      console.log(`       box mid-clip: ${JSON.stringify(boxMid.slice(0, 70))} · box after: ${JSON.stringify(box.slice(0, 120))}`);
      check(`${engine} run ${i + 1}: final text in the box after what was there`, /^Draft: /.test(box) && /country/i.test(box), box.slice(0, 60));
      check(`${engine} run ${i + 1}: level meter moves`, r.meterMoved);
      await sleep(600);
    }
    const s = k => med(R.runs.map(r => r[k]).filter(v => v != null));
    R.median = {first: s("first"), lag: s("lag"), final: s("final"), wer: s("wer"), micOpen: s("micOpen")};
    console.log(`median ${engine}: first ${R.median.first} ms · lag ${R.median.lag} ms · final ${R.median.final} ms · WER ${(R.median.wer * 100).toFixed(1)}% · ready cached ${R.ready.cached} ms`);
    if (engine === "auto") {
      check("live: words show in the box while speaking", R.runs.every(r => r.liveInBox));
      console.log(`${R.median.first <= 350 ? "MET " : "MISS"}  target: first words within ~300 ms of speech (median ${R.median.first} ms; reported, not failed: the model decodes in ~0.6 s chunks)`);
      check("live: final text within ~500 ms of release (median)", R.median.final <= 500, `${R.median.final} ms`);
      check("live: WER ≤ 10% on the clip", R.median.wer <= 0.10, `${(R.median.wer * 100).toFixed(1)}%`);
      // Esc while talking: the box goes back to what it was
      await ev(BOX); await sleep(300);
      await key("rawKeyDown", RCTRL);
      await until("document.getElementById('vtestbox').value.length > 'Draft: '.length + 8", 15000, 50).catch(() => null);
      await key("rawKeyDown", ESC); await key("keyUp", ESC); await key("keyUp", RCTRL);
      await sleep(800);
      check("Esc cancels and takes the words back out", await ev("document.getElementById('vtestbox').value === 'Draft: ' && !document.getElementById('vstrip')"));
      // tap the box's mic chip: starts; tap again: finishes, the text lands
      await ev(BOX); await sleep(300);
      const chip = await until("(() => { const c = document.getElementById('vchip'); if (!c) return null; const r = c.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()", 5000);
      const tap = async () => { for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", {type, x: chip[0], y: chip[1], button: "left", clickCount: 1}); };
      await tap();
      await until("document.getElementById('vstrip')", 5000, 50);
      await sleep(4000);
      check("tap on the mic chip: still listening after release (toggle)", await ev("!!document.getElementById('vstrip') && !document.querySelector('#vstrip .vspin')"));
      await tap();
      const tapped = await until("(() => { const c = window.batonVoiceStats.clips.at(-1); return c.final && document.getElementById('vtestbox').value; })()", 20000, 50).catch(() => "");
      check("second tap finishes: text in the box", /^Draft: \w/.test(tapped), tapped.slice(0, 60));
    }
  }
  const a = out.engines.tiny?.median, b = out.engines.auto?.median;
  if (a && b) console.log(`\nbefore (Whisper tiny) → after (live): first words ${a.first} → ${b.first} ms · final ${a.final} → ${b.final} ms · WER ${(a.wer * 100).toFixed(1)} → ${(b.wer * 100).toFixed(1)}% · ready (cached) ${out.engines.tiny.ready.cached} → ${out.engines.auto.ready.cached} ms`);
} catch (e) {
  ok = false; console.log("ERROR", e.message);
} finally {
  try { ws?.close(); } catch (e) {}
  proc.kill("SIGTERM"); await sleep(500); try { proc.kill("SIGKILL"); } catch (e) {}
  rmSync(prof, {recursive: true, force: true});
}
if (arg("--json")) writeFileSync(arg("--json"), JSON.stringify(out, null, 1));
console.log(ok ? "ALL PASS" : "SOME FAILED");
process.exit(ok ? 0 : 1);
