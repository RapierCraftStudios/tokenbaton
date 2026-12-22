// baton voice: speech-to-text in this browser. Models and runtime come from baton itself (/stt/...), never the internet;
// audio arrives as Float32 buffers, lives only in memory, and is dropped when the clip ends or is cancelled.
import {pipeline, env} from "/stt/vendor/transformers.min.js";

env.allowRemoteModels = false;
env.allowLocalModels = true;
env.localModelPath = "/stt/models/";
env.useBrowserCache = true;                    // weights are cached per device (Cache Storage "transformers-cache")
const ORT = {mjs: "/stt/vendor/ort-wasm-simd-threaded.asyncify.mjs", wasm: "/stt/vendor/ort-wasm-simd-threaded.asyncify.wasm"};
env.backends.onnx.wasm.wasmPaths = {...ORT};   // (transformers.js swaps these for blob: URLs once loaded: prefetch uses ORT)
env.backends.onnx.wasm.numThreads = self.crossOriginIsolated ? Math.max(1, Math.min(4, (navigator.hardwareConcurrency || 2) - 1)) : 1;

const SR = 16000;
let MODELS = null, CONF = null, gpu = null;
const pipes = {};                              // key → Promise<pipeline>
let clip = null;                               // {id, chunks:[], len, lang, key, busy, lastLen, done, cancelled}

async function models() {
  if (!MODELS) { CONF = await (await fetch("/voice/models.json", {cache: "no-store"})).json(); MODELS = CONF.models; }
  return MODELS;
}
async function hasGpu() {
  if (gpu !== null) return gpu;
  try {                                        // some GPU-less setups never answer requestAdapter: give up after 3 s
    const a = await Promise.race([navigator.gpu?.requestAdapter({powerPreference: "high-performance"}), new Promise(r => setTimeout(() => r(null), 3000))]);
    gpu = !!a && a.features.has("shader-f16");
  }
  catch (e) { gpu = false; }
  return gpu;
}
// "auto" | "tiny" | "best" | "balanced" | "fast" | "fast-en" → a concrete entry of models.json for this device.
// auto is the tiny tier (30-80 MB, downloads in well under a minute even over a relayed tailnet link): the GPU
// when this device has a usable one, the CPU otherwise. The bigger models are there to pick.
async function resolve(choice, lang) {
  const g = await hasGpu(), en = lang === "en";
  if (choice === "best") return g ? "best" : (en ? "fast-en" : "fast");
  if (choice === "balanced") return g ? "balanced-gpu" : "balanced-cpu";
  if (choice === "fast" || choice === "fast-en") return choice;
  return en ? (g ? "tiny-en-gpu" : "tiny-en-cpu") : (g ? "tiny-gpu" : "tiny-cpu");
}
// Every file the model needs (and the onnxruntime wasm), fetched in parallel straight into the Cache Storage
// transformers.js reads from (same keys: the file's URL on baton), so it downloads once per device and the
// pipeline then loads from the cache. Fetching ourselves is several times quicker than the library's own
// download (measured in the app over the relayed tailnet: 41 MB in 15 s against ~90 s), and gives one progress
// figure for the whole model.
async function prefetch(key, as) {
  const m = MODELS[key], base = `${env.localModelPath}${m.repo}.r${m.rev.slice(0, 8)}/`;
  const urls = [...CONF.common.map(f => base + f), ...Object.entries(m.dtype).map(([part, dt]) => `${base}onnx/${part}${CONF.suffix[dt]}.onnx`),
                ORT.mjs, ORT.wasm];
  const cache = await caches.open("transformers-cache");
  const sizes = {}, got = {}; let last = 0;
  const report = force => {
    const now = performance.now(); if (!force && now - last < 150) return; last = now;
    const loaded = Object.values(got).reduce((a, b) => a + b, 0), total = Math.max(Object.values(sizes).reduce((a, b) => a + b, 0), m.mb * 1e6);
    postMessage({t: "progress", key: as, file: m.repo + "#all", loaded, total, mb: m.mb});
  };
  await Promise.all(urls.map(async u => {
    const hit = await cache.match(u);
    if (hit) { got[u] = sizes[u] = +(hit.headers.get("content-length") || 0); return; }
    // a connection dropped mid-file (a relayed link does that) resumes where it stopped (Range); it keeps trying while
    // tries make progress, and gives up after 4 in a row that got nothing
    const parts = []; got[u] = 0; let stuck = 0;
    for (;;) {
      const before = got[u];
      try {
        const r = await fetch(u, {cache: u.startsWith("/stt/vendor/") ? "no-cache" : "default", ...(got[u] ? {headers: {Range: `bytes=${got[u]}-`}} : {})});    // (a runtime keeps its name across versions)
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        if (got[u] && r.status !== 206) { parts.length = 0; got[u] = 0; }          // the server sent it whole: start over
        if (!sizes[u]) sizes[u] = got[u] + +(r.headers.get("content-length") || 0);
        const rd = r.body.getReader();
        for (;;) { const {done, value} = await rd.read(); if (done) break; parts.push(value); got[u] += value.length; report(); }
        if (sizes[u] && got[u] < sizes[u]) throw new Error("cut short");
        await cache.put(u, new Response(new Blob(parts), {headers: {"content-type": r.headers.get("content-type") || "application/octet-stream", "content-length": String(got[u])}}));
        return;
      } catch (e) {
        stuck = got[u] > before ? 0 : stuck + 1;
        if (stuck >= 4 || /HTTP 4\d\d/.test(e.message)) throw new Error(`${u.split("/").slice(-2).join("/")}: ${e.message}`);
        await new Promise(r => setTimeout(r, 500 * (stuck + 1)));
      }
    }
  }));
  report(true);
}

