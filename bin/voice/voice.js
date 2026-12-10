// baton voice: dictation for replies and the copilot. Speech-to-text runs on this device (stt-worker.js);
// audio never leaves it and nothing is stored. Settings are this device's only (localStorage "baton.voice").
import {correct, autoTerms} from "/voice/vocab.js";

const H = window.batonVoiceHost;                // the page's side: targets, composers, send, toast (tokenbaton-board-web.html)
const KEY = "baton.voice";
const APP = /\bbaton-app\//.test(navigator.userAgent);  // the desktop app: built for voice (mic allowed), so on unless turned off
const DEFAULTS = {
  enabled: APP,
  ptt: {code: "ControlRight", alt: false, shift: false, ctrl: false, meta: false},
  toggle: {code: "KeyV", alt: true, shift: true, ctrl: false, meta: false},
  mic: "default", model: "auto", twoPass: false, language: "auto", target: "auto",
  autoSend: false, vocab: ["ForgeDock", "Legion", "marcode2", "tokenbaton", "baton"], vocabAuto: true, replace: [], keepWarm: false,
};
export const S = Object.assign({}, DEFAULTS, (() => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; } })());
const save = () => localStorage.setItem(KEY, JSON.stringify(S));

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
const keyName = k => [k.ctrl && "Ctrl", k.alt && "Alt", k.shift && "Shift", k.meta && "Meta"].filter(Boolean)
  .concat(k.code.replace(/^Key|^Digit/, "").replace(/^(Control|Alt|Shift|Meta)(Left|Right)$/, "$2 $1")).join("+");
const matches = (e, k) => e.code === k.code && e.altKey === !!k.alt && e.shiftKey === !!k.shift && (e.ctrlKey === !!k.ctrl || /^Control/.test(k.code)) && e.metaKey === !!k.meta;

// ── why voice can't run here (secure page, a mic, a browser that can do it) ──
export function blocker() {
  if (!window.isSecureContext) return "Voice needs baton over HTTPS (or the desktop app): browsers only allow the microphone on secure pages.";
  if (!navigator.mediaDevices?.getUserMedia) return "This browser doesn't offer microphone access.";
  if (!window.AudioWorkletNode || !window.Worker) return "This browser can't run speech-to-text locally.";
  return "";
}

