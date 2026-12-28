// baton voice: dictation for replies, the copilot and any text box. Speech-to-text runs on this device: live (streaming,
// stream-worker.js: words appear in the box as you speak) for English, Whisper (stt-worker.js) for other languages.
// On Legion, live text comes from a GPU speech server on the same machine (127.0.0.1, bin/voice/gpu) when it runs.
// Audio never leaves the device and nothing is stored. Settings are this device's only (localStorage "baton.voice").
import {correct, autoTerms} from "/voice/vocab.js";
import {prune, stamp} from "/voice/cache.js";
import {isApple, settings, stored, holdToTalk, isModifier} from "/voice/keys.js";

const H = window.batonVoiceHost;                // the page's side: targets, composers, send, toast (tokenbaton-board-web.html)
const KEY = "baton.voice";
const APP = /\bbaton-app\//.test(navigator.userAgent);  // the desktop app: built for voice (mic allowed), so on unless turned off
const DEFAULTS = {
  enabled: APP,
  // ptt (hold to talk): Right ⌘ on macOS, Right ⌥ on iPadOS / iOS, Right Ctrl elsewhere, until the user records one (keys.js settings())
  toggle: {code: "KeyV", alt: true, shift: true, ctrl: false, meta: false},
  mic: "default", model: "auto", twoPass: false, language: "auto", target: "auto",
  autoSend: false, vocab: ["ForgeDock", "Legion", "marcode2", "tokenbaton", "baton"], vocabAuto: true, replace: [], keepWarm: false, localGpu: true,
};
export const S = settings(DEFAULTS, (() => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; } })());
const save = () => localStorage.setItem(KEY, JSON.stringify(stored(S)));
const MAC = isApple();

// keys baton (and the desktop app) already use: a recorded hotkey may not take them
const TAKEN = [/^Escape$/, /^F(5|11|12)$/, /^Enter$/, /^Arrow/];
const TAKEN_ALT = /^(Digit[1-9]|Key[CEGMNOPRTWXY]|BracketLeft|BracketRight|Equal|Minus)$/;
export function clash(k) {
  if (TAKEN.some(r => r.test(k.code))) return "baton or the app uses that key";
  if (k.alt && !k.shift && TAKEN_ALT.test(k.code)) return "baton uses Alt+" + k.code.replace(/^(Key|Digit)/, "");
  if (k.ctrl && k.code === "KeyK") return "Ctrl+K is the command palette";
  if (k.ctrl && !k.alt && !k.shift && /^Key[A-Z]$/.test(k.code)) return "Ctrl+letter goes to your sessions";
  if (!/^(Control|Alt|Shift|Meta)/.test(k.code) && !k.alt && !k.ctrl && !k.meta && !/^F\d+$/.test(k.code)) return "a plain key would type into your sessions";
  return "";
}
const META = MAC ? "⌘" : "Meta";
const keyName = k => [k.ctrl && "Ctrl", k.alt && "Alt", k.shift && "Shift", k.meta && META].filter(Boolean)
  .concat(k.code.replace(/^Key|^Digit/, "").replace(/^(Control|Alt|Shift|Meta)(Left|Right)$/, "$2 $1").replace(/ Meta$/, " " + META).replace(/ Alt$/, MAC ? " ⌥" : " Alt").replace(/ Control$/, " Ctrl")).join("+");
const matches = (e, k) => e.code === k.code && e.altKey === !!k.alt && e.shiftKey === !!k.shift && (e.ctrlKey === !!k.ctrl || /^Control/.test(k.code)) && e.metaKey === !!k.meta;

// ── why voice can't run here (secure page, a mic, a browser that can do it) ──
export function blocker() {
  if (!window.isSecureContext) return "Voice needs baton over HTTPS (or the desktop app): browsers only allow the microphone on secure pages.";
  if (!navigator.mediaDevices?.getUserMedia) return "This browser doesn't offer microphone access.";
  if (!window.AudioWorkletNode || !window.Worker) return "This browser can't run speech-to-text locally.";
  return "";
}
// said as a toast (the hold key, a mic tap): over http, with this baton's HTTPS address to switch to
const blocked = why => H.toast(why + (!window.isSecureContext && H.httpsUrl?.() ? " Open " + H.httpsUrl() : ""), true);

// ── the speech workers: live (streaming) and Whisper ──
const workers = {};
let req = 0;
const waiters = {}, progress = {}, loadErr = {}, sizeMb = {};
let ready = {};                                  // model key → {device, ms}
let onMsg = () => {};
export const LIVE = "live-en";                    // the streaming model (models.json "stream")
const isLive = k => /^live/.test(k || "");
const WK = k => W(isLive(k) ? "live" : "whisper");
function W(kind = "whisper") {
  if (workers[kind]) return workers[kind];
  const worker = workers[kind] = kind === "live" ? new Worker("/voice/stream-worker.js") : new Worker("/voice/stt-worker.js", {type: "module"});
  worker.onmessage = ({data: m}) => {
    if (m.req && waiters[m.req]) { waiters[m.req](m); delete waiters[m.req]; return; }
    if (m.t === "progress") { progress[m.key] = progress[m.key] || {}; progress[m.key][m.file] = [m.loaded, m.total]; sizeMb[m.key] = m.mb; drawerUpdate(); pill(); if (rec && rec.key === m.key) strip(); }
    if (m.t === "warn") { console.warn("voice: " + m.msg); return; }
    if (m.t === "gpuload") { gpuLoading = !!m.on; pill(); if (rec) strip(); return; }
    if (m.t === "phase") { (window.batonVoicePhases ??= []).push([m.key, m.phase, m.ms]); return; }
    if (m.t === "fallback") { console.warn(`voice: ${m.key} can't run on the GPU here (${m.msg}); using ${m.to}`); for (const k in progress[m.key] || {}) delete progress[m.key][k]; }    // the CPU build: counts again from 0
    if (m.t === "ready") { ready[m.key] = m; stamp(m.key); tidySoon(); delete loadErr[m.key]; drawerUpdate(); pill(); if (rec) { strip(); armGuard(rec); } }
    if (m.t === "error" && !m.id && m.key) {      // the model didn't load (download, WebGPU, memory): never silently
      loadErr[m.key] = m.msg; drawerUpdate(); pill(); console.warn(`voice: ${m.key} didn't load: ${m.msg}`);
      missingNote(m.key).then(note => {                // baton itself lacks the files: say which, not a raw importScripts/404 error
        if (note) { loadErr[m.key] = note; drawerUpdate(); pill(); }
        H.toast(note ? `Voice: the speech model (${m.key}) can't load yet: ${note}` : `Voice: the speech model (${m.key}) didn't load: ${m.msg}`, true);
      });
      if (rec && rec.key === m.key) { const r = rec; cancel(); if (r.partial) editor(r, r.partial, "The speech model stopped loading"); }
      return;
    }
    onMsg(m);
  };
  worker.onerror = e => { console.warn(`voice: ${kind} worker error: ${e.message} (${e.filename}:${e.lineno})`); H.toast("Voice: speech engine failed to start (" + (e.message || "error") + ")", true); delete workers[kind]; if (rec) cancel(); };
  return worker;
}
// the voice files model `key` needs (models.json) that baton hasn't got yet: "" when none are missing (or baton can't say)
const needs = (key, p) => isLive(key) ? p.startsWith(`/stt/stream/${key}/`) || /^\/stt\/vendor\/sherpa-/.test(p)
  : !p.startsWith("/stt/stream/") && !/^\/stt\/vendor\/sherpa-/.test(p);
