// baton voice, live: streaming speech-to-text, words appear while you speak. Two engines, the fastest that answers:
//  - the GPU speech server on THIS machine (bin/voice/gpu/stt-ws.py: Parakeet on CUDA, ws://127.0.0.1:7471; on Legion only):
//    first words ~0.3 s after you start, final text ~0.05 s after you stop. Reached over loopback: the audio stays on the device.
//  - sherpa-onnx in the browser (sherpa-worker.js, a worker of its own: its start-up blocks its thread for seconds, and this
//    one must never wait behind it): everywhere else. Only loaded when the server isn't there: while the server answers,
//    the clip's audio is kept here instead, and if the server goes away mid-clip (or gives no final text within 3 s)
//    sherpa loads then and is handed the whole clip. (It used to load with every page and hear every clip alongside the
//    server: on the Main PC that was a 71 MB model and a CPU core of decoding per window, for nothing; 2026-12-16.)
// This worker only routes: it gets the audio straight from the capture worklet (its own channel, not through the page),
// sends it to the server first, then to sherpa. Audio lives only in memory and is dropped when the clip ends or is cancelled.
"use strict";
const SR = 16000;
let key = "", t0 = 0;
let clip = null;                 // {id, port, gpu, wasm, kept, gtext, wtext, last, len, ended, eos, endWanted}
let ready = false;               // sherpa loaded

// ── sherpa, in its own worker ──
let sub = null;
function S() {
  if (sub) return sub;
  sub = new Worker("/voice/sherpa-worker.js");
  sub.onmessage = ({data: m}) => {
    if (m.t === "ready") { ready = true; announce(); return; }
    if (m.t === "progress" || m.t === "phase" || (m.t === "error" && !m.id)) {
      if (m.t === "error" && gpu) { console.warn("voice: the in-browser model didn't load (" + m.msg + "); the GPU server carries on"); return; }
      postMessage(m); return;
    }
    const c = clip;
    if (!c || m.id !== c.id) return;
    if (m.t === "partial") { c.wtext = m.text; if (!c.gpu) post(c, c.wtext, m.ms); }
    else if (m.t === "final") { if (!c.gpu) done(c, m.text, "wasm", m.ms); }
    else if (m.t === "error") { if (!c.gpu) { postMessage({t: "error", id: c.id, msg: m.msg}); drop(c); } }
  };
  // (handled here: an unhandled error in a nested worker goes on up to the page, which would cancel the clip)
  sub.onerror = e => { e.preventDefault(); postMessage({t: "warn", msg: "in-browser speech worker failed: " + (e.message || "error")}); sub = null; ready = false; };
  return sub;
}

