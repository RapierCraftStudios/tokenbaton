// A session dropped on a tab that takes in a group, without a browser: regroup and back in bin/page/menus.js with the page's own
// tabMatch, tabRule, reopen and leavesOf, and where the page's drop handler sends a drop.      node --test tests/regroup/unit.mjs
import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import vm from "node:vm";

const root = fileURLToPath(new URL("../../", import.meta.url)), read = f => readFileSync(root + "bin/" + f, "utf8");
const html = read("tokenbaton-board-web.html"), menus = read("page/menus.js");
const grab = re => { const m = html.match(re); assert.ok(m, "not found in the page: " + re); return m[0]; };
const PAGE = [/^const MAX_TILES = [^\n]+/m, /^const isPt = [^\n]+/m, /^const inProj = [^\n]+/m, /const tabMatch = [^\n]+\n[^\n]+/, /^function tabRule\([\s\S]*?\n}\n/m, /^const reopen = [^\n]+/m, /^const leavesOf = [^\n]+/m].map(grab).join("\n");
const CODE = menus.slice(menus.indexOf("const HELD")).replace(/^export /gm, "");
const HANDLER = html.match(/\$\("#tabs"\)\.addEventListener\("drop", (e => \{[\s\S]*?\n\})\);/)[1];

const S = (id, group = "", cwd = "~/x") => ({id, group, cwd}), sl = ids => ids.map(id => ({pin: id, cur: id})), plain = x => JSON.parse(JSON.stringify(x));
const tab = (name, o = {}) => ({id: name, name, kind: "group", rule: name, layout: "auto", slots: [], focus: 0, max: null, ...o});
function world(sessions, tabs, fail = "") {
  const heard = {}, timers = [], box = {textContent: "", kids: [], classList: {add() {}}, append(b) { this.kids.push(b); }}, calls = [], says = [];
  const ctx = {structuredClone, D: {sessions}, ws: {tabs}, saves: 0, byId: id => sessions.find(s => s.id === id), tabById: id => ctx.ws.tabs.find(t => t.id === id), nm: s => s.id,
    // the tabs fill themselves, as the page's assign() does for the ones on screen
    render() { for (const t of ctx.ws.tabs) if (t.kind !== "manual") { const want = sessions.filter(s => ctx.match(t, s) && !(t.hidden || []).includes(s.id)).map(s => s.id); t.slots = t.slots.filter(x => want.includes(x.pin)); for (const id of want) if (!t.slots.some(x => x.pin === id) && t.slots.length < 12) t.slots.push({pin: id, cur: id}); } }, poll() {}, adopt(j) { sessions.splice(0, 99, ...j.sessions); ctx.render(); },
    api: async (path, body) => { if (ctx.fail) throw new Error(ctx.fail); calls.push([path, body]); },
    toast: (msg, err) => { says.push((err ? "! " : "") + msg); box.kids = []; }, saveWs() { ctx.saves++; }, setInterval: f => timers.push(f), clearInterval: h => { timers[h - 1] = () => {}; }, addEventListener: (e, f) => { heard[e] = f; }, removeEventListener() {}, document: {createElement: () => ({})}, $: () => box, fail};
  vm.runInNewContext(`${PAGE}\n${CODE}\n;globalThis.match = tabMatch; globalThis.regroup = regroup;`, ctx);
  return {ctx, calls, says, heard, tick: () => timers.forEach(f => f()), undo: () => box.kids[0]?.onclick(), button: () => box.kids[0]?.textContent};
}
const pins = t => plain(t.slots.map(x => x.pin));

