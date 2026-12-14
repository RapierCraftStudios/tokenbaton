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
  grab(/const tabMatch = [^\n]+\n[^\n]+/),
  grab(/const artTab = [^\n]+/),
  grab(/function newHome\([\s\S]*?\n}\n/),
].join("\n");
const {newHome, artTab, inProj, tabMatch} = new Function(src + "\nreturn {newHome, artTab, inProj, tabMatch};")();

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

console.log(fails ? `\nplacement: ${fails} failed` : "\nplacement: all passed"); process.exit(fails ? 1 : 0);
