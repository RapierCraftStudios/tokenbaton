// Unit test of where a session that just started goes (newHome in bin/tokenbaton-board-web.html), and of the
// copilot's tab remove card (cop_card in bin/tokenbaton-board-web). No browser, no baton:  node tests/tabs/placement.mjs
import {readFileSync} from "node:fs";
import {execFileSync} from "node:child_process";
import {dirname, join} from "node:path";
import {fileURLToPath} from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const html = readFileSync(join(ROOT, "bin/tokenbaton-board-web.html"), "utf8");
const grab = re => { const m = html.match(re); if (!m) throw new Error("not found in the page: " + re); return m[0]; };
const src = [
  grab(/const MAX_TILES = \d+;/),
  grab(/const isPt = [^\n]+/),
  grab(/const inProj = [^\n]+/),
  grab(/const tabMatch = [^\n]+\n[^\n]+/), grab(/function tabRule\([\s\S]*?\n}\n/),
  grab(/const artTab = [^\n]+/),
  grab(/const tabFits = [^\n]+/),
  grab(/function roomTab\([\s\S]*?\n}\n/),
  grab(/const fullNote = [^\n]+/),
  grab(/const fullSaid = [^\n]+/),
  grab(/function moveToTab\([\s\S]*?\n}\n/),
  grab(/function artHome\([\s\S]*?\n}\n/),
  grab(/function newHome\([\s\S]*?\n}\n/),
].join("\n");
const {newHome, roomTab, moveToTab, fullNote, fullSaid, artHome, artTab, inProj, tabMatch} = new Function("ws", src + "\nreturn {newHome, roomTab, moveToTab, fullNote, fullSaid, artHome, artTab, inProj, tabMatch};")({tabs: [1, 2]});
const MAX_TILES_V = () => +grab(/const MAX_TILES = (\d+);/).match(/\d+/)[0];