// ── the local GPU server: one socket, opened when the page loads voice and kept; tried again at most every 20 s ──
const GPU_URL = "ws://127.0.0.1:7471";
// Once it has answered, a lost connection is opened again by itself (the server restarted, the PC slept): a press must never
// be what reconnects it, that whole clip would go to the in-browser model
let gpuSeen = false, gpuBack = 0, gpuTimer = null;
function gpuAgain() {
  if (!gpuSeen || !useGpu || gpuTimer) return;
  gpuTimer = setTimeout(() => {
    gpuTimer = null;
    if (gpu || !useGpu) return;
    gpuTry = 0;
    Promise.resolve(gpuConnect()).then(() => { if (!gpu) gpuAgain(); });
  }, Math.min(30000, 1000 * 2 ** gpuBack++));
}
let gpu = null, gpuTry = 0, gpuWait = null;   // gpu: {ws, info, loading} while connected (loading: the server is loading its model)
let useGpu = true;                             // the Voice drawer can turn it off
function gpuConnect() {
  if (!useGpu) { if (gpu) { const w = gpu.ws; gpu = null; try { w.close(); } catch (e) {} announce(); } return null; }
  if (gpu || gpuWait || Date.now() - gpuTry < 20000) return gpuWait;
  gpuTry = Date.now();
  return gpuWait = new Promise(res => {
    let ws, settled = false;
    const fin = ok => { if (settled) return; settled = true; clearTimeout(t); gpuWait = null; if (!ok) { try { ws?.close(); } catch (e) {} } res(ok); };
    const t = setTimeout(() => fin(false), 1500);    // nothing listening (every machine but Legion) fails in a few ms
    try { ws = new WebSocket(GPU_URL); } catch (e) { return fin(false); }
    ws.binaryType = "arraybuffer";
    ws.onerror = () => fin(false);
    ws.onclose = () => { fin(false); if (gpu && gpu.ws === ws) { if (gpu.loading) postMessage({t: "gpuload", key, on: false}); gpu = null; if (clip?.gpu) gpuDrop(clip, "closed"); else wasmLoad(); announce(); gpuAgain(); } };
    ws.onmessage = ({data}) => {
      let m; try { m = JSON.parse(data); } catch (e) { return; }
      gpuSeen = true; gpuBack = 0;
      // a server that loads its model on demand (stt-ws.py --idle-unload) says "loading" first: it is the
      // engine all the same (clips wait for it there), so no in-browser fallback; the page shows "loading voice model…"
      if (m.t === "loading") { gpu = {ws, info: m, loading: true}; fin(true); postMessage({t: "gpuload", key, on: true}); return; }
      if (m.t === "ready") { const was = gpu?.loading; gpu = {ws, info: m}; fin(true); if (was) postMessage({t: "gpuload", key, on: false}); announce(); return; }
      const c = clip;
      if (!c || c.gpu !== ws) return;
      if (m.t === "partial") { c.gtext = m.text || ""; post(c, c.gtext, m.ms, m.at); }
      else if (m.t === "final") { if (c.ended) done(c, m.text || "", "gpu", m.ms); }
      else if (m.t === "error") gpuDrop(c, m.msg);
    };
  });
}
// what the page is told: which engine is live now (device "gpu-local" or "wasm-stream")
function announce() {
  const g = gpu && !gpu.loading ? gpu : null;
  if (!g && !ready) return;
  postMessage({t: "ready", key, device: g ? "gpu-local" : "wasm-stream", engine: g ? `${g.info.model} (${g.info.device}, local server)` : "kroko (wasm)",
               ms: Math.round(performance.now() - t0), threads: 1});
}
// the in-browser model, for when there is no server: loaded in the background, so the next clip doesn't wait for it
function wasmLoad() { if (key) S().postMessage({t: "load", key}); }
// sherpa takes the clip: told about it, then handed what the server heard so far (it queues it until it has loaded)
function wasmStart(c) {
  if (c.wasm) return;
  c.wasm = true;
  S().postMessage({t: "start", id: c.id, key});
  for (const pcm of c.kept || []) S().postMessage({t: "audio", id: c.id, pcm}, [pcm.buffer]);
  c.kept = null;
}
// the server went away or failed this clip: carry on in the browser with the whole clip
function gpuDrop(c, why) {
  if (!c.gpu) return;
  console.warn("voice: local GPU server dropped (" + why + "), carrying on in the browser");
  clearTimeout(c.guard);
  try { c.gpu.send(JSON.stringify({t: "cancel"})); } catch (e) {}
  c.gpu = null;
  wasmStart(c);
  if (c.wtext) post(c, c.wtext, 0);
  if (c.ended) S().postMessage({t: "end", id: c.id});
}
function post(c, text, ms, at) { if (text !== c.last) { c.last = text; postMessage({t: "partial", id: c.id, text, ms: Math.round(ms || 0), at, src: c.gpu ? "gpu" : "wasm"}); } }
function done(c, text, src, ms) {
  clearTimeout(c.guard); clearTimeout(c.eosWait);
  if (src === "gpu" && c.wasm) S().postMessage({t: "cancel", id: c.id});
  try { c.port?.close(); } catch (e) {}
  if (clip === c) clip = null;
  postMessage({t: "final", id: c.id, text, key: src === "gpu" ? key + "+gpu" : key, src, ms: Math.round(ms || 0), sec: +(c.len / SR).toFixed(2)});
}
function drop(c) {
  clearTimeout(c.guard); clearTimeout(c.eosWait);
  try { c.port?.close(); } catch (e) {}
  if (clip === c) clip = null;
}

