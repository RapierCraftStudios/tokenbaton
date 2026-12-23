// What fills a tab, without a browser: the rule helpers of bin/tokenbaton-board-web.html (tabMatch, tabRule, artHome, newHome,
// tabIds, ruleFind …) with one rule and with several, and bin/page/fill.js, which saves them. Tabs with one rule are also compared
// with the page of b44ac9b, before tabs could have several.      node --test tests/tabfill/unit.mjs
import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import vm from "node:vm";

const root = fileURLToPath(new URL("../../", import.meta.url)), read = f => readFileSync(root + "bin/" + f, "utf8");
const html = read("tokenbaton-board-web.html"), fill = read("page/fill.js"), menus = read("page/menus.js"), server = read("tokenbaton-board-web");
const line = n => new RegExp(`^const ${n} = [^\\n]+`, "m"), fn = n => new RegExp(`^function ${n}\\([\\s\\S]*?\\n}\\n`, "m");
const COMMON = [line("MAX_TILES"), line("isPt"), line("inProj"), /const tabMatch = [^\n]+\n[^\n]+/, line("artTab"), fn("artHome"), fn("newHome"), fn("tabIds")];
const MORE = [fn("tabRule"), line("fillSay"), line("normRule"), /const ruleFind = [^\n]+\n[^\n]+/, line("pcopOut"), fn("ruleTab"), fn("pcopTabCheck"), fn("pcopOpenTab"), line("HIDGONE"), fn("hiddenGc"), line("tabGone")];
const APPLY = fill.slice(fill.indexOf("const isSmart"), fill.indexOf("const css")).replace(/^export /gm, "");
function page(src, sessions, tabs, more = "") {
  const ctx = {structuredClone, WS_SYNC: false, wsSynced: true, POP: null, PEEK: new Set(), D: {sessions, all: sessions}, ws: {tabs, panels: {}}, waited: [], saveWs() {}, phone: () => false,
    byId: id => sessions.find(s => s.id === id), ptSpec: id => ({kind: id.split(":")[0].slice(1), title: id}), ptTitle: id => id, waitAdd: (t, sp) => ctx.waited.push(sp.title), nm: s => s.id};
  ctx.tabByName = n => ctx.ws.tabs.find(t => t.name === n); ctx.addTab = t => { ctx.ws.tabs.push({id: "new", slots: [], ...t}); return "new"; };
  const names = ["tabMatch", "artHome", "newHome", "tabIds", ...(more ? ["tabRule", "fillSay", "ruleFind", "ruleTab", "pcopTabCheck", "pcopOpenTab", "hiddenGc", "read", "apply"] : [])];
  vm.runInNewContext(src + "\n" + more + `\n;globalThis.api = {${names}};`, ctx);
  return {ctx, ...ctx.api};
}
const grab = (text, res) => res.map(re => { const m = text.match(re); assert.ok(m, "not found in the page: " + re); return m[0]; }).join("\n");
const NOW = grab(html, [...COMMON, ...MORE]);
const now = (sessions, tabs) => page(NOW, sessions, tabs, APPLY);
const S = (id, group, cwd) => ({id, group, cwd}), sl = ids => ids.map(id => ({pin: id, cur: id})), plain = x => JSON.parse(JSON.stringify(x));
const tab = (name, o = {}) => ({id: name, name, kind: "manual", layout: "auto", slots: [], focus: 0, max: null, ...o});
const rules = (name, inn, out = [], pins = [], o = {}) => tab(name, {kind: "rules", fill: {in: inn, out, pins}, ...o});
const AL = ["project", "~/Projects/AlterLab"], REL = ["group", "Release"], INF = ["group", "Infra"];
const A = S("%1", "AlterLab", "~/Projects/AlterLab"), R = S("%2", "Release", "~/Projects/AlterLab-wt/rel"), I = S("%3", "Infra", "~/infra"), O = S("%4", "", "~/other"), ALL = [A, R, I, O];
const ids = (p, t) => plain(p.tabIds(t, false));

