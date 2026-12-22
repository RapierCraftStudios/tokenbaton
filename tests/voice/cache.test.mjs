// The limit on downloaded speech models (bin/voice/cache.js).   node --test tests/voice/cache.test.mjs
import {test} from "node:test"; import assert from "node:assert/strict"; import {readFileSync} from "node:fs";
const dir = new URL("../../bin/voice/", import.meta.url);
const {plan, filesOf, CAP} = await import("data:text/javascript," + encodeURIComponent(readFileSync(new URL("cache.js", dir), "utf8")));
const conf = JSON.parse(readFileSync(new URL("models.json", dir), "utf8")), F = filesOf(conf), now = 1.8e12, day = 86400e3;
const MB = {best: 540, "tiny-gpu": 95, "live-en": 68, "balanced-cpu": 240, fast: 77};
const have = (...ks) => { const m = new Map(); for (const k of ks) { const on = F[k].filter(p => /\.onnx$/.test(p)); F[k].forEach(p => m.set(p, on.includes(p) ? MB[k] * 1e6 / on.length : p.endsWith(".wasm") ? 13e6 : 1e4)); } return [...m].map(([path, size]) => ({path, size})); };
const left = (E, drop) => E.filter(e => !drop.includes(e.path)); const sum = E => E.reduce((n, e) => n + e.size, 0);
test("Legion on 2026-12-22: the big model nobody uses goes, the live one stays whole", () => {
  const E = have("best", "tiny-gpu", "live-en"), L = left(E, plan(E, conf, {"live-en": now}, ["live-en"], now));
  assert.ok(sum(E) > 700e6 && sum(L) <= CAP); assert.ok(F["live-en"].every(p => L.some(e => e.path === p))); assert.ok(!L.some(e => /large-v3/.test(e.path))); });
test("a big model in use stays, over the cap or not", () => { const E = have("best", "live-en"); assert.ok(F.best.every(p => !plan(E, conf, {}, ["best"], now).includes(p))); });
test("one another window started within the hour stays", () => { const E = have("best", "live-en"); assert.ok(F.best.every(p => !plan(E, conf, {best: now - 60e3}, ["live-en"], now).includes(p))); });
test("an old revision, and any file models.json doesn't list, goes", () => { const E = [...have("live-en"), {path: "/stt/models/onnx-community/whisper-tiny.r00000000/onnx/encoder_model_q4.onnx", size: 9e6}]; assert.deepEqual(plan(E, conf, {}, ["live-en"], now), [E.at(-1).path]); });
test("not used for two weeks goes, even under the cap; its runtime with it", () => { const E = have("fast", "live-en"); assert.equal(plan(E, conf, {fast: now - 3 * day}, ["live-en"], now).length, 0);
  assert.deepEqual(plan(E, conf, {fast: now - 15 * day}, ["live-en"], now).sort(), F.fast.slice().sort()); });
test("over the cap the least recently used goes first", () => { const E = have("balanced-cpu", "fast", "live-en"), d = plan(E, conf, {fast: now - day, "balanced-cpu": now - 2 * day}, ["live-en"], now); assert.ok(d.some(p => /whisper-small/.test(p)) && !d.some(p => /whisper-base/.test(p))); });