export async function missingNote(key, retry = false) {
  try {
    const r = await (await fetch("/voice/missing" + (retry ? "?retry=1" : ""), {cache: "no-store"})).json();
    const miss = (r.paths || []).filter(p => !key || needs(key, p))       // the runtime first: it is what fails first
      .sort((a, b) => b.startsWith("/stt/vendor/") - a.startsWith("/stt/vendor/")).map(p => p.split("/").pop());
    const n = miss.length;
    if (!n) return "";
    const names = miss.slice(0, 3).join(", ") + (n > 3 ? ` and ${n - 3} more` : "");
    return `baton is missing ${names} on its machine` + (r.fetching ? "; it is downloading them now. Retry in a minute."
      : r.error ? ` (${r.error}). Retry fetches them again.` : ". Retry fetches them.");
  } catch (e) { return ""; }
}
const ask = m => new Promise(r => { const id = ++req; waiters[id] = r; W().postMessage({...m, req: id}); });
// live (streaming) for English, the default; Whisper for other languages or when picked in the Voice drawer
const liveFor = () => (S.model === "auto" || S.model === "live") && (S.language === "auto" || S.language === "en");
export async function modelKey() {
  if (liveFor()) return LIVE;
  const r = await Promise.race([ask({t: "resolve", choice: S.model, lang: S.language}), new Promise((_, no) => setTimeout(() => no(new Error("the speech engine didn't answer in 15 s")), 15000))]);
  if (!r.key) throw new Error(r.msg || "no speech model for this device");
  return r.key;
}
// how far the model download is: null when it's ready (or nothing has started)
function loadPct(key) {
  if (!key || ready[key]) return null;
  const p = progress[key]; if (!p) return 0;
  let l = 0, t = 0; for (const [a, b] of Object.values(p)) { l += a || 0; t += b || 0; }
  t = Math.max(t, (sizeMb[key] || 0) * 1e6);       // the whole model, not only the files that have started
  return t ? Math.min(99, Math.floor(l / t * 100)) : 0;
}
// a while after a model is ready: the ones this device no longer uses leave its storage (cache.js)
let tidyT = 0;
function tidySoon() {
  clearTimeout(tidyT);
  tidyT = setTimeout(() => {
    if (rec || Object.keys(progress).some(k => !ready[k] && !loadErr[k])) return tidySoon();
    const act = [curKey, ...Object.keys(ready), ...(S.twoPass ? ["balanced-cpu"] : [])].filter(Boolean);
    prune(act).then(n => { if (n) console.info(`voice: ${Math.round(n / 1e6)} MB of unused speech models removed from this device`); }).catch(e => console.warn("voice: tidying the models failed: " + e.message));
  }, 20000);
}
// "voice model 37%" next to the mic from the moment the page opens until the model is ready; Retry if it failed
let curKey = "";
let gpuLoading = false;                          // the GPU speech server is loading its model (on demand, after it idled)
function warmUp() {
  modelKey().then(k => { curKey = k; stamp(k); delete loadErr[k]; WK(k).postMessage({t: "load", key: k, gpu: S.localGpu}); pill(); })
    .catch(e => { curKey = ""; pill(String(e.message || e)); });
}
function pill(err) {
  let b = $("#vmodelpill");
  const k = curKey, fail = err || (k && loadErr[k]);
  if (!S.enabled || blocker() || (!fail && !gpuLoading && (!k || ready[k]))) { b?.remove(); return; }
  if (!b) {
    b = el("button", "vmodelpill", ""); b.id = "vmodelpill";
    b.onclick = () => { if (b.classList.contains("err")) missingNote(curKey, true).finally(warmUp); else openDrawer(); };
    const mic = $("#micbtn"); mic ? mic.after(b) : document.body.appendChild(b);
  }
  b.classList.toggle("err", !!fail);
  b.title = fail ? `The speech model didn't load: ${fail}. Click to try again.` : `Downloading the speech model (${k}) to this device, once`;
  if (gpuLoading && !fail) b.title = "The GPU speech server is loading its model; dictation waits for it";
  b.textContent = fail ? "voice model failed · Retry" : gpuLoading ? "loading voice model…" : `voice model ${loadPct(k) ?? 0}%`;
}

// ── one clip: target locked at press, mic → worklet → worker → partials → final ──
let rec = null;                                  // {id, target, mode, stream, ctx, node, level, partial, state}
let warm = null;                                 // kept-open mic when keepWarm
let clipN = 0;

