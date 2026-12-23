// The "Main + list" setting, read from the page and bin/page/mainlist.js (no browser):   node --test tests/mainstack/static.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
const read = f => readFileSync(new URL("../../bin/" + f, import.meta.url), "utf8");
const html = read("tokenbaton-board-web.html"), js = read("page/mainlist.js"), server = read("tokenbaton-board-web");

test("the page holds only the switch and a loader that asks for the code when the setting is on", () => {
  const lines = html.split("\n").filter(l => /mainlist/i.test(l));
  assert.equal(lines.length, 4, lines.join("\n"));
  assert.match(lines[0], /data-hm="mainlist" role="menuitemcheckbox" aria-checked="false".*<small>off<\/small>/);
  assert.match(lines[1], /if \(k === "mainlist"\) return mainList\(\)\.then\(m => m\?\.toggle\(\)\)/);
  assert.match(lines[2], /^const mainList = \(\) => import\("\/page\/mainlist\.js"\)/);
  assert.equal(lines[3], `if (LS("baton.mainlist")) mainList();`);
  assert.ok(!/\bmlist\b|data-lay="main"/.test(html), "none of the layout is in the page");
});
test("the switch is in the menu's Layout section, which a phone doesn't show", () => {
  const sec = html.slice(html.indexOf(`<div class="hmsec hmlay">`), html.indexOf(`<div class="hmsec hmfs">`));
  assert.ok(sec.includes(`data-hm="mainlist"`));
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
