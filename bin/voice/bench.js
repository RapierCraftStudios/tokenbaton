// baton voice benchmark: each model on the test clip, in this browser, then live dictation (the GPU server on this machine
// and the in-browser streaming model) streamed in real time. ?models=fast,fast-en&auto=1 for unattended runs; ?live=1&auto=1
// for live only. window.__bench = {gpu, isolated, cores, results, live: [{engine, ready, first, final, wer, text}], budget}.
const REF = "and so my fellow americans ask not what your country can do for you ask what you can do for your country";
const q = new URLSearchParams(location.search);
const words = s => s.toLowerCase().replace(/[^a-z0-9' ]/g, " ").split(/\s+/).filter(Boolean);
function wer(hyp) {
  const a = words(REF), b = words(hyp);
  let p = Array.from({length: b.length + 1}, (_, j) => j);
  for (let i = 1; i <= a.length; i++) { const c = [i]; for (let j = 1; j <= b.length; j++) c[j] = Math.min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)); p = c; }
  return p[b.length] / a.length;
}
async function clip() {
  const buf = await (await fetch("/voice/clips/jfk.wav")).arrayBuffer();
  const ctx = new OfflineAudioContext(1, 16000 * 11, 16000);
  return (await ctx.decodeAudioData(buf)).getChannelData(0);
}
const st = m => document.getElementById("st").textContent = m;
async function run() {
  const conf = (await (await fetch("/voice/models.json")).json()).models;
  const gpu = !!(await navigator.gpu?.requestAdapter().catch(() => null))?.features.has("shader-f16");
  const keys = (q.get("live") && !q.get("models") ? [] : (q.get("models") || Object.keys(conf).join(",")).split(",")).filter(k => conf[k] && (conf[k].device === "wasm" || gpu));
  const pcm = await clip();
  const worker = new Worker("/voice/stt-worker.js", {type: "module"});
  let n = 0; const wait = {};
  worker.onmessage = ({data}) => { if (data.req && wait[data.req]) { wait[data.req](data); delete wait[data.req]; } };
  const bench = key => new Promise(r => { const req = ++n; wait[req] = r; worker.postMessage({t: "bench", req, key, lang: "en", pcm: pcm.slice()}); });
  const out = [];
  for (const key of keys) {
    st(`${key}: loading and warming up…`);
    const first = await bench(key);
    if (first.t === "error") { out.push({key, error: first.msg}); continue; }
    st(`${key}: timing…`);
    const r = await bench(key);
    const row = {key, device: conf[key].device, threads: crossOriginIsolated ? "threads" : "1 thread", loadMs: first.loadMs, ms: r.ms, rtf: +(r.ms / 1000 / r.sec).toFixed(3), wer: +wer(r.text).toFixed(3), text: r.text};
    out.push(row);
    document.getElementById("rows").insertAdjacentHTML("beforeend", `<tr><td>${key}</td><td>${row.device === "webgpu" ? "GPU" : "CPU"}</td><td>${(row.loadMs / 1000).toFixed(1)} s</td><td>${(row.ms / 1000).toFixed(2)} s</td><td>${(1 / row.rtf).toFixed(1)}× real time</td><td>${(row.wer * 100).toFixed(0)}%</td><td class="d">${row.text.replace(/</g, "&lt;")}</td></tr>`);
  }
  const live = [];
  for (const useGpu of [true, false]) {
    st(`live ${useGpu ? "(GPU server)" : "(in the browser)"}: streaming the clip in real time…`);
    const r = await liveRun(pcm, useGpu);
    if (useGpu && r.engine !== "gpu") { document.getElementById("live").insertAdjacentHTML("beforeend", `<tr><td>GPU speech server</td><td colspan="5" class="d">not running on this machine</td></tr>`); continue; }
    live.push(r);
    const ok = (v, b) => v != null && v <= b ? `${v} ms` : `<b style="color:#f87171">${v ?? "—"} ms</b>`;
    document.getElementById("live").insertAdjacentHTML("beforeend", `<tr><td>${r.engine === "gpu" ? "GPU speech server (" + (r.model || "") + ")" : "In the browser (CPU)"}</td><td>${(r.ready / 1000).toFixed(1)} s</td><td>${ok(r.first, BUDGET.first)}</td><td>${ok(r.final, BUDGET.final)}</td><td>${(r.wer * 100).toFixed(0)}%</td><td class="d">${r.text.replace(/</g, "&lt;")}</td></tr>`);
  }
  st(`Done. ${gpu ? "WebGPU with f16: yes." : "No usable GPU here: CPU models only."} Cross-origin isolated (WASM threads): ${crossOriginIsolated}.`);
  window.__bench = {gpu, isolated: crossOriginIsolated, cores: navigator.hardwareConcurrency, results: out, live, budget: BUDGET};
}
const BUDGET = {first: 300, final: 400};
// live: the stream worker as voice.js drives it, fed the clip at real-time pace; times from the first loud sample
async function liveRun(pcm, useGpu) {
  const w = new Worker("/voice/stream-worker.js");
  const key = "live-en", msgs = [];
  let onMsg = () => {};
  w.onmessage = ({data}) => { msgs.push([performance.now(), data]); onMsg(data); };
  const t0 = performance.now();
  const ready = await new Promise(res => { onMsg = m => { if (m.t === "ready" && (!useGpu || m.device === "gpu-local" || performance.now() - t0 > 3000)) res(m); if (m.t === "error") res(m); };
    w.postMessage({t: "load", key, gpu: useGpu}); if (useGpu) setTimeout(() => res(null), 5000); });
  const readyMs = Math.round(performance.now() - t0);
  if (!ready || ready.t === "error" || (useGpu && ready.device !== "gpu-local")) { w.terminate(); return {engine: "none"}; }
  const onsetAt = (() => { for (let i = 0; i < pcm.length; i++) if (Math.abs(pcm[i]) > 0.05) return i; return 0; })();
  w.postMessage({t: "start", id: 1, key, lang: "en", gpu: useGpu});
  const start = performance.now();
  let first = null, firstText = "";
  onMsg = m => { if (m.t === "partial" && m.text && first === null) { first = performance.now(); firstText = m.text; } };
  for (let i = 0, n = 0; i < pcm.length; i += 800, n++) {
    const wait = start + n * 50 - performance.now(); if (wait > 0) await new Promise(r => setTimeout(r, wait));
    w.postMessage({t: "audio", id: 1, pcm: pcm.slice(i, i + 800)});
  }
  const endAt = start + pcm.length / 16;
  await new Promise(r => setTimeout(r, Math.max(0, endAt - performance.now())));
  const stop = performance.now();
  const fin = await new Promise(res => { onMsg = m => { if (m.t === "final") res(m); }; w.postMessage({t: "end", id: 1}); setTimeout(() => res({text: "", src: "timeout"}), 15000); });
  const final = performance.now();
  w.terminate();
  return {engine: fin.src, model: ready.engine, ready: readyMs, first: first && Math.round(first - (start + onsetAt / 16)), firstText, final: Math.round(final - stop), wer: +wer(fin.text).toFixed(3), text: fin.text};
}
document.getElementById("go").onclick = run;
if (q.get("auto")) run();
