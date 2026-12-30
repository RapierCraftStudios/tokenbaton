// Parts of the page that come only when they are used: the Work view (bin/page/work.js), a tab's menu and the "Main + list"
// switch (menus.js), owner pairing's banner (owner.js). No browser:   node --test tests/lazy/static.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {gzipSync} from "node:zlib";
import vm from "node:vm";
const read = f => readFileSync(new URL("../../bin/" + f, import.meta.url), "utf8");
const html = read("tokenbaton-board-web.html"), server = read("tokenbaton-board-web");
const names = js => [...js.matchAll(/^(?:export )?(?:async )?(?:function|const|let) (\w+)/gm)].map(m => m[1]);

test("each file parses, is served, and a change to it counts as a new version", () => {
  for (const f of ["work", "menus", "owner", "topics", "flow", "prodact", "choice", "newsession"]) {
    new vm.Script(read(`page/${f}.js`).replace(/^export /gm, ""));
    assert.match(server, new RegExp(`if u\\.path in \\([^)]*"/page/${f}\\.js"`)); assert.ok(server.slice(server.indexOf("def ui_version")).slice(0, 900).includes(`"page/${f}.js"`), f);
  }
});
test("nothing they define is left in the page, declared twice, or used there without asking for the file first", () => {
  for (const f of ["work", "menus", "owner"]) for (const n of names(read(`page/${f}.js`))) {
    if (n === "tabCtx") continue;                                  // the page's own tabCtx imports the menu
    assert.ok(!new RegExp(`^(?:async )?(?:function|const|let) ${n}\\b`, "m").test(html), n + " is declared in the page too");
    const uses = html.split("\n").filter(l => new RegExp(`(?<![\\w.$"-])${n}\\(`).test(l) && !l.trim().startsWith("//"));
    for (const l of uses) assert.match(l, /typeof (loadWork|renderWork) === "function"/, `${n}: ${l.slice(0, 120)}`);
  }
});
test("the page stays small: under 232 KB gzipped (tests/phonecop's 250 KB counts the first load, with the state)", () => {
  const kb = gzipSync(html, {level: 9}).length / 1024; assert.ok(kb < 232, kb.toFixed(1) + " KB");
});