// ── the speech worker ──
let worker = null, req = 0;
const waiters = {}, progress = {}, loadErr = {}, sizeMb = {};
let ready = {};                                  // model key → {device, ms}
let onMsg = () => {};
function W() {
  if (worker) return worker;
  worker = new Worker("/voice/stt-worker.js", {type: "module"});
  worker.onmessage = ({data: m}) => {
    if (m.req && waiters[m.req]) { waiters[m.req](m); delete waiters[m.req]; return; }
    if (m.t === "progress") { progress[m.key] = progress[m.key] || {}; progress[m.key][m.file] = [m.loaded, m.total]; sizeMb[m.key] = m.mb; drawerUpdate(); pill(); if (rec && rec.key === m.key) strip(); }
    if (m.t === "fallback") { console.warn(`voice: ${m.key} can't run on the GPU here (${m.msg}); using ${m.to}`); for (const k in progress[m.key] || {}) delete progress[m.key][k]; }    // the CPU build: counts again from 0
    if (m.t === "ready") { ready[m.key] = m; delete loadErr[m.key]; drawerUpdate(); pill(); if (rec) { strip(); armGuard(rec); } }
    if (m.t === "error" && !m.id && m.key) {      // the model didn't load (download, WebGPU, memory): never silently
      loadErr[m.key] = m.msg; drawerUpdate(); pill(); console.warn(`voice: ${m.key} didn't load: ${m.msg}`);
      H.toast(`Voice: the speech model (${m.key}) didn't load: ${m.msg}`, true);
      if (rec && rec.key === m.key) { const r = rec; cancel(); if (r.partial) editor(r, r.partial, "The speech model stopped loading"); }
      return;
    }
    onMsg(m);
  };
  worker.onerror = e => { H.toast("Voice: speech engine failed to start (" + (e.message || "error") + ")", true); worker = null; if (rec) cancel(); };
  return worker;
}
const ask = m => new Promise(r => { const id = ++req; waiters[id] = r; W().postMessage({...m, req: id}); });
export async function modelKey() {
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
// "voice model 37%" next to the mic from the moment the page opens until the model is ready; Retry if it failed
let curKey = "";
function warmUp() {
  modelKey().then(k => { curKey = k; delete loadErr[k]; W().postMessage({t: "load", key: k}); pill(); })
    .catch(e => { curKey = ""; pill(String(e.message || e)); });
}
function pill(err) {
  let b = $("#vmodelpill");
  const k = curKey, fail = err || (k && loadErr[k]);
  if (!S.enabled || blocker() || (!fail && (!k || ready[k]))) { b?.remove(); return; }
  if (!b) {
    b = el("button", "vmodelpill", ""); b.id = "vmodelpill";
    b.onclick = () => { if (b.classList.contains("err")) warmUp(); else openDrawer(); };
    const mic = $("#micbtn"); mic ? mic.after(b) : document.body.appendChild(b);
  }
  b.classList.toggle("err", !!fail);
  b.title = fail ? `The speech model didn't load: ${fail}. Click to try again.` : `Downloading the speech model (${k}) to this device, once`;
  b.textContent = fail ? "voice model failed · Retry" : `voice model ${loadPct(k) ?? 0}%`;
}

// ── one clip: target locked at press, mic → worklet → worker → partials → final ──
let rec = null;                                  // {id, target, mode, stream, ctx, node, level, partial, state}
let warm = null;                                 // kept-open mic when keepWarm
let clipN = 0;

async function openMic() {
  if (warm && warm.stream.active && warm.dev === S.mic) return warm;
  closeMic(true);
  const audio = {channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true};
  if (S.mic && S.mic !== "default") audio.deviceId = {exact: S.mic};
  let timer;
  const stream = await Promise.race([navigator.mediaDevices.getUserMedia({audio}),
    new Promise((_, no) => timer = setTimeout(() => no(Object.assign(new Error("the microphone didn't open within 10 s (in use by another app, or blocked in Windows: Settings → Privacy → Microphone)"), {name: "TimeoutError"})), 10000))])
    .finally(() => clearTimeout(timer));
  let ctx;
  try { ctx = new AudioContext({sampleRate: 16000}); } catch (e) { ctx = new AudioContext(); }
  await ctx.audioWorklet.addModule("/voice/capture-worklet.js");
  const src = ctx.createMediaStreamSource(stream);
  const node = new AudioWorkletNode(ctx, "baton-capture");
  src.connect(node);
  warm = {stream, ctx, node, dev: S.mic};
  return warm;
}
function closeMic(force) {
  if (!warm || (S.keepWarm && !force)) return;
  warm.node.port.onmessage = null;
  warm.stream.getTracks().forEach(t => t.stop());           // the OS mic light goes off
  warm.ctx.close().catch(() => {});
  warm = null;
}

export async function start(mode) {
  if (rec) return;
  const why = blocker();
  if (why) { H.toast(why, true); return; }
  if (!S.enabled) { H.toast("Voice dictation is off on this device: turn it on here, then hold " + keyName(S.ptt) + " again", true); openDrawer(); return; }
  const target = H.target(S.target);                         // locked now: moving focus later can't redirect the text
  const id = ++clipN;
  rec = {id, target, mode, level: 0, partial: "", state: "starting"};
  ui();
  try {
    const key = await modelKey();
    if (!rec || rec.id !== id) return;
    rec.key = key;
    W().postMessage({t: "load", key});
    const mic = await openMic();
    if (!rec || rec.id !== id) return closeMic();
    rec.key = key;
    W().postMessage({t: "start", id, key, lang: S.language});
    mic.node.port.onmessage = ({data}) => {
      if (!rec || rec.id !== id || rec.state === "finishing") return;
      rec.level = data.rms; rec.sec = (rec.sec || 0) + data.pcm.length / 16000;
      W().postMessage({t: "audio", id, pcm: data.pcm}, [data.pcm.buffer]);
      meter();
    };
    rec.state = "listening"; ui();
  } catch (e) {
    const msg = e.name === "NotAllowedError" ? "Microphone access was refused" + (APP ? " (check Windows: Settings → Privacy → Microphone → let desktop apps use it)." : ". Allow it for this page, then try again.")
      : e.name === "NotFoundError" || e.name === "OverconstrainedError" ? "No microphone found (or that one isn't available). Pick another in Voice settings."
      : e.name === "NotReadableError" ? "The microphone is in use or blocked by the system: " + (e.message || e.name) : "Voice: " + (e.message || e);
    H.toast(msg, true); rec = null; closeMic(true); ui();
  }
}

export function stop() {
  if (!rec || rec.state === "finishing") return;
  if (rec.state !== "listening") return cancel();
  rec.state = "finishing"; ui();
  if (warm) warm.node.port.onmessage = null;
  closeMic();
  W().postMessage({t: "end", id: rec.id, twoPass: S.twoPass});
  armGuard(rec);
}
// the final pass never came back: keep what was heard so far. Counted only from when the model is ready (a model
// still downloading shows its progress instead; a download that fails says so and keeps the text)
function armGuard(r) {
  if (!r || r.state !== "finishing" || r.guard || !ready[r.key]) return;
  r.guard = setTimeout(() => {
    if (rec !== r) return;
    W().postMessage({t: "cancel", id: r.id});
    rec = null; ui();
    const text = correct(r.partial.replace(/^…\s*/, ""), {vocab: vocabulary(), replace: S.replace});
    H.toast("Speech-to-text took too long: kept the live text", true);
    if (text) editor(r, text, "From the live text (the final pass timed out)");
  }, 45000 + (r.sec || 0) * 1000);
}

export function cancel() {
  if (!rec) return;
  clearTimeout(rec.guard);
  W().postMessage({t: "cancel", id: rec.id});
  if (warm) warm.node.port.onmessage = null;
  closeMic();
  rec = null; ui();
}

onMsg = m => {
  if (!rec || m.id !== rec.id) return;
  if (m.t === "partial") { rec.partial = m.text; strip(); }
  if (m.t === "error") { H.toast("Voice: " + m.msg, true); cancel(); }
  if (m.t === "final") {
    const r = rec; clearTimeout(r.guard); rec = null; ui();
    const text = correct(m.text, {vocab: vocabulary(), replace: S.replace});
    if (!text) { H.toast("Didn't catch anything"); return; }
    deliver(r, text);
  }
};

export function vocabulary() {
  return [...S.vocab, ...(S.vocabAuto ? autoTerms(H.knownNames()) : [])];
}

// ── where the text goes ──
function deliver(r, text) {
  const t = r.target, lost = r.mode === "lost";
  if (t && t.kind === "copilot" && !H.copilotOpen()) return editor(r, text, "The copilot was closed");
  if (t && t.kind === "session" && !H.session(t.id)) return editor(r, text, "That session has ended");
  const box = t && H.composer(t);
  if (S.autoSend && !lost && t) return autoSend(r, text, box);
  if (box) { insertAt(box, text); return; }
  editor(r, text);
}
function insertAt(ta, text) {
  const a = ta.selectionStart ?? ta.value.length, b = ta.selectionEnd ?? a;
  const pre = ta.value.slice(0, a), post = ta.value.slice(b);
  const s = (pre && !/\s$/.test(pre) ? " " : "") + text + (post && !/^\s/.test(post) ? " " : "");
  ta.focus({preventScroll: true});
  ta.setRangeText(s, a, b, "end");
  ta.dispatchEvent(new Event("input", {bubbles: true}));
}
function stillOk(t) {                            // the same guard as copilot cards: only send where you meant, while it waits for you
  if (t.kind === "copilot") return H.copilotOpen() ? "" : "the copilot was closed";
  const s = H.session(t.id);
  if (!s) return "that session has ended";
  if (s.state === "busy") return "that session is working again";
  return "";
}
function autoSend(r, text, box) {
  const t = r.target;
  const why = stillOk(t);
  if (why) return box ? (insertAt(box, text), H.toast(`Not sent: ${why}. The text is in the box.`, true)) : editor(r, text, `Not sent: ${why}`);
  const pill = el("div", "vpill", `<span>Sending to <b>${H.esc(H.targetName(t))}</b>…</span><span class="vk">Esc cancels</span>`);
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

// a small editor on the tile (terminal tiles have no reply box, and lost targets land here): Enter sends, Esc closes
function editor(r, text, note) {
  $(".veditor")?.remove();
  const t = r.target;
  const ed = el("div", "veditor", `<div class="vh">${note ? `<span class="vn">${H.esc(note)}</span>` : ""}<span>${t ? "To <b>" + H.esc(H.targetName(t)) + "</b>" : "Dictated text"}</span>
    <span class="sp"></span><button class="ib" data-vx title="Close (Esc)">✕</button></div>
    <textarea rows="3"></textarea><div class="vf"><span class="vk">↵ send · ⇧↵ new line · Esc close</span><span class="sp"></span>
    <button class="btn" data-vcopy>Copy</button>${t && !note ? `<button class="btn pri" data-vsend>Send</button>` : ""}</div>`);
  const anchor = t && H.anchor(t);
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
  if (on && rec.target) H.anchor(rec.target)?.classList.add("vtarget");
  strip();
}
// what the clip is doing, in a few words, for the strip and the badge: [text, busy (spinner)]
function phase() {
  const pct = loadPct(rec.key), model = pct === null ? "" : `loading model ${pct}%`;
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
  b.innerHTML = `${busy ? `<span class="vspin"></span>` : `<span class="vdot"></span>`}<span>${H.esc(txt)}</span>`;
  const r = (rec.target && H.composer(rec.target) || rec.target && H.anchor(rec.target) || $("#micbtn"))?.getBoundingClientRect();
  if (r && r.width) { b.style.left = Math.max(8, r.right - b.offsetWidth - 6) + "px"; b.style.top = Math.max(8, r.top - b.offsetHeight / 2) + "px"; b.style.transform = ""; }
  else { b.style.left = "50%"; b.style.transform = "translateX(-50%)"; b.style.top = "12px"; }
}
function meter() {
  const v = Math.min(1, (rec?.level || 0) * 12);
  document.documentElement.style.setProperty("--vlevel", v.toFixed(2));
}
function strip() {
  badge();
  let s = $("#vstrip");
  if (!rec) { s?.remove(); return; }
  if (!s) { s = el("div", "vstrip", ""); s.id = "vstrip"; document.body.appendChild(s); }
  const [what, busy] = phase(), cap = what[0].toUpperCase() + what.slice(1);
  const words = rec.partial.split(" "), tail = words.splice(-3).join(" ");
  s.innerHTML = `${busy ? `<span class="vspin"></span>` : `<span class="vdot"></span>`}<span class="vt">${rec.partial
    ? `${H.esc(words.join(" "))} <i>${H.esc(tail)}</i>${busy ? ` <i>· ${H.esc(what)}</i>` : ""}` : `<i>${H.esc(cap)}${what === "listening" ? "…" : ""}</i>`}</span>
    <span class="vk">${rec.target ? "→ " + H.esc(H.targetName(rec.target)) + " · " : ""}${rec.state === "finishing" ? "" : rec.mode === "ptt" ? "release to finish · " : H.esc(keyName(S.toggle)) + " or the mic to finish · "}Esc cancels</span>`;
  place(s, rec.target && H.anchor(rec.target));
}

// ── keys: hold to talk (alone, 200 ms, so Ctrl+W and friends still work), toggle, Escape ──
let pttTimer = null, pttDown = false;
addEventListener("keydown", e => {
  if (rec && e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); cancel(); return; }
  if (e.repeat || keyCapture) return;
  if (!S.enabled && e.code !== S.ptt.code) return;               // off: only the hold-to-talk key, to say it's off
  if (matches(e, S.toggle)) { e.preventDefault(); e.stopImmediatePropagation(); rec ? stop() : start("toggle"); return; }
  if (e.code === S.ptt.code && !rec) {
    pttDown = true; clearTimeout(pttTimer);
    pttTimer = setTimeout(() => { if (pttDown) start("ptt"); }, /^(Control|Alt|Shift|Meta)/.test(S.ptt.code) ? 200 : 0);
    if (!/^(Control|Alt|Shift|Meta)/.test(S.ptt.code)) { e.preventDefault(); e.stopImmediatePropagation(); }
    return;
  }
  if (pttDown && !rec) { clearTimeout(pttTimer); pttDown = false; }      // a combination (Ctrl+W…): not talking
}, true);
addEventListener("keyup", e => {
  if (e.code !== S.ptt.code) return;
  clearTimeout(pttTimer); pttDown = false;
  if (rec && rec.mode === "ptt") stop();
}, true);
const lost = () => { clearTimeout(pttTimer); pttDown = false; if (rec && rec.mode === "ptt") { rec.mode = "lost"; stop(); } };
addEventListener("blur", lost);                                            // the key-up may never come: keep the text, never auto-send
document.addEventListener("visibilitychange", () => { if (document.hidden) lost(); });

export function click(b, e) {                    // a mic button (top bar, a composer): click starts / stops, Shift+click is settings
  if (e?.shiftKey || !S.enabled) return openDrawer();
  const why = blocker();
  if (why) { H.toast(why, true); return openDrawer(); }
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
    <div class="vrow"><select id="vmodel">${opt("auto", "Automatic: Tiny, ready in seconds (GPU if this device has one)", S.model)}${opt("best", "Best: Whisper large-v3 turbo (needs a GPU)", S.model)}${opt("balanced", "Balanced: Whisper small", S.model)}${opt("fast", "Fast: Whisper base", S.model)}${opt("fast-en", "Fast English: Moonshine base", S.model)}</select></div>
    <div class="vrow small" id="vmstate">${modelState(key)}</div>
    <div class="vrow"><button class="btn" id="vdl" ${why ? "disabled" : ""}>Download now</button><button class="btn" id="vdel">Delete downloaded models</button>${why ? "" : `<a class="btn" href="/voice/bench.html" target="_blank">Benchmark this device</a>`}</div>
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
  $("#vva").onchange = e => set("vocabAuto", e.target.checked);
  $("#vwarm").onchange = e => { set("keepWarm", e.target.checked); if (!e.target.checked) closeMic(true); };
  $("#vvocab").onchange = e => set("vocab", e.target.value.split("\n").map(s => s.trim()).filter(Boolean));
  $("#vrep").onchange = e => set("replace", e.target.value.split("\n").map(l => l.split("=>").map(s => s.trim())).filter(p => p.length === 2 && p[0]));
  $("#vdl").onclick = () => { warmUp(); drawerUpdate(); };
  $("#vdel").onclick = async () => {
    await caches.delete("transformers-cache"); ready = {}; for (const k in progress) delete progress[k];
    worker?.terminate(); worker = null; H.toast("Downloaded models deleted from this device"); drawerDraw();
  };
  $("#vtest").onclick = testMic;
  document.querySelectorAll(".vkey").forEach(btn => btn.onclick = () => recordKey(btn));
}
function modelState(key) {
  if (!key) return "";
  if (loadErr[key]) return `<b>${key}</b> didn't load: ${H.esc(loadErr[key])}. Press Download now to try again.`;
  if (ready[key]) return `Ready: <b>${key}</b> on ${ready[key].device === "webgpu" ? "the GPU" : `the CPU (${ready[key].threads} thread${ready[key].threads > 1 ? "s" : ""})`}.`;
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
    if (c && !(which === "ptt" && /^(Control|Alt|Shift|Meta)/.test(k.code))) { H.toast(`${keyName(k)}: ${c}`, true); return done(); }
    S[which] = k; save(); done();
  };
  const done = () => { removeEventListener("keydown", keyCapture, true); keyCapture = null; drawerDraw(); };
  addEventListener("keydown", keyCapture, true);
}

document.body.classList.toggle("voice", S.enabled);
// for tests and the Voice drawer's diagnostics: where the background load stands
window.batonVoiceState = () => ({key: curKey, ready: !!ready[curKey], device: ready[curKey]?.device || "", ms: ready[curKey]?.ms ?? null,
  pct: loadPct(curKey), err: loadErr[curKey] || ""});
if (S.enabled && !blocker()) warmUp();          // load the model in the background as soon as the page opens
export default {start, stop, cancel, openDrawer, click, S};