test("a drop sets the group; Undo gives back the old one, and the tile its place", async () => {
  const shop = tab("Shop", {slots: sl(["%1", "%2", "%3"])}), rel = tab("Release", {slots: sl(["%4"])}), w = world([S("%1", "Shop"), S("%2", "Shop"), S("%3", "Shop"), S("%4", "Release")], [shop, rel]);
  await w.ctx.regroup(rel, "%2", shop);
  assert.deepEqual(plain(w.calls), [["/api/meta", {id: "%2", group: "Release"}]]); assert.deepEqual([pins(shop), pins(rel)], [["%1", "%3"], ["%4", "%2"]]);
  assert.equal(w.says.at(-1), "%2 is now in group Release"); assert.equal(w.button(), "Undo");
  await w.undo(); assert.equal(w.ctx.byId("%2").group, "Shop"); assert.deepEqual([pins(shop), pins(rel)], [["%1", "%2", "%3"], ["%4"]]); assert.equal(w.says.at(-1), "%2 is back in group Shop");
});
test("Undo works after another device's change brought new tab objects, and keeps a tiling arranged by hand", async () => {
  const tree = {d: "h", k: ["%1", {d: "v", k: ["%2", "%3"], s: [3, 1]}], s: [2, 1]}, shop = tab("Shop", {slots: sl(["%1", "%2", "%3"]), custom: true, tree}), rel = tab("Release");
  const w = world([S("%1", "Shop"), S("%2", "Shop"), S("%3", "Shop")], [shop, rel]); await w.ctx.regroup(rel, "%2", shop);
  w.ctx.ws.tabs = plain(w.ctx.ws.tabs); w.ctx.ws.tabs[0].tree = {d: "h", k: ["%1", "%3"], s: [1, 1]}; await w.undo();
  assert.deepEqual(pins(w.ctx.ws.tabs[0]), ["%1", "%2", "%3"]); assert.deepEqual(plain(w.ctx.ws.tabs[0].tree), tree);
});
test("an answer from before the change doesn't bring the old group back; Undo works at once; somebody else's change shows", async () => {
  const shop = tab("Shop", {slots: sl(["%1", "%2", "%3"])}), rel = tab("Release"), w = world([S("%1", "Shop"), S("%2", "Shop"), S("%3", "Shop")], [shop, rel]), old = g => w.ctx.adopt({sessions: [S("%1", "Shop"), S("%2", g), S("%3", "Shop")]});
  await w.ctx.regroup(rel, "%2", shop); old("Shop"); assert.deepEqual([pins(shop), pins(rel)], [["%1", "%3"], ["%2"]]);
  await w.undo(); assert.equal(w.says.at(-1), "%2 is back in group Shop"); old("Release"); assert.deepEqual([pins(shop), pins(rel)], [["%1", "%2", "%3"], []]);
  old("Ops"); assert.equal(w.ctx.byId("%2").group, "Ops"); assert.deepEqual(pins(shop), ["%1", "%3"]);
});
test("another window's layout, saved last with the session at the end: the tile goes back, until you do something yourself", async () => {
  const shop = tab("Shop", {slots: sl(["%1", "%2", "%3"])}), rel = tab("Release"), w = world([S("%1", "Shop"), S("%2", "Shop"), S("%3", "Shop")], [shop, rel]); await w.ctx.regroup(rel, "%2", shop); await w.undo();
  const theirs = () => { w.ctx.ws.tabs = plain(w.ctx.ws.tabs); w.ctx.ws.tabs[0].slots = sl(["%1", "%3", "%2"]); }, now = () => pins(w.ctx.ws.tabs[0]);
  theirs(); w.tick(); assert.deepEqual(now(), ["%1", "%2", "%3"]); const n = w.ctx.saves; w.tick(); assert.equal(w.ctx.saves, n, "nothing to do: nothing saved");
  w.ctx.ws.tabs[0].slots = sl(["%2", "%1", "%3"]); w.tick(); assert.deepEqual(now(), ["%2", "%1", "%3"], "moved elsewhere: left there"); theirs(); w.heard.pointerdown(); w.tick(); assert.deepEqual(now(), ["%1", "%3", "%2"]);
});
test("a session without a group, both ways; the Ungrouped tab takes the group away", async () => {
  const rel = tab("Release"), un = tab("Ungrouped"), w = world([S("%1"), S("%2", "Release")], [rel, un]);
  await w.ctx.regroup(rel, "%1"); assert.equal(w.ctx.byId("%1").group, "Release"); await w.undo(); assert.equal(w.ctx.byId("%1").group, ""); assert.equal(w.says.at(-1), "%1 has no group, as before");
  await w.ctx.regroup(un, "%2"); assert.equal(w.ctx.byId("%2").group, ""); assert.equal(w.says.at(-1), "%2 has no group now"); await w.undo(); assert.equal(w.ctx.byId("%2").group, "Release");
});
test("already in that group: nothing is sent; a tile closed there shows again, and is closed again by Undo", async () => {
  const rel = tab("Release", {hidden: ["%1", "%2"]}), w = world([S("%1", "Release"), S("%2", "Shop"), S("%3", "Release")], [rel]);
  await w.ctx.regroup(rel, "%3"); assert.equal(w.says.at(-1), "%3 is already in Release"); await w.ctx.regroup(rel, "%1"); assert.equal(w.says.at(-1), "%1 shows in Release again"); assert.deepEqual(plain(rel.hidden), ["%2"]);
  assert.equal(w.calls.length, 0); assert.equal(w.button(), undefined);
  await w.ctx.regroup(rel, "%2"); assert.ok(pins(rel).includes("%2")); await w.undo(); assert.deepEqual(plain(rel.hidden), ["%2"]);
});
test("tabs with several rules: one group is that group; several, or one it leaves out, are refused", async () => {
  const f = (name, inn, out = []) => tab(name, {kind: "rules", rule: undefined, fill: {in: inn, out, pins: []}}), P = ["project", "~/Projects/shop"], R = ["group", "Release"], O = ["group", "Ops"];
  const one = f("one", [P, R]), two = f("two", [R, O]), not = f("not", [R], [P]), w = world([S("%1", "Shop"), S("%2", "Shop", "~/Projects/shop")], [one, two, not]);
  await w.ctx.regroup(one, "%1"); assert.equal(w.ctx.byId("%1").group, "Release"); await w.ctx.regroup(two, "%2"); assert.match(w.says.at(-1), /^! two takes in several groups/);
  await w.ctx.regroup(not, "%2"); assert.equal(w.says.at(-1), "! not leaves %2 out"); assert.equal(w.ctx.byId("%2").group, "Shop"); assert.equal(w.calls.length, 1);
});
test("no Undo over a later change, and a failure changes nothing", async () => {
  const rel = tab("Release", {hidden: ["%1"]}), w = world([S("%1", "Shop")], [rel]); await w.ctx.regroup(rel, "%1"); w.ctx.byId("%1").group = "Ops"; await w.undo();
  assert.equal(w.ctx.byId("%1").group, "Ops"); assert.equal(w.says.at(-1), "! Not undone: %1 has changed group since");
  const r2 = tab("Release", {hidden: ["%1"]}), v = world([S("%1", "Shop")], [r2], "offline"); await v.ctx.regroup(r2, "%1");
  assert.equal(v.says.at(-1), "! Group not changed: offline"); assert.equal(v.ctx.byId("%1").group, "Shop"); assert.deepEqual(plain(r2.hidden), ["%1"]); assert.equal(v.button(), undefined);
});
test("the drop handler: only a session on a tab with a group goes there; folders, pages and your own tabs as before", async () => {
  const drop = async (to, d) => {
    const from = tab("From", {slots: sl(["%1", "@web:1"])}), went = [], says = [];
    const ctx = {drag: d, ws: {tabs: [from, to]}, curTab: () => from, MAX_TILES: 12, isPt: id => id.startsWith("@"), $$: () => [], toast: m => says.push(m), saveWs() {}, render() {}, menusJs: async () => ({regroup: (...a) => went.push(a.map(x => x?.id || x))})};
    vm.runInNewContext(`(${HANDLER})(E)`, Object.assign(ctx, {E: {preventDefault() {}, target: {closest: () => ({dataset: {tab: to.id}})}}})); await null; await null; return {went, says, to, from};
  };
  const REFUSED = ["That tab fills itself from its rule; drop into a plain tab"];
  assert.deepEqual((await drop(tab("G"), {from: 0})).went, [["G", "%1", "From"]]); assert.deepEqual((await drop(tab("G"), {id: "%9"})).went, [["G", "%9", false]]);
  for (const [to, d] of [[tab("P", {kind: "project"}), {from: 0}], [tab("G"), {from: 1}], [tab("R", {kind: "rules", fill: {in: [["project", "~/x"]], out: [], pins: []}}), {from: 0}]]) { const r = await drop(to, d); assert.deepEqual([r.went, r.says], [[], REFUSED]); }
  const m = await drop(tab("Mine", {kind: "manual"}), {from: 0}); assert.deepEqual([m.went, m.says, pins(m.to)], [[], ["Moved to Mine"], ["%1"]]);
});