// the audio graph (context + capture worklet) is built once, when the page opens, and kept: a press only opens the mic
let graphP = null;
function graph() {
  return graphP ??= (async () => {
    let ctx;
    try { ctx = new AudioContext({sampleRate: 16000}); } catch (e) { ctx = new AudioContext(); }
    await ctx.audioWorklet.addModule("/voice/capture-worklet.js");
    return {ctx, node: new AudioWorkletNode(ctx, "baton-capture")};
  })().catch(e => { graphP = null; throw e; });
}
async function openMic() {
  if (warm && warm.stream.active && warm.dev === S.mic) return warm;
  closeMic(true);
  const audio = {channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true};
  if (S.mic && S.mic !== "default") audio.deviceId = {exact: S.mic};
  let timer;
  const g = graph();                                          // (resume inside the press: browsers start audio only on a gesture)
  g.then(x => x.ctx.state !== "running" && x.ctx.resume()).catch(() => {});
  const stream = await Promise.race([navigator.mediaDevices.getUserMedia({audio}),
    new Promise((_, no) => timer = setTimeout(() => no(Object.assign(new Error("the microphone didn't open within 10 s (in use by another app, or blocked in Windows: Settings → Privacy → Microphone)"), {name: "TimeoutError"})), 10000))])
    .finally(() => clearTimeout(timer));
  const {ctx, node} = await g;
  if (ctx.state !== "running") await ctx.resume();
  node.port.postMessage("reset");
  const src = ctx.createMediaStreamSource(stream);
  src.connect(node);
  warm = {stream, ctx, node, src, dev: S.mic};
  return warm;
}
function closeMic(force) {
  if (!warm || (S.keepWarm && !force)) return;
  warm.node.port.onmessage = null;
  try { warm.src.disconnect(); } catch (e) {}
  warm.stream.getTracks().forEach(t => t.stop());           // the OS mic light goes off
  warm.ctx.suspend().catch(() => {});
  warm = null;
}

export async function start(mode) {
  if (rec) return;
  const why = blocker();
  if (why) { blocked(why); return; }
  if (!S.enabled) { H.toast("Voice dictation is off on this device: turn it on here, then hold " + keyName(S.ptt) + " again", true); openDrawer(); return; }
  const target = pickTarget();                               // locked now: moving focus later can't redirect the text
  const id = ++clipN;
  const st = {press: performance.now(), partials: []};
  STATS.clips.push(st); STATS.clips.splice(0, STATS.clips.length - 5);
  rec = {id, target, mode, level: 0, partial: "", state: "starting", st, live: liveBox(target)};
  ui();
  try {
    const key = await modelKey();
    if (!rec || rec.id !== id) return;
    rec.key = key; st.key = key;
    const w = WK(key);
    w.postMessage({t: "load", key, gpu: S.localGpu});
    // live: the capture worklet sends the audio to the worker itself (its own channel), never through this page
    const ch = isLive(key) ? new MessageChannel() : null;
    w.postMessage({t: "start", id, key, lang: S.language, gpu: S.localGpu, port: ch?.port2}, ch ? [ch.port2] : []);   // the engine gets ready while the mic opens
    const mic = await openMic();
    if (!rec || rec.id !== id) return closeMic();
    if (ch) { mic.node.port.postMessage({t: "attach", port: ch.port1}, [ch.port1]); rec.attached = true; }
    st.listening = performance.now();
    mic.node.port.onmessage = ({data}) => {
      if (!rec || rec.id !== id || rec.state === "finishing") return;
      const n = data.pcm ? data.pcm.length : data.n, now = performance.now(), dur = n / 16000 * 1000;
      rec.level = data.rms; rec.sec = (rec.sec || 0) + dur / 1000;
      st.audio0 ??= now - dur;                                  // the wall time of this clip's first sample
      if (data.rms > 0.02) st.voice ??= now - dur / 2;          // speech starts (about): the first loud frame
      if (data.pcm) w.postMessage({t: "audio", id, pcm: data.pcm}, [data.pcm.buffer]);
      meter();
    };
    rec.state = "listening"; ui();
  } catch (e) {
    const msg = e.name === "NotAllowedError" ? "Microphone access was refused" + (APP ? " (check Windows: Settings → Privacy → Microphone → let desktop apps use it)." : ". Allow it for this page, then try again.")
      : e.name === "NotFoundError" || e.name === "OverconstrainedError" ? "No microphone found (or that one isn't available). Pick another in Voice settings."
      : e.name === "NotReadableError" ? "The microphone is in use or blocked by the system: " + (e.message || e.name) : "Voice: " + (e.message || e);
    if (rec?.key) WK(rec.key).postMessage({t: "cancel", id});           // the engine was told about the clip already
    H.toast(msg, true); rec = null; closeMic(true); ui();
  }
}

export function stop() {
  if (!rec || rec.state === "finishing") return;
  if (rec.state !== "listening") return cancel();
  rec.state = "finishing"; rec.st.stop = performance.now(); ui();
  if (warm) warm.node.port.onmessage = null;
  if (rec.attached && warm) {                                   // the worklet sends the last samples, then "eos": give it a moment
    warm.node.port.postMessage("detach");                       // before the audio context is suspended
    const mine = warm, id = rec.id; setTimeout(() => { if (warm === mine && (!rec || rec.id === id)) closeMic(); }, 150);
  } else closeMic();
  WK(rec.key).postMessage({t: "end", id: rec.id, twoPass: S.twoPass});
  armGuard(rec);
}
// the final pass never came back: keep what was heard so far. Counted only from when the model is ready (a model
// still downloading shows its progress instead; a download that fails says so and keeps the text)
function armGuard(r) {
  if (!r || r.state !== "finishing" || r.guard || !ready[r.key]) return;
  r.guard = setTimeout(() => {
    if (rec !== r) return;
    WK(r.key).postMessage({t: "cancel", id: r.id});
    rec = null; ui();
    const text = correct(r.partial.replace(/^…\s*/, ""), {vocab: vocabulary(), replace: S.replace});
    if (r.live && livePut(r, text)) { H.toast("Speech-to-text took too long: kept the live text", true); return; }
    H.toast("Speech-to-text took too long: kept the live text", true);
    if (text) editor(r, text, "From the live text (the final pass timed out)");
  }, 45000 + (r.sec || 0) * 1000);
}