function audio(c, pcm) {
  c.len += pcm.length;
  if (c.gpu && c.len > 590 * SR) gpuDrop(c, "clip longer than the server keeps (10 min)");
  if (c.gpu) {                                             // the server first: it is the one the words come from
    const o = new Int16Array(pcm.length);
    for (let i = 0; i < pcm.length; i++) { const v = pcm[i] < -1 ? -1 : pcm[i] > 1 ? 1 : pcm[i]; o[i] = v < 0 ? v * 32768 : v * 32767; }
    try { c.gpu.send(o.buffer); } catch (e) { gpuDrop(c, e.message); }
  }
  if (c.wasm) S().postMessage({t: "audio", id: c.id, pcm}, [pcm.buffer]);
  else c.kept.push(pcm);                                   // kept for sherpa in case the server drops (10 min at most: ~38 MB)
}
// release: the GPU server's final if it is on (one decode away: 30-60 ms), else sherpa's flush. A server that hasn't
// answered within 3 s (Legion starving its WSL VM) is given up on: sherpa then loads and decodes the whole clip
function end(c) {
  if (c.ended) return;
  clearTimeout(c.eosWait);
  c.ended = true;
  if (!c.gpu) { S().postMessage({t: "end", id: c.id}); return; }
  try { c.gpu.send(JSON.stringify({t: "end"})); } catch (e) { return gpuDrop(c, e.message); }
  const wait = gpu?.loading ? 120000 : 3000;              // a server still loading its model owes the whole clip: give it time
  c.guard = setTimeout(() => gpuDrop(c, `no final in ${wait / 1000} s`), wait);
}
function cancel(c) {
  if (c.gpu) try { c.gpu.send(JSON.stringify({t: "cancel"})); } catch (e) {}
  if (c.wasm) S().postMessage({t: "cancel", id: c.id});
  drop(c);
}

onmessage = ({data: m}) => {
  if ("gpu" in m) useGpu = m.gpu !== false;
  if (m.t === "load") {
    if (!t0) t0 = performance.now();
    key = m.key;
    if (gpu && useGpu) return;                            // the server is up: no in-browser model
    Promise.resolve(gpuConnect()).then(() => { if (!(gpu && useGpu)) wasmLoad(); });
    return;
  }
  if (m.t === "start") {
    if (clip) cancel(clip);
    key = m.key;
    const c = clip = {id: m.id, gpu: null, wasm: false, kept: [], gtext: "", wtext: "", last: "", len: 0, ended: false};
    if (m.port) {                                         // the capture worklet's own channel: audio, then "eos"
      c.port = m.port;
      c.port.onmessage = ({data}) => {
        if (clip !== c || c.ended) return;
        if (data.pcm) audio(c, data.pcm);
        else if (data.t === "eos") { c.eos = true; if (c.endWanted) end(c); }
      };
    }
    if (gpu && useGpu) { c.gpu = gpu.ws; try { c.gpu.send(JSON.stringify({t: "start", lang: "en"})); } catch (e) { c.gpu = null; } }
    if (!c.gpu) { gpuConnect(); wasmStart(c); }           // (the server, for the next clip: this one is under way in sherpa, which queues the audio until it has loaded)
    return;
  }
  const c = clip;
  if (!c || c.id !== m.id) return;
  if (m.t === "audio") audio(c, m.pcm);
  else if (m.t === "end") {
    // the last samples come on the worklet's channel, followed by "eos": wait for it (briefly: a suspended context may never send it)
    if (c.port && !c.eos) { c.endWanted = true; c.eosWait = setTimeout(() => end(c), 120); }
    else end(c);
  }
  else if (m.t === "cancel") cancel(c);
};
