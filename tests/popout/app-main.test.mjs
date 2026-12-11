// node --test tests/popout/app-main.test.mjs : app/main.js with electron stubbed
import test from "node:test";
import assert from "node:assert/strict";
import Module, {createRequire} from "node:module";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {fileURLToPath} from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "baton-app-test-"));
const wins = [];
class FakeWin {
  constructor(o) { this.o = o; this.b = {x: o.x, y: o.y, width: o.width, height: o.height}; this.h = {}; this.destroyed = false;
    this.webContents = {getUserAgent: () => "UA", setUserAgent() {}, on() {}, setWindowOpenHandler() {}, loadURL() {}};
    wins.push(this); }
  on(ev, f) { (this.h[ev] ||= []).push(f); }
  loadURL(u) { this.url = u; }
  getBounds() { return this.b; } getNormalBounds() { return this.b; }
  isDestroyed() { return this.destroyed; } isMinimized() { return false; } isMaximized() { return false; }
  maximize() {} show() {} focus() { this.focused = true; } restore() {} flashFrame() {} isFocused() { return false; }
  close() { (this.h.close || []).forEach(f => f()); this.destroyed = true; (this.h.closed || []).forEach(f => f()); }
}
const displays = [{workArea: {x: 0, y: 0, width: 1920, height: 1040}}];
const electron = {
  app: {setPath() {}, getPath: () => tmp, commandLine: {appendSwitch() {}}, setAppUserModelId() {}, requestSingleInstanceLock: () => true,
    on() {}, quit() {}, getVersion: () => "0.6.0", whenReady: () => new Promise(() => {})},
  BrowserWindow: FakeWin, Menu: {setApplicationMenu() {}}, shell: {openExternal() {}}, session: {}, Notification: class {},
  screen: {getCursorScreenPoint: () => ({x: 500, y: 300}), getAllDisplays: () => displays},
};
const origLoad = Module._load;
Module._load = function (req, ...r) { return req === "electron" ? electron : origLoad.call(this, req, ...r); };
process.env.BATON_APP_TEST = "1";
const m = createRequire(import.meta.url)(path.join(here, "../../app/main.js"));

const two = [{workArea: {x: 0, y: 0, width: 1920, height: 1040}}, {workArea: {x: 1920, y: 0, width: 1920, height: 1040}}];
const one = displays;

test("isView", () => {
  for (const v of ["tab:waiting", "session:abc-123", "tile:x:y"]) assert.ok(m.isView(v), v);
  for (const v of ["main", "tab:", "tab:a b", "x:foo", "tab:" + "a".repeat(201), "", null, 5, "tab:a\nb"]) assert.ok(!m.isView(v), String(v));
  assert.ok(m.isView("tab:" + "a".repeat(200)));
  assert.equal(m.viewOf("http://localhost:7461/?view=tab%3Awaiting"), "tab:waiting");
  assert.equal(m.viewOf("http://localhost:7461/?view=evil"), null);
});

test("placePop: cursor drop", () => {
  const p = m.placePop(null, {drop: true, w: 700, h: 500}, {x: 500, y: 300}, one, null);
  assert.deepEqual(p, {x: 460, y: 280, width: 700, height: 500});
});
test("placePop: drop keeps remembered size", () => {
  const p = m.placePop({x: 10, y: 10, width: 800, height: 600}, {drop: true, w: 700, h: 500}, {x: 500, y: 300}, one, null);
  assert.deepEqual(p, {x: 460, y: 280, width: 800, height: 600});
});
test("placePop: remembered bounds beat message", () => {
  const p = m.placePop({x: 100, y: 120, width: 800, height: 600}, {x: 5, y: 5, w: 300, h: 300}, null, one, null);
  assert.deepEqual(p, {x: 100, y: 120, width: 800, height: 600});
});
test("placePop: message x/y/w/h, then main offset, then defaults", () => {
  assert.deepEqual(m.placePop(null, {x: 50, y: 60, w: 400, h: 300}, null, one, null), {x: 50, y: 60, width: 400, height: 300});
  assert.deepEqual(m.placePop(null, {}, null, one, {x: 100, y: 100, width: 1500, height: 900}), {x: 160, y: 160, width: 900, height: 640});
  assert.deepEqual(m.placePop(undefined, undefined, null, one, null), {x: 60, y: 60, width: 900, height: 640});
});
test("placePop: clamps when the saved monitor is gone", () => {
  const s = {x: 2500, y: 200, width: 800, height: 600};
  assert.deepEqual(m.placePop(s, {}, null, two, null), s);                       // monitor 2 there: kept
  const p = m.placePop(s, {}, null, one, {x: 0, y: 0, width: 1500, height: 900});  // gone: pulled onto the main display
  assert.deepEqual(p, {x: 1120, y: 200, width: 800, height: 600});
});
test("placePop: clamps size and edges; drop near the bottom-right", () => {
  assert.deepEqual(m.placePop({x: -50, y: -50, width: 5000, height: 5000}, {}, null, one, null), {x: 0, y: 0, width: 1920, height: 1040});
  const p = m.placePop(null, {drop: true}, {x: 1900, y: 1030}, one, null);
  assert.deepEqual(p, {x: 1020, y: 400, width: 900, height: 640});
});

test("pop / dock / focus messages", () => {
  const n = wins.length;
  m.onAppMessage('baton-app:pop {"view":"tab:waiting","drop":true,"w":700,"h":500,"title":"Waiting"}');
  assert.equal(wins.length, n + 1);
  const w = wins[n];
  assert.match(w.url, /\/\?view=tab%3Awaiting$/);
  assert.equal(w.o.x, 460); assert.equal(w.o.title, "Waiting");
  assert.equal(w.o.webPreferences.sandbox, true);
  m.onAppMessage('baton-app:pop {"view":"tab:waiting"}');        // already open: focused, not duplicated
  assert.equal(wins.length, n + 1); assert.ok(w.focused);
  m.onAppMessage('baton-app:pop {"view":"bad view"}');
  m.onAppMessage('baton-app:pop not json');
  assert.equal(wins.length, n + 1);
  m.onAppMessage('baton-app:dock {"view":"tab:waiting"}');
  assert.ok(w.destroyed);
  assert.equal(m.popStore["tab:waiting"].open, false);
  assert.ok(!m.pops.has("tab:waiting"));
  m.onAppMessage('baton-app:pop {"view":"session:s1"}');
  assert.equal(m.popStore["session:s1"].open, true);
});
test.after(() => { fs.rmSync(tmp, {recursive: true, force: true}); setTimeout(() => process.exit(), 0).unref?.(); });
