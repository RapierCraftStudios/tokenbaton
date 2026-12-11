// Unit tests for the pop-out window core (POPC): view routing and state sync. The block between /* pop:core */ and
// /* /pop:core */ in bin/tokenbaton-board-web.html is evaluated alone in node:vm (no DOM, no page globals).
//   node --test tests/popout/core.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import vm from "node:vm";
const html = readFileSync(new URL("../../bin/tokenbaton-board-web.html", import.meta.url), "utf8");
const m = html.match(/\/\* pop:core \*\/([\s\S]*?)\/\* \/pop:core \*\//);
if (!m) throw new Error("no /* pop:core */ ... /* /pop:core */ block in bin/tokenbaton-board-web.html");
const P = vm.runInNewContext(m[1] + "\n;POPC", {URLSearchParams}, {timeout: 2000})   // only what a page gives it: URLSearchParams;
const plain = x => JSON.parse(JSON.stringify(x));   // objects made in the vm have another prototype

test("parse: views from a query string", () => {
  assert.equal(P.parse("?view=tab%3At1"), "tab:t1");
  assert.equal(P.parse("?view=session%3A%2512"), "session:%12");
  assert.equal(P.parse("?view=tile%3A%40web-x"), "tile:@web-x");
  assert.equal(P.parse("?t=abc&view=tab%3Atk9x"), "tab:tk9x");
  assert.equal(P.parse("?view=tab:t1"), "tab:t1");
});
test("parse: no view, bad and hostile input are null", () => {
  for (const s of ["", "?", "?x=1", "?view=", "?view=tab", "?view=tab%3A", "?view=nope%3Ax", "?view=%3Ax",
    "?view=tab%3A%3Cscript%3E", "?view=tab%3A..%2F..%2Fetc", "?view=tab%3At1%22%3E%3Cimg",     "?view=tile%3Aweb", "?view=tab%3At1%0Aevil", "?view=tab%3A" + "a".repeat(500), "?view=%E0%A4%A", "?view=javascript%3Aalert(1)",
    "?view=tab%3At1%20t2", "?view=__proto__%3Ax"])
    assert.equal(P.parse(s), null, JSON.stringify(s));
  assert.equal(P.parse(undefined), null);
  assert.equal(P.parse(null), null);
});
test("split", () => {
  assert.deepEqual(plain(P.split("tab:t1")), {kind: "tab", id: "t1"});
  assert.deepEqual(plain(P.split("session:%12")), {kind: "session", id: "%12"});
  assert.deepEqual(plain(P.split("tile:@web-x")), {kind: "tile", id: "@web-x"});
  for (const v of ["", "tab", "tab:", "x:1", ":1", null, undefined, 5, "tab:<b>"]) assert.equal(P.split(v), null, String(v));
});
test("url encodes % and @ and round-trips through parse", () => {
  assert.equal(P.url("tab:t1"), "/?view=tab%3At1");
  assert.equal(P.url("session:%12"), "/?view=session%3A%2512");
  assert.equal(P.url("tile:@web-x"), "/?view=tile%3A%40web-x");
  for (const v of ["tab:t1", "tab:tk9x", "session:%12", "session:%3", "tile:@web-x", "tile:@1"]) {
    const u = P.url(v); assert.equal(P.parse(u.slice(1)), v, v);
    assert.deepEqual(plain(P.split(v)), plain(P.split(P.parse(u.slice(1)))));
  }
});
test("live: heartbeats within the ttl", () => {
  const now = 100000, pops = {"tab:t2": now - 1000, "session:%1": now - 11999, "tile:@a": now - 12000, "tab:old": now - 60000};
  const s = P.live(pops, now);
  assert.ok(s instanceof Set || typeof s.has === "function");
  assert.ok(s.has("tab:t2") && s.has("session:%1"));
  assert.ok(!s.has("tab:old"));
  assert.ok(!s.has("tab:nope"));
  assert.ok(!P.live(pops, now + 5000).has("tab:t2") === false, "still live 6 s on");
  assert.ok(!P.live(pops, now + 20000).has("tab:t2"), "expired after the ttl");
  assert.ok(P.live(pops, now, 500).size === 0, "custom ttl");
  assert.ok(P.live(pops, now, 5000).has("tab:t2") && !P.live(pops, now, 5000).has("session:%1"));
  assert.equal(P.live({}, now).size, 0);
});
test("covers", () => {
  const s = new Set(["tab:t2", "session:%12", "tile:@w"]);
  assert.equal(P.covers(s, "tab", "t2"), true);
  assert.equal(P.covers(s, "session", "%12"), true);
  assert.equal(P.covers(s, "tile", "@w"), true);
  assert.equal(P.covers(s, "tab", "t1"), false);
  assert.equal(P.covers(s, "session", "t2"), false, "kind matters");
  assert.equal(P.covers(new Set(), "tab", "t2"), false);
});
test("shouldFetch: routine ticks skip while another window's fetch is fresh", () => {
  const now = 1e6;
  assert.equal(P.shouldFetch(now - 100, now, true), false);
  assert.equal(P.shouldFetch(now - 2000, now, true), false, "0.8 x every is still fresh");
  assert.equal(P.shouldFetch(now - 2300, now, true), true, "stale: past 0.9 x 2500");
  assert.equal(P.shouldFetch(now - 5000, now, true), true);
  assert.equal(P.shouldFetch(0, now, true), true, "never fetched");
  assert.equal(P.shouldFetch(now - 1000, now, true, 1000), true, "custom every");
  assert.equal(P.shouldFetch(now - 500, now, true, 1000), false);
  assert.equal(P.shouldFetch(now + 1000, now, true), false, "a claim from a clock slightly ahead is fresh");
});
test("shouldFetch: after an action it always fetches", () => {
  const now = 1e6;
  for (const last of [now, now - 1, now - 100, now - 2000, now - 9999, 0, now + 500]) assert.equal(P.shouldFetch(last, now, false), true, String(last));
});
test("outside: a point against the window's screen rect", () => {
  const b = {x: 100, y: 50, w: 800, h: 600};
  assert.equal(P.outside(500, 300, b), false);
  assert.equal(P.outside(100, 50, b), false, "corner is inside");
  assert.equal(P.outside(99, 300, b), true);
  assert.equal(P.outside(901, 300, b), true);
  assert.equal(P.outside(500, 49, b), true);
  assert.equal(P.outside(500, 651, b), true);
  assert.equal(P.outside(-300, -20, b), true);
  assert.equal(P.outside(2500, 300, b), true, "on a second monitor");
});
test("features: the window.open features string", () => {
  const f = P.features(120.6, 80, 900, 700.2);
  assert.match(f, /^popup/);
  for (const re of [/left=121\b/, /top=80\b/, /width=900\b/, /height=700\b/]) assert.match(f, re);
  assert.ok(!/NaN|undefined/.test(P.features(1, 2, 3, 4)));
  assert.equal(P.features(10, 20, 300, 400).split(",").length, 5);
});
test("adopt: shared layout keys replace the window's, local keys stay", () => {
  const ws = {tabs: [{id: "t1"}], tab: "t1", slots: ["a"], gone: 1, mode: "term", rail: false, focus: "a"};
  const shared = {tabs: [{id: "t1"}, {id: "t2"}], tab: "t2", slots: ["a", "b"], mode: "inbox", rail: true, focus: "b", extra: {x: 1}};
  const r = P.adopt(ws, shared, ["mode", "rail", "tab"]);
  assert.equal(r, ws, "in place, returned");
  assert.equal(ws.tabs.length, 2);
  assert.deepEqual(plain(ws.slots), ["a", "b"]);
  assert.equal(ws.focus, "b");
  assert.deepEqual(plain(ws.extra), {x: 1});
  assert.equal(ws.mode, "term"); assert.equal(ws.rail, false); assert.equal(ws.tab, "t1");
  assert.ok(!("gone" in ws), "a shared key absent from shared is removed");
});
test("adopt: local keys missing from shared survive, shared is not aliased", () => {
  const ws = {mode: "term", rail: true, tab: "t1", tabs: [1]};
  P.adopt(ws, {tabs: [1, 2]}, ["mode", "rail", "tab"]);
  assert.deepEqual(plain(ws), {mode: "term", rail: true, tab: "t1", tabs: [1, 2]});
});
test("fastUrl: the shared cached page with the view in the hash; parse reads it back; a bad version falls back", () => {
  const u = P.fastUrl("session:%12", "18f3a2b");
  assert.equal(u, "/?pv=18f3a2b#view=session%3A%2512");
  assert.equal(P.parse(u.split("#")[1]), "session:%12");
  assert.equal(P.fastUrl("tab:t1", "../x"), "/?view=tab%3At1");
  assert.equal(P.fastUrl("tab:t1", null), "/?view=tab%3At1");
});
