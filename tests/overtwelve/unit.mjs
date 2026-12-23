// Unit checks of a self-filling tab with more sessions than tiles (tabLeft, moreIn and assign in bin/tokenbaton-board-web.html):
// which sessions the "7 more" line names, and what a click on one changes. No browser:   node --test tests/overtwelve/unit.mjs
import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import vm from "node:vm";

const html = readFileSync(new URL("../../bin/tokenbaton-board-web.html", import.meta.url), "utf8");
const grab = re => { const m = html.match(re); assert.ok(m, "not found in the page: " + re); return m[0]; };
const SRC = [/const MAX_TILES = \d+;/, /const isPt = [^\n]+/, /const inProj = [^\n]+/, /const tabMatch = [^\n]+\n[^\n]+/, /function tabRule\([\s\S]*?\n}\n/, /function tabIds\([\s\S]*?\n}\n/,
  /function assign\([\s\S]*?\n}\n/, /const tabLeft = [^\n]+/, /const leafSwap = [^\n]+/, /function moreIn\([\s\S]*?\n}\n/].map(grab).join("\n");

// n sessions in ~/work/shop, and one elsewhere; the tab follows ~/work/shop
function page(n, tab = {}) {
  const sessions = [...Array(n)].map((_, i) => ({id: "%" + (i + 1), cwd: i % 2 ? "~/work/shop" : "~/work/shop-wt/a", state: "idle", group: "web"}));
  sessions.push({id: "%99", cwd: "~/work/other", state: "idle", group: "api"});
  const t = {id: "t1", name: "shop", kind: "project", rule: "~/work/shop", layout: "auto", slots: [], focus: 0, max: null, ...tab}, said = [];
  const ctx = {booted: true, D: {sessions}, PEEK: new Set(), POP: null, POPLIVE: new Set(), ws: {mode: "term", tabs: [t], panels: {"@web:a": {kind: "web"}}}, LAYOUTS: {"2x2": [2, 2]},
    W: () => t, isAuto: () => t.layout === "auto", byId: id => sessions.find(s => s.id === id), ptSpec: id => ctx.ws.panels[id], popdId: () => false, phone: () => false, saveWs() {},
    renderSoon: () => said.push("render"), focusInput() {}, setTimeout() {}, toast: m => said.push(m)};
  vm.runInNewContext(SRC + "\n;globalThis.api = {assign, tabLeft, moreIn, tabIds, MAX_TILES};", ctx);
  return {t, ctx, said, ...ctx.api, pins: () => [...t.slots].map(s => s.pin), left: () => [...ctx.api.tabLeft(t)]};
}
const ids = (a, b) => [...Array(b - a + 1)].map((_, i) => "%" + (a + i));
const leaves = n => typeof n === "string" ? [n] : [...n.k].flatMap(leaves);

test("20 matching sessions, one closed by hand: 12 tiles, a count of 19, 7 names", () => {
  const p = page(20, {hidden: ["%3"]}); p.assign();
  assert.equal(p.MAX_TILES, 12); assert.equal(p.pins().length, 12); assert.equal(p.tabIds(p.t).length, 19);
  assert.deepEqual(p.left(), ids(14, 20));
});
test("no line when every session has a tile, in a manual tab, and in a fixed layout", () => {
  const p = page(12); p.assign(); assert.deepEqual(p.left(), []);
  const m = page(20, {kind: "manual", rule: undefined, slots: [{pin: "%1", cur: "%1"}], extra: ["%2"]}); assert.deepEqual(m.left(), []);
  assert.deepEqual(page(20, {layout: "2x2"}).left(), []);
});
test("pages take tiles, and are never named in the line", () => {
  const p = page(12, {slots: [{pin: "@web:a", cur: "@web:a"}]}); p.assign();
  assert.equal(p.pins().length, 12); assert.deepEqual(p.left(), ["%12"]);
});
test("a click puts the session in the focused tile's place, in the arranged tree too, and only that tile changes", () => {
  const p = page(20); p.assign();
  p.t.focus = 4; p.t.max = 4; p.t.custom = true; p.t.tree = {d: "v", k: [{d: "h", k: ids(1, 6), s: [1, 2, 1, 1, 3, 1]}, {d: "h", k: ids(7, 12), s: Array(6).fill(1)}], s: [2, 1]};
  const was = p.pins(), sizes = JSON.stringify([p.t.tree.s, p.t.tree.k.map(c => c.s)]);
  p.moreIn("%17");
  const want = was.map((id, i) => i === 4 ? "%17" : id);
  assert.deepEqual(p.pins(), want); assert.deepEqual(leaves(p.t.tree), want);
  assert.equal(JSON.stringify([p.t.tree.s, [...p.t.tree.k].map(c => c.s)]), sizes);
  assert.equal(p.t.focus, 4); assert.equal(p.t.max, 4); assert.equal(p.t.hidden, undefined);
  assert.deepEqual(p.left(), ["%5", ...ids(13, 16), ...ids(18, 20)]);
  for (let i = 0; i < 5; i++) p.assign();
  assert.deepEqual(p.pins(), want, "nothing swaps back by itself");
});
test("a reload keeps the tiles while only the copy kept on the device is there, however old it is", () => {
  const p = page(20); p.assign(); p.moreIn("%17"); const was = p.pins(), live = p.ctx.D;
  p.ctx.booted = false; p.ctx.D = {sessions: live.sessions.filter(s => s.id !== "%17").map(s => ({...s, cwd: "~"}))}; p.assign();
  assert.deepEqual(p.pins(), was);
  p.ctx.booted = true; p.ctx.D = live; p.assign(); assert.deepEqual(p.pins(), was);
  p.ctx.D = {sessions: live.sessions.filter(s => s.id !== "%17")}; p.assign();
  assert.ok(!p.pins().includes("%17") && p.pins().length === 12, "live: a session that is gone gives its place up, as before");
});
test("a page in the focused tile stays, and the click says why", () => {
  const p = page(13, {slots: [{pin: "@web:a", cur: "@web:a"}]}); p.assign(); const was = p.pins();
  p.moreIn("%13"); assert.deepEqual(p.pins(), was); assert.match(p.said.join(), /not a session/);
});
test("a name that is no longer in the line does nothing", () => {
  const p = page(20); p.assign(); const was = p.pins();
  p.moreIn("%1"); p.moreIn("%99"); p.moreIn("%404"); assert.deepEqual(p.pins(), was); assert.deepEqual(p.said, []);
});
test("the line's working dots never keep the page drawing", () => {
  assert.match(html, /const BEAT_SEL = "\.d\.busy:not\(\.tabmore \.d\),/);
  assert.match(html, /\.tabmore \.d\.busy\{opacity:1!important\}/);
});
