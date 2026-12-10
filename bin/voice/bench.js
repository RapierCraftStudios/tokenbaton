// baton voice benchmark: each model on the test clip, in this browser. ?models=fast,fast-en&auto=1 for unattended runs.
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
  const keys = (q.get("models") || Object.keys(conf).join(",")).split(",").filter(k => conf[k] && (conf[k].device === "wasm" || gpu));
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
  st(`Done. ${gpu ? "WebGPU with f16: yes." : "No usable GPU here: CPU models only."} Cross-origin isolated (WASM threads): ${crossOriginIsolated}.`);
  window.__bench = {gpu, isolated: crossOriginIsolated, cores: navigator.hardwareConcurrency, results: out};
}
document.getElementById("go").onclick = run;
if (q.get("auto")) run();
