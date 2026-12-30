// A tab's shelf, without a browser: the helpers of bin/tokenbaton-board-web.html that keep it, and bin/page/shelf.js moving
// pages between tiles and shelf.   node --test tests/shelf/unit.mjs
import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import vm from "node:vm";

const read = f => readFileSync(new URL("../../bin/" + f, import.meta.url), "utf8");
const html = read("tokenbaton-board-web.html"), js = read("page/shelf.js"), server = read("tokenbaton-board-web");
const grab = re => { const m = html.match(re); assert.ok(m, "not found in the page: " + re); return m[0]; };
const SRC = [/const MAX_TILES = \d+;/, /const isPt = [^\n]+/, /const ptSpec = [^\n]+/, /const ptHash = [^\n]+/, /const ptHolders = [^\n]+/, /const waits = [\s\S]*?\nfunction ptGc\([^\n]+/, /function tabDrop\([\s\S]*?\n}\n/,
  /const tabFits = [^\n]+/, /const artTab = [^\n]+/, /const tabEmpty = [^\n]+/, /const tabUpd = [^\n]+/].map(grab).join("\n");
const MOVES = js.slice(js.indexOf("const TAKES"), js.indexOf("const css")) + js.slice(js.indexOf("function take("), js.indexOf("// ── the page's functions, wrapped")).replace("export function", "function");

const S = (n, from = 1) => [...Array(n)].map((_, i) => "%" + (from + i)), sl = ids => ids.map(id => ({pin: id, cur: id}));
const web = n => ({kind: "web", target: "/r/k/" + n + "/", title: n, v: 1, seen: 1});
function page(tab, panels = {}) {
  const said = [], t = {id: "t1", name: "Shop", kind: "group", rule: "Shop", layout: "auto", focus: 0, max: null, ...tab};
  const ctx = {structuredClone, ws: {tabs: [t], panels}, saveWs() {}, render() {}, toast: m => said.push(m), ptTitle: id => ctx.ws.panels[id]?.title || id, tabById: id => ctx.ws.tabs.find(x => x.id === id)};
  vm.runInNewContext(SRC + "\n" + MOVES + "\n;globalThis.api = {take, toggle, tabFits, artTab, tabEmpty, tabUpd, ptGc, ptHolders, ptHash, waits};", ctx);
  return {ctx, t, said, ...ctx.api, pins: () => [...t.slots].map(s => s.pin), shelf: () => t.shelf && [...t.shelf]};
}
const id = n => "@web:" + page({slots: []}).ptHash("/r/k/" + n + "/"), [A, B, C] = ["a", "b", "c"].map(id), P = () => ({[A]: web("a"), [B]: web("b"), [C]: web("c"), "@gh:x#pr/1": {kind: "gh", target: "x#pr/1"}, "@decisions:tray": {kind: "decisions", target: "tray"}});

test("to the shelf: pages leave the tiles, sessions keep their order; Decisions is no page", () => {
  const p = page({slots: sl(["%1", A, "%2", "@gh:x#pr/1", "@decisions:tray", "%3"]), focus: 5}, P()); p.toggle("t1");
  assert.deepEqual(p.pins(), ["%1", "%2", "@decisions:tray", "%3"]); assert.deepEqual(p.shelf(), [A, "@gh:x#pr/1"]); assert.equal(p.t.focus, 3, "the focused session stays the focused one");
});
test("a page that was waiting for a tile goes on the shelf too, and keeps its address", () => {
  const p = page({slots: sl(S(12)), wait: [{id: A, ...web("a")}]}, {}); p.toggle("t1");
  assert.deepEqual(p.shelf(), [A]); assert.equal(p.t.wait, undefined); assert.equal(p.ctx.ws.panels[A].target, "/r/k/a/");
});
test("there and back is the arrangement it was, with sizes of your own too", () => {
  const was = ["%1", A, "%2", B, "%3"], tree = {d: "h", k: [...was], s: [5, 1, 1, 2, 1]}, p = page({slots: sl(was), custom: true, tree}, P());
  p.toggle("t1"); p.t.slots.push(...sl(["%4"])); p.toggle("t1");
  assert.deepEqual(p.pins(), [...was, "%4"]); assert.deepEqual([...p.t.tree.s], [5, 1, 1, 2, 1]); assert.ok(!("shelf" in p.t) && !("shelfWas" in p.t));
});
test("back in a tab that fills itself: its pages have their places again; sessions that came since go to the line under the tiles", () => {
  const p = page({slots: sl([...S(10), A, B])}, P()); p.toggle("t1"); p.t.slots = sl([...S(12)]); p.toggle("t1");
  assert.deepEqual(p.pins(), [...S(10), A, B]);
});
test("back in a full tab of your own: no session is pushed out, web pages wait; a GitHub view can't, so nothing changes", () => {
  const p = page({kind: "manual", slots: sl([...S(10), A])}, P()); p.toggle("t1"); p.t.slots = sl(S(12)); p.toggle("t1");
  assert.deepEqual(p.pins(), S(12)); assert.deepEqual([...p.waits(p.t)].map(w => w.id), [A]);
  const q = page({kind: "manual", slots: sl([...S(10), "@gh:x#pr/1"])}, P()); q.toggle("t1"); q.t.slots = sl(S(12)); q.toggle("t1");
  assert.deepEqual(q.shelf(), ["@gh:x#pr/1"]); assert.deepEqual(q.pins(), S(12)); assert.match(q.said.at(-1), /close a tile first/);
});
test("a fixed layout: the panes empty for sessions, and back; a page or session out of the panes stays in the tab", () => {
  const p = page({kind: "manual", layout: "2x1", slots: sl(["%1", A]), extra: [B, "%2"]}, P()); p.toggle("t1");
  assert.deepEqual(p.pins(), ["%1", null]); assert.deepEqual([...p.t.extra], ["%2"]); assert.deepEqual(p.shelf(), [A, B]);
  p.t.slots[1] = {pin: "%2", cur: "%2"}; p.t.extra = []; p.toggle("t1");
  assert.deepEqual(p.pins(), ["%1", A]); assert.deepEqual([...p.t.extra].sort(), ["%2", B].sort());
});
test("nothing loses a shelved page: not the clean-up, not the empty-tab sweep; one nobody describes is dropped", () => {
  const p = page({kind: "manual", slots: sl([A, B])}, P()); p.toggle("t1"); p.ptGc();
  assert.deepEqual(Object.keys(p.ctx.ws.panels).sort(), [A, B].sort()); assert.equal(p.tabEmpty(p.t), false); assert.equal(p.artTab(p.t), true, "no session lands in a tab of pages"); assert.equal(p.ptHolders(A).length, 1);
  p.ctx.ws.panels[A].v = 2; assert.equal(p.tabUpd(p.t), true); delete p.ctx.ws.panels[A]; p.take(p.t); assert.deepEqual(p.shelf(), [B]);
});
test("a full tab has room for a page only when it has a shelf, and never for a session", () => {
  const p = page({slots: sl(S(12))}, P()); assert.equal(p.tabFits(p.t, A), false); p.toggle("t1");
  assert.equal(p.tabFits(p.t, A), true); assert.equal(p.tabFits(p.t, "%99"), false); assert.equal(p.tabFits(p.t, "@decisions:tray"), false);
});
test("the page holds the menu entry and a loader that runs only for a tab with a shelf; baton serves the file and counts its changes", () => {
  assert.match(html, /if \(!shelfOn && ws\.tabs\.some\(t => t\.shelf\)\) shelfJs\(\);/); assert.equal(html.match(/import\("\/page\/shelf\.js"\)/g).length, 1);
  assert.ok(!/\bshov\b|data-sh\b/.test(html), "none of the shelf's drawing is in the page");
  assert.match(server, /if u\.path in \([^)]*"\/page\/shelf\.js"/); assert.ok(server.slice(server.indexOf("def ui_version")).slice(0, 700).includes(`"page/shelf.js"`));
  const names = js.match(/const page = \{([^}]+)\}/)[1].split(",").map(s => s.trim());
  for (const n of names) assert.match(html, new RegExp(`^function ${n}\\(`, "m"), n);
  for (const [, n] of js.matchAll(/^(\w+) = /gm)) assert.ok(names.includes(n), n + " is replaced but not kept");
});
