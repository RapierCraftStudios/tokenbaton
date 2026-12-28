// stream-worker.js: the in-browser model (sherpa) loads only when the local GPU speech server isn't there, and if the
// server drops mid-clip sherpa is handed the whole clip. Runs the worker in node with Worker/WebSocket stubbed.
//   node tests/voice/stream-lazy.test.mjs
import {readFileSync} from "node:fs";
import vm from "node:vm";
const src = readFileSync(new URL("../../bin/voice/stream-worker.js", import.meta.url), "utf8");
let ok = true; const check = (n, c, i = "") => { if (!c) ok = false; console.log(`${c ? "PASS" : "FAIL"}  ${n}${i ? "  · " + i : ""}`); };
const tick = () => new Promise(r => setTimeout(r, 5));
const wait = ms => new Promise(r => setTimeout(r, ms));

function make(serverUp, first = "ready") {
  const sub = [], out = [], sockets = [];
  class FakeWorker { constructor() { this.onmessage = null; } postMessage(m) { sub.push(m); } }
  class FakeWS {
    constructor() { this.sent = []; sockets.push(this); setTimeout(() => serverUp ? this.onmessage?.({data: JSON.stringify({t: first, model: "m", device: "cuda"})}) : this.onerror?.(), 1); }
    say(m) { this.onmessage?.({data: JSON.stringify(m)}); }
    send(x) { this.sent.push(x); } close() { this.onclose?.(); }
  }
  const ctx = {Worker: FakeWorker, WebSocket: FakeWS, postMessage: m => out.push(m), performance, setTimeout, clearTimeout, console: {warn() {}}, Int16Array, Float32Array, Promise, JSON, Date};
  vm.createContext(ctx); vm.runInContext(src, ctx);
  return {send: m => ctx.onmessage({data: m}), sub, out, sockets};
}

{ // the server answers: no sherpa at load, none during a clip
  const w = make(true);
  w.send({t: "load", key: "live-en", gpu: true}); await tick(); await tick();
  check("server up: ready on the GPU", w.out.some(m => m.t === "ready" && m.device === "gpu-local"));
  w.send({t: "load", key: "live-en", gpu: true}); w.send({t: "start", id: 1, key: "live-en", gpu: true});
  w.send({t: "audio", id: 1, pcm: new Float32Array(320)}); w.send({t: "audio", id: 1, pcm: new Float32Array(320)});
  check("server up: the in-browser model never loads or hears the clip", w.sub.length === 0, JSON.stringify(w.sub.map(m => m.t)));
  // the server drops mid-clip: sherpa starts and gets both chunks heard so far, then the rest
  w.sockets[0].close();
  w.send({t: "audio", id: 1, pcm: new Float32Array(320)});
  const t = w.sub.map(m => m.t);
  check("server drops: sherpa takes the clip with all its audio", t[0] === "start" && t.filter(x => x === "audio").length === 3, t.join(","));
}
{ // no server: sherpa loads with the page and takes the clip
  const w = make(false);
  w.send({t: "load", key: "live-en", gpu: true}); await tick(); await tick();
  check("no server: the in-browser model loads", w.sub.some(m => m.t === "load"));
  w.send({t: "start", id: 2, key: "live-en", gpu: true}); w.send({t: "audio", id: 2, pcm: new Float32Array(320)});
  check("no server: sherpa hears the clip", w.sub.some(m => m.t === "start") && w.sub.some(m => m.t === "audio"));
}
{ // GPU turned off in the Voice drawer
  const w = make(true);
  w.send({t: "load", key: "live-en", gpu: false}); await tick();
  check("GPU off: the in-browser model loads", w.sub.some(m => m.t === "load"));
}
{ // a server loading its model on demand: the GPU engine all the same, no fallback, the page told it is loading
  const w = make(true, "loading");
  w.send({t: "load", key: "live-en", gpu: true}); await tick(); await tick();
  check("loading: the page hears 'loading', not ready", w.out.some(m => m.t === "gpuload" && m.on) && !w.out.some(m => m.t === "ready"));
  w.send({t: "start", id: 3, key: "live-en", gpu: true}); w.send({t: "audio", id: 3, pcm: new Float32Array(320)}); w.send({t: "end", id: 3});
  check("loading: the clip goes to the server, the in-browser model stays out", w.sub.length === 0 && w.sockets[0].sent.length >= 2, JSON.stringify(w.sub.map(m => m.t)));
  w.sockets[0].say({t: "ready", model: "m", device: "cuda"});
  check("loaded: ready on the GPU, loading cleared", w.out.some(m => m.t === "gpuload" && !m.on) && w.out.some(m => m.t === "ready" && m.device === "gpu-local"));
  w.sockets[0].say({t: "final", text: "hi", ms: 5});
  check("loaded: the clip's final comes from the server", w.out.some(m => m.t === "final" && m.src === "gpu" && m.text === "hi"));
}
{ // the server restarts while nobody talks: the connection comes back by itself, so the next press is the GPU's
  const w = make(true);
  w.send({t: "load", key: "live-en", gpu: true}); await tick(); await tick();
  w.sockets[0].close(); await wait(1200);
  check("connection lost while idle: opened again by itself", w.sockets.length === 2, w.sockets.length + " sockets");
  w.sub.length = 0;
  w.send({t: "start", id: 4, key: "live-en", gpu: true}); w.send({t: "audio", id: 4, pcm: new Float32Array(320)});
  check("...and the next press goes to the server", w.sockets[1]?.sent.length === 2 && w.sub.length === 0, JSON.stringify(w.sub.map(m => m.t)));
}
{ // a machine that never had a server: no reconnecting
  const w = make(false);
  w.send({t: "load", key: "live-en", gpu: true}); await tick(); await wait(1200);
  check("no server ever: not tried over and over", w.sockets.length === 1, w.sockets.length + " sockets");
}
console.log(ok ? "ALL PASS" : "SOME FAILED"); process.exit(ok ? 0 : 1);