test("AlterLab without Release: the folder's sessions, its worktrees too, but none of the group", () => {
  const t = rules("AL", [AL], [REL]), p = now(ALL, [t]);
  assert.deepEqual(ids(p, t), ["%1"]); assert.equal(p.tabMatch(t, S("%9", "AlterLab", "~/Projects/AlterLab-wt/x")), true); assert.equal(p.tabMatch(t, S("%9", "", "~/Projects/AlterLabFoo")), false);
});
test("two groups together; a pin wins over what is left out; no group is Ungrouped", () => {
  const p = now(ALL, []); assert.deepEqual(ids(p, rules("two", [REL, INF])), ["%2", "%3"]); assert.deepEqual(ids(p, rules("pin", [AL], [REL], ["%2", "%4"])), ["%1", "%2", "%4"]);
  assert.deepEqual(ids(p, rules("un", [["group", "Ungrouped"]])), ["%4"]); assert.deepEqual(ids(p, rules("only", [], [], ["%3"])), ["%3"]);
});
test("a new session: only to a tab that takes it in. Release goes to Release, though the AlterLab tab is on screen", () => {
  const al = rules("AL", [AL], [REL]), rel = tab("Release", {kind: "group", rule: "Release"}), m = tab("Mine"), p = now(ALL, [al, rel, m]);
  assert.equal(p.newHome([al, rel, m], R, "AL").tab, rel); assert.equal(p.newHome([al, rel, m], A, "Release").tab, al);
  const none = p.newHome([al, m], R, "AL"); assert.equal(none.tab, m, "left out everywhere: a tab of your own, not the one that leaves it out"); assert.equal(none.smart, false);
});
test("…with several that take it: the one on screen, else the longest folder, a folder before a group, whatever else they hold", () => {
  const wide = rules("wide", [["project", "~/Projects"], INF]), al = rules("AL", [INF, AL]), g = rules("g", [REL, INF]), p = now(ALL, []);
  assert.equal(p.newHome([wide, g, al], R, "").tab, al); assert.equal(p.newHome([wide, g, al], R, "g").tab, g); assert.equal(p.newHome([g, wide], R, "").tab, wide);
});
test("a page: its session's pinned tab, then a group, then the longest folder; never where its session is left out", () => {
  const al = rules("AL", [AL], [REL]), pin = rules("pin", [INF], [], ["%2"]), rel = rules("rel", [REL, INF]), pr = tab("pr", {kind: "project", rule: "~/Projects"}), p = now(ALL, []), home = (t, s, a = {}) => p.artHome(t, {title: "x", ...a}, s);
  assert.equal(home([al, rel, pin], R).tab, pin); assert.equal(home([pr, al, rel], R).tab, rel); assert.equal(home([al, pr], R).tab, pr); assert.equal(home([pr, al], A).tab, al);
  assert.equal(home([al], R).tab, null, "left out: a tab of its own"); assert.equal(home([pr, al], null, {dir: "~/Projects/AlterLab"}).tab, al, "its session is gone: by the folder");
  assert.equal(home([rules("u", [["group", "Ungrouped"]])], null, {dir: "~/x"}).tab, null, "a page with no session is in no group"); assert.equal(home([al, tab("x")], R, {tab: "AL"}).tab, al, "a tab the line names wins");
});
test("a pinned session that is gone for a minute is dropped; one missing for a moment stays", () => {
  const t = rules("AL", [AL], [], ["%2", "%77"]), p = now(ALL, [t]);
  p.hiddenGc(0); assert.deepEqual(plain(t.fill.pins), ["%2", "%77"]); p.hiddenGc(61000); assert.deepEqual(plain(t.fill.pins), ["%2"]);
});

