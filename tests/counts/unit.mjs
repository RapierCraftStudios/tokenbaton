// Unit test of the header's counts (headCounts in bin/tokenbaton-board-web.html) over a fixture with every state and
// archived sessions. No browser, no baton:  node tests/counts/unit.mjs
import {readFileSync} from "node:fs";
import {dirname, join} from "node:path";
import {fileURLToPath} from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const html = readFileSync(join(ROOT, "bin/tokenbaton-board-web.html"), "utf8");
const m = html.match(/function headCounts\([\s\S]*?\n}\n/); if (!m) throw new Error("headCounts not found in the page");
const headCounts = new Function(m[0] + "\nreturn headCounts;")();
export const FIXTURE = JSON.parse(readFileSync(join(ROOT, "tests/counts/sessions.json"), "utf8"));

let fails = 0;
const check = (name, cond, info) => { if (!cond) fails++; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${!cond && info !== undefined ? "  · " + JSON.stringify(info) : ""}`); };
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const S = FIXTURE.sessions, live = S.filter(s => !s.archived);
const want = {ask: 2, idle: 3, busy: 1, job: 4};
check("fixture has every state, live and archived", ["ask", "idle", "busy", "job", "gone"].every(st => live.some(s => s.state === st) && S.some(s => s.archived && s.state === st)));
check("counts live sessions per state", eq(headCounts(live), want), headCounts(live));
check("archived sessions never count, even when handed the whole list", eq(headCounts(S), want), headCounts(S));
check("closed (gone) sessions never count", headCounts([{state: "gone"}, {state: "gone"}]).ask === 0 && Object.values(headCounts([{state: "gone"}])).every(v => v === 0));
check("an unknown state counts nowhere", Object.values(headCounts([{state: "weird"}, {}])).every(v => v === 0));
check("the owner's case: every live session waiting on its own job", eq(headCounts([1, 2, 3, 4, 5, 6].map(i => ({id: "%" + i, state: "job"}))), {ask: 0, idle: 0, busy: 0, job: 6}));
check("nothing", eq(headCounts([]), {ask: 0, idle: 0, busy: 0, job: 0}));
check("each count matches a filter over /api/sessions", ["ask", "idle", "busy", "job"].every(st => headCounts(S)[st] === S.filter(s => !s.archived && s.state === st).length));
// cost: one pass, no allocations per state; 200 sessions well under a millisecond
const big = Array.from({length: 200}, (_, i) => ({state: ["ask", "idle", "busy", "job", "gone"][i % 5], archived: i % 7 === 0}));
const t0 = performance.now(); for (let i = 0; i < 1000; i++) headCounts(big); const per = (performance.now() - t0) / 1000;
check(`200 sessions counted in ${(per * 1000).toFixed(1)} µs (< 200 µs)`, per < 0.2, per);
console.log(fails ? `\ncounts unit: ${fails} failed` : "\ncounts unit: all passed"); process.exit(fails ? 1 : 0);