export function cancel() {
  if (!rec) return;
  clearTimeout(rec.guard);
  if (rec.key) WK(rec.key).postMessage({t: "cancel", id: rec.id});
  if (rec.live) livePut(rec, null);                          // Esc: the box is as it was before you spoke
  if (warm) { warm.node.port.onmessage = null; if (rec.attached) warm.node.port.postMessage("detach"); }
  closeMic();
  rec = null; ui();
}

onMsg = m => {
  if (!rec || m.id !== rec.id) return;
  if (m.t === "partial") {
    rec.partial = m.text;
    rec.st.partials.push([performance.now(), m.text, m.at, m.ms]);      // (at: seconds of audio it covers; ms: decode)
    if (m.text && !rec.st.first) rec.st.first = performance.now();
    if (rec.live && m.text) livePut(rec, correct(m.text.replace(/^…\s*/, ""), {vocab: vocabulary(), replace: S.replace}));
    strip();
  }
  if (m.t === "error") { H.toast("Voice: " + m.msg, true); cancel(); }
  if (m.t === "final") {
    const r = rec; clearTimeout(r.guard); rec = null; ui();
    const text = correct(m.text, {vocab: vocabulary(), replace: S.replace});
    r.st.final = performance.now(); r.st.text = text; r.st.engineMs = m.ms; r.st.src = m.src || "";
    if (!text) { if (r.live) livePut(r, null); H.toast("Didn't catch anything"); return; }
    deliver(r, text);
  }
};

// ── the box you dictate into shows the words as you speak; the final text replaces them, Esc takes them out ──
const FIELD = 'textarea:not(.kin), input:not([type]), input[type="text"], input[type="search"]';
const editable = el => !!el && el.matches?.(FIELD) && !el.disabled && !el.readOnly && !el.closest(".vdrawer, .veditor");
// the box that has focus wins (any text box on the page); else the copilot or focused session, as set in Voice settings
function pickTarget() {
  const a = document.activeElement, ed = a?.closest?.(".veditor");
  if (ed?._t) return ed._t;                                   // talking on in an editor: its session, whichever tile has focus
  const t = H.target(S.target);
  if (editable(a) && !(t && H.composer(t) === a)) return {kind: "field", el: a};
  return t;
}
// the box a target's words go into: its own, else its open editor (a terminal tile that couldn't take them: talk goes on there)
const composerOf = t => !t ? null : t.kind === "field" ? (t.el.isConnected ? t.el : null) : H.composer(t) || edOf(t)?.querySelector("textarea");
const edKey = t => !t ? "" : t.kind === "session" ? t.id : t.kind;
const edOf = t => [...document.querySelectorAll(".veditor")].find(e => e._k === edKey(t));
const anchorOf = t => !t ? null : t.kind === "field" ? t.el : H.anchor(t);
const nameOf = t => t.kind === "field" ? (t.el.getAttribute("aria-label") || t.el.placeholder || "this box").replace(/[…:.]+$/, "").slice(0, 40) : H.targetName(t);
function liveBox(t) {
  const box = composerOf(t);
  if (!box) return null;
  const a = box.selectionStart ?? box.value.length, b = box.selectionEnd ?? a;
  return {box, start: a, len: b - a, put: box.value.slice(a, b), was: box.value.slice(a, b)};
}
// text into the box in place of what dictation put there before (null: what was there before you spoke). false when the
// box was changed by hand or replaced meanwhile: then dictation stops writing into it
function livePut(r, text) {
  const L = r.live;
  if (!L) return false;
  const box = L.box;
  if (!box.isConnected || box.value.slice(L.start, L.start + L.len) !== L.put) { r.live = null; return false; }
  let s = text ?? L.was;
  if (text) {
    const pre = box.value.slice(0, L.start), post = box.value.slice(L.start + L.len);
    s = (pre && !/\s$/.test(pre) ? " " : "") + text + (post && !/^\s/.test(post) ? " " : "");
  }
  box.setRangeText(s, L.start, L.start + L.len, "end");
  L.len = s.length; L.put = s;
  box.dispatchEvent(new Event("input", {bubbles: true}));
  return true;
}

export function vocabulary() {
  return [...S.vocab, ...(S.vocabAuto ? autoTerms(H.knownNames()) : [])];
}

