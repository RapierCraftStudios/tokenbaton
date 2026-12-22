// The page's half of the deltas (DLT, /* delta:core */ in the page) against messages the real server half made
// (tests/delta/store.py): lost, repeated, late and mixed-up messages, gaps, a restart.   node --test tests/delta/core.test.mjs
import {test} from "node:test"; import assert from "node:assert/strict";
import {execFileSync} from "node:child_process"; import {mkdtempSync, readFileSync} from "node:fs"; import {tmpdir} from "node:os"; import {join} from "node:path";
const here = new URL(".", import.meta.url).pathname;
const src = /\/\* delta:core \*\/([\s\S]*?)\/\* \/delta:core \*\//.exec(readFileSync(here + "../../bin/tokenbaton-board-web.html", "utf8"))[1];
const DLT = new Function(src + "; return DLT;")();
const f = join(mkdtempSync(join(tmpdir(), "delta-")), "runs.json"); execFileSync("python3", [here + "store.py", f]);
const {runs} = JSON.parse(readFileSync(f, "utf8"));
const cp = x => JSON.parse(JSON.stringify(x));
const LITE = {trackers: ["id", "title", "status", "ended"], asks: ["id", "state", "stale", "upd", "seen_upd", "upd_by"], coptasks: ["id", "to", "label", "user", "t", "state", "ta", "tc"]};
const pick = (k, x) => k === "sessions" ? (({paras, ...y}) => y)(x) : LITE[k] ? Object.fromEntries(Object.entries(x).filter(([a]) => LITE[k].includes(a))) : x;
// the page's store equals the server's state: every light field, and the heavy ones of the groups complete at this version
function same(S, state, v) {
  assert.equal(S.v, v);
  for (const k of Object.keys(state)) {
    if (k === "events") continue;
    const got = DLT.view(S, k), key = DLT.KEY[k];
    if (key === undefined) { assert.deepEqual(got, state[k], k); continue; }
    const L = key ? state[k][key] : state[k], G = key ? got[key] : got;
    assert.deepEqual(G.map(x => pick(k, x)), L.map(x => pick(k, x)), k);
    if (key) assert.deepEqual({...got, [key]: 0}, {...state[k], [key]: 0});
    L.forEach((x, i) => { if (S.hv[DLT.group(k, x.id)] === v) assert.deepEqual(G[i], x, k + " whole"); });
  }
}
const rnd = seed => () => (seed = (seed * 16807) % 2147483647) / 2147483647;
test("every message, in any order, repeated or lost: the store is the server's state or says gap; one more request always heals it", () => {
  const n = {full: 0, delta: 0, dup: 0, stale: 0, gap: 0};
  runs.forEach((steps, ri) => {
    const R = rnd(ri + 1), S = DLT.fresh(), late = [], byV = new Map(steps.map(s => [s.v, s]));
    assert.equal(DLT.apply(S, cp(steps[0].full)), "full"); same(S, steps[0].state, steps[0].v);
    for (const st of steps) {
      const box = st.asks.map(a => a.m).filter(() => R() > .3);                    // some are lost
      box.push(...box.filter(() => R() > .6), ...late.splice(0, 2));             // some come twice, some late
      if (box.length && R() > .5) late.push(box.pop());
      box.sort(() => R() - .5);
      for (const m of box) {
        const before = JSON.stringify([S.e, S.v, S.sec, S.col, S.hv]), r = DLT.apply(S, cp(m)); n[r]++;
        if (r === "gap" || r === "stale" || r === "dup") assert.equal(JSON.stringify([S.e, S.v, S.sec, S.col, S.hv]), before, r + " changes nothing");
        same(S, byV.get(S.v).state, S.v);
      }
      if (S.v !== st.v) { assert.notEqual(DLT.apply(S, cp(st.full)), "gap"); }
      same(S, st.state, st.v);
    }
  });
  for (const k of ["full", "delta", "dup", "stale", "gap"]) assert.ok(n[k] > 20, `${k} came up ${n[k]} times`);
});
const base = () => { const S = DLT.fresh(); DLT.apply(S, {e: "A", v: 5, full: 1, now: 50, w: {}, sessions: [{id: "%1", state: "busy"}, {id: "%2", state: "idle"}], trackers: [{id: "t1", status: "ok"}], arts: 1}); return S; };
const D = (from, v, x = {}) => ({e: "A", from, v, now: v * 10, w: {}, ...x});
test("in order", () => { const S = base(); assert.equal(DLT.apply(S, D(5, 6, {set: {arts: 2}})), "delta"); assert.equal(S.sec.arts, 2); });
test("missed: the next one doesn't follow", () => { const S = base(); assert.equal(DLT.apply(S, D(6, 7, {set: {arts: 3}})), "gap"); assert.equal(S.sec.arts, 1); assert.equal(S.v, 5);
  assert.equal(DLT.apply(S, D(5, 7, {set: {arts: 3}})), "delta", "asked again from what it has"); });
