// Unit checks of the narrow tile header, read from bin/tokenbaton-board-web.html (no browser): what a narrow tile drops, that
// it never applies on a phone, and that menu() offers "Open as chat" exactly when the tile's own chat button is hidden.
//   node --test tests/tilenames/static.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import vm from "node:vm";
const html = readFileSync(new URL("../../bin/tokenbaton-board-web.html", import.meta.url), "utf8");
const between = (a, b) => { const i = html.indexOf(a), j = html.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return html.slice(i, j); };

test("a tile drops the state word and typing badge under 528 px, chat and pop-out under 360 px, the project icon under 264 px, and nothing else", () => {
  const m = [...html.matchAll(/@container tilehead \(max-width:([\d.]+)px\)\{([^{}]+)\{display:none\}/g)].map(x => [x[1], x[2].split(",")]);
  assert.deepEqual(m, [["511.9", [".panel.tile .tl .ms", ".panel.tile .tl .typ"]], ["343.9", ['.panel.tile .ph [data-act="chat"]', ".panel.tile .ph .popb"]], ["247.9", [".panel.tile .tl .picw"]]]);
});
test("only above the phone width is a tile's header a container", () => {
  assert.equal(html.split("tilehead/inline-size").length, 2);
  assert.match(html, /@media \(min-width:821px\)\{\.panel\.tile \.ph\{container:tilehead\/inline-size\}\}/);
});

// menu() itself, with stand-ins for the page around it
function open(chat, POP = null) {
  const calls = [], src = between("function openAs(", "function confirmClose(");
  let out = "", click;
  const p = {}, s = {id: "%1", label: "a", title: "a", cwd: "~", tmux: "main", loc: "1.0", group: "", tags: []};
  const ctx = {D: {clients: [], groups: [], tags: []}, POP, ICON: {chat: "<svg/>"}, esc: String, nm: x => x.label, dl: () => "",
    $: (sel, at) => at === p ? (chat === null ? null : {offsetWidth: chat ? 24 : 0}) : {focus() {}, value: ""},
    overlay: (h, c, f) => { out = h; click = f; }, closeOv: () => calls.push("closeOv"), phone: () => false, W: () => ({focus: 3}),
    setMode: m => calls.push("mode " + m), place: (id, i) => calls.push(`place ${id} ${i}`), popRect: x => x === p ? {x: 7} : {},
    popOut: (v, r) => calls.push(`pop ${v} ${r.x}`), toast: m => calls.push("toast " + m)};
  vm.runInNewContext(src + "\n;globalThis.run = menu", ctx);
  ctx.run(s, p);
  return {out, calls, press: id => click({target: {closest: () => ({id, dataset: {}})}})};
}
test("the chat button hidden: the menu has chat and pop-out, and both do what the buttons did", async () => {
  const a = open(false);
  assert.match(a.out, /id="mchat"/); assert.match(a.out, /id="mpop"/);
  await a.press("mchat"); assert.deepEqual(a.calls, ["closeOv", "mode inbox", "place %1 3"]);
  const b = open(false); await b.press("mpop"); assert.deepEqual(b.calls, ["closeOv", "pop session:%1 7"]);
});
test("the chat button shown (a wide tile, a phone) or absent (a chat panel): the menu is as it was", () => {
  for (const c of [true, null]) { const {out} = open(c); assert.doesNotMatch(out, /mchat/); assert.match(out, /id="mpop"/); }
});
