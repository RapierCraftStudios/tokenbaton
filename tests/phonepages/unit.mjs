// Unit checks of a tab's pages on a phone (tabPages, pageRow), the pages in Jump (pagesAll, pageOpen) and Back closing a
// full-screen page (sheetIn, sheetOut, sheetPop) in bin/tokenbaton-board-web.html. No browser:   node --test tests/phonepages/unit.mjs
import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import vm from "node:vm";

const html = readFileSync(new URL("../../bin/tokenbaton-board-web.html", import.meta.url), "utf8");
const grab = re => { const m = html.match(re); assert.ok(m, "not found in the page: " + re); return m[0]; };
const SRC = [/const esc = [^\n]+/, /const MAX_TILES = \d+;/, /const isPt = [^\n]+/, /const ptSpec = [^\n]+/, /const ptHash = [^\n]+/, /const ptHolders = [^\n]+/, /const ptTitle = [^\n]+/,
  /const waits = [\s\S]*?\nfunction ptGc\([^\n]+/, /const tabFits = [^\n]+/, /const leafSwap = [^\n]+/, /const PG_SHEET = [\s\S]*?(?=\nconst tabUpd)/,
  /const SHEET = [\s\S]*?\nfunction sheetPop\([\s\S]*?\n}\n/].map(grab).join("\n");

const web = (name, x = {}) => ({kind: "web", target: "/r/k/" + name + "/", title: name, dir: "~/work/shop", ...x});
const slots = n => [...Array(n)].map((_, i) => ({pin: "%" + (i + 1), cur: "%" + (i + 1)}));
const tab = (id, x = {}) => ({id, name: id, kind: "manual", layout: "auto", slots: [], focus: 0, max: null, ...x});
function page({tabs = [tab("a")], panels = {}, arts = [], phone = false} = {}) {
  const calls = [], stack = [null], dom = new Set();
  const ctx = {ws: {mode: "term", tabs, tab: tabs[0].id, panels}, ART: {list: arts}, TP: {m: null}, PT: {kinds: {web: {title: s => s.title || "page"}, gh: {title: s => s.target}, decisions: {title: () => "Decisions"}, sketch: {title: s => s.title}}},
    phone: () => phone, POP: null, popdId: () => false, age: t => t ? "t" + t : "", saveWs() {}, render() {}, renderSoon() {}, toast: m => calls.push(["toast", m]), assign() {}, isAuto: () => true,
    ptOpen: (k, target, o) => calls.push(["open", target, o.tabObj.id, o.init]), switchTab: id => { ctx.ws.tab = id; }, setMode: m => { ctx.ws.mode = m; },
    webSheet: u => { if (u) { dom.add("#webfull"); ctx.api.sheetIn(2); calls.push(["sheet", u]); } else if (dom.delete("#webfull")) ctx.api.sheetOut(2); },
    ghSheet: u => { if (u) { dom.add("#ghfull"); ctx.api.sheetIn(3); } else if (dom.delete("#ghfull")) ctx.api.sheetOut(3); },
    $: q => dom.has(q) ? {} : null, setTimeout: () => 1, clearTimeout() {},
    history: {get state() { return stack.at(-1); }, pushState: s => stack.push(s), replaceState: s => { stack[stack.length - 1] = s; }, back: () => { stack.pop(); ctx.other = !ctx.api.sheetPop(); }}};
  ctx.curTab = ctx.W = () => ctx.ws.tabs.find(t => t.id === ctx.ws.tab);
  vm.runInNewContext(SRC + "\n;globalThis.api = {tabPages, pageRow, pgFind, pagesAll, pageOpen, ptHash, waits, sheetIn, sheetOut, sheetPop};", ctx);
  return {ctx, calls, stack, dom, ...ctx.api};
}
const id = name => "@web:" + page().ptHash("/r/k/" + name + "/");
const art = (name, ut, x = {}) => ({id: name, url: "/r/k/" + name + "/", src: "~/reports/" + name + "/", title: name, dir: "~/work/shop", v: 2, t: 1, ut, ...x});
const names = l => [...l].map(p => p.title);

test("a tab's pages: every tile that isn't a session and every waiting page, the newest first", () => {
  const t = tab("a", {slots: [{pin: "%1"}, {pin: id("old")}, {pin: "@decisions:tray"}, {pin: id("new")}, {pin: "@gone:x"}], wait: [{...web("mid"), id: id("mid")}]});
  const p = page({tabs: [t], panels: {[id("old")]: web("old"), [id("new")]: web("new"), "@decisions:tray": {kind: "decisions", target: "tray"}}, arts: [art("old", 10), art("mid", 20), art("new", 30)]});
  assert.deepEqual(names(p.tabPages(t)), ["new", "mid", "old", "Decisions"]);
});
test("a row: its own mark; a waiting one says so and can be dismissed; titles are escaped", () => {
  const p = page(), open = p.pageRow({...web("a <b>"), id: "@web:1", t: 5}), wait = p.pageRow({...web("w"), id: "@web:2", t: 5, wait: true});
  assert.match(open, /data-pg="@web:1"/); assert.match(open, /a &lt;b&gt;/); assert.match(open, /class="a">t5</); assert.doesNotMatch(open, /data-waitx/);
  assert.match(wait, /data-wait="@web:2"/); assert.match(wait, /data-waitx="@web:2"/); assert.match(wait, /waiting for a tile · ~\/work\/shop/);
});
test("Jump: every page once, closed ones too, the newest first, then tiles nobody announced", () => {
  const t = tab("a", {slots: [{pin: id("one")}, {pin: id("mine")}]});
  const p = page({tabs: [t], panels: {[id("one")]: web("one"), [id("mine")]: web("mine")}, arts: [art("one", 10), art("closed", 40), art("two", 20)]});
  assert.deepEqual(names(p.pagesAll()), ["closed", "two", "one", "mine"]);
});
test("a search looks at the title, the project and the report's folder, not at the path every report shares", () => {
  const p = page(), x = {title: "Launch", dir: "~/work/shop", src: "/home/x/reports/kit-2026/"};
  for (const q of ["laun", "SHOP", "kit-20"]) assert.equal(p.pgFind(x, q), true, q);
  assert.equal(p.pgFind(x, "reports"), false);
});
test("chosen in Jump: a new tile in the tab on screen; one that has a tile goes to it", () => {
  const p = page({tabs: [tab("a"), tab("b", {slots: [{pin: id("held")}]})], panels: {[id("held")]: web("held")}, arts: [art("closed", 2), art("held", 1)]}), [closed, held] = p.pagesAll();
  p.pageOpen(closed); assert.deepEqual([...p.calls[0].slice(0, 3)], ["open", "/r/k/closed/", "a"]);
  assert.deepEqual({...p.calls[0][3]}, {target: "/r/k/closed/", title: "closed", dir: "~/work/shop", src: "~/reports/closed/", aid: "closed", v: 2, seen: 2});
  p.pageOpen(held); assert.equal(p.ctx.ws.tab, "b"); assert.equal(p.calls[1][2], "b");
});
test("a full tab that fills itself: the focused tile's place; one you fill yourself: it waits, no session is pushed out", () => {
  const g = page({tabs: [tab("a", {kind: "group", rule: "a", slots: slots(12), focus: 3})], arts: [art("x", 1)]}); g.pageOpen(g.pagesAll()[0]);
  assert.equal(g.ctx.ws.tabs[0].slots[3].pin, id("x")); assert.equal(g.ctx.ws.tabs[0].slots.length, 12); assert.equal(g.waits(g.ctx.ws.tabs[0]).length, 0);
  const m = page({tabs: [tab("a", {slots: slots(12), focus: 3})], arts: [art("x", 1)]}); m.pageOpen(m.pagesAll()[0]);
  assert.equal(m.ctx.ws.tabs[0].slots[3].pin, "%4"); assert.equal(m.waits(m.ctx.ws.tabs[0])[0].id, id("x")); assert.match(m.calls[0][1], /close a tile/);
});
test("on a phone a page from Jump opens full screen and the layout stays as it is", () => {
  const p = page({phone: true, arts: [art("x", 1)]}); p.pageOpen(p.pagesAll()[0]);
  assert.deepEqual(p.calls, [["sheet", "/r/k/x/"]]); assert.deepEqual([...p.ctx.ws.tabs[0].slots], []);
});
test("Back closes a page and nothing else; ✕ leaves no step behind", () => {
  const p = page({phone: true}); p.stack.push({m: 1});            // over an open session
  p.ctx.webSheet("/a"); p.ctx.webSheet("/b"); assert.equal(p.stack.length, 3, "one step, however many pages");
  p.ctx.history.back(); assert.ok(!p.dom.size && !p.ctx.other); assert.deepEqual(p.stack.at(-1), {m: 1});
  p.ctx.webSheet("/a"); p.ctx.webSheet(null); assert.ok(!p.ctx.other, "✕'s own step doesn't close the session"); assert.equal(p.stack.length, 2);
  p.ctx.history.back(); assert.ok(p.ctx.other, "the next Back is the session's");
});
test("Topics open: Back is its own, after a page over it", () => {
  const p = page({phone: true}); let n = 0; p.ctx.TP.m = {back: () => ++n < 2}; p.ctx.webSheet("/a");
  p.ctx.history.back(); assert.equal(n, 0); assert.ok(!p.dom.size);
  p.stack.push({m: 4}); p.ctx.history.back(); assert.ok(n === 1 && !p.ctx.other); p.stack.push({m: 1}); p.ctx.history.back(); assert.ok(p.ctx.other, "not open: the session's");
});
test("a GitHub view over a page: Back closes the view, then the page", () => {
  const p = page({phone: true}); p.ctx.webSheet("/a"); p.ctx.ghSheet("x");
  p.ctx.history.back(); assert.deepEqual([...p.dom], ["#webfull"]); p.ctx.history.back(); assert.equal(p.dom.size, 0); assert.equal(p.stack.length, 1);
});
