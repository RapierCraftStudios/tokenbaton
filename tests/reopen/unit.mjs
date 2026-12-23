// Unit checks of opening a session again whose tile you closed in a self-filling tab (reopen, place, hiddenGc and tabIds in
// bin/tokenbaton-board-web.html). No browser:   node --test tests/reopen/unit.mjs
import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import vm from "node:vm";

const html = readFileSync(new URL("../../bin/tokenbaton-board-web.html", import.meta.url), "utf8");
const grab = re => { const m = html.match(re); assert.ok(m, "not found in the page: " + re); return m[0]; };
const SRC = [/const MAX_TILES = \d+;/, /const isPt = [^\n]+/, /const inProj = [^\n]+/, /const tabMatch = [^\n]+\n[^\n]+/, /function tabRule\([\s\S]*?\n}\n/, /function nslots\([^\n]+/, /function tabIds\([\s\S]*?\n}\n/,
  /function assign\([\s\S]*?\n}\n/, /const tabLeft = [^\n]+/, /const leafSwap = [^\n]+/, /function moreIn\([\s\S]*?\n}\n/, /const reopen = [^\n]+/, /const HIDGONE = [^\n]+/,
  /function hiddenGc\([\s\S]*?\n}\n/, /function place\([\s\S]*?\n}\n/, /function untile\([\s\S]*?\n}\n/].map(grab).join("\n");

// n sessions in ~/work/shop; the tab follows ~/work/shop
function page(n, tab = {}, phone = false) {
  const sessions = [...Array(n)].map((_, i) => ({id: "%" + (i + 1), cwd: "~/work/shop", state: "idle"}));
  const t = {id: "t1", name: "shop", kind: "project", rule: "~/work/shop", layout: "auto", slots: [], focus: 0, max: null, ...tab}, said = [], opened = [];
  const st = {saves: 0}, ctx = {booted: true, D: {sessions, all: sessions}, PEEK: new Set(), POP: null, POPLIVE: new Set(), WS_SYNC: true, wsSynced: true,
    ws: {mode: "term", tabs: [t], panels: {"@web:a": {kind: "web"}}}, LAYOUTS: {"2x2": [2, 2]}, W: () => t, isAuto: () => t.layout === "auto",
    byId: id => ctx.D.all.find(s => s.id === id), ptSpec: id => ctx.ws.panels[id], popdId: () => false, phone: () => phone, openMobile: id => opened.push(id),
    saveWs() { st.saves++; }, ptGc() {}, render: () => ctx.api.assign(), renderSoon: () => ctx.api.assign(), $$: () => [], CSS: {escape: x => x}, focusInput() {}, setTimeout() {}, toast: m => said.push(m)};
  vm.runInNewContext(SRC + "\n;globalThis.api = {assign, tabLeft, tabIds, place, untile, hiddenGc};", ctx);
  return {t, ctx, said, opened, st, ...ctx.api, pins: () => [...t.slots].map(s => s.pin), hidden: () => [...(t.hidden || [])], ids: () => [...ctx.api.tabIds(t)]};
}

test("closed, then opened again: the tile is back, focused, and stays", () => {
  for (const soon of [true, undefined]) {            // a click in the list, and Jump
    const p = page(4); p.assign(); p.untile(1);
    assert.deepEqual(p.pins(), ["%1", "%3", "%4"]); assert.deepEqual(p.hidden(), ["%2"]);
    p.place("%2", p.t.focus, soon);
    for (let i = 0; i < 5; i++) p.assign();
    assert.deepEqual(p.pins(), ["%1", "%3", "%4", "%2"]); assert.deepEqual(p.hidden(), []); assert.equal(p.t.focus, 3); assert.deepEqual(p.said, []);
  }
});
test("only the one you open comes back", () => {
  const p = page(5); p.assign(); p.untile(0); p.untile(0); p.place("%2", 0);
  assert.deepEqual(p.hidden(), ["%1"]); assert.deepEqual(p.pins(), ["%3", "%4", "%5", "%2"]);
});
test("a full tab: it takes the focused tile's place, and that session goes to the line under the tiles", () => {
  const p = page(14); p.assign(); p.untile(2); p.assign();
  assert.equal(p.pins().length, 12); p.t.focus = 5; const was = p.pins();
  p.place("%3", 5, true); for (let i = 0; i < 5; i++) p.assign();
  assert.deepEqual(p.pins(), was.map((id, i) => i === 5 ? "%3" : id)); assert.ok([...p.tabLeft(p.t)].includes(was[5])); assert.deepEqual(p.said, []);
});
test("a session never closed, in a full tab: the message, as before", () => {
  const p = page(14); p.assign(); const was = p.pins(); p.place("%14", 0, true);
  assert.deepEqual(p.pins(), was); assert.match(p.said.join(), /12 tiles at most/);
});
test("a fixed layout: the closed one opens in the focused pane", () => {
  const p = page(6, {layout: "2x2", hidden: ["%2"]}); p.assign(); assert.deepEqual(p.pins(), ["%1", "%3", "%4", "%5"]);
  p.place("%2", 1); p.assign(); assert.deepEqual(p.pins(), ["%1", "%2", "%4", "%5"]); assert.deepEqual(p.hidden(), []);
});
test("a phone lists the closed one, opens it, and leaves the desktop's tiles alone", () => {
  const p = page(4, {hidden: ["%2"]}, true); p.assign();
  assert.deepEqual(p.ids(), ["%1", "%2", "%3", "%4"]); p.place("%2");
  assert.deepEqual(p.opened, ["%2"]); assert.deepEqual(p.hidden(), ["%2"]); assert.deepEqual(p.pins(), ["%1", "%3", "%4"]);
  const f = page(3, {layout: "2x2", hidden: ["%2"]}, true); f.assign(); assert.ok(!f.pins().includes("%2"), "a fixed layout drawn on a phone doesn't take it back in");
});
test("remembered ids with no session are dropped after a minute, the others kept", () => {
  const p = page(3, {hidden: ["%2", "%77", "%5@1700"]}); p.hiddenGc(0); p.hiddenGc(59000);
  assert.deepEqual(p.hidden(), ["%2", "%77", "%5@1700"]); assert.equal(p.st.saves, 0);
  p.hiddenGc(60000); assert.deepEqual(p.hidden(), ["%2"]); assert.equal(p.st.saves, 1);
  p.hiddenGc(200000); assert.equal(p.st.saves, 1, "nothing left to drop: no save");
});
test("a session missing from some scans, archived, or not loaded yet keeps its place in that memory", () => {
  const p = page(3, {hidden: ["%2"]}), all = p.ctx.D.all, less = {sessions: all.slice(2), all: all.slice(2)}, full = {sessions: all, all};
  p.ctx.D = less; p.hiddenGc(0); p.ctx.D = full; p.hiddenGc(50000); p.ctx.D = less; p.hiddenGc(70000); p.hiddenGc(120000);
  assert.deepEqual(p.hidden(), ["%2"], "the minute starts again once it was seen");
  p.ctx.D = {sessions: all.filter(s => s.id !== "%2"), all}; p.hiddenGc(500000); assert.deepEqual(p.hidden(), ["%2"], "archived");
  p.ctx.D = {sessions: [], all: []}; p.hiddenGc(600000); p.hiddenGc(900000); assert.deepEqual(p.hidden(), ["%2"], "an empty list says nothing");
  p.ctx.D = less; p.ctx.wsSynced = false; p.hiddenGc(1000000); p.hiddenGc(2000000); assert.deepEqual(p.hidden(), ["%2"], "before the shared layout is in");
});