// ── where the text goes ──
function deliver(r, text) {
  const t = r.target, lost = r.mode === "lost";
  if (r.live && S.autoSend && !lost && t && t.kind !== "field") livePut(r, null);    // sent, not left in the box
  else if (r.live && livePut(r, text)) return;                                    // the words are already there: now final
  if (t && t.kind === "copilot" && !H.copilotOpen()) return editor(r, text, "The copilot was closed");
  if (t && t.kind === "session" && !H.session(t.id)) return editor(r, text, "That session has ended");
  const box = composerOf(t);
  if (S.autoSend && !lost && t && t.kind !== "field") return autoSend(r, text, box);
  if (box) { insertAt(box, text); return; }
  if (t && t.kind === "session") return typeIn(r, text);
  editor(r, text, t && t.kind === "field" ? "That box is gone" : "");
}
// a terminal tile has no box of baton's: the words go into the session's own prompt, after what is there, for you to
// send with Enter; one dictation at a time, in order. Where it can't take them, the editor has them, and says why
let typing = Promise.resolve();
function typeIn(r, text) {
  typing = typing.then(() => H.type(r.target, text)).catch(e => editor(r, text, "Not typed in: " + (e.message || e), true));
}
function insertAt(ta, text) {
  const a = ta.selectionStart ?? ta.value.length, b = ta.selectionEnd ?? a;
  const pre = ta.value.slice(0, a), post = ta.value.slice(b);
  const s = (pre && !/\s$/.test(pre) ? " " : "") + text + (post && !/^\s/.test(post) ? " " : "");
  ta.focus({preventScroll: true});
  ta.setRangeText(s, a, b, "end");
  ta.dispatchEvent(new Event("input", {bubbles: true}));
}
function stillOk(t) {                            // only send where you meant. A session that is working, or shows a prompt,
  if (t.kind === "field") return "that is not a reply box";   // still takes it: baton types it now or holds it, queued
  if (t.kind === "copilot") return H.copilotOpen() ? "" : "the copilot was closed";   // on its tile, until it can
  if (!H.session(t.id)) return "that session has ended";
  return "";
}
function autoSend(r, text, box) {
  const t = r.target;
  const why = stillOk(t);
  if (why) return box ? (insertAt(box, text), H.toast(`Not sent: ${why}. The text is in the box.`, true)) : editor(r, text, `Not sent: ${why}`);
  const pill = el("div", "vpill", `<span>Sending to <b>${H.esc(nameOf(t))}</b>…</span><span class="vk">Esc cancels</span>`);
  document.body.appendChild(pill);
  const done = send => { removeEventListener("keydown", key, true); pill.remove(); clearTimeout(h); if (!send) (box ? insertAt(box, text) : editor(r, text)); };
  const key = e => { if (e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); done(false); } };
  addEventListener("keydown", key, true);
  const h = setTimeout(() => {
    const why = stillOk(t);
    if (why) { done(false); H.toast(`Not sent: ${why}`, true); return; }
    pill.remove(); removeEventListener("keydown", key, true);
    H.send(t, text);
  }, 1500);
}

// a small editor on the tile (a terminal that can't take text now, and lost targets, land here): Enter sends, Esc closes.
// One per target: more words for it go on after what is there, never in place of it
function editor(r, text, note, canSend = !note) {
  const t = r.target, open = edOf(t);
  if (open) { insertAt(open.querySelector("textarea"), text); return; }
  const ed = el("div", "veditor", `<div class="vh">${note ? `<span class="vn">${H.esc(note)}</span>` : ""}<span>${t ? "To <b>" + H.esc(nameOf(t)) + "</b>" : "Dictated text"}</span>
    <span class="sp"></span><button class="ib" data-vx title="Close (Esc)">✕</button></div>
    <textarea rows="3"></textarea><div class="vf"><span class="vk">↵ send · ⇧↵ new line · Esc close</span><span class="sp"></span>
    <button class="btn" data-vcopy>Copy</button>${t && t.kind !== "field" && canSend ? `<button class="btn pri" data-vsend>Send</button>` : ""}</div>`);
  const anchor = anchorOf(t);
  ed._t = t; ed._k = edKey(t);
  document.body.appendChild(ed);
  place(ed, anchor);
  const ta = ed.querySelector("textarea"); ta.value = text; ta.focus(); ta.setSelectionRange(text.length, text.length);
  const close = () => ed.remove();
  const go = () => {
    const v = ta.value.trim(); if (!v) return;
    const why = stillOk(t);
    if (why) { H.toast(`Not sent: ${why}`, true); return; }
    H.send(t, v); close();
  };
  ed.querySelector("[data-vx]").onclick = close;
  ed.querySelector("[data-vcopy]").onclick = () => navigator.clipboard?.writeText(ta.value).then(() => H.toast("Copied"));
  const sb = ed.querySelector("[data-vsend]"); if (sb) sb.onclick = go;
  ta.addEventListener("keydown", e => {
    e.stopPropagation();
    if (e.key === "Escape") { e.preventDefault(); close(); }
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing && sb) { e.preventDefault(); go(); }
  });
}

// ── what you see: mic state on the top-bar button and the target's composer, live text in a strip ──
const $ = (s, r = document) => r.querySelector(s);
const el = (tag, cls, html) => { const d = document.createElement(tag); d.className = cls; d.innerHTML = html; return d; };
function place(node, anchor) {
  const r = anchor?.getBoundingClientRect();
  if (r && r.width) {
    node.style.left = Math.max(8, Math.min(innerWidth - node.offsetWidth - 8, r.left)) + "px";
    node.style.width = Math.min(Math.max(r.width, 320), innerWidth - 16) + "px";
    node.style.top = Math.max(8, r.top - node.offsetHeight - 6) + "px";
  } else { node.style.left = "50%"; node.style.transform = "translateX(-50%)"; node.style.bottom = "72px"; node.style.width = "min(640px, 92vw)"; }
}
function ui() {
  const on = !!rec;
  document.body.classList.toggle("vrec", on);
  $("#micbtn")?.classList.toggle("rec", on);
  $("#micbtn")?.classList.toggle("busy", on && rec.state !== "listening");
  document.querySelectorAll(".vtarget").forEach(x => x.classList.remove("vtarget"));
  if (on && rec.target) anchorOf(rec.target)?.classList.add("vtarget");
  strip();
}
// what the clip is doing, in a few words, for the strip and the badge: [text, busy (spinner)]
function phase() {
  const pct = loadPct(rec.key), model = gpuLoading ? "loading voice model…" : pct === null ? "" : `loading model ${pct}%`;
  if (rec.state === "starting") return [model || "starting the mic…", true];
  if (rec.state === "finishing") return [model ? `transcribing… (${model})` : "transcribing…", true];
  return [model ? `listening · ${model}` : "listening", false];
}
function badge() {
  let b = $("#vbadge");
  if (!rec) { b?.remove(); return; }
  if (!b) { b = el("div", "vbadge", ""); b.id = "vbadge"; document.body.appendChild(b); }
  const [txt, busy] = phase();
  b.className = "vbadge" + (busy ? " busy" : "");
  b.innerHTML = `${busy ? `<span class="vspin"></span>` : `<span class="vdot"></span>`}<span>${H.esc(txt)}</span>${busy ? "" : LEVEL}`;
  const r = (composerOf(rec.target) || anchorOf(rec.target) || $("#micbtn"))?.getBoundingClientRect();
  if (r && r.width) { b.style.left = Math.max(8, r.right - b.offsetWidth - 6) + "px"; b.style.top = Math.max(8, r.top - b.offsetHeight / 2) + "px"; b.style.transform = ""; }
  else { b.style.left = "50%"; b.style.transform = "translateX(-50%)"; b.style.top = "12px"; }
}
// the live level: how loud the mic hears you, in dB from -60 (silence) to -10 (loud)
const LEVEL = `<span class="vlvl" aria-hidden="true"><i></i></span>`;
function meter() {
  const db = 20 * Math.log10(Math.max(1e-6, rec?.level || 0));
  document.documentElement.style.setProperty("--vlevel", Math.max(0, Math.min(1, (db + 60) / 50)).toFixed(2));
}
function strip() {
  badge();
  let s = $("#vstrip");
  if (!rec) { s?.remove(); return; }
  if (!s) { s = el("div", "vstrip", ""); s.id = "vstrip"; document.body.appendChild(s); }
  const [what, busy] = phase(), cap = what[0].toUpperCase() + what.slice(1);
  const words = rec.partial.split(" "), tail = words.splice(-3).join(" ");
  // with the words going straight into the box, the strip only says what's happening (and shows the level)
  const inBox = rec.live && rec.partial;
  s.classList.toggle("slim", !!rec.live);
  s.innerHTML = `${busy ? `<span class="vspin"></span>` : `<span class="vdot"></span>`}${busy ? "" : LEVEL}<span class="vt">${rec.partial && !inBox
    ? `${H.esc(words.join(" "))} <i>${H.esc(tail)}</i>${busy ? ` <i>· ${H.esc(what)}</i>` : ""}` : `<i>${H.esc(cap)}${what === "listening" ? "…" : ""}</i>`}</span>
    <span class="vk">${rec.target ? "→ " + H.esc(nameOf(rec.target)) + " · " : ""}${rec.state === "finishing" ? "" : /^(ptt|hold)$/.test(rec.mode) ? "release to finish · " : H.esc(keyName(S.toggle)) + " or the mic to finish · "}Esc cancels</span>`;
  place(s, anchorOf(rec.target));
}

