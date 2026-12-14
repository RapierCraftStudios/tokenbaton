// Unit tests for the live decision chips (bin/tokenbaton-board-web.html, "live decision chips"): the chip module is cut
// out of the page and run in node with stand-ins for the page's helpers. No browser, no instance.
//   node tests/decchips/unit.mjs
import {readFileSync} from "node:fs";
const page = readFileSync(new URL("../../bin/tokenbaton-board-web.html", import.meta.url), "utf8");
const a = page.indexOf("// ── live decision chips"), b = page.indexOf("function copText(t, live)");
let fail = 0, n = 0;
const check = (name, ok, got) => { n++; if (ok) console.log("ok  ", name); else { fail++; console.log("FAIL", name, got === undefined ? "" : JSON.stringify(got)); } };
check("chip module found in the page", a > 0 && b > a);
const calls = [];
const env = {
  COP: {items: [], open: true, busy: false}, named: x => String(x).replace(/%252\b/g, "per-project copilots"),
  esc: x => String(x).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"),
  api: async u => { calls.push(u); return {refs: env.server(u)}; }, server: () => ({}), copDraw: () => { env.draws++; }, draws: 0,
  decItems: () => [], toast: m => env.toasts.push(m), toasts: [], DEC: {}, WAIT: {}, narrow: () => false, decSheet: () => {}, decDraw: () => {}, copWaitSync: () => {},
  $: () => null, CSS: {escape: x => x}, localStorage: {setItem() {}},
};
const names = Object.keys(env);
const M = new Function(...names, page.slice(a, b) + "\nreturn {DS, dsProtect, dsPre, dsPost, dsCheck, dsFetch, dsChip};")(...names.map(k => env[k]));
const md = t => env.esc(t).replace(/\uE002/g, "");   // the page's md(): escapes; mdTables strips its own \uE002 marks
const render = (t, it, mi = 0) => M.dsPost(md(M.dsPre(env.named(M.dsProtect(t)), it, mi)), it);
const tick = () => new Promise(r => setTimeout(r, 0));

