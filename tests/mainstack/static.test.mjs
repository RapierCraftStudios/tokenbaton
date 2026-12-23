// The "Main + list" setting, read from the page and bin/page/mainlist.js (no browser):   node --test tests/mainstack/static.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
const read = f => readFileSync(new URL("../../bin/" + f, import.meta.url), "utf8");
const html = read("tokenbaton-board-web.html"), js = read("page/mainlist.js"), menus = read("page/menus.js"), server = read("tokenbaton-board-web");

test("the page holds only a loader that asks for the code when the setting is on; the switch comes with the menus (bin/page/menus.js)", () => {
  const lines = html.split("\n").filter(l => /mainlist/i.test(l));
  assert.equal(lines.length, 2, lines.join("\n"));
  assert.match(lines[0], /if \(k === "mainlist"\) return;/);
  assert.match(lines[1], /^if \(LS\("baton\.mainlist"\)\) menusJs\(\)\.then\(m => m\.mainList\(\)/);
  assert.match(menus, /data-hm="mainlist" role="menuitemcheckbox" aria-checked="false".*<small>off<\/small>/);
  assert.match(menus, /^export const mainList = \(\) => import\("\/page\/mainlist\.js"\)/m);
  assert.match(menus, /\$\('\[data-hm="mainlist"\]'\)\.addEventListener\("click", \(\) => mainList\(\)\.then\(m => m\?\.toggle\(\)\)\);/);
  assert.ok(!/\bmlist\b|data-lay="main"/.test(html), "none of the layout is in the page");
});
test("the switch is in the menu's Layout section, which a phone doesn't show", () => {
  assert.ok(html.includes(`<div class="hmsec hmlay">`) && menus.includes('$("#hmenu .hmlay").insertAdjacentHTML("beforeend", `<button class="hmi" data-hm="mainlist"'));
  assert.match(html, /@media \(max-width:820px\)\{\.hmenu \.hmlay\{display:none!important\}/);
});
test("off is the default, and everything the file wraps is a function the page declares", () => {
  assert.match(js, /let on = LS\(KEY, false\) === true/);
  const names = js.match(/const page = \{([^}]+)\}/)[1].split(",").map(s => s.trim());
  assert.equal(names.length, 9);
  for (const n of names) assert.match(html, new RegExp(`^function ${n}\\(`, "m"), n);
  for (const [, n] of js.matchAll(/^(\w+) = /gm)) assert.ok(names.includes(n), n + " is replaced but not kept");
});
test("baton serves the file, and a change to it counts as a new version", () => {
  assert.match(server, /if u\.path in \("\/page\/usage\.js", "\/page\/mainlist\.js"[^)]*\):/);
  assert.ok(server.slice(server.indexOf("def ui_version")).slice(0, 700).includes(`"page/mainlist.js"`));
});