// ── keys: hold to talk (a modifier alone for 200 ms, so Ctrl+W, ⌘C and friends still work; keys.js), toggle, Escape ──
const ptt = holdToTalk({key: () => S.ptt, mode: () => rec ? rec.mode : "", start, stop, cancel});
addEventListener("keydown", e => {
  if (rec && e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); cancel(); return; }
  if (keyCapture) return;
  if (ptt.keydown(e) || e.repeat || !S.enabled) return;           // off: only the hold-to-talk key, to say it's off
  if (matches(e, S.toggle)) { e.preventDefault(); e.stopImmediatePropagation(); rec ? stop() : start("toggle"); return; }
}, true);
addEventListener("keyup", e => { if (!keyCapture) ptt.keyup(e); }, true);
const lost = () => { ptt.lost(); press = null; if (rec && /^(ptt|hold)$/.test(rec.mode)) { rec.mode = "lost"; stop(); } };
addEventListener("blur", lost);                                            // the key-up may never come: keep the text, never auto-send
document.addEventListener("visibilitychange", () => { if (document.hidden) lost(); });

// ── mic buttons (top bar, composers, and the chip on any focused text box): press and hold to talk, release to finish;
// a quick tap starts, the next tap finishes. Listening starts on the press itself, not the release ──
let press = null, pressedAt = 0;
addEventListener("pointerdown", e => {
  const b = e.target.closest?.("[data-mic]");
  if (!b || e.button > 0 || e.shiftKey || !S.enabled || blocker()) return;     // (the click then opens settings / says why)
  e.preventDefault();                                                          // the box keeps its focus and caret
  press = {t: performance.now(), was: !!rec}; pressedAt = press.t;
  if (rec) return;                                                             // a tap while listening finishes, on release
  if (b.id !== "vchip") { const p = b.closest(".panel, #cop"); if (p) H.focusFor(p); }
  start("hold");
}, true);
const release = () => {
  if (!press) return;
  const p = press; press = null;
  if (p.was) { if (rec) rec.state === "listening" ? stop() : cancel(); return; }
  if (rec && rec.mode === "hold") { if (performance.now() - p.t > 400) stop(); else { rec.mode = "toggle"; strip(); } }
};
addEventListener("pointerup", release, true);
addEventListener("pointercancel", release, true);

// the chip: a mic on whichever text box has focus (phone and desktop), for boxes without a mic button of their own
function chip() {
  const a = document.activeElement;
  let c = $("#vchip");
  const own = a?.closest?.(".cmp, .wf")?.querySelector("[data-mic]");
  if (!S.enabled || blocker() || !editable(a) || own || a.offsetWidth < 120) { if (!(rec && c && rec.target?.el === a)) c?.remove(); return; }
  if (!c) {
    c = el("button", "vchip", `<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><rect x="5.5" y="1.5" width="5" height="8.5" rx="2.5"/><path d="M3 8a5 5 0 0010 0M8 13v2"/></svg>`);
    c.id = "vchip"; c.dataset.mic = ""; c.tabIndex = -1; c.type = "button";
    c.title = `Dictate into this box: hold to talk, or tap to start and tap to finish (${keyName(S.toggle)})`;
    document.body.appendChild(c);
  }
  const r = a.getBoundingClientRect();
  c.style.left = (r.right - 30) + "px";
  c.style.top = (a.tagName === "INPUT" ? r.top + (r.height - 26) / 2 : r.top + 3) + "px";
}
document.addEventListener("focusin", chip);
document.addEventListener("focusout", () => setTimeout(chip, 0));
addEventListener("resize", chip);
document.addEventListener("scroll", () => $("#vchip") && chip(), true);

export function click(b, e) {                    // a mic button (top bar, a composer): click starts / stops, Shift+click is settings
  if (e?.shiftKey || !S.enabled) return openDrawer();
  const why = blocker();
  if (why) { blocked(why); return openDrawer(); }
  if (performance.now() - pressedAt < 1500) return;                          // the press already did it
  if (rec) return rec.state === "listening" ? stop() : cancel();
  const p = b.closest(".panel, #cop");
  if (p) H.focusFor(p);
  start("toggle");
}