// progress is reported against the model's whole size (models.json "mb"), so it never jumps back as files start
function load(key, as = key) {
  if (!pipes[key]) pipes[key] = (async () => {
    const m = (await models())[key];
    const t0 = performance.now();
    let p, device = m.device;
    try {
      await prefetch(key, as);
      p = await pipeline("automatic-speech-recognition", `${m.repo}.r${m.rev.slice(0, 8)}`, {
        device: m.device, dtype: m.dtype,           // (no progress_callback: prefetch reports the download; this only reads the cache)
      });
    } catch (e) {                              // the GPU can't run it after all: the CPU build of the same model
      const fb = m.fallback;
      if (m.device !== "webgpu" || !fb) throw e;
      gpu = false;
      postMessage({t: "fallback", key: as, to: fb, msg: String(e.message || e)});
      p = await load(fb, as); device = MODELS[fb].device;
    }
    postMessage({t: "ready", key: as, device, ms: Math.round(performance.now() - t0), threads: env.backends.onnx.wasm.numThreads});
    return p;
  })().catch(e => { delete pipes[key]; throw e; });
  return pipes[key];
}

function joined(c, fromSample = 0) {
  const out = new Float32Array(c.len - fromSample);
  let o = 0, at = 0;
  for (const ch of c.chunks) {
    const end = at + ch.length;
    if (end > fromSample) { const s = Math.max(0, fromSample - at); out.set(ch.subarray(s), o); o += ch.length - s; }
    at = end;
  }
  return out;
}
const loud = a => { let m = 0; for (let i = 0; i < a.length; i += 16) m = Math.max(m, Math.abs(a[i])); return m > 0.015; };
// Whisper's well-known inventions on near-silence
const JUNK = /^\s*(\[.*\]|\(.*\)|thank you\.?|thanks for watching!?|you|\.|bye\.?)\s*$/i;

