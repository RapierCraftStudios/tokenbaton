// baton voice: speech-to-text in this browser. Models and runtime come from baton itself (/stt/...), never the internet;
// audio arrives as Float32 buffers, lives only in memory, and is dropped when the clip ends or is cancelled.
import {pipeline, env} from "/stt/vendor/transformers.min.js";

env.allowRemoteModels = false;
env.allowLocalModels = true;
env.localModelPath = "/stt/models/";
env.useBrowserCache = true;                    // weights are cached per device (Cache Storage "transformers-cache")
env.backends.onnx.wasm.wasmPaths = {mjs: "/stt/vendor/ort-wasm-simd-threaded.asyncify.mjs",
                                    wasm: "/stt/vendor/ort-wasm-simd-threaded.asyncify.wasm"};
env.backends.onnx.wasm.numThreads = self.crossOriginIsolated ? Math.max(1, Math.min(4, (navigator.hardwareConcurrency || 2) - 1)) : 1;

const SR = 16000;
let MODELS = null, gpu = null;
const pipes = {};                              // key → Promise<pipeline>
let clip = null;                               // {id, chunks:[], len, lang, key, busy, lastLen, done, cancelled}

async function models() {
  if (!MODELS) MODELS = (await (await fetch("/voice/models.json", {cache: "no-store"})).json()).models;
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
// "auto" | "best" | "balanced" | "fast" | "fast-en" → a concrete entry of models.json for this device
async function resolve(choice, lang) {
  const g = await hasGpu();
  if (choice === "best") return g ? "best" : (lang === "en" ? "fast-en" : "fast");
  if (choice === "balanced") return g ? "balanced-gpu" : "balanced-cpu";
  if (choice === "fast" || choice === "fast-en") return choice;
  return g ? "best" : (lang === "en" ? "fast-en" : "fast");
}
function load(key) {
  if (!pipes[key]) pipes[key] = (async () => {
    const m = (await models())[key];
    const t0 = performance.now();
    const p = await pipeline("automatic-speech-recognition", `${m.repo}.r${m.rev.slice(0, 8)}`, {
      device: m.device, dtype: m.dtype,
      progress_callback: x => { if (x.status === "progress") postMessage({t: "progress", key, file: x.file, loaded: x.loaded, total: x.total}); },
    });
    postMessage({t: "ready", key, device: m.device, ms: Math.round(performance.now() - t0), threads: env.backends.onnx.wasm.numThreads});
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
  if (m.repo.includes("whisper")) { opt.task = "transcribe"; if (lang && lang !== "auto" && m.multilingual) opt.language = lang; }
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