test("duplicate", () => { const S = base(), m = D(5, 6, {set: {arts: 2}}); DLT.apply(S, cp(m)); assert.equal(DLT.apply(S, cp(m)), "dup"); });
test("out of order: the older one, late, is dropped", () => { const S = base(); DLT.apply(S, D(5, 8, {set: {arts: 8}})); assert.equal(DLT.apply(S, D(5, 6, {set: {arts: 6}})), "stale"); assert.equal(S.sec.arts, 8); });
test("overlap: a poll and a push of the same change", () => { const S = base(); DLT.apply(S, D(5, 6, {set: {arts: 6}})); assert.equal(DLT.apply(S, D(5, 7, {set: {arts: 7}})), "delta"); assert.equal(S.sec.arts, 7); });
test("a late full of the same epoch never goes back", () => { const S = base(); DLT.apply(S, D(5, 9, {set: {arts: 9}})); assert.equal(DLT.apply(S, {e: "A", v: 6, full: 1, arts: 6}), "stale"); assert.equal(S.sec.arts, 9); });
test("a restart (another epoch): a delta is a gap, a full is taken, also with a lower version", () => { const S = base(); assert.equal(DLT.apply(S, {e: "B", from: 1, v: 2, w: {}}), "gap");
  S.col.sessions.h["%2"] = {paras: [1]}; S.hv["p:%2"] = 5;
  assert.equal(DLT.apply(S, {e: "B", v: 1, full: 1, w: {}, sessions: [{id: "%2", state: "ask"}]}), "full"); assert.equal(S.v, 1);
  assert.deepEqual(DLT.view(S, "sessions"), [{id: "%2", state: "ask", paras: [1]}], "the text shown last stays"); assert.equal(S.hv["p:%2"], undefined, "… and is asked for again"); });
test("an order naming an item it never got is a gap", () => { const S = base(); assert.equal(DLT.apply(S, D(5, 6, {col: {sessions: {o: ["%1", "%3"]}}})), "gap"); assert.equal(DLT.view(S, "sessions").length, 2); });
test("a heavy group: comes at the same version, and only on top of what this page has of it", () => { const S = base(), ch = new Set();
  assert.equal(DLT.apply(S, D(5, 5, {w: {"p:%1": 0}, col: {sessions: {h: {"%1": {paras: ["x"]}}}}}), ch), "delta"); assert.deepEqual([...ch], ["paras"]);
  assert.equal(DLT.apply(S, D(5, 6, {w: {trackers: 4}, col: {}})), "gap"); });
test("items keep their identity until they change", () => { const S = base(), a = DLT.view(S, "sessions"); DLT.apply(S, D(5, 6, {col: {sessions: {i: [{id: "%2", state: "ask"}]}}})); const b = DLT.view(S, "sessions");
  assert.equal(a[0], b[0]); assert.notEqual(a[1], b[1]); assert.notEqual(DLT.view(S, "sessions", true)[0], b[0]); });
test("a field that went away in an item goes away", () => { const S = base(); DLT.apply(S, D(5, 6, {col: {trackers: {i: [{id: "t1", status: "ok", ended: 3}]}}})); DLT.apply(S, D(6, 7, {col: {trackers: {i: [{id: "t1", status: "ok"}]}}})); assert.ok(!("ended" in DLT.view(S, "trackers")[0])); });
test("the kept copy is trimmed, goes on from its version, and its heavy parts are asked for again", () => { const S = base();
  DLT.apply(S, D(5, 5, {w: {"p:%2": 0, trackers: 0}, col: {sessions: {h: {"%2": {paras: Array(300).fill("x")}}}, trackers: {h: {t1: {hist: [1], note: "n"}}}}}));
  const T = cp(DLT.trim(S)); assert.equal(T.col.sessions.h["%2"].paras.length, 40); assert.deepEqual(T.col.trackers.h.t1, {note: "n"}); assert.deepEqual(T.hv, {}); assert.equal(S.col.sessions.h["%2"].paras.length, 300);
  assert.equal(DLT.apply(T, D(5, 6, {set: {arts: 6}})), "delta"); });
test("garbage is a gap", () => { const S = base(); for (const m of [null, {}, {e: "A"}, {e: "A", v: 7}, {e: "A", v: "x", from: 1}]) assert.equal(DLT.apply(S, m), "gap"); });