// long audio: cut it ourselves, at the quietest 0.1 s in the 4 s before each 28 s mark, and transcribe the pieces in turn
// (the pipeline's own chunking stalled on WASM in testing)
function pieces(a) {
  const out = [], MAX = 28 * SR, WIN = 1600;
  let at = 0;
  while (a.length - at > MAX) {
    let best = at + MAX, low = Infinity;
    for (let s = at + MAX - 4 * SR; s + WIN <= at + MAX; s += WIN) {
      let e = 0; for (let i = s; i < s + WIN; i += 4) e += a[i] * a[i];
      if (e < low) { low = e; best = s + WIN / 2; }
    }
    out.push(a.subarray(at, best)); at = best;
  }
  out.push(a.subarray(at));
  return out;
}
async function run(key, audio, lang, long) {
  if (long) {
    const texts = [];
    for (const piece of pieces(audio)) if (loud(piece)) texts.push(await run(key, piece, lang, false));
    return texts.filter(Boolean).join(" ");
  }
  const p = await load(key);
  const m = MODELS[key];
  const opt = {};
  if (m.repo.includes("whisper") && m.multilingual) { opt.task = "transcribe"; if (lang && lang !== "auto") opt.language = lang; }   // English-only (.en) models take neither
  const r = await p(audio, opt);
  const text = (Array.isArray(r) ? r.map(x => x.text).join(" ") : r.text || "").replace(/\s+/g, " ").trim();
  return JUNK.test(text) ? "" : text;
}

async function partialLoop(c) {
  if (c.busy || c.done || c.cancelled) return;
  if (c.len - c.lastLen < 0.5 * SR || c.len < 0.6 * SR) return;
  c.busy = true; c.lastLen = c.len;
  try {
    const from = Math.max(0, c.len - 25 * SR);            // partials look at the last 25 s; the final pass reads it all
    const a = joined(c, from);
    const text = loud(a) ? await run(c.key, a, c.lang, false) : "";
    if (!c.done && !c.cancelled) postMessage({t: "partial", id: c.id, text: (from ? "… " : "") + text});
  } catch (e) { postMessage({t: "error", id: c.id, msg: String(e.message || e)}); }
  c.busy = false;
  partialLoop(c);
}

async function finish(c, twoPass) {
  c.done = true;
  while (c.busy) await new Promise(r => setTimeout(r, 20));
  if (c.cancelled) return;
  const a = joined(c);
  c.chunks = [];                                            // the clip's audio is not kept past this point
  const t0 = performance.now();
  let text = "", key = c.key;
  try {
    if (loud(a)) {
      text = await run(c.key, a, c.lang, a.length > 28 * SR);
      if (twoPass && MODELS[c.key].device === "wasm" && c.key !== "balanced-cpu") {
        const better = run("balanced-cpu", a, c.lang, a.length > 28 * SR).then(t => ({t}));
        const r = await Promise.race([better, new Promise(r => setTimeout(() => r(null), 3000))]);
        if (r && r.t) { text = r.t; key = "balanced-cpu"; }
      }
    }
  } catch (e) { postMessage({t: "error", id: c.id, msg: String(e.message || e)}); return; }
  if (!c.cancelled) postMessage({t: "final", id: c.id, text, key, ms: Math.round(performance.now() - t0), sec: +(a.length / SR).toFixed(2)});
}

onmessage = async ({data: m}) => {
  try {
    if (m.t === "resolve") postMessage({t: "resolved", req: m.req, key: await resolve(m.choice, m.lang), gpu: await hasGpu()});
    else if (m.t === "load") { await models(); await load(m.key); }
    else if (m.t === "start") { await models(); clip = {id: m.id, chunks: [], len: 0, lang: m.lang, key: m.key, busy: false, lastLen: 0}; }
    else if (m.t === "audio" && clip && clip.id === m.id && !clip.done) { clip.chunks.push(m.pcm); clip.len += m.pcm.length; partialLoop(clip); }
    else if (m.t === "end" && clip && clip.id === m.id) finish(clip, m.twoPass);
    else if (m.t === "cancel" && clip && clip.id === m.id) { clip.cancelled = true; clip.chunks = []; clip = null; }
    else if (m.t === "bench") {                              // the benchmark page: one clip, one model, timed
      await models();
      const t0 = performance.now(); await load(m.key); const loadMs = performance.now() - t0;
      const t1 = performance.now(); const text = await run(m.key, m.pcm, m.lang, m.pcm.length > 28 * SR);
      postMessage({t: "benched", req: m.req, key: m.key, text, loadMs: Math.round(loadMs), ms: Math.round(performance.now() - t1), sec: m.pcm.length / SR});
    }
  } catch (e) { postMessage({t: "error", id: m.id, req: m.req, key: m.key, msg: String(e.message || e)}); }
};