let fails = 0;
const check = (name, cond, info) => { if (!cond) fails++; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${!cond && info !== undefined ? "  · " + JSON.stringify(info) : ""}`); };
const sl = (...ids) => ids.map(id => ({pin: id, cur: id}));
const tab = (id, o = {}) => ({id, name: id, kind: "manual", layout: "auto", slots: [], ...o});
const S = (cwd, group = "Ungrouped") => ({id: "%9", cwd, group});

const review = tab("review", {art: 1, slots: sl("@web:x", "%1")});
const tb = tab("tb", {kind: "project", rule: "~/Projects/tokenbaton"});
const projects = tab("projects", {kind: "project", rule: "~/Projects"});
const infra = tab("infra", {kind: "group", rule: "Infra"});
const main = tab("main", {slots: sl("%2")});
const onlyPanels = tab("pages", {slots: sl("@sketch:a")});
const board = tab("board", {board: 1, slots: sl("@sketch:b", "%3")});

// a card that opens something in a full tab: a new tab next to it, used again until it is full too (2026-12-22, audit #13)
{
  const fill = (n, p = "%") => sl(...Array.from({length: n}, (_, i) => p + (100 + i)));
  const N = MAX_TILES_V(), A = tab("AlterLab", {kind: "project", rule: "~/a", slots: fill(N)}), B = tab("B", {slots: fill(N - 1)}), T = [B, A, tab("Z")];
  const mk = (name, x) => { const t = tab("t" + T.length, {name, ...x}); T.push(t); return t; }, names = () => T.map(t => t.name).join();
  check("a tab with room takes it", roomTab(T, B, "@web:n", mk) === B && T.length === 3);
  check("a full one that holds it already keeps it", roomTab(T, A, "%100", mk) === A && T.length === 3);
  const o = roomTab(T, A, "@web:n", mk);
  check("a full tab: a new manual tab, right after it", o.name === "AlterLab 2" && o.kind === "manual" && names() === "B,AlterLab,AlterLab 2,Z", names());
  o.slots = sl("@web:n");
  check("the next one goes to that tab, no third", roomTab(T, A, "@web:m", mk) === o && roomTab(T, A, "@web:n", mk) === o && T.length === 4, names());
  o.slots = [...sl("@web:n"), ...fill(N - 1)]; T[0].name = "alterlab 3";
  const o2 = roomTab(T, A, "@web:m", mk);
  check("that one full too: another after it, never a name in use", o2.name === "AlterLab 4" && names() === "alterlab 3,AlterLab,AlterLab 2,AlterLab 4,Z", names());
  check("…and what the first already shows stays there", roomTab(T, A, "@web:n", mk) === o);
  check("a tab in a fixed layout replaces a tile, as before", (t => roomTab(T, t, "%1", mk) === t)(tab("G", {layout: "2x2", slots: fill(N)})));
  const say = "moved" + fullNote({name: "Main"}, {name: "Main 2"}, 1, "to"), had = "opened" + fullNote({name: "Main"}, {name: "Main 2"}, 2);
  check("the card says where it went and why", say === "moved to a new tab Main 2: Main is full" && had === "opened in tab Main 2: Main is full", [say, had]);
  check("…its label too, without what else the card noted", fullSaid(say) === say && fullSaid(had + " (it had changed: was working, now idle)") === had);
  check("…any other result keeps its short word", !fullSaid("moved") && !fullSaid("opened in tab Main") && !fullSaid("sent"));
  // a "move to tab" card: the same, and the session leaves its other manual tabs only
  const P = t => t.slots.map(x => x.pin), F = tab("Main", {slots: fill(N)}), Src = tab("Src", {slots: sl("%1", "%2")}), Pj = tab("Pj", {kind: "project", slots: sl("%1")}), R = tab("Room");
  T.splice(0, T.length, F, Src, Pj, R);
  check("move into a tab with room: that tab, out of the old one", moveToTab(T, R, "%1", mk) === R && P(R).join() === "%1" && P(Src).join() === "%2" && T.length === 4);
  check("…a project tab keeps showing it", P(Pj).join() === "%1");
  const m = moveToTab(T, F, "%1", mk);
  check("move into a full tab: a new one next to it takes it", m.name === "Main 2" && names() === "Main,Main 2,Src,Pj,Room" && P(m).join() === "%1" && !P(R).length && F.slots.length === N, names());
  check("the next move there goes to the same tab", moveToTab(T, F, "%2", mk) === m && P(m).join() === "%1,%2" && !P(Src).length && T.length === 5, names());
  check("one the full tab already holds stays, out of the other", (m.slots.push({pin: "%100"}), moveToTab(T, F, "%100", mk) === F) && F.slots.length === N && P(m).join() === "%1,%2", P(m));
}

// the owner's case: a manual artifact tab on screen, a project tab whose rule takes the session
let h = newHome([review, tb, main], S("~/Projects/tokenbaton"), "review");
check("a project tab that takes it gets it, not the artifact tab on screen", h.smart && h.tab === tb, h.tab?.id);
h = newHome([main, tb], S("~/Projects/tokenbaton/sub"), "main");
check("a matching project tab wins over a normal manual tab on screen too (only there)", h.smart && h.tab === tb, h.tab?.id);
h = newHome([projects, tb, main], S("~/Projects/tokenbaton"), "main");
check("of two matching project tabs, the most specific folder", h.tab === tb, h.tab?.id);
h = newHome([projects, tb], S("~/Projects/tokenbaton"), "projects");
check("a matching tab already on screen stays", h.tab === projects, h.tab?.id);
h = newHome([infra, tb], S("~/Projects/tokenbaton", "Infra"), "review");
check("a project tab before a group tab", h.tab === tb, h.tab?.id);
h = newHome([review, infra, main], S("~/x", "Infra"), "review");
check("a group tab whose group it is", h.smart && h.tab === infra, h.tab?.id);
h = newHome([tb, main], S("~/Projects/tokenbaton-live"), "main");
check("a folder that only shares a prefix is no match", !h.smart && h.tab === main, h.tab?.id);

// a project's worktree folder <rule>-wt/ is part of the project (2026-12-14: AlterLab next-release lanes in
// ~/Projects/AlterLab-wt/... showed outside the AlterLab tab), on folder boundaries only
const al = tab("AlterLab", {kind: "project", rule: "~/Projects/AlterLab"});
h = newHome([al, main], S("~/Projects/AlterLab-wt/next-release"), "main");
check("a session in the project's worktree folder goes to the project tab", h.smart && h.tab === al, h.tab?.id);
h = newHome([al, main], S("~/Projects/AlterLabFoo"), "main");
check("a sibling folder sharing the prefix is no match", !h.smart && h.tab === main, h.tab?.id);
h = newHome([al, main], S("~/Projects/AlterLabFoo-wt/x"), "main");
check("nor its worktree folder", !h.smart, h.tab?.id);
h = newHome([projects, tb, main], S("~/Projects/tokenbaton-wt/tabs-include-worktrees"), "main");
check("a worktree session: the most specific project tab (tokenbaton over ~/Projects)", h.tab === tb, h.tab?.id);
// the shared project test: the same answers in the page (inProj) and on the server (proj_takes)
const CASES = [
  ["~/Projects/AlterLab", "~/Projects/AlterLab", true], ["~/Projects/AlterLab", "~/Projects/AlterLab/web/src", true],
  ["~/Projects/AlterLab", "~/Projects/AlterLab-wt", true], ["~/Projects/AlterLab", "~/Projects/AlterLab-wt/next-release", true],
  ["~/Projects/AlterLab", "~/Projects/AlterLab-wt/next-release/api", true], ["~/Projects/AlterLab/", "~/Projects/AlterLab-wt/a", true],
  ["~/Projects/AlterLab", "~/Projects/AlterLabFoo", false], ["~/Projects/AlterLab", "~/Projects/AlterLabFoo/x", false],
  ["~/Projects/AlterLab", "~/Projects/AlterLab-wtx", false], ["~/Projects/AlterLab", "~/Projects/AlterLab-wtx/a", false],
  ["~/Projects/AlterLab", "~/Projects/AlterLab-live", false], ["~/Projects/AlterLab", "~/Projects", false],
  ["~/Projects/AlterLab-wt", "~/Projects/AlterLab-wt/a", true], ["~/Projects/AlterLab-wt", "~/Projects/AlterLab", false],
  ["", "~/Projects/AlterLab", false], ["~/Projects/AlterLab", "", false], ["~/Projects", "~/Projects/AlterLab-wt/a", true],
];
for (const [d, c, want] of CASES) check(`inProj(${d}, ${c}) is ${want}`, inProj(d, c) === want);
check("tabMatch uses it", tabMatch(al, S("~/Projects/AlterLab-wt/next-release")) && !tabMatch(al, S("~/Projects/AlterLabFoo")));
const pyc = `
import importlib.machinery as m, importlib.util as u, json, os, sys, tempfile
os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-tabs-unit-")
L = m.SourceFileLoader("bw", ${JSON.stringify(join(ROOT, "bin/tokenbaton-board-web"))}); b = u.module_from_spec(u.spec_from_loader("bw", L)); L.exec_module(b)
print(json.dumps([b.proj_takes(d, c) for d, c, _ in json.loads(sys.argv[1])]))
`;
let pr = null;
try { pr = JSON.parse(execFileSync("python3", ["-c", pyc, JSON.stringify(CASES)], {encoding: "utf8"}).trim().split("\n").pop()); }
catch (e) { check("proj_takes loads", false, String(e).slice(0, 300)); }
if (pr) CASES.forEach(([d, c, want], i) => check(`server proj_takes(${d}, ${c}) is ${want}`, pr[i] === want));
const page = readFileSync(join(ROOT, "bin/tokenbaton-board-web.html"), "utf8");
check("the page has no other project-folder prefix test", !/\.cwd\.startsWith\(/.test(page));

// no rule takes it: today's behaviour, but never an artifact tab
h = newHome([review, main], S("~/elsewhere"), "main");
check("no match: the normal manual tab on screen", !h.smart && h.tab === main, h.tab?.id);
h = newHome([review, tb, main], S("~/elsewhere"), "review");
check("no match, an artifact tab on screen: another normal manual tab", !h.smart && h.tab === main, h.tab?.id);
h = newHome([review, onlyPanels, board, tb], S("~/elsewhere"), "pages");
check("no match and only artifact/smart tabs: none (a new tab is made)", h.tab === null, h.tab?.id);
h = newHome([review, tb, main], S("~/elsewhere"), "tb");
check("no match, a project tab on screen that doesn't take it: a normal manual tab", h.tab === main, h.tab?.id);
const full = tab("full", {slots: sl(...Array.from({length: 12}, (_, i) => "%" + (100 + i)))});
h = newHome([full, main], S("~/elsewhere"), "full");
check("a full tab is skipped", h.tab === main, h.tab?.id);

check("art flag → artifact tab", artTab(review));
check("the Board → artifact tab", artTab(board));
check("only panel tiles → artifact tab", artTab(onlyPanels));
check("a manual tab with a session → normal", !artTab(main) && !artTab(tab("empty")));
check("a project tab is never an artifact tab", !artTab(tab("p", {kind: "project", rule: "~/x", slots: sl("@web:y")})));

// where a page a session announced opens (artHome): the tab the line names > a group tab that takes the session > the
// most specific project tab that takes it > a new artifact tab. 2026-12-18: the Website session's pages (folder
// ~/Projects/AlterLab-wt/public-site-redesign, group Website) went to artifact tabs, not the Website group tab.
{
  const manualPass = tab("Alterlab Redesign manual pass", {art: 1, slots: sl("@web:signup", "%309")});
  const website = tab("Website", {kind: "group", rule: "Website", slots: sl("%309", "%299")});
  const alp = tab("AlterLab", {kind: "project", rule: "~/Projects/AlterLab", slots: sl("%271")});
  const alwt = tab("Redesign wt", {kind: "project", rule: "~/Projects/AlterLab-wt/public-site-redesign"});
  const ss = {id: "%309", cwd: "~/Projects/AlterLab-wt/public-site-redesign", group: "Website"};
  const A = (o = {}) => ({title: "Playground audit", tab: "", dir: "~/Projects/AlterLab-wt/public-site-redesign", pid: "%309", ...o});
  const all = [manualPass, alp, website, main];
  let g = artHome(all, A({tab: "alterlab redesign MANUAL pass"}), ss);
  check("art 1: the tab the line names wins (any case), even over a group tab", g.tab === manualPass, g);
  g = artHome(all, A({tab: "Reports"}), ss);
  check("art 1: a named tab that doesn't exist yet is made with that name", g.tab === null && g.name === "Reports", g);
  g = artHome(all, A(), ss);
  check("art 2: the owner's case: the Website group tab, not the artifact tab or the project tab", g.tab === website, g.tab?.id);
  g = artHome([main, alp, alwt], A(), ss);
  check("art 3: no group tab: the most specific project tab (the worktree's own)", g.tab === alwt, g.tab?.id);
  g = artHome([manualPass, main, alp], A(), ss);
  check("art 3: a project tab takes its <folder>-wt/ worktree session", g.tab === alp, g.tab?.id);
  g = artHome([manualPass, main, alp], A(), null);
  check("art 3: the session gone: the page's own folder still finds the project tab", g.tab === alp, g.tab?.id);
  g = artHome([website, main], A(), null);
  check("art 2: the session gone: its group is unknown, no group tab", g.tab === null, g.tab?.id);
  g = artHome([manualPass, main, tab("Other", {kind: "group", rule: "Other"}), tab("x", {kind: "project", rule: "~/Projects/AlterLabFoo"})], A(), ss);
  check("art 4: nothing takes it: a new artifact tab named after the page, never the tab on screen", g.tab === null && g.name === "Playground audit", g);
  const own = tab("Playground audit", {art: 1, slots: sl("@web:old")});
  g = artHome([manualPass, own], A(), ss);
  check("art 4: an artifact tab of that name already there is reused", g.tab === own, g.tab?.id);
  const longT = "Run live hand-off and plan finder";
  const ownLong = tab(longT.slice(0, 32), {art: 1, slots: sl("@web:old2")});
  g = artHome([ownLong], A({title: longT}), ss);
  check("art 4: also when its name was cut at 32 characters", g.tab === ownLong, g.tab?.id);
  g = artHome([tab("Playground audit", {slots: sl("%5")})], A(), ss);
  check("art 4: a normal manual tab of that name is not taken", g.tab === null, g.tab?.id);
  const fullW = tab("Website", {kind: "group", rule: "Website", slots: sl(...Array.from({length: 12}, (_, i) => "%" + (200 + i)))});
  g = artHome([fullW, alp], A(), ss);
  check("a full group tab is skipped for the next step", g.tab === alp, g.tab?.id);
  const page = readFileSync(join(ROOT, "bin/tokenbaton-board-web.html"), "utf8");
  check("artCheck places pages with artHome", /artHome\(ws\.tabs, a, a\.pid \? byId\(a\.pid\) : null\)/.test(page) && !/tab: a\.tab \|\| a\.title/.test(page));
}

// the copilot's card: {"do": "tab", "op": "remove", "id", "tab"}
const py = `
import importlib.machinery as m, importlib.util as u, json, os, tempfile
os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-tabs-unit-")
L = m.SourceFileLoader("bw", ${JSON.stringify(join(ROOT, "bin/tokenbaton-board-web"))}); b = u.module_from_spec(u.spec_from_loader("bw", L)); L.exec_module(b)
live = {"%5": {"id": "%5"}}
out = [b.cop_card(a, live) for a in ({"do": "tab", "op": "remove", "id": "%5", "tab": "review"},
       {"do": "tab", "op": "remove", "id": "%6", "tab": "review"}, {"do": "tab", "op": "remove", "id": "%5"})]
print(json.dumps([{k: c.get(k) for k in ("op", "id", "tab", "invalid")} for c in out]))
`;
let r;
try { r = JSON.parse(execFileSync("python3", ["-c", py], {encoding: "utf8"}).trim().split("\n").pop()); }
catch (e) { r = null; check("cop_card loads", false, String(e).slice(0, 300)); }
if (r) {
  check("a remove card for a live session and a tab is valid", r[0].op === "remove" && r[0].id === "%5" && r[0].tab === "review" && !r[0].invalid, r[0]);
  check("a remove card for a gone session is not", !!r[1].invalid, r[1]);
  check("a remove card without its tab is not", !!r[2].invalid, r[2]);
}
const prompt = readFileSync(join(ROOT, "bin/tokenbaton-board-web"), "utf8");
check("the copilot's system prompt documents the remove op", /"op": "remove", "id": "%54", "tab": "review"\}\s+\(out of a manual tab; the session keeps running/.test(prompt));

// 2026-12-19 (ledger a144): a session no tab took made one empty "Tab N" per tab there was (7 at 19:10:44, 8 at 11:31:16,
// all in one millisecond, two sharing an id): placeNew ran addTab inside ws.tabs.find's callback, once per tab.
{
  const pn = grab(/function placeNew\([\s\S]*?\n}\n/), code = t => t.replace(/\/\/[^\n]*/g, "");
  check("placeNew makes its one tab outside any callback", !/\.(find|filter|some|map|forEach)\([^)]*addTab\(/.test(code(pn)) && /tabById\(addTab\(/.test(pn), pn.slice(0, 400));
  check("no addTab inside an array callback anywhere in the page", !/\.(find|filter|some|every|map|forEach)\(\s*\w+\s*=>[^\n;]*addTab\(/.test(code(html)));
  // run it: the owner's 19:10 layout (project, group and artifact tabs only), a session in ~/Projects no tab takes
  const env = new Function("MAX_TILES", "isPt", "tabMatch", "artTab", "newHome", grab(/function addTab\([\s\S]*?\n}\n/) + "\n" + grab(/const tabById = [^\n]+/) + "\n" + grab(/function freeTabName\(\) [^\n]+/) + "\n" + pn + `
    let made = 0; const ws = {mode: "term", tabs: [], tab: ""}, s = {id: "%358", cwd: "~/Projects", group: "SSB"};
    const byId = () => s, phone = () => false, PEEK = new Set(), saveWs = () => {}, render = () => {}, curTab = () => ws.tabs.find(t => t.id === ws.tab) || ws.tabs[0];
    const tabByName = n => ws.tabs.find(t => t.name.toLowerCase() === String(n).toLowerCase());
    const W = () => curTab(), placed = [];
    function place(id) { const w = W(); w.slots.push({pin: id, cur: id}); placed.push(w.id); }
    return {ws, run: () => placeNew("%358"), placed};`)(MAX_TILES_V(), id => typeof id === "string" && id[0] === "@", tabMatch, artTab, newHome);
  env.ws.tabs = [tab("AlterLab", {kind: "project", rule: "~/Projects/AlterLab"}), tab("Alterlab Redesign manual pass", {art: 1, slots: sl("@web:signup", "%309")}),
    tab("Release", {kind: "group", rule: "Release"}), tab("Website", {kind: "group", rule: "Website"}), tab("ForgeDock", {kind: "project", rule: "~/Projects/forgedock"}),
    tab("RapierCraft", {kind: "project", rule: "~/Projects/RapierCraft"}), tab("tokenbaton", {kind: "project", rule: "~/Projects/tokenbaton"})];
  env.ws.tab = "AlterLab";
  let err = null; try { env.run(); } catch (e) { err = String(e); }
  const made = env.ws.tabs.slice(7);
  check("the 19:10 layout: exactly one new tab", made.length === 1 && !err, {made: made.map(t => t.name), err});
  check("…with the session in it, and on screen", made[0]?.slots.some(sl => sl.pin === "%358") && env.ws.tab === made[0]?.id, made[0]);
  check("…named Tab 8", made[0]?.name === "Tab 8", made[0]?.name);
  env.ws.tabs.push(tab("Tab 9")); env.ws.tabs.splice(7, 1);
  const ids = new Set(); for (let i = 0; i < 50; i++) { env.ws.tab = "AlterLab"; env.ws.tabs = env.ws.tabs.filter(t => t.kind !== "manual" || t.art); env.run(); ids.add(env.ws.tab); }
  check("tab ids made in the same millisecond differ", ids.size === 50, ids.size);
}
// empty manual tabs go by themselves: tabGcPick
{
  const src2 = [grab(/const TAB_GRACE = \d+;/), grab(/const tabBorn = [^\n]+/), grab(/const tabEmpty = [^\n]+/), grab(/function tabGcPick\([\s\S]*?\n}\n/)].join("\n");
  const {tabGcPick, tabBorn} = new Function(src2 + "\nreturn {tabGcPick, tabBorn};")();
  const NOW = Date.parse("2026-12-19T19:30:00+05:30"), idAt = (ms, x = "") => "t" + ms.toString(36) + x;
  const old = idAt(NOW - 10 * 60000), fresh = idAt(NOW - 5000, "ab");
  check("tabBorn reads the time from a tab id (with or without the 2-letter tail)", tabBorn(old) === NOW - 10 * 60000 && tabBorn(fresh) === NOW - 5000 && tabBorn("t1") === 0);
  const E = (id, o = {}) => ({id, name: id, kind: "manual", layout: "auto", slots: [], ...o});
  const T = [E("tmxo96jg0", {kind: "project", rule: "~/Projects/AlterLab"}), E(idAt(NOW - 9e5, "a1")), E(idAt(NOW - 9e5, "a2"), {slots: sl("%5")}),
    E(idAt(NOW - 9e5, "a3"), {slots: sl("@web:x")}), E(idAt(NOW - 9e5, "a4"), {extra: ["%7"]}), E(idAt(NOW - 9e5, "a5"), {board: 1}),
    E(idAt(NOW - 9e5, "a6")), E(idAt(NOW - 9e5, "a7")), E(fresh), E("t1", {name: "Main"}), E(idAt(NOW - 9e5, "a8"), {layout: "2x2", slots: [{pin: null}, {pin: null}]}),
    E(idAt(NOW - 9e5, "a9"), {kind: "group", rule: "Empty"})];
  const pick = o => tabGcPick(T, {cur: "", shown: new Set(), now: NOW, ...o}).map(t => t.id);
  let d = pick({cur: T[6].id, shown: new Set([T[7].id])});
  check("an empty manual tab goes (and an old one with no time in its id, and an empty fixed layout)", d.includes(T[1].id) && d.includes("t1") && d.includes(T[10].id), d);
  check("never one with a session, a panel tile or a session kept aside", ![T[2], T[3], T[4]].some(t => d.includes(t.id)), d);
  check("never the Board, a project tab or a group tab, even empty", ![T[5], T[0], T[11]].some(t => d.includes(t.id)), d);
  check("never the tab on screen here", !d.includes(T[6].id), d);
  check("never one on screen in another window (popped out, another device)", !d.includes(T[7].id), d);
  check("never one made in the last minute", !d.includes(fresh), d);
  const only = [E(idAt(NOW - 9e5, "b1")), E(idAt(NOW - 9e5, "b2"))];
  d = tabGcPick(only, {cur: "", shown: new Set(), now: NOW}).map(t => t.id);
  check("never the last tab", d.length === 1 && d[0] === only[1].id, d);
}
// the server's on-screen report: X-Baton-On "<window> <tab>,<tab>" → tabson in /api/sessions
{
  const py2 = `
import importlib.machinery as m, importlib.util as u, json, os, tempfile
os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-tabs-unit-")
L = m.SourceFileLoader("bw", ${JSON.stringify(join(ROOT, "bin/tokenbaton-board-web"))}); b = u.module_from_spec(u.spec_from_loader("bw", L)); L.exec_module(b)
r = [b.tabs_on_note("w1 tabc,tabd", 1000), b.tabs_on_note("W1 x", 1000), b.tabs_on_note("w2 ../x,ok", 1000), b.tabs_on_note("w3 ", 1000), b.tabs_on_note("", 1000),
     b.tabs_on_note("w4 t1", 980)]
print(json.dumps({"ok": r, "now": b.tabs_on_public(1010), "later": b.tabs_on_public(1040), "gone": b.tabs_on_public(1100)}))
`;
  let q = null; try { q = JSON.parse(execFileSync("python3", ["-c", py2], {encoding: "utf8"}).trim().split("\n").pop()); } catch (e) { check("tabs_on loads", false, String(e).slice(0, 300)); }
  if (q) {
    check("a window's report is kept; a malformed one is not", JSON.stringify(q.ok) === "[true,false,false,true,false,true]", q.ok);
    check("tabson lists each window's tabs (none: left out)", JSON.stringify(q.now) === JSON.stringify({w1: ["tabc", "tabd"], w4: ["t1"]}), q.now);
    check("a window quiet for 45 s no longer counts", JSON.stringify(q.later) === JSON.stringify({w1: ["tabc", "tabd"]}) && JSON.stringify(q.gone) === "{}", [q.later, q.gone]);
  }
}

console.log(fails ? `\nplacement: ${fails} failed` : "\nplacement: all passed"); process.exit(fails ? 1 : 0);
