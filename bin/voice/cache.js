// baton voice: what the downloaded speech models may take on this device. The workers keep every model they ever loaded in
// Cache Storage ("transformers-cache", "baton-stt-live"); nothing removed one, so a device that once tried the 540 MB model
// kept it for good (740 MB on Legion, 2026-12-22). After a model is ready: files models.json no longer lists go (an older
// revision), then models not used for KEEP_DAYS, then the least recently used until the rest fits CAP. The model in use, and
// any used in the last hour (another window may be loading it), always stay. A model picked again downloads again from baton.
export const CACHES = ["transformers-cache", "baton-stt-live"], CAP = 300e6, KEEP_DAYS = 14;
const ORT = ["/stt/vendor/ort-wasm-simd-threaded.asyncify.mjs", "/stt/vendor/ort-wasm-simd-threaded.asyncify.wasm"];

export function filesOf(conf) {                 // model key → the paths it needs
  const out = {};
  for (const [k, m] of Object.entries(conf.models)) {
    const base = `/stt/models/${m.repo}.r${m.rev.slice(0, 8)}/`;
    out[k] = [...conf.common.map(f => base + f), ...Object.entries(m.dtype).map(([p, dt]) => `${base}onnx/${p}${conf.suffix[dt]}.onnx`), ...ORT];
  }
  for (const [k, m] of Object.entries(conf.stream || {})) out[k] = [...Object.values(m.files).map(f => `/stt/stream/${k}/${f}`), "/stt/vendor/sherpa-onnx-wasm-main-asr.wasm"];
  return out;
}
// entries: [{path, size}]; used: {key: ms}; active: keys in use. → the paths to delete
export function plan(entries, conf, used, active, now) {
  const files = filesOf(conf), size = new Map(entries.map(e => [e.path, e.size])), keep = new Set();
  const have = Object.keys(files).filter(k => files[k].some(p => size.has(p) && /\.onnx$/.test(p)));
  const add = k => files[k].forEach(p => size.has(p) && keep.add(p));
  const total = () => [...keep].reduce((n, p) => n + size.get(p), 0);
  const on = k => active.includes(k) || now - (used[k] || 0) < 3600e3;
  have.filter(on).forEach(add);
  for (const k of have.filter(k => !on(k)).sort((a, b) => (used[b] || 0) - (used[a] || 0))) {
    if (used[k] && now - used[k] > KEEP_DAYS * 86400e3) continue;
    const more = files[k].reduce((n, p) => n + (size.has(p) && !keep.has(p) ? size.get(p) : 0), 0);
    if (total() + more <= CAP) add(k);
  }
  active.forEach(k => files[k]?.forEach(p => keep.add(p)));
  return entries.map(e => e.path).filter(p => !keep.has(p));
}
export async function prune(active) {           // → bytes freed; one window at a time
  const work = async lock => {
    if (!lock) return 0;
    const conf = await (await fetch("/voice/models.json", {cache: "no-store"})).json(), entries = [], at = {};
    const vend = JSON.stringify(Object.values(conf.vendor).map(v => v.tgz_sha256 || v.sha256));       // the runtimes' file names don't change with their version
    const newRt = (localStorage.getItem("baton.sttvendor") || vend) !== vend;
    for (const c of CACHES) {
      if (!await caches.has(c)) continue;
      const cache = await caches.open(c);
      for (const rq of await cache.keys()) {
        const r = await cache.match(rq), path = new URL(rq.url).pathname; if (!r) continue;
        entries.push({path, size: +(r.headers.get("content-length") || 0) || (await r.blob()).size}); (at[path] ??= []).push([cache, rq]);
      }
    }
    let used = {}; try { used = JSON.parse(localStorage.getItem("baton.sttused")) || {}; } catch (e) {}
    const drop = new Set(plan(entries, conf, used, active, Date.now()));
    if (newRt) entries.forEach(e => e.path.startsWith("/stt/vendor/") && drop.add(e.path));
    let freed = 0;
    for (const e of entries) if (drop.has(e.path)) { for (const [cache, rq] of at[e.path]) await cache.delete(rq); freed += e.size; }
    localStorage.setItem("baton.sttvendor", vend);
    return freed;
  };
  return navigator.locks ? navigator.locks.request("baton-stt-cache", {ifAvailable: true}, work) : work(true);
}
export function stamp(k) {                      // this model was asked for or used now
  try { const u = JSON.parse(localStorage.getItem("baton.sttused")) || {}; u[k] = Date.now(); localStorage.setItem("baton.sttused", JSON.stringify(u)); }
  catch (e) { localStorage.setItem("baton.sttused", JSON.stringify({[k]: Date.now()})); }
}
