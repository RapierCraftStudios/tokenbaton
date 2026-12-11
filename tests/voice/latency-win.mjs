// baton voice, in-browser streaming candidates measured in WINDOWS Chrome on Legion (portable Chrome for Testing in a temp dir,
// own --user-data-dir, fake mic playing jfk.wav), driven over CDP through an ssh -L tunnel. TEST instance only.
//   node tests/voice/latency-win.mjs http://100.105.62.23:7468 --live live-en,live-nemo80 [--runs 3] [--json out.json]
// Needs on Legion: %TEMP%\vw\chrome-win64\chrome.exe and %TEMP%\vw\jfk.wav (see the prototype notes).
import {spawn, execFileSync} from "node:child_process";
import {writeFileSync, readFileSync} from "node:fs";
import {join, dirname} from "node:path";
import {fileURLToPath} from "node:url";
const base = process.argv[2];
if (!base || /:(7461|7465)\b/.test(base)) { console.error("give the test instance's address, never the real baton"); process.exit(2); }
const arg = (k, d) => process.argv.includes(k) ? process.argv[process.argv.indexOf(k) + 1] : d;
const lives = arg("--live", "live-en").split(","), runs = +arg("--runs", "3");
const here = dirname(fileURLToPath(import.meta.url));
const wav = join(here, "../../bin/voice/clips/jfk.wav");
const CLIP_MS = (() => { const b = readFileSync(wav); return (b.readUInt32LE(40) / b.readUInt32LE(28)) * 1000; })();
const REF = "and so my fellow americans ask not what your country can do for you ask what you can do for your country";
const port = 9400 + Math.floor(Math.random() * 500), tag = "vw" + port;
import {mkdtempSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
const CM = ["-o", "ControlMaster=auto", "-o", `ControlPath=${process.env.HOME}/.ssh/cm-vw-%C`, "-o", "ControlPersist=3m", "-o", "ConnectTimeout=15"];   // one ssh connection for everything: Legion's sshd resets bursts of new ones
const WT = "C:/Users/artac-remote.Legion/AppData/Local/Temp/vw";
// PowerShell over ssh: quoting through cmd is a mess, so each step is a small .ps1 copied over and run (-ExecutionPolicy Bypass for this process only)
const ssh = (a, o = {}) => execFileSync("ssh", [...CM, "legion", ...a], {encoding: "utf8", timeout: 100000, stdio: ["ignore", "pipe", "ignore"], ...o}).trim();
const ps = (name, body) => { const d = mkdtempSync(join(tmpdir(), "vwps-")); writeFileSync(join(d, name), body); execFileSync("scp", [...CM, "-q", join(d, name), `legion:${WT}/${name}`], {stdio: "ignore"}); rmSync(d, {recursive: true});
  return ssh(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", `${WT.replace(/\//g, "\\")}\\${name}`.replace("C:\\Users\\artac-remote.Legion\\AppData\\Local\\Temp", "%TEMP%")]); };
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0, pid = null, tun = null, launcher = null; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params})); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 100) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
const key = (type, k) => cdp("Input.dispatchKeyEvent", {type, ...k});
const RCTRL = {key: "Control", code: "ControlRight", windowsVirtualKeyCode: 17, location: 2};
const med = a => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.floor((s.length - 1) / 2)] : NaN; };
const words = s => s.toLowerCase().replace(/[^a-z0-9' ]+/g, " ").split(/\s+/).filter(Boolean);
function wer(hyp, ref = REF) {
  const h = words(hyp), r = words(ref), d = Array.from({length: r.length + 1}, (_, i) => [i, ...Array(h.length).fill(0)]);
  for (let j = 1; j <= h.length; j++) d[0][j] = j;
  for (let i = 1; i <= r.length; i++) for (let j = 1; j <= h.length; j++) d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (r[i - 1] === h[j - 1] ? 0 : 1));
  return d[r.length][h.length] / r.length;
}
const BOX = `(() => { let t = document.getElementById('vtestbox'); if (!t) { t = document.createElement('textarea'); t.id = 'vtestbox';
  t.style.cssText = 'position:fixed;left:40px;bottom:40px;width:520px;height:90px;z-index:99'; document.body.appendChild(t); }
  t.value = 'Draft: '; t.focus(); t.setSelectionRange(t.value.length, t.value.length); return true; })()`;
const out = {clipMs: CLIP_MS, live: {}};
const cleanup = () => { try { ps(`kill-${tag}.ps1`, `$T="$env:TEMP\\vw"\nGet-CimInstance Win32_Process | Where-Object { $_.Name -eq 'chrome.exe' -and $_.CommandLine -like '*prof-${tag}*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }\nStart-Sleep 2\nRemove-Item -Recurse -Force "$T\\prof-${tag}" -ErrorAction SilentlyContinue\nRemove-Item -Force "$T\\launch-${tag}.ps1","$T\\kill-${tag}.ps1" -ErrorAction SilentlyContinue`); } catch (e) { console.log("cleanup:", e.message); } try { tun?.kill(); launcher?.kill(); } catch (e) {} };
try {
  const origin = new URL(base).origin;
  const args = [`--user-data-dir=$T\\prof-${tag}`, `--remote-debugging-port=${port}`, "--headless=new", "--no-first-run", "--no-default-browser-check",
    "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", `--use-file-for-fake-audio-capture=$T\\jfk.wav`, "--autoplay-policy=no-user-gesture-required",
    `--unsafely-treat-insecure-origin-as-secure=${origin}`, "about:blank"].map(f => `"${f}"`).join(",");
  // the ssh session must stay open for as long as Chrome runs (Windows OpenSSH ends a session's children with it)
  const body = `$T="$env:TEMP\\vw"\n$p = Start-Process -PassThru -FilePath "$T\\chrome-win64\\chrome.exe" -ArgumentList ${args}\n"PID " + $p.Id\n"VER " + (Get-Item "$T\\chrome-win64\\chrome.exe").VersionInfo.ProductVersion\n"LOAD " + (Get-CimInstance Win32_Processor).LoadPercentage\nWait-Process -Id $p.Id`;
  { const d = mkdtempSync(join(tmpdir(), "vwps-")); writeFileSync(join(d, "l.ps1"), body); execFileSync("scp", [...CM, "-q", join(d, "l.ps1"), `legion:${WT}/launch-${tag}.ps1`], {stdio: "ignore"}); rmSync(d, {recursive: true}); }
  launcher = spawn("ssh", [...CM, "legion", "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", `%TEMP%\\vw\\launch-${tag}.ps1`], {stdio: ["ignore", "pipe", "ignore"]});
  let info = ""; launcher.stdout.on("data", d => info += d);
  for (let i = 0; i < 240 && !/LOAD/.test(info); i++) await sleep(250);
  pid = +(/PID (\d+)/.exec(info)?.[1] || 0);
  console.log(`windows chrome pid ${pid}, ${/VER (\S+)/.exec(info)?.[1]}, cpu load before ${/LOAD (\d+)/.exec(info)?.[1]}%`);
  tun = spawn("ssh", [...CM, "-N", "-L", `${port}:127.0.0.1:${port}`, "legion"], {stdio: "ignore"});
  let list;
  for (let i = 0; i < 180 && !list; i++) { await sleep(500); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise(r => ws.onopen = r);
  ws.onmessage = m => { const d = JSON.parse(m.data);
    if (d.method === "Runtime.exceptionThrown") console.log("  [page exception]", (d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text || "").slice(0, 300));
    if (d.method === "Runtime.consoleAPICalled" && /error/.test(d.params.type)) console.log(`  [console.${d.params.type}]`, d.params.args.map(a => a.value ?? a.description ?? "").join(" ").slice(0, 300));
    if (d.id && pend[d.id]) { d.error ? pend[d.id].rej(new Error(d.error.message)) : pend[d.id].res(d.result); delete pend[d.id]; } };
  await cdp("Page.enable"); await cdp("Runtime.enable");
  const go = async url => { await cdp("Page.navigate", {url}); await sleep(800); await until("document.readyState === 'complete'", 60000); };
  if (process.env.BATON_TEST_TOKEN) await go(`${base}/?t=${encodeURIComponent(process.env.BATON_TEST_TOKEN)}`);
  await go(`${base}/`);
  console.log("secure", await ev("isSecureContext"), "isolated", await ev("crossOriginIsolated"), await ev("navigator.userAgent"));
  for (const k of lives) {
    const R = out.live[k] = {runs: []};
    console.log(`\n== ${k} ==`);
    await ev(`localStorage.setItem("baton.live", ${JSON.stringify(k)}); localStorage.setItem("baton.voice", JSON.stringify({enabled: true, model: "auto", language: "en", target: "auto"})); true`);
    for (const pass of ["first", "cached"]) {
      const t0 = Date.now(); await go(`${base}/`);
      const st = await until("(() => { const v = window.batonVoiceState && window.batonVoiceState(); return v && (v.ready || v.err) && v; })()", 8 * 60000, 50);
      R["ready_" + pass] = Date.now() - t0;
      console.log(`ready (${pass}): ${st.key} ${st.device} ${R["ready_" + pass]} ms ${st.err || ""}`);
      if (st.err) throw new Error(st.err);
    }
    for (let i = 0; i < runs; i++) {
      await ev(BOX); await sleep(300);
      const n0 = await ev("window.batonVoiceStats.clips.length");
      await key("rawKeyDown", RCTRL);
      await until(`window.batonVoiceStats.clips.length > ${n0} && window.batonVoiceStats.clips.at(-1).audio0`, 20000, 20);
      const a0 = await ev("window.batonVoiceStats.clips.at(-1).audio0");
      for (;;) { const now = await ev("performance.now()"); if (now - a0 >= CLIP_MS + 150) break; await sleep(50); }
      await key("keyUp", RCTRL);
      const c = await until("(() => { const c = window.batonVoiceStats.clips.at(-1); return c.final && c; })()", 120000, 20);
      const r = {first: c.first ? Math.round(c.first - c.voice) : null, final: Math.round(c.final - c.stop), engineMs: c.engineMs, wer: +wer(c.text).toFixed(3), text: c.text, updates: c.partials.length, tl: c.partials.slice(0, 6).map(([t, x]) => [Math.round(t - c.voice), x.slice(0, 40)]), voiceAt: Math.round(c.voice - c.audio0), dec: c.dec, key: c.key};
      R.runs.push(r);
      console.log(`run ${i + 1}: first ${r.first} ms · final ${r.final} ms (engine ${r.engineMs}) · WER ${(r.wer * 100).toFixed(1)}% · decode n=${r.dec?.n} med ${r.dec?.med?.toFixed(1)} p95 ${r.dec?.p95?.toFixed(1)} max ${r.dec?.max?.toFixed(1)} ms · ${JSON.stringify(c.text)}`);
      if (process.env.TL) console.log('       timeline (ms after speech start; speech starts ' + r.voiceAt + ' ms into clip):', JSON.stringify(r.tl));
      await sleep(600);
    }
    const s = f => med(R.runs.map(f).filter(v => v != null));
    R.median = {first: s(r => r.first), final: s(r => r.final), wer: s(r => r.wer), decMed: s(r => r.dec?.med), decP95: s(r => r.dec?.p95), decMax: s(r => r.dec?.max)};
    console.log(`MEDIAN ${k}: first ${R.median.first} ms · final ${R.median.final} ms · WER ${(R.median.wer * 100).toFixed(1)}% · decode med ${R.median.decMed?.toFixed(1)} p95 ${R.median.decP95?.toFixed(1)} max ${R.median.decMax?.toFixed(1)} ms`);
  }
} catch (e) { console.log("ERROR", e.message); } finally {
  try { ws?.close(); } catch (e) {}
  cleanup();
}
if (arg("--json")) writeFileSync(arg("--json"), JSON.stringify(out, null, 1));
process.exit(0);
