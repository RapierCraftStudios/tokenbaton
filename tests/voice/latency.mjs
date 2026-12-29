// baton voice, measured: how fast dictation is, engine against engine, on the TEST instance only (never :7461/:7465).
//   node tests/voice/latency.mjs <test instance> [--engines auto,auto-cpu,tiny] [--runs 3] [--json out.json]
//        [--legion [--host main-pc] [--electron 'C:\...\baton.exe']] [--budget-first 300] [--budget-final 400] [--max-wer 0.045]
// A fresh browser profile whose fake microphone plays bin/voice/clips/jfk.wav (11 s, JFK), driven over DevTools:
//   default    headless Chromium here, at nice 19 (a functional run; its numbers are this box's, not the owner's)
//   --legion   the owner's setup: Windows Chrome on the Main PC (give --host main-pc; never Legion since 2026-12-29) (or, with --electron, the desktop app with its own APPDATA),
//              at NORMAL priority so the numbers are what the owner gets; reached over ssh, CDP through ssh -L.
//              give the test instance as http://100.105.62.23:<port> (treated as secure, as the app does).
// Engines: "auto" = live (the GPU speech server on the same machine when it answers, bin/voice/gpu; else in-browser),
// "auto-cpu" = live with the GPU server turned off (the in-browser fallback), "tiny" = Whisper tiny (the old default).
// For each it opens baton, times the model load (first and cached), then dictates the clip into a text box with
// hold-to-talk, several times, and reports:
//   ready       page open → model ready (and which engine: device, model)
//   first       speech starts (first loud mic frame) → first words shown          budget: --budget-first (auto: FAIL over it)
//   lag         how far the text shown runs behind the audio, median over the clip (each update: now − audio it covers)
//   final       release → final text in the box                                   budget: --budget-final (auto: FAIL over it)
//   WER         word error rate of the final text against the reference (case and punctuation ignored; auto: FAIL over --max-wer)
//   live in box the words appear in the box while you speak (not only after release)
// With --legion it also samples, during the clips, Windows CPU load and GPU utilisation (nvidia-smi) on Legion.
// and checks the controls: Esc takes the words back out of the box; a quick tap on a box's mic chip starts, a second
// tap finishes; the level meter moves with the voice.
import {spawn, spawnSync} from "node:child_process";
import {mkdtempSync, rmSync, writeFileSync, readFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join, dirname} from "node:path";
import {fileURLToPath} from "node:url";

