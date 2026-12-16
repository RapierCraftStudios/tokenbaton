// Unit tests for own-words answers (bin/tokenbaton-board-web.html, "own-words answers"): the matcher that decides
// whether a free-text answer to an ask plainly means one option, the voice-input test, and the confirm block. The
// section is cut out of the page and run in node. No browser, no instance.   node tests/askmatch/unit.mjs
import {readFileSync} from "node:fs";
const page = readFileSync(new URL("../../bin/tokenbaton-board-web.html", import.meta.url), "utf8");
const a = page.indexOf("// ── own-words answers"), b = page.indexOf("// ── end own-words answers");
let fail = 0, n = 0;
const check = (name, ok, got) => { n++; if (ok) console.log("ok  ", name); else { fail++; console.log("FAIL", name, got === undefined ? "" : JSON.stringify(got)); } };
check("own-words section found in the page", a > 0 && b > a);
const esc = x => String(x).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
class InputEvent { constructor(type, o = {}) { this.type = type; Object.assign(this, o); } }
const M = new Function("esc", "InputEvent", page.slice(a, b) + "\nreturn {askMatch, amVoiceInput, aqcNeed, aqcHTML, AQC};")(esc, InputEvent);
const m = (t, o, d, r = -1) => M.askMatch(t, o, d, r);

// the 2026-12-16 case: q89, answered by speech in the free-text box
const Q89 = ["Cut now, subs off", "Wait for the redesign"];
const Q89D = ["release/<id> from develop with subscriptions dark; the redesign follows in a later release",
  "keep this morning's plan: one big release after you sign off the redesigned site"];
const said = "Right? Uh yeah, we can probably cut. uh subs can remain off They will be turned on when the redesign is actually. live together so like it will feel like a bigger update. even though there's like other uh reasons";
check("q89 dictated answer matches 'Cut now, subs off'", m(said, Q89, Q89D, 0)?.oi === 0, m(said, Q89, Q89D, 0));
check("q89 short form 'yeah, we can probably cut, subs can remain off' matches it", m("yeah, we can probably cut, subs can remain off", Q89, Q89D, 0)?.oi === 0);
check("…also with no recommendation", m("yeah, we can probably cut, subs can remain off", Q89, Q89D, -1)?.oi === 0);
check("'let's wait for the redesign' matches the other option", m("let's wait for the redesign", Q89, Q89D, 0)?.oi === 1, m("let's wait for the redesign", Q89, Q89D, 0));
check("'don't cut yet, wait for the redesign' is not 'Cut now'", m("don't cut yet, wait for the redesign", Q89, Q89D, 0)?.oi !== 0);

// unrelated text never matches
for (const t of ["can you check the logs from yesterday's deploy first", "what does the redesign change for the pricing page?",
  "remind me tomorrow morning", "hmm let me think about it", "the build on Legion is failing again, look at that first"])
  check(`unrelated: ${JSON.stringify(t)} → no match`, m(t, Q89, Q89D, 0) === null, m(t, Q89, Q89D, 0));

// other shapes
const Q1 = ["Merge now", "Split the cookie change", "Wait for review"];
check("'yeah merge it' → Merge now", m("yeah merge it", Q1, [], 1)?.oi === 0, m("yeah merge it", Q1, [], 1));
check("'split it out, the cookie change separately' → Split", m("split it out, the cookie change separately", Q1, [], 1)?.oi === 1);
check("'don't merge yet' → not Merge now", m("don't merge yet", Q1, [], 1)?.oi !== 0, m("don't merge yet", Q1, [], 1));
check("a question back ('should we split the cookie change?') → no match", m("should we split the cookie change?", Q1, [], 1) === null);
const YN = ["Yes", "Yes, and don't ask again for gh pr merge", "No"];
check("'yeah go ahead' → Yes", m("yeah go ahead", YN, [], 0)?.oi === 0, m("yeah go ahead", YN, [], 0));
check("'nope' → No", m("nope", YN, [], 0)?.oi === 2, m("nope", YN, [], 0));
check("'yes and don't ask again for gh pr merge' → the second", m("yes and don't ask again for gh pr merge", YN, [], 0)?.oi === 1, m("yes and don't ask again for gh pr merge", YN, [], 0));
const P = ["Profile 2", "Profile 4"];
check("'profile' alone is ambiguous → no match", m("use the profile", P, [], -1) === null, m("use the profile", P, [], -1));
check("subs on vs off: 'cut now with subs on' is not 'Cut now, subs off' over 'Cut now, subs on'",
  m("cut now with subs on", ["Cut now, subs off", "Cut now, subs on"], [], 0)?.oi === 1, m("cut now with subs on", ["Cut now, subs off", "Cut now, subs on"], [], 0));
check("'yeah merge it now, squash first' → 'Merge #12 now' (a number in the label weighs less)", m("yeah merge it now, squash first", ["Merge #12 now", "Hold it"], [], -1)?.oi === 0, m("yeah merge it now, squash first", ["Merge #12 now", "Hold it"], [], -1));
check("'profile 4' → Profile 4", m("profile 4 please", P, [], -1)?.oi === 1, m("profile 4 please", P, [], -1));
check("empty text → no match", m("", Q89, Q89D, 0) === null);

// voice input detection
check("baton's dictation (a plain input event) is voice", M.amVoiceInput({type: "input"}) === true);
check("OS dictation (insertFromDictation) is voice", M.amVoiceInput(new InputEvent("input", {inputType: "insertFromDictation", data: "yes"})));
check("a phone keyboard's speech insert (several words at once) is voice", M.amVoiceInput(new InputEvent("input", {inputType: "insertText", data: "we can probably cut"})));
check("typing a key is not voice", !M.amVoiceInput(new InputEvent("input", {inputType: "insertText", data: "y"})));
check("pasting is not voice", !M.amVoiceInput(new InputEvent("input", {inputType: "insertFromPaste", data: "a b c d e"})));

// the confirm decision and its block
check("a clear match asks to confirm", M.aqcNeed("d:1", "yeah, we can probably cut, subs can remain off", Q89, Q89D, 0, false) && M.AQC["d:1"].oi === 0);
const h = M.aqcHTML("d:1", true);
check("…the block says Run “Cut now, subs off”? with Run and Just send my text", /Run “<b>Cut now, subs off<\/b>”\?/.test(h) && /data-aqc="run"[^>]*>Run</.test(h) && />Just send my text</.test(h), h);
check("…tray buttons carry data-dec=aqc", (h.match(/data-dec="aqc"/g) || []).length === 3);
check("typed text with no match sends at once (no confirm)", !M.aqcNeed("d:2", "remind me tomorrow morning", Q89, Q89D, 0, false) && !M.AQC["d:2"]);
check("dictated text with no match confirms with Send / Edit", M.aqcNeed("d:3", "remind me tomorrow morning", Q89, Q89D, 0, true) && M.AQC["d:3"].oi === -1);
const h3 = M.aqcHTML("d:3");
check("…'Send this as your answer?' with Send and Edit, marked dictated, no Run", /Send this as your answer\?/.test(h3) && />Send</.test(h3) && />Edit</.test(h3) && /dictated/.test(h3) && !/data-aqc="run"/.test(h3), h3);
check("…the text is escaped", M.aqcNeed("d:4", "<b>x</b> remind", Q89, Q89D, 0, true) && !/<b>x<\/b>/.test(M.aqcHTML("d:4")));
console.log(`\n${n - fail}/${n} passed`);
process.exit(fail ? 1 : 0);