// ── saving ──
const save = (t, f, sessions = ALL) => { const p = now(sessions, [t]); return {why: p.apply(t, f), t, p}; };
test("every tab opens with what fills it ticked, and saving that changes nothing", () => {
  for (const t of [tab("g", {kind: "group", rule: "Release", slots: sl(["%2"]), hidden: ["%5"], max: 0}), tab("p", {kind: "project", rule: AL[1], slots: sl(["%1", "%2"])}), tab("m", {slots: sl(["%3", "@web:a", "%1"]), focus: 2}), rules("r", [AL], [REL], ["%2"])]) {
    const was = plain(t), p = now(ALL, [t]), f = p.read(t); assert.equal(p.apply(t, f), ""); assert.deepEqual(plain(t), was, t.name);
  }
  const p = now(ALL, []); assert.deepEqual(plain(p.read(tab("g", {kind: "group", rule: "Release"}))), {in: [REL], out: [], pins: []}); assert.deepEqual(plain(p.read(tab("m", {slots: sl(["%3", "@web:a"])}))), {in: [], out: [], pins: ["%3"]});
});
test("leaving a group out drops its tiles, keeps pages and the focused session; back to one rule is the plain tab again", () => {
  const {t, p} = save(tab("AL", {kind: "project", rule: AL[1], slots: sl(["%2", "@web:a", "%1"]), focus: 2, max: 1}), {in: [AL], out: [REL], pins: []});
  assert.equal(t.kind, "rules"); assert.ok(!("rule" in t)); assert.deepEqual(t.slots.map(s => s.pin), ["@web:a", "%1"]); assert.equal(t.focus, 1); assert.equal(t.max, null);
  p.apply(t, {in: [AL], out: [], pins: []}); assert.deepEqual([t.kind, t.rule, "fill" in t], ["project", AL[1], false]);
});
test("a pinned session shows again though its tile was closed here; others stay closed", () => {
  const {t} = save(tab("g", {kind: "group", rule: "Release", hidden: ["%3", "%2"]}), {in: [REL], out: [], pins: ["%3"]}); assert.deepEqual(plain(t.hidden), ["%2"]);
});
test("a tab of your own that takes a folder in: its sessions are pins; its pages keep a place", () => {
  const {t, p} = save(tab("m", {layout: "2x1", slots: sl(["%3", "@web:a"]), extra: ["%4", "@web:b"], art: 1}), {in: [AL], out: [], pins: ["%3", "%4"]});
  assert.equal(t.kind, "rules"); assert.ok(!("extra" in t) && !("art" in t)); assert.deepEqual(plain(p.ctx.waited), ["@web:b"]); assert.deepEqual(ids(p, t), ["%1", "%2", "%3", "%4", "@web:a"]);
  const x = tab("m", {layout: "2x1", slots: sl(["%3"]), extra: ["@sketch:s"]}), was = plain(x), r = save(x, {in: [AL], out: [], pins: ["%3"]}); assert.match(r.why, /not in a pane/); assert.deepEqual(plain(x), was, "refused: nothing changed");
});
test("only pinned sessions: a tab you fill yourself, up to its 12 tiles; leaving out alone means nothing", () => {
  const {t} = save(tab("g", {kind: "group", rule: "Release", slots: sl(["%2", "@web:a"]), hidden: ["%9"]}), {in: [], out: [INF], pins: ["%2", "%3"]});
  assert.equal(t.kind, "manual"); assert.ok(!("rule" in t) && !("hidden" in t) && !("fill" in t)); assert.deepEqual(t.slots.map(s => s.pin), ["%2", "@web:a", "%3"]);
  const many = Array.from({length: 14}, (_, i) => S("%" + (20 + i), "x", "~/x")), r = save(tab("g", {kind: "group", rule: "y"}), {in: [], out: [], pins: many.map(s => s.id)}, many); assert.equal(r.t.kind, "rules"); assert.equal(ids(r.p, r.t).length, 14, "more than fit: none is lost");
});