// 1. an explicit reference becomes a chip; named() never touches the %id inside it
let h = render("Press Yes on it [[prompt:%252]] or approve [[c:279e31908d]].", {t: "", at: 1000});
check("explicit references become chips", (h.match(/class="dchip/g) || []).length === 2, h);
check("…the reference survives named() (no session name inside the token)", M.DS.want.has("prompt:%252") && M.DS.want.has("c:279e31908d"), [...M.DS.want]);
check("…an unknown item shows as looking up", /…<\/button>/.test(h));
check("no raw [[ ]] left", !/\[\[/.test(h));

// 2. live: the store's counter moves (dstore on /api/sessions), the statuses are fetched, the chat redraws
env.server = u => ({"c:279e31908d": {id: "c:279e31908d", kind: "card", title: "press 1", status: "pending", line: "pending"},
                    "prompt:%252": {id: "s:%252:1", kind: "prompt", session: "%252", status: "pending", line: "pending"}});
M.dsCheck(5); await tick(); await tick();
check("a store change fetches the chips' statuses once", calls.length === 1 && /\/api\/dec\/refs\?ids=/.test(calls[0]), calls);
check("…and redraws the chat", env.draws === 1);
h = render("Approve [[c:279e31908d]].", {t: "", at: 1000});
check("a pending item: an open chip saying 'pending'", /class="dchip s-open"[^>]*>pending<\/button>/.test(h), h);
env.server = u => ({"c:279e31908d": {id: "c:279e31908d", kind: "card", title: "press 1", status: "executed", decided_by: "owner",
  resolved_at: 1050, line: "approved 07:25 by you · ran: pressed 1"}, "prompt:%252": {id: "s:%252:1", kind: "prompt", session: "%252", status: "executed", resolved_at: 1050, line: "approved 07:25 by you · ran: pressed 1"}});
M.dsCheck(6); await tick(); await tick();
h = render("Approve [[c:279e31908d]].", {t: "", at: 1000});
check("the owner approves it: the same chip now says 'approved 07:25 by you · ran'", /class="dchip s-done"[^>]*>approved 07:25 by you · ran: pressed 1<\/button>/.test(h), h);
check("…after one more fetch and redraw", calls.length === 2 && env.draws === 2);
M.dsCheck(6); await tick();
check("the same counter fetches nothing", calls.length === 2);

// 3. stale wording in an explicit reply: struck through in place
h = render("The Yes card [[c:279e31908d]] is still pending in your tray.", {t: "", at: 1000});
check("'still pending' next to a settled item is struck through", /<del class="dstale" title="no longer true: approved 07:25 by you · ran: pressed 1">(is )?still pending<\/del>/.test(h), h);
h = render("The Yes card [[c:279e31908d]] is still pending.", {t: "", at: 2000});
check("…but not when the reply was written after it settled (nothing stale then)", !/<del/.test(h), h);

// 4. the 07:25:43 reply: no reference at all, about the session its wake named
env.COP.items = [{k: "wake", lines: ["- 07:25 %252 \"per-project copilots\" needs you (prompt or question on screen)"]},
                 {k: "ai", t: "The per-project copilots session is still on the same prompt, and the \"Yes\" card for it is already in your tray.", at: 1043}];
const it = env.COP.items[1];
h = render(it.t, it, 1);
const want = [...M.DS.want];
check("an old reply's session comes from the wake it answers: it asks for the card and the prompt at that time",
  want.includes("card:%252~1043") && want.includes("%252~1043"), want);
env.server = u => ({"card:%252~1043": {id: "c:54ac1a9fe9", kind: "card", title: "press 1", status: "executed", resolved_at: 1050, line: "approved 07:25 by you · ran: pressed 1"},
                    "%252~1043": {id: "s:%252:1", kind: "prompt", session: "%252", status: "executed", resolved_at: 1050, line: "approved 07:25 by you · ran: pressed 1"}});
M.dsCheck(7); await tick(); await tick();
h = render(it.t, it, 1);
check("07:28: 'is still on the same prompt' is struck through, with the live status after it", /<del class="dstale"[^>]*>still on the same prompt<\/del> <button class="dchip s-done"/.test(h), h);
check("…'already in your tray' too", /<del class="dstale"[^>]*>(is |already )?in your tray<\/del>/.test(h) && (h.match(/dchip/g) || []).length === 2, h);
env.server = u => ({"card:%252~1043": {id: "c:54ac1a9fe9", kind: "card", title: "press 1", status: "pending", line: "pending"}, "%252~1043": {id: "s:%252:1", kind: "prompt", status: "pending", line: "pending"}});
M.dsCheck(8); await tick(); await tick();
h = render(it.t, it, 1);
check("while it still waits, the same words stand (nothing struck)", !/<del/.test(h) && !/dchip/.test(h), h);

// 5. plain ids in old replies get a chip once the store knows them; ids it doesn't know stay plain text
M.DS.refs.set("c:aaaaaaaaaa", {id: "c:aaaaaaaaaa", kind: "card", title: "x", status: "superseded", replaced_by: "c:bbbbbbbbbb", line: "superseded 07:29 by c:bbbbbbbbbb"});
h = render("I proposed c:aaaaaaaaaa earlier and c:cccccccccc too.", {t: "", at: 1000});
check("a plain item id the store knows gets its chip (struck: superseded)", /c:aaaaaaaaaa <button class="dchip s-gone"/.test(h), h);
check("an id the store doesn't know stays plain text", /c:cccccccccc too/.test(h) && (h.match(/dchip/g) || []).length === 1, h);

// 6. markup: escaped, one line, no new colours
check("a chip's title is escaped", !/<script/.test(M.dsChip("c:<script>")));
const css = page.match(/\.dchip\{[^}]*\}/)?.[0] || "";
check("chips: square, 1px line, inherit the font", /border-radius:0/.test(css) && /border:1px/.test(css) && /font:inherit/.test(css), css);
check("chips use only existing colour tokens", !/#[0-9a-f]{3,6}|rgb\(|oklch\(/i.test((page.match(/\.dchip[^{]*\{[^}]*\}/g) || []).join("")));
console.log(`\n${n - fail}/${n} passed`);
process.exit(fail ? 1 : 0);
