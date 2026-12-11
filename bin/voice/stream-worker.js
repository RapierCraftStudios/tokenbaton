// baton voice, live: streaming speech-to-text in this browser (sherpa-onnx, WebAssembly, one CPU thread).
// A streaming transducer: every ~0.1 s of audio is decoded as it arrives, so words show while you speak and the final
// text is ready one short flush after you stop. Runtime and model come from baton itself (/stt/...), never the
// internet; audio lives only in memory and is dropped when the clip ends or is cancelled.
"use strict";
const SR = 16000;
let CONF = null, rec = null, loading = null, key = "";
const DEC = [];                  // ms per rec.decode call (one model chunk), for measurement
let clip = null;                 // {id, stream, kept: [], last, queue: [], t0}

// Every file, fetched in parallel into Cache Storage (once per device); a dropped transfer resumes (Range).
async function fetchAll(urls, report) {
  const cache = await caches.open("baton-stt-live");
  const sizes = {}, got = {}, out = {};
  let last = 0;
  const tick = force => { const now = performance.now(); if (!force && now - last < 150) return; last = now;
    report(Object.values(got).reduce((a, b) => a + b, 0), Object.values(sizes).reduce((a, b) => a + b, 0)); };
  await Promise.all(urls.map(async u => {
    const hit = await cache.match(u);
    if (hit) { out[u] = await hit.arrayBuffer(); got[u] = sizes[u] = out[u].byteLength; return; }
    const parts = []; got[u] = 0; let stuck = 0;
    for (;;) {
      const before = got[u];
      try {
        const r = await fetch(u, got[u] ? {headers: {Range: `bytes=${got[u]}-`}} : {});
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        if (got[u] && r.status !== 206) { parts.length = 0; got[u] = 0; }
        if (!sizes[u]) sizes[u] = got[u] + +(r.headers.get("content-length") || 0);
        const rd = r.body.getReader();
        for (;;) { const {done, value} = await rd.read(); if (done) break; parts.push(value); got[u] += value.length; tick(); }
        if (sizes[u] && got[u] < sizes[u]) throw new Error("cut short");
        const blob = new Blob(parts);
        await cache.put(u, new Response(blob, {headers: {"content-length": String(got[u])}}));
        out[u] = await blob.arrayBuffer();
        return;
      } catch (e) {
        stuck = got[u] > before ? 0 : stuck + 1;
        if (stuck >= 4 || /HTTP 4\d\d/.test(e.message)) throw new Error(`${u.split("/").slice(-2).join("/")}: ${e.message}`);
        await new Promise(r => setTimeout(r, 500 * (stuck + 1)));
      }
    }
  }));
  tick(true);
  return out;
}

function load(k) {
  if (loading && key === k) return loading;
  key = k;
  loading = (async () => {
    const t0 = performance.now();
    CONF = await (await fetch("/voice/models.json", {cache: "no-store"})).json();
    const m = CONF.stream[k];
    if (!m) throw new Error(`no live model ${k}`);
    const base = `/stt/stream/${k}/`, wasm = "/stt/vendor/sherpa-onnx-wasm-main-asr.wasm";
    const names = Object.values(m.roles);
    const got = await fetchAll([...names.map(f => base + f), wasm],
      (loaded, total) => postMessage({t: "progress", key: k, file: "#all", loaded, total: Math.max(total, m.mb * 1e6), mb: m.mb}));
    postMessage({t: "phase", key: k, phase: "runtime", ms: Math.round(performance.now() - t0)});
    await new Promise((res, rej) => {
      self.Module = {wasmBinary: got[wasm], locateFile: p => "/stt/vendor/" + p, print: () => {}, printErr: () => {},
                     onRuntimeInitialized: res, onAbort: e => rej(new Error("speech runtime aborted: " + e))};
      importScripts("/stt/vendor/sherpa-onnx-asr.js", "/stt/vendor/sherpa-onnx-wasm-main-asr.js");
    });
    for (const f of names) Module.FS_createDataFile("/", f, new Uint8Array(got[base + f]), true, false, false);
    postMessage({t: "phase", key: k, phase: "model", ms: Math.round(performance.now() - t0)});
    const path = role => "/" + m.roles[role];
    rec = createOnlineRecognizer(Module, {
      featConfig: {sampleRate: SR, featureDim: 80},
      modelConfig: {transducer: {encoder: path("encoder"), decoder: path("decoder"), joiner: path("joiner")},
                    paraformer: {encoder: "", decoder: ""}, zipformer2Ctc: {model: ""}, nemoCtc: {model: ""}, toneCtc: {model: ""},
                    tokens: path("tokens"), numThreads: 1, provider: "cpu", debug: 0, modelType: "", modelingUnit: "", bpeVocab: ""},
      decodingMethod: "greedy_search", maxActivePaths: 4,
      // a pause closes a stretch of speech: its text is kept and decoding starts afresh, so it never slows down
      enableEndpoint: 1, rule1MinTrailingSilence: 2.4, rule2MinTrailingSilence: 0.8, rule3MinUtteranceLength: 20,
      hotwordsFile: "", hotwordsScore: 1.5, ctcFstDecoderConfig: {graph: "", maxActive: 3000}, ruleFsts: "", ruleFars: "",
    });
    for (const f of names) Module.FS_unlink("/" + f);        // the model now lives in the recognizer: free the file copy
    // warm: the first decode allocates; do it now, not on the first word
    const s = rec.createStream(); s.acceptWaveform(SR, new Float32Array(SR)); while (rec.isReady(s)) rec.decode(s); s.free();
    postMessage({t: "ready", key: k, device: "wasm-stream", ms: Math.round(performance.now() - t0), threads: 1});
    return rec;
  })().catch(e => { loading = null; throw e; });
  return loading;
}

