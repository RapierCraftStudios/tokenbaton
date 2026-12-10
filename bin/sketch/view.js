// baton's Sketch frame: renders one sketch (Excalidraw skeleton elements) sent by the page with postMessage.
// Read-only unless the page turns editing on; edits stay in this frame. Everything is loaded from baton itself.
// The scene background stays white: Excalidraw's dark theme draws it inverted (dark), and so does the PNG export.
window.EXCALIDRAW_ASSET_PATH = "/sketch/vendor/";
// Asleep (the page says so while this frame is off screen, or waiting for its first sketch): animation frames are held,
// not run. A mounted Excalidraw keeps an animation loop going even when hidden, on the page's main thread (about 35 ms a
// second); held, it costs nothing and Excalidraw stays mounted, so waking up and drawing stays quick.
let asleep = false; const held = new Map(); let heldN = 0;
const raf0 = window.requestAnimationFrame.bind(window), caf0 = window.cancelAnimationFrame.bind(window);
window.requestAnimationFrame = cb => { if (!asleep) return raf0(cb); const k = -(++heldN); held.set(k, cb); return k; };
window.cancelAnimationFrame = k => k < 0 ? held.delete(k) : caf0(k);
function sleep(on) {
  asleep = !!on; if (asleep) return;
  const L = [...held.values()]; held.clear(); L.forEach(cb => raf0(cb));
}
const err = m => { document.getElementById("err").textContent = m || ""; };
let X, view, api, elements = [], edit = false, theme = "dark", want = null;
const post = m => parent.postMessage({src: "baton-sketch", ...m}, location.origin);

function props() {
  return {initialData: {elements, appState: {viewBackgroundColor: "#ffffff", theme}, scrollToContent: true},
    viewModeEnabled: !edit, zenModeEnabled: !edit, theme, detectScroll: false, handleKeyboardGlobally: false,
    UIOptions: {canvasActions: {loadScene: false, saveToActiveFile: false, export: false, saveAsImage: false, clearCanvas: edit, changeViewBackgroundColor: false, toggleTheme: false}, tools: {image: false}},
    onApi: a => { if (api) return; api = a; if (want) setTimeout(() => show(want), 0); }};
}
let fontsOk = null;                       // text is measured when converted: wait for the hand-drawn font first
const fonts = () => fontsOk ||= Promise.race([Promise.all(["Excalifont", "Nunito", "Comic Shanns"].map(f => document.fonts.load(`20px "${f}"`).catch(() => {}))),
  new Promise(r => setTimeout(r, 2500))]);
async function show(sk) {
  want = sk; if (!api) return;              // drawn once Excalidraw hands over its API
  await fonts(); if (want !== sk) return;
  try { elements = X.convertToExcalidrawElements(sk.elements || [], {regenerateIds: false}); err(""); }
  catch (e) { elements = []; err("couldn't draw this sketch: " + e.message); post({t: "error", error: e.message}); }
  document.body.classList.toggle("ro", !edit);
  view.render(props());
  api.updateScene({elements, appState: {viewBackgroundColor: "#ffffff", theme}});
  requestAnimationFrame(() => api.scrollToContent(elements, {fitToContent: true, animate: false}));
  post({t: "shown", id: sk.id, v: sk.v, n: elements.length});
}
async function png(name) {
  const els = api ? api.getSceneElements() : elements;
  const blob = await X.exportToBlob({elements: els, files: api?.getFiles() || null, mimeType: "image/png", exportPadding: 24,
    appState: {exportBackground: true, viewBackgroundColor: "#ffffff", exportWithDarkMode: theme === "dark"}});
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = (name || "sketch").replace(/[^\w.-]+/g, "-") + ".png";
  document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 2000);
  post({t: "exported", bytes: blob.size});
}
window.addEventListener("message", e => {
  if (e.origin !== location.origin || e.source !== parent || !e.data || e.data.src !== "baton") return;
  const m = e.data;
  if (m.t === "sleep") { sleep(m.on); return; }
  sleep(false);                             // anything else is work: awake
  if (m.t === "show") { edit = !!m.edit; theme = m.theme === "light" ? "light" : "dark"; show(m.sketch); }
  else if (m.t === "edit" && X) { edit = !!m.on; document.body.classList.toggle("ro", !edit); view.render(props()); api?.updateScene({appState: {viewModeEnabled: !edit, zenModeEnabled: !edit}}); }
  else if (m.t === "png" && X) png(m.name).catch(e => post({t: "error", error: "export failed: " + e.message}));
});
try {
  X = await import("/sketch/vendor/excalidraw.js");
  view = X.mount(document.getElementById("app"), props());
  fonts();                                  // a frame made ahead of time has its fonts ready too: the first draw doesn't wait
  post({t: "ready"});
} catch (e) { err("Excalidraw didn't load: " + e.message); post({t: "error", error: e.message}); }