// ── the Voice drawer: this device's settings ──
let keyCapture = null;
export function openDrawer() {
  const d = $("#drawer");
  d.innerHTML = `<div class="scrim" style="background:oklch(0.05 0 0 / .5);padding:0"></div><div class="drawer vdrawer"><div class="dh"><h2>Voice</h2><button class="ib" id="vclose">✕</button></div><div class="dl" id="vbody"></div></div>`;
  d.querySelector(".scrim").onclick = () => d.innerHTML = "";
  $("#vclose").onclick = () => d.innerHTML = "";
  drawerDraw();
}
function opt(v, l, cur) { return `<option value="${H.esc(v)}" ${v === cur ? "selected" : ""}>${H.esc(l)}</option>`; }
const LANGS = [["auto", "Detect automatically"], ["en", "English"], ["hi", "Hindi"], ["de", "German"], ["fr", "French"], ["es", "Spanish"], ["nl", "Dutch"], ["it", "Italian"], ["pt", "Portuguese"], ["ja", "Japanese"], ["zh", "Chinese"]];
async function drawerDraw() {
  const b = $("#vbody"); if (!b) return;
  const why = blocker();
  let mics = [];
  if (!why) try { mics = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === "audioinput"); } catch (e) {}
  const key = why ? "" : await modelKey().catch(() => "");
  b.innerHTML = `
    ${why ? `<div class="vwarn">${H.esc(why)}${H.httpsHint ? "<br>" + H.httpsHint() : ""}</div>` : ""}
    <label class="tog"><input type="checkbox" id="ven" ${S.enabled ? "checked" : ""} ${why ? "disabled" : ""}> Voice dictation on this device</label>
    <div class="vsec">Keys</div>
    <div class="vrow"><span>Hold to talk</span><button class="btn vkey" data-k="ptt">${H.esc(keyName(S.ptt))}</button></div>
    <div class="vrow"><span>Start / stop</span><button class="btn vkey" data-k="toggle">${H.esc(keyName(S.toggle))}</button></div>
    <div class="vrow small">Esc cancels. Keys only work while baton has focus.</div>
    <div class="vsec">Microphone</div>
    <div class="vrow"><select id="vmic">${opt("default", "System default", S.mic)}${mics.filter(m => m.deviceId && m.deviceId !== "default").map(m => opt(m.deviceId, m.label || "Microphone", S.mic)).join("")}</select>
      <button class="btn" id="vtest" ${why ? "disabled" : ""}>Test</button></div>
    <div class="vmeter"><i id="vmeter"></i></div>
    ${mics.length && !mics.some(m => m.label) ? `<div class="vrow small">Names appear after you allow the microphone once (press Test).</div>` : ""}
    <div class="vsec">Speech model</div>
    <div class="vrow"><select id="vmodel">${opt("auto", "Automatic: Live, words appear as you speak (English; Whisper tiny for other languages)", S.model)}${opt("tiny", "Whisper tiny: transcribes when you finish (GPU if this device has one)", S.model)}${opt("best", "Best: Whisper large-v3 turbo (needs a GPU)", S.model)}${opt("balanced", "Balanced: Whisper small", S.model)}${opt("fast", "Fast: Whisper base", S.model)}${opt("fast-en", "Fast English: Moonshine base", S.model)}</select></div>
    <div class="vrow small" id="vmstate">${modelState(key)}</div>
    <div class="vrow"><button class="btn" id="vdl" ${why ? "disabled" : ""}>Download now</button><button class="btn" id="vdel">Delete downloaded models</button>${why ? "" : `<a class="btn" href="/voice/bench.html" target="_blank">Benchmark this device</a>`}</div>
    <label class="tog"><input type="checkbox" id="vgpu" ${S.localGpu ? "checked" : ""}> Live: use this machine's GPU speech server when it runs (Legion; audio stays on this machine)</label>
    <label class="tog"><input type="checkbox" id="v2p" ${S.twoPass ? "checked" : ""}> On CPU: re-check with Whisper small after you finish (if it takes under 3 s)</label>
    <div class="vrow"><span>Language</span><select id="vlang">${LANGS.map(([v, l]) => opt(v, l, S.language)).join("")}</select></div>
    <div class="vsec">Where the text goes</div>
    <div class="vrow"><select id="vtarget">${opt("auto", "Where I'm typing: the copilot, else the focused session", S.target)}${opt("session", "The focused session's reply box", S.target)}${opt("copilot", "The copilot", S.target)}</select></div>
    <label class="tog"><input type="checkbox" id="vauto" ${S.autoSend ? "checked" : ""}> Send when I finish (1.5 s to cancel with Esc). Off: the text goes into the box for you to edit first.</label>
    <div class="vsec">Your words</div>
    <div class="vrow small">Spelled your way when heard: one per line (repo names, tools, hosts).</div>
    <textarea id="vvocab" rows="4">${H.esc(S.vocab.join("\n"))}</textarea>
    <label class="tog"><input type="checkbox" id="vva" ${S.vocabAuto ? "checked" : ""}> Also session, project and repo names baton knows</label>
    <div class="vrow small">Replacements, one per line: <code>heard =&gt; written</code>, or <code>/regex/ =&gt; written</code>.</div>
    <textarea id="vrep" rows="3">${H.esc(S.replace.map(([a, b]) => a + " => " + b).join("\n"))}</textarea>
    <label class="tog"><input type="checkbox" id="vwarm" ${S.keepWarm ? "checked" : ""}> Keep the microphone open between uses (starts faster; the OS mic light stays on)</label>
    <div class="vsec">Privacy</div>
    <div class="vrow small">Speech is turned into text on this device. Audio never leaves it and nothing is recorded or stored; the text goes only where you send it.</div>`;
  const set = (k, v) => { S[k] = v; save(); };
  $("#ven").onchange = e => { set("enabled", e.target.checked); document.body.classList.toggle("voice", S.enabled); if (S.enabled) warmUp(); else pill(); };
  $("#vmic").onchange = e => { set("mic", e.target.value); closeMic(true); };
  $("#vmodel").onchange = e => { set("model", e.target.value); drawerDraw(); warmUp(); };
  $("#vlang").onchange = e => { set("language", e.target.value); drawerDraw(); warmUp(); };
  $("#vtarget").onchange = e => set("target", e.target.value);
  $("#vauto").onchange = e => set("autoSend", e.target.checked);
  $("#v2p").onchange = e => set("twoPass", e.target.checked);
  $("#vgpu").onchange = e => { set("localGpu", e.target.checked); warmUp(); };
  $("#vva").onchange = e => set("vocabAuto", e.target.checked);
  $("#vwarm").onchange = e => { set("keepWarm", e.target.checked); if (!e.target.checked) closeMic(true); };
  $("#vvocab").onchange = e => set("vocab", e.target.value.split("\n").map(s => s.trim()).filter(Boolean));
  $("#vrep").onchange = e => set("replace", e.target.value.split("\n").map(l => l.split("=>").map(s => s.trim())).filter(p => p.length === 2 && p[0]));
  $("#vdl").onclick = () => { missingNote("", true).finally(warmUp); drawerUpdate(); };
  $("#vdel").onclick = async () => {
    await caches.delete("transformers-cache"); await caches.delete("baton-stt-live"); ready = {}; for (const k in progress) delete progress[k];
    for (const k in workers) { workers[k].terminate(); delete workers[k]; } H.toast("Downloaded models deleted from this device"); drawerDraw();
  };
  $("#vtest").onclick = testMic;
  document.querySelectorAll(".vkey").forEach(btn => btn.onclick = () => recordKey(btn));
}
function modelState(key) {
  if (!key) return "";
  if (loadErr[key]) return `<b>${key}</b> didn't load: ${H.esc(loadErr[key])}. Press Download now to try again.`;
  if (ready[key]) return `Ready: <b>${key}</b> on ${ready[key].device === "webgpu" ? "the GPU" : ready[key].device === "gpu-local" ? `this machine's GPU speech server (${H.esc(ready[key].engine || "")}), live: words appear as you speak` : ready[key].device === "wasm-stream" ? "the CPU, live: words appear as you speak" : `the CPU (${ready[key].threads} thread${ready[key].threads > 1 ? "s" : ""})`}.`;
  const p = progress[key];
  if (p) { let l = 0, t = 0; for (const [a, b] of Object.values(p)) { l += a || 0; t += b || 0; } t = Math.max(t, (sizeMb[key] || 0) * 1e6); return `Downloading <b>${key}</b> from baton, once: ${Math.round(l / 1e6)} / ${Math.round(t / 1e6)} MB…`; }
  return `This device will use <b>${key}</b>. It downloads from baton once, in the background.`;
}
async function drawerUpdate() { const m = $("#vmstate"); if (m) m.innerHTML = modelState(await modelKey().catch(() => "")); }
async function testMic() {
  try {
    const mic = await openMic();
    const end = Date.now() + 4000;
    mic.node.port.onmessage = ({data}) => { const m = $("#vmeter"); if (m) m.style.width = Math.min(100, data.rms * 1200) + "%"; };
    setTimeout(() => { if (Date.now() >= end && !rec) { mic.node.port.onmessage = null; closeMic(); const m = $("#vmeter"); if (m) m.style.width = "0"; } drawerDraw(); }, 4000);
  } catch (e) { H.toast("Microphone: " + (e.message || e.name), true); }
}
function recordKey(btn) {
  const which = btn.dataset.k;
  btn.textContent = "Press a key… (Esc: keep)";
  keyCapture = e => {
    if (e.type === "keydown" && /^(Control|Alt|Shift|Meta)/.test(e.code) && which === "toggle") return;   // wait for the full combination
    e.preventDefault(); e.stopImmediatePropagation();
    if (e.type === "keyup" && which === "toggle") return;
    if (e.code === "Escape") return done();
    const k = {code: e.code, alt: e.altKey, shift: e.shiftKey, ctrl: e.ctrlKey, meta: e.metaKey};
    if (/^(Control|Alt|Shift|Meta)/.test(k.code)) { k.alt = k.shift = k.ctrl = k.meta = false; }                // a lone modifier for hold-to-talk
    const other = which === "ptt" ? S.toggle : S.ptt;
    const c = clash(k) || (other.code === k.code && keyName(other) === keyName(k) ? "already used for the other action" : "");
    if (c && !(which === "ptt" && isModifier(k.code))) { H.toast(`${keyName(k)}: ${c}`, true); return done(); }
    S[which] = k; if (which === "ptt") S.pttSet = true; save(); window.batonPttLabels?.(); done();
  };
  const done = () => { removeEventListener("keydown", keyCapture, true); keyCapture = null; drawerDraw(); };
  addEventListener("keydown", keyCapture, true);
}

document.body.classList.toggle("voice", S.enabled);
window.batonVoicePtt = () => keyName(S.ptt);                  // the page's hold-to-talk labels ([data-pttt], composer mics)
window.batonPttLabels?.();
// for tests and the Voice drawer's diagnostics: where the background load stands
// for tests: each clip's timings (performance.now() ms): press, listening, audio0 (first sample), voice (speech starts),
// first (first words shown), partials [[t, text]], stop (release), final (final text placed), text. Nothing about the audio.
const STATS = window.batonVoiceStats = {clips: []};
window.batonVoiceState = () => ({key: curKey, ready: !!ready[curKey], device: ready[curKey]?.device || "", engine: ready[curKey]?.engine || "", ms: ready[curKey]?.ms ?? null,
  pct: loadPct(curKey), err: loadErr[curKey] || ""});
if (S.enabled && !blocker()) { warmUp(); graph().catch(() => {}); }   // the model and the audio graph load as soon as the page opens
export default {start, stop, cancel, openDrawer, click, S};