// ── copilots ──
test("a copilot's \"the tab of this folder\" is the plain one, else one that takes it in; for a project copilot only while it holds nothing else's", () => {
  const al = rules("AL", [AL], [REL]), mix = rules("mix", [INF, AL]), p = now(ALL, [mix, al]);
  assert.equal(p.ruleTab("project", AL[1] + "/", "", AL[1]).t, al); assert.equal(p.ruleTab("project", AL[1]).t, mix); const pl = tab("pl", {kind: "project", rule: AL[1]}); p.ctx.ws.tabs.push(pl); assert.equal(p.ruleTab("project", AL[1]).t, pl);
  assert.throws(() => p.pcopTabCheck(AL[1], mix), /outside/); p.pcopTabCheck(AL[1], al);
  const q = now(ALL, [mix]); assert.equal(q.ruleTab("project", AL[1], "", AL[1]).made, true, "no such tab: its own is made, as before");
});
test("a project copilot's open card: into the tab the server named, never where the session is left out", () => {
  const al = rules("AL", [AL], [REL]), p = now(ALL, [al]), c = {proj: AL[1], ptab: AL[1], ptabk: "project", ptabn: "AL"};
  assert.equal(p.pcopOpenTab({...c, to: "%1"}), al); assert.throws(() => p.pcopOpenTab({...c, to: "%2"}), /leaves that session out/);
  assert.equal(p.pcopOpenTab({...c, ptab: "AL", ptabk: "rules", to: "%1"}), al); assert.throws(() => p.pcopOpenTab({...c, ptabk: "rules", ptabn: "gone"}), /no tab called gone/);
});

test("tabs with one rule answer as on the page of b44ac9b: 4000 made-up layouts", t => {
  let old; try { old = execFileSync("git", ["show", "b44ac9b:bin/tokenbaton-board-web.html"], {cwd: root, encoding: "utf8", maxBuffer: 1 << 24, stdio: ["ignore", "pipe", "ignore"]}); } catch { return t.skip("no git history here"); }
  let seed = 7; const rnd = n => (seed = (seed * 1103515245 + 12345) & 0x7fffffff, (seed >> 8) % n), one = l => l[rnd(l.length)];
  const DIRS = ["~/Projects", "~/Projects/A", "~/Projects/A-wt/x", "~/Projects/A/web", "~/Projects/AB", "~/x", ""], GR = ["", "Release", "Infra", "Ungrouped", undefined];
  const ctxs = [grab(old, COMMON), NOW].map((src, i) => page(src, [], [], i ? APPLY : ""));
  for (let k = 0; k < 4000; k++) {
    const ss = Array.from({length: 6}, (_, i) => S("%" + i, one(GR), one(DIRS)));
    const tabs = Array.from({length: 1 + rnd(5)}, (_, i) => { const kind = one(["manual", "group", "project", "project", undefined]), n = one([0, 1, 3, 12]);
      return tab("T" + i, {kind, ...(kind === "group" ? {rule: one(["Release", "Infra", "Ungrouped"])} : kind === "project" ? {rule: one(DIRS.slice(0, 5)) + one(["", "/"])} : {}), slots: sl(Array.from({length: n}, (_, j) => one(["%" + j, "@web:" + j]))), ...(rnd(4) ? {} : {hidden: ["%1", "%2"]}), ...(rnd(6) ? {} : {art: 1})}); });
    const s = one([...ss, null]), a = {title: one(["T0", "T1", "Report"]), dir: one(DIRS), ...(rnd(5) ? {} : {tab: one(["t1", "Other"])})}, cur = one(tabs).id;
    const [was, is] = ctxs.map(p => { p.ctx.D.sessions = p.ctx.D.all = ss; p.ctx.byId = id => ss.find(x => x.id === id);
      return plain([tabs.map(t => [p.tabIds(t, false), p.tabIds(t, true)]), p.newHome(tabs, s, cur), p.artHome(tabs, a, s), tabs.map(t => ss.map(x => p.tabMatch(t, x)))]); });
    assert.deepEqual(is, was, JSON.stringify({tabs, s, a, cur}));
  }
});
test("the page has the rule and the menu's file the entry; the dialog's code comes only when it is chosen, and baton serves it", () => {
  assert.ok(!/page\/fill\.js"\)|What fills this tab…</.test(html)); assert.match(menus, /data-tc="fill">What fills this tab…/); assert.equal(menus.match(/import\("\/page\/fill\.js"\)/g).length, 1);
  assert.match(server, /if u\.path in \([^)]*"\/page\/fill\.js"/); assert.ok(server.slice(server.indexOf("def ui_version")).slice(0, 900).includes(`"page/fill.js"`));
});
