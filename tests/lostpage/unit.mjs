// Unit checks of a page announced for a full tab (artCheck, artHome, waits, waitFill, waitIn, waitOut and assign in
// bin/tokenbaton-board-web.html): it waits in that tab until it opens or is dismissed. No browser:   node --test tests/lostpage/unit.mjs
import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import vm from "node:vm";

const html = readFileSync(new URL("../../bin/tokenbaton-board-web.html", import.meta.url), "utf8");
const grab = re => { const m = html.match(re); assert.ok(m, "not found in the page: " + re); return m[0]; };
const SRC = [/const MAX_TILES = \d+;/, /const isPt = [^\n]+/, /const ptSpec = [^\n]+/, /const ptHash = [^\n]+/, /const ptHolders = [^\n]+/, /const waits = [\s\S]*?\nfunction ptGc\([^\n]+/,
  /const tabFits = [^\n]+/, /function ptOpen\([\s\S]*?\n}\n/, /const inProj = [^\n]+/, /const tabMatch = [^\n]+\n[^\n]+/, /function tabRule\([\s\S]*?\n}\n/, /const artTab = [^\n]+/, /function artHome\([\s\S]*?\n}\n/,
  /const ART = [^\n]+/, /async function artCheck\([\s\S]*?\n}\n/, /function nslots\([^\n]+/, /function tabIds\([\s\S]*?\n}\n/, /function assign\([\s\S]*?\n}\n/, /const tabLeft = [^\n]+/,
  /const leafSwap = [^\n]+/, /const tabEmpty = [^\n]+/].map(grab).join("\n");

const slots = (n, from = 1) => [...Array(n)].map((_, i) => ({pin: "%" + (from + i), cur: "%" + (from + i)}));
const group = {id: "t1", name: "Shop", kind: "group", rule: "Shop", layout: "auto", slots: [], focus: 0, max: null};
const manual = {id: "t2", name: "Mine", kind: "manual", layout: "auto", slots: slots(12), focus: 0, max: null};
// n sessions in group Shop; the first tab is on screen
function page(n, ...tabs) {
  const sessions = [...Array(n)].map((_, i) => ({id: "%" + (i + 1), cwd: "~/work/shop", group: "Shop", state: "idle"})), said = [];
  tabs = structuredClone(tabs);
  const arts = [];
  const ctx = {booted: true, D: {sessions}, PEEK: new Set(), POP: null, POPLIVE: new Set(), LAYOUTS: {"2x2": [2, 2]}, ws: {mode: "term", tabs, tab: tabs[0].id, panels: {}, arts: {since: 1, h: {}}},
    byId: id => sessions.find(s => s.id === id), phone: () => false, saveWs() {}, renderTabs() {}, toast: m => said.push(m), PT: {kinds: {web: {key: u => ctx.api.ptHash(u)}}},
    ptNewTab: (name, x) => { const t = {id: "t" + (tabs.length + 1), name, kind: "manual", layout: "auto", slots: [], focus: 0, max: null, ...x}; ctx.ws.tabs.push(t); return t; },
    api: async () => ({now: 1, artifacts: structuredClone(arts)})};
  ctx.curTab = ctx.W = () => ctx.ws.tabs.find(t => t.id === ctx.ws.tab); ctx.isAuto = () => ctx.W().layout === "auto";
  ctx.render = ctx.renderSoon = () => ctx.api.assign();
  vm.runInNewContext(SRC + "\n;globalThis.api2 = {assign, artCheck, waitIn, waitOut, waits, tabLeft, tabEmpty, ptHash, ptGc};", ctx);
  const api = ctx.api; ctx.api = Object.assign((...a) => api(...a), ctx.api2);
  let stamp = 0;
  const announce = async (title, o = {}) => {
    const url = "/r/k/" + title + "/", had = arts.find(a => a.url === url);
    if (had) Object.assign(had, {p: had.p + 1, v: had.v + 1, pt: 10 + stamp}, o); else arts.push({id: title, url, src: "~/reports/" + title, title, tab: "", dir: "", pid: "%1", pt: 10, p: 1, v: 1, ...o});
    await ctx.api2.artCheck(++stamp); return "@web:" + ctx.api2.ptHash(url);
  };
  const t = i => ctx.ws.tabs[i];
  return {ctx, said, announce, t, ...ctx.api2, pins: (i = 0) => [...t(i).slots].map(s => s.pin), wait: (i = 0) => [...ctx.api2.waits(t(i))].map(x => x.id)};
}

test("a page for a full tab waits there, is said to, and is still there after many redraws", async () => {
  const p = page(14, group); p.assign(); const was = p.pins(), id = await p.announce("report", {tab: "Shop"});
  for (let i = 0; i < 5; i++) p.assign();
  assert.deepEqual(p.pins(), was); assert.deepEqual(p.wait(), [id]); assert.equal(p.ctx.ws.tabs.length, 1); assert.match(p.said.join(), /report: Shop is full, the page waits there/);
});
test("a tab with room opens it at once, as before", async () => {
  const p = page(3, group); p.assign(); const id = await p.announce("report", {tab: "Shop"});
  assert.ok(p.pins().includes(id)); assert.deepEqual(p.wait(), []);
});
test("no tab named and the group tab full: it waits there, no tab is made for one page", async () => {
  const p = page(14, group); p.assign(); const id = await p.announce("report");
  assert.deepEqual(p.wait(), [id]); assert.equal(p.ctx.ws.tabs.length, 1);
  const q = page(14, group, {...group, id: "t2", name: "shop dir", kind: "project", rule: "~/work/shop"}); q.assign(); await q.announce("report");
  assert.equal(q.pins(1).length, 1, "another tab that takes it and has room comes first"); assert.deepEqual(q.wait(), []);
});
test("closing a tile opens it, before the next session; the rest go on waiting in order", async () => {
  const p = page(14, group); p.assign(); const a = await p.announce("a", {tab: "Shop"}), b = await p.announce("b", {tab: "Shop"});
  p.t(0).hidden = ["%3"]; p.assign();
  assert.equal(p.pins().length, 12); assert.equal(p.pins()[11], a); assert.deepEqual(p.wait(), [b]);
  assert.deepEqual({...p.ctx.ws.panels[a]}, {kind: "web", target: "/r/k/a/", title: "a", dir: "", src: "~/reports/a", aid: "a", v: 1, seen: 1});
});
test("a click: the focused session's place, and that session goes to the line", async () => {
  const p = page(14, group); p.assign(); const id = await p.announce("a", {tab: "Shop"}), was = p.pins(); p.t(0).focus = 4;
  p.t(0).tree = {d: "h", k: was, s: was.map(() => 1)}; p.waitIn(id); p.assign();
  const want = was.map((x, i) => i === 4 ? id : x);
  assert.deepEqual(p.pins(), want); assert.deepEqual([...p.t(0).tree.k], want); assert.ok([...p.tabLeft(p.t(0))].includes(was[4])); assert.deepEqual(p.wait(), []);
});
test("a click with a page focused: the two change places, and neither is lost", async () => {
  const p = page(14, group); const a = await p.announce("a", {tab: "Shop"}); p.assign(); const b = await p.announce("b", {tab: "Shop"});
  p.t(0).focus = p.pins().indexOf(a); p.waitIn(b);
  assert.ok(p.pins().includes(b) && !p.pins().includes(a)); assert.deepEqual(p.wait(), [a]); assert.equal(p.t(0).wait[0].target, "/r/k/a/");
});
test("a tab you fill yourself: a click never pushes a session out; it opens when a tile closes", async () => {
  const p = page(12, manual); p.assign(); const id = await p.announce("a", {tab: "mine"}), was = p.pins();
  p.waitIn(id); assert.deepEqual(p.pins(), was); assert.deepEqual(p.wait(), [id]); assert.match(p.said.at(-1), /close a tile/);
  p.t(0).slots.splice(2, 1); p.assign(); assert.equal(p.pins()[11], id); assert.deepEqual(p.wait(), []);
});
test("dismissed: gone, and nothing brings it back but a new announcement", async () => {
  const p = page(14, group); p.assign(); const id = await p.announce("a", {tab: "Shop"});
  p.waitOut(id); await p.ctx.api2.artCheck(99); p.t(0).hidden = ["%3"]; p.assign();
  assert.deepEqual(p.wait(), []); assert.ok(!p.pins().includes(id)); assert.equal("wait" in p.t(0), false);
  await p.announce("a"); assert.deepEqual(p.wait(), [id]);
});
test("announced again while it waits: one entry, with the new title", async () => {
  const p = page(14, group); p.assign(); await p.announce("a", {tab: "Shop"}); await p.announce("a", {title: "a, second version"});
  assert.equal(p.wait().length, 1); assert.equal(p.t(0).wait[0].title, "a, second version"); assert.equal(p.t(0).wait[0].v, 2); assert.match(p.said.at(-1), /was updated/);
});
test("a tab off screen keeps it, tidying up doesn't drop it, and a tab with only a waiting page is not empty", async () => {
  const p = page(12, group, manual); p.assign(); const id = await p.announce("a", {tab: "Mine"});
  p.ptGc(); p.assign(); assert.deepEqual(p.wait(1), [id]); p.t(1).slots = []; assert.equal(p.tabEmpty(p.t(1)), false);
  p.ctx.ws.tab = "t2"; p.assign(); assert.deepEqual(p.pins(1), [id]);
});
test("before the first answer nothing opens from the copy kept on the device", async () => {
  const p = page(14, group); p.assign(); const id = await p.announce("a", {tab: "Shop"});
  p.ctx.booted = false; p.t(0).slots.pop(); p.assign(); assert.deepEqual(p.wait(), [id]);
});