const base = process.argv[2];
if (!base || /:(7461|7465)\b/.test(base) || !/:(746[2-46-9]|747[2-9]|748\d)\b/.test(base)) { console.error("give the test instance's address (:7462 / :7464), never the real baton"); process.exit(2); }
const arg = (k, d) => process.argv.includes(k) ? process.argv[process.argv.indexOf(k) + 1] : d;
if (process.argv.includes("--legion") && arg("--host", "legion") === "legion") { console.error("no jobs on Legion (owner, 2026-12-29): give --host main-pc"); process.exit(2); }
const engines = arg("--engines", "auto,auto-cpu").split(",");
const runs = +arg("--runs", "3");
const LEGION = process.argv.includes("--legion"), electron = arg("--electron", "");
const WINHOST = arg("--host", "legion");      // with --legion: the Windows PC's ssh host (main-pc: the Main PC, bin/voice/gpu/gpu-host.sh)
const WINNAME = WINHOST === "legion" ? "Legion" : WINHOST;
const controls = +arg("--controls", "1");     // how many times the Esc / chip-tap checks run (with --runs 0: only those)
const B = {first: +arg("--budget-first", "300"), final: +arg("--budget-final", "400"), wer: +arg("--max-wer", "0.045")};
const token = process.env.BATON_TEST_TOKEN || "";
const here = dirname(fileURLToPath(import.meta.url));
const wav = join(here, "../../bin/voice/clips/jfk.wav");
const CLIP_MS = (() => { const b = readFileSync(wav); return (b.readUInt32LE(40) / b.readUInt32LE(28)) * 1000; })();   // data bytes / byte rate
const REF = "and so my fellow americans ask not what your country can do for you ask what you can do for your country";
const chrome = process.env.CHROME || `${process.env.HOME}/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome`;
const host = new URL(base).hostname;
const port = 9300 + Math.floor(Math.random() * 600);
const fakeMic = w => ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", `--use-file-for-fake-audio-capture=${w}`, "--autoplay-policy=no-user-gesture-required"];
const extra = (process.env.CHROME_FLAGS || "").split(" ").filter(Boolean);
let prof, proc, holder, tunnel, winPid, winTmp;
// one ssh connection for every call (ControlMaster): Legion's sshd resets new connections when it is busy
const MUX = ["-o", "ControlMaster=auto", "-o", `ControlPath=${join(process.env.TMPDIR || tmpdir(), "baton-voice-latency-%C")}`, "-o", "ControlPersist=120"];
// a PowerShell script as one argument that survives whichever shell sshd starts (cmd on Legion, PowerShell on the Main PC)
const pw = script => `powershell -NoProfile -EncodedCommand ${Buffer.from(script, "utf16le").toString("base64")}`;
const ssh = (cmd, o = {}) => spawnSync("ssh", [...MUX, "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=15", WINHOST, cmd], {encoding: "utf8", timeout: 60000, ...o});
if (!LEGION) {
  prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-voice-latency-"));
  proc = spawn("nice", ["-n19", chrome, "--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`,
    `--host-resolver-rules=MAP ${host} 100.105.62.23`, ...fakeMic(wav), ...extra, "about:blank"], {stdio: "ignore"});
} else {
  // Windows Chrome (or the app) on Legion. It lives as long as the ssh session holding it (Windows ends a session's processes)
  const winChrome = process.env.WIN_CHROME || (WINHOST === "legion" ? "C:\\Users\\ItsMr\\AppData\\Local\\Google\\Chrome\\Application\\chrome.exe"
    : "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe");     // the Main PC: the machine-wide install
  winTmp = ssh(pw(`$env:TEMP`)).stdout.trim() + `\\baton-voice-latency-${Date.now()}`;
  const winWav = `${winTmp}\\jfk.wav`;
  ssh(pw(`New-Item -ItemType Directory -Force '${winTmp}' | Out-Null`));
  const cp = spawnSync("scp", ["-q", ...MUX, "-o", "LogLevel=ERROR", wav, `${WINHOST}:${winWav.replace(/\\/g, "/")}`], {timeout: 60000});   // (a big stdin to PowerShell stalls)
  if (cp.status !== 0) { console.error(`could not copy the clip to ${WINNAME}`); process.exit(2); }
  const flags = [...(electron ? [] : ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${winTmp}\\profile`]), `--remote-debugging-port=${port}`,
    ...fakeMic(winWav), `--unsafely-treat-insecure-origin-as-secure=${new URL(base).origin}`, ...extra];
  if (electron) {      // the app reads %USERPROFILE%\AppData\Roaming\baton\config.json of the ssh account (not the owner's):
    // pointed at the test instance (the real one is never loaded); refused if that account already has one, removed after
    const conf = JSON.stringify({url: `${base}/${token ? "?t=" + encodeURIComponent(token) : ""}`});
    const r = ssh(pw(`$d = Join-Path $env:USERPROFILE 'AppData\\Roaming\\baton'; if (Test-Path $d) { 'EXISTS' } else { New-Item -ItemType Directory -Force $d | Out-Null; Set-Content -Path (Join-Path $d 'config.json') -Value '${conf}'; 'OK' }`));
    if (!/OK/.test(r.stdout)) { console.error("the ssh account already has a baton app profile: not touching it"); process.exit(2); }
  }
  const exe = electron || winChrome;
  const ps = `$p = Start-Process -PassThru -FilePath '${exe}' -ArgumentList ${flags.map(f => `'${f}'`).join(",")}; $p.Id; Wait-Process -Id $p.Id`;
  holder = spawn("ssh", [...MUX, "-o", "LogLevel=ERROR", WINHOST, pw(ps)], {stdio: ["ignore", "pipe", "inherit"]});
  winPid = await new Promise(res => { let b = ""; holder.stdout.on("data", d => { b += d; const m = b.match(/^(\d+)/m); if (m) res(+m[1]); }); setTimeout(() => res(0), 20000); });
  tunnel = spawn("ssh", [...MUX, "-o", "LogLevel=ERROR", "-N", "-L", `${port}:127.0.0.1:${port}`, WINHOST], {stdio: "ignore"});
}
// Legion's load while dictating: Windows CPU % and GPU % (a sample every ~1 s, in the background over one ssh). Bounded
// (40 samples): killing the ssh client does not end the remote loop, and loops left running pile up until sshd refuses
let loadProc = null, loadBuf = "";
function loadStart() {
  if (!LEGION) return;
  loadBuf = "";
  loadProc = spawn("ssh", [...MUX, "-o", "LogLevel=ERROR", WINHOST, pw(`for ($i = 0; $i -lt 40; $i++) { $c = (Get-CimInstance Win32_Processor | Measure-Object LoadPercentage -Average).Average; $g = (nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits); Write-Output ('L ' + $c + ' ' + $g); Start-Sleep -Milliseconds 700 }`)], {stdio: ["ignore", "pipe", "ignore"]});
  loadProc.stdout.on("data", d => loadBuf += d);
}
function loadStop() {
  if (!loadProc) return null;
  loadProc.kill(); loadProc = null;
  const s = [...loadBuf.matchAll(/^L (\d+) (\d+)/gm)].map(m => [+m[1], +m[2]]);
  return s.length ? {cpu: Math.round(s.reduce((a, x) => a + x[0], 0) / s.length), cpuMax: Math.max(...s.map(x => x[0])), gpu: Math.round(s.reduce((a, x) => a + x[1], 0) / s.length), gpuMax: Math.max(...s.map(x => x[1])), n: s.length} : null;
}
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
  for (let i = 0; i < 240 && !list?.some(t => t.type === "page"); i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  out.browser = await fetch(`http://127.0.0.1:${port}/json/version`).then(r => r.json()).then(v => v.Browser).catch(() => "?");
  console.log(`browser: ${out.browser}${LEGION ? ` on ${WINNAME} (normal priority)` : " here (nice 19)"}`);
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
  out.webgpu = await ev(`(async () => { const a = await navigator.gpu?.requestAdapter({powerPreference: "high-performance"}).catch(() => null); return a ? {f16: a.features.has("shader-f16"), vendor: a.info?.vendor, arch: a.info?.architecture, desc: a.info?.description} : null; })()`);
  console.log("WebGPU:", JSON.stringify(out.webgpu));

  for (const engine of engines) {
    const R = out.engines[engine] = {ready: {}, runs: []};
    console.log(`\n── engine: ${engine} ──`);
    const model = engine === "auto-cpu" ? "auto" : engine, localGpu = engine !== "auto-cpu";
    await ev(`localStorage.setItem("baton.voice", JSON.stringify({enabled: true, model: ${JSON.stringify(model)}, language: "en", target: "auto", localGpu: ${localGpu}})); true`);
    for (const pass of ["first", "cached"]) {
      const t0 = Date.now();
      await go(`${base}/`);
      const st = await until("(() => { const v = window.batonVoiceState && window.batonVoiceState(); return v && (v.ready || v.err) && v; })()", 6 * 60000, 50);
      R.ready[pass] = Date.now() - t0;
      if (/^auto/.test(engine)) await sleep(engine === "auto" ? 2500 : 0);     // the in-browser model and the GPU server both announce: take the settled one
      const st2 = await ev("window.batonVoiceState()");
      R.device = st2.device; R.engine = st2.engine;
      console.log(`model ready (${pass}): ${st.key} on ${st2.device}${st2.engine ? " (" + st2.engine + ")" : ""} · page open → ready ${R.ready[pass]} ms${st.err ? " · ERROR " + st.err : ""}`);
      check(`${engine}: model loads when the page opens (${pass})`, st.ready && !st.err, st.err || st.key);
    }
    for (let i = 0; i < runs; i++) {
      await ev(BOX);
      await sleep(300);
      const p0 = await ev("window.batonVoiceStats.clips.at(-1)?.press ?? -1");       // (the page keeps only the last 5 clips)
      loadStart();
      await key("rawKeyDown", RCTRL);
      // hold for the whole clip, counted from its first sample; sample the box while talking
      await until(`(window.batonVoiceStats.clips.at(-1)?.press ?? -1) !== ${p0} && window.batonVoiceStats.clips.at(-1).audio0`, 20000, 20);
      const a0 = await ev("window.batonVoiceStats.clips.at(-1).audio0");
      let boxMid = "", levels = new Set(), skew = 0, rtt = 0;
      // the release lands on the clip's end (speech runs to its last 50 ms; later, the fake mic starts the clip again): page
      // time → this clock from each poll's round trip (over Legion's relayed link a poll takes ~150 ms, so polling overshoots)
      for (;;) {
        const t1 = Date.now();
        const [now, v, lv] = await ev("[performance.now(), document.getElementById('vtestbox').value, getComputedStyle(document.documentElement).getPropertyValue('--vlevel')]");
        const t2 = Date.now(); rtt = t2 - t1; skew = now - (t1 + t2) / 2;
        levels.add(lv);
        if (now - a0 > CLIP_MS * 0.6 && !boxMid) boxMid = v;
        if ((a0 + CLIP_MS + 40 - skew) - rtt / 2 - Date.now() < 250) break;
        await sleep(100);
      }
      await sleep(Math.max(0, (a0 + CLIP_MS + 40 - skew) - rtt / 2 - Date.now()));
      await key("keyUp", RCTRL);
      const c = await until("(() => { const c = window.batonVoiceStats.clips.at(-1); return c.final && c; })()", 120000, 20);
      const load = loadStop();
      const box = await ev("document.getElementById('vtestbox').value");
      // lag: each update's time minus the wall time of the audio it covers (its words are ~ that old) — measured as
      // update time − (audio0 + the clip position the text has reached, from the word count against the reference)
      const refW = words(REF), lag = [];
      for (const [t, text] of c.partials) { const n = Math.min(words(text).length, refW.length); if (n) lag.push(t - (c.voice + (n / refW.length) * (CLIP_MS - (c.voice - c.audio0)))); }
      const r = {first: c.first ? Math.round(c.first - c.voice) : null, lag: Math.round(med(lag)), updates: c.partials.length,
                 final: Math.round(c.final - c.stop), engineMs: c.engineMs, wer: +wer(c.text).toFixed(3), text: c.text,
                 liveInBox: words(boxMid).length > 3, box, micOpen: Math.round(c.listening - c.press), meterMoved: levels.size > 3, src: c.src, load};
      const p1 = c.partials.find(p => p[1]);                  // the first words: how much audio past the onset they needed
      if (p1 && p1[2] != null) { r.firstAudio = Math.round(p1[2] * 1000 - (c.voice - c.audio0)); r.firstText = p1[1]; r.firstDecode = p1[3]; }
      R.runs.push(r);
      console.log(`run ${i + 1}: first words ${r.first} ms after speech · lag ${r.lag} ms · ${r.updates} updates · final ${r.final} ms after release (engine ${r.engineMs} ms) · mic open ${r.micOpen} ms · WER ${(r.wer * 100).toFixed(1)}% · engine ${r.src || "?"}${r.firstAudio != null ? ` · first words ${JSON.stringify(r.firstText)} covered ${r.firstAudio} ms of speech (decode ${r.firstDecode} ms)` : ""}${load ? ` · ${WINNAME} CPU ${load.cpu}% (max ${load.cpuMax}) GPU ${load.gpu}% (max ${load.gpuMax})` : ""}`);
      console.log(`       box mid-clip: ${JSON.stringify(boxMid.slice(0, 70))} · box after: ${JSON.stringify(box.slice(0, 120))}`);
      check(`${engine} run ${i + 1}: final text in the box after what was there`, /^Draft: /.test(box) && /country/i.test(box), box.slice(0, 60));
      check(`${engine} run ${i + 1}: level meter moves`, r.meterMoved);
      await sleep(600);
    }
    const s = k => med(R.runs.map(r => r[k]).filter(v => v != null));
    R.median = {first: s("first"), lag: s("lag"), final: s("final"), wer: s("wer"), micOpen: s("micOpen")};
    console.log(`median ${engine}: first ${R.median.first} ms · lag ${R.median.lag} ms · final ${R.median.final} ms · WER ${(R.median.wer * 100).toFixed(1)}% · ready cached ${R.ready.cached} ms`);
    if (/^auto/.test(engine) && runs) {
      check(`${engine}: words show in the box while speaking`, R.runs.every(r => r.liveInBox));
      if (engine === "auto") {                       // the budget: what the owner gets on Legion
        if (LEGION) check(`auto: the GPU speech server is the engine on ${WINNAME}`, R.device === "gpu-local" && R.runs.every(r => r.src === "gpu"), `${R.device} · ${R.runs.map(r => r.src).join(",")}`);
        check(`auto: first words within ${B.first} ms of speech (median)`, R.median.first <= B.first, `${R.median.first} ms`);
        check(`auto: final text within ${B.final} ms of release (median)`, R.median.final <= B.final, `${R.median.final} ms`);
        check(`auto: WER ≤ ${(B.wer * 100).toFixed(1)}% on the clip (median)`, R.median.wer <= B.wer, `${(R.median.wer * 100).toFixed(1)}%`);
      } else {                                       // the in-browser fallback: as before this change
        check("auto-cpu: in-browser engine", R.device === "wasm-stream" && R.runs.every(r => r.src === "wasm"), `${R.device} · ${R.runs.map(r => r.src).join(",")}`);
        check("auto-cpu: final text within ~500 ms of release (median)", R.median.final <= 500, `${R.median.final} ms`);
        check("auto-cpu: WER ≤ 10% on the clip", R.median.wer <= 0.10, `${(R.median.wer * 100).toFixed(1)}%`);
      }
    }
    if (/^auto/.test(engine)) for (let k = 0; k < controls; k++) {
      const tag = controls > 1 ? ` (${k + 1}/${controls})` : "";
      // Esc while talking: the box goes back to what it was
      await ev(BOX); await sleep(300);
      await key("rawKeyDown", RCTRL);
      await until("document.getElementById('vtestbox').value.length > 'Draft: '.length + 8", 15000, 50).catch(() => null);
      await key("rawKeyDown", ESC); await key("keyUp", ESC); await key("keyUp", RCTRL);
      await sleep(800);
      check("Esc cancels and takes the words back out" + tag, await ev("document.getElementById('vtestbox').value === 'Draft: ' && !document.getElementById('vstrip')"));
      // tap the box's mic chip: starts; tap again: finishes, the text lands
      await ev(BOX); await sleep(300);
      const chip = await until("(() => { const c = document.getElementById('vchip'); if (!c) return null; const r = c.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()", 5000);
      // a tap: press and release sent back to back (DevTools runs them in order). Awaiting the press before sending the release
      // made the gap one round trip over Legion's relayed link (150 ms+, more when it is loaded): past 400 ms the page reads a
      // hold, released before the mic was open, and cancels — the chip test failed that way once in ~10
      const tap = () => Promise.all(["mousePressed", "mouseReleased"].map(type => cdp("Input.dispatchMouseEvent", {type, x: chip[0], y: chip[1], button: "left", clickCount: 1})));
      await tap();
      if (!await until("document.getElementById('vstrip')", 5000, 50).catch(() => null)) {     // say why, then go on
        const why = await ev(`(() => { const e = document.elementFromPoint(${chip[0]}, ${chip[1]}); return {at: e && (e.id || e.className || e.tagName), clips: window.batonVoiceStats.clips.length, state: window.batonVoiceState(), toast: document.querySelector('.toast, #toast')?.textContent || ""}; })()`);
        console.log("  the tap didn't start a clip:", JSON.stringify(why));
      }
      await sleep(4000);
      check("tap on the mic chip: still listening after release (toggle)" + tag, await ev("!!document.getElementById('vstrip') && !document.querySelector('#vstrip .vspin')"));
      await tap();
      const tapped = await until("(() => { const c = window.batonVoiceStats.clips.at(-1); return c.final && document.getElementById('vtestbox').value; })()", 20000, 50).catch(() => "");
      check("second tap finishes: text in the box" + tag, /^Draft: \w/.test(tapped), tapped.slice(0, 60));
    }
  }
  const a = out.engines["auto-cpu"]?.median, b = out.engines.auto?.median;
  if (a && b) console.log(`\nin-browser (before) → with the GPU server (after): first words ${a.first} → ${b.first} ms · final ${a.final} → ${b.final} ms · WER ${(a.wer * 100).toFixed(1)} → ${(b.wer * 100).toFixed(1)}% · ready (cached) ${out.engines["auto-cpu"].ready.cached} → ${out.engines.auto.ready.cached} ms`);
} catch (e) {
  ok = false; console.log("ERROR", e.message);
} finally {
  try { ws?.close(); } catch (e) {}
  loadStop();
  if (proc) { proc.kill("SIGTERM"); await sleep(500); try { proc.kill("SIGKILL"); } catch (e) {} rmSync(prof, {recursive: true, force: true}); }
  if (LEGION) {
    tunnel?.kill();
    if (winPid) ssh(`taskkill /F /T /PID ${winPid}`);
    holder?.kill(); await sleep(1500);
    if (winTmp) ssh(pw(`Remove-Item -Recurse -Force '${winTmp}' -ErrorAction SilentlyContinue`));
    if (electron) ssh(pw(`Remove-Item -Recurse -Force (Join-Path $env:USERPROFILE 'AppData\\Roaming\\baton') -ErrorAction SilentlyContinue`));
  }
}
if (arg("--json")) writeFileSync(arg("--json"), JSON.stringify(out, null, 1));
console.log(ok ? "ALL PASS" : "SOME FAILED");
process.exit(ok ? 0 : 1);