// the model writes lower case with no punctuation (or, for some models, upper case): sentence case it
function tidy(s) {
  s = s.trim().replace(/\s+/g, " ");
  if (!s) return "";
  if (s === s.toUpperCase()) s = s.toLowerCase();
  s = s.replace(/\bi\b/g, "I").replace(/\bi'(m|ve|ll|d)\b/g, "I'$1");
  return s[0].toUpperCase() + s.slice(1);
}
const textOf = c => tidy(c.kept.concat(c.cur ? [c.cur] : []).join(" "));

function feed(c, pcm) {
  c.stream.acceptWaveform(SR, pcm);
  const t = performance.now();
  while (rec.isReady(c.stream)) { const d0 = performance.now(); rec.decode(c.stream); DEC.push(performance.now() - d0); }
  c.cur = rec.getResult(c.stream).text || "";
  if (rec.isEndpoint(c.stream)) { if (c.cur.trim()) c.kept.push(c.cur); c.cur = ""; rec.reset(c.stream); }
  const text = textOf(c);
  if (text !== c.last) { c.last = text; postMessage({t: "partial", id: c.id, text, ms: Math.round(performance.now() - t)}); }
}

function finish(c) {
  const t = performance.now();
  c.stream.acceptWaveform(SR, new Float32Array(SR));        // a second of silence pushes the last words through the model's chunk
  c.stream.inputFinished();
  while (rec.isReady(c.stream)) rec.decode(c.stream);
  c.cur = rec.getResult(c.stream).text || "";
  const text = textOf(c);
  c.stream.free(); clip = null;
  const ds = DEC.slice().sort((a, b) => a - b); DEC.length = 0;
  const dec = {n: ds.length, med: ds[ds.length >> 1], p95: ds[Math.floor(ds.length * .95)], max: ds[ds.length - 1], sum: ds.reduce((a, b) => a + b, 0)};
  postMessage({t: "final", id: c.id, dec, text, key, ms: Math.round(performance.now() - t), sec: +(c.len / SR).toFixed(2)});
}

onmessage = async ({data: m}) => {
  try {
    if (m.t === "load") { await load(m.key); return; }
    if (m.t === "start") {
      if (clip) { clip.stream?.free(); clip = null; }
      const c = clip = {id: m.id, kept: [], cur: "", last: "", queue: [], len: 0, stream: null, ended: false};
      await load(m.key);
      if (clip !== c) return;
      c.stream = rec.createStream();
      for (const pcm of c.queue) feed(c, pcm);              // audio that came in while the model was still loading
      c.queue = [];
      if (c.ended) finish(c);
      return;
    }
    const c = clip;
    if (!c || c.id !== m.id) return;
    if (m.t === "audio") { c.len += m.pcm.length; if (c.stream) feed(c, m.pcm); else c.queue.push(m.pcm); }
    else if (m.t === "end") { if (c.stream) finish(c); else c.ended = true; }
    else if (m.t === "cancel") { c.stream?.free(); clip = null; }
  } catch (e) {
    postMessage({t: "error", id: m.id, key: m.t === "load" ? m.key : undefined, msg: String(e.message || e)});
  }
};
