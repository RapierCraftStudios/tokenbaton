// keys.js: the platform's default hold-to-talk key, saved-key precedence, and the hold-to-talk key machine
// (Right ⌘ / Right ⌥ swallowed, ⌘+key or ⌥+key cancels talk and goes through, talk ends on keyup or lost focus).
//   node --test tests/voice/keys.test.mjs
import {test} from "node:test";
import assert from "node:assert/strict";
import {isApple, isIOS, defaultPtt, settings, stored, holdToTalk} from "../../bin/voice/keys.js";

const MAC_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
const WIN_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
const LINUX_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
const IPAD_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15";

test("platform detection", () => {
  assert.equal(isApple({userAgentData: {platform: "macOS"}, platform: "Linux x86_64", userAgent: LINUX_UA}), true, "userAgentData wins");
  assert.equal(isApple({userAgentData: {platform: "Windows"}, platform: "MacIntel", userAgent: MAC_UA}), false, "userAgentData wins");
  assert.equal(isApple({userAgentData: {platform: "Linux"}}), false);
  assert.equal(isApple({userAgentData: {platform: ""}, platform: "MacIntel", userAgent: MAC_UA}), true, "empty userAgentData platform: fall back");
  assert.equal(isApple({platform: "MacIntel", userAgent: MAC_UA}), true, "Safari on a Mac (no userAgentData)");
  assert.equal(isApple({platform: "MacIntel", userAgent: IPAD_UA, maxTouchPoints: 5}), true, "iPadOS Safari says MacIntel");
  assert.equal(isApple({platform: "iPad", userAgent: "Mozilla/5.0 (iPad; CPU OS 16_0 like Mac OS X)"}), true, "older iPadOS");
  assert.equal(isApple({platform: "", userAgent: MAC_UA}), true, "platform empty: the UA");
  assert.equal(isApple({platform: "Win32", userAgent: WIN_UA}), false);
  assert.equal(isApple({platform: "Linux x86_64", userAgent: LINUX_UA}), false);
  assert.equal(isApple(undefined), false);
  assert.equal(defaultPtt({userAgentData: {platform: "macOS"}}).code, "MetaRight");
  assert.equal(defaultPtt({platform: "MacIntel", userAgent: MAC_UA, maxTouchPoints: 0}).code, "MetaRight", "Safari on a Mac");
  assert.equal(defaultPtt({platform: "Win32", userAgent: WIN_UA}).code, "ControlRight");
  assert.equal(defaultPtt({platform: "Linux x86_64", userAgent: LINUX_UA}).code, "ControlRight");
});

test("iPadOS / iOS: Right ⌥ (holding ⌘ opens the system's shortcut overlay)", () => {
  const IPAD = {platform: "MacIntel", userAgent: IPAD_UA, maxTouchPoints: 5};
  assert.equal(isIOS(IPAD), true, "iPadOS Safari: MacIntel with touch");
  assert.equal(isIOS({platform: "MacIntel", userAgent: MAC_UA, maxTouchPoints: 0}), false, "a Mac");
  assert.equal(isIOS({platform: "iPad", userAgent: "Mozilla/5.0 (iPad; CPU OS 16_0 like Mac OS X)"}), true, "older iPadOS");
  assert.equal(isIOS({platform: "iPhone", userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)"}), true, "iPhone");
  assert.equal(isIOS({platform: "", userAgent: "Mozilla/5.0 (iPad; CPU OS 18_0 like Mac OS X)"}), true, "the UA");
  assert.equal(isIOS({userAgentData: {platform: "iOS"}}), true);
  assert.equal(isIOS({userAgentData: {platform: "macOS"}, platform: "MacIntel", maxTouchPoints: 5}), false, "userAgentData wins");
  assert.equal(isIOS({platform: "Win32", userAgent: WIN_UA, maxTouchPoints: 10}), false, "a Windows touch screen");
  assert.equal(isIOS(undefined), false);
  assert.equal(defaultPtt(IPAD).code, "AltRight");
  assert.equal(defaultPtt({platform: "iPhone", userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)"}).code, "AltRight");
  // the default follows the platform; a recorded key always wins
  const D0 = {enabled: false};
  assert.equal(settings(D0, null, IPAD).ptt.code, "AltRight");
  assert.equal(settings(D0, {enabled: true, ptt: lone0("ControlRight")}, IPAD).ptt.code, "AltRight", "the old saved default gives way");
  assert.equal(settings(D0, {ptt: lone0("MetaRight"), pttSet: true}, IPAD).ptt.code, "MetaRight", "recorded Right ⌘ stays");
  assert.equal(settings(D0, {ptt: lone0("ControlRight"), pttSet: true}, IPAD).ptt.code, "ControlRight", "recorded Right Ctrl stays");
  assert.equal("ptt" in stored(settings(D0, {}, IPAD)), false, "the iPad default is never written");
  assert.equal(S_roundTrip(stored(settings(D0, {enabled: true}, IPAD)), {userAgentData: {platform: "macOS"}}).ptt.code, "MetaRight", "carried to a Mac: Right ⌘");
});
const lone0 = code => ({code, alt: false, shift: false, ctrl: false, meta: false});

const MAC = {userAgentData: {platform: "macOS"}}, LIN = {platform: "Linux x86_64", userAgent: LINUX_UA};
const D = {enabled: false, toggle: {code: "KeyV", alt: true, shift: true, ctrl: false, meta: false}};
const lone = code => ({code, alt: false, shift: false, ctrl: false, meta: false});

test("saved-key precedence", () => {
  assert.equal(settings(D, null, MAC).ptt.code, "MetaRight", "nothing saved, Mac");
  assert.equal(settings(D, {}, LIN).ptt.code, "ControlRight", "nothing saved, Linux");
  // saved before pttSet: every save wrote the then-default Right Ctrl, which is not a choice
  assert.equal(settings(D, {enabled: true, ptt: lone("ControlRight")}, MAC).ptt.code, "MetaRight");
  assert.equal(settings(D, {enabled: true, ptt: lone("ControlRight")}, LIN).ptt.code, "ControlRight");
  // any other saved key was recorded: it stays, on every platform
  for (const nav of [MAC, LIN]) {
    const s = settings(D, {ptt: lone("AltRight")}, nav);
    assert.equal(s.ptt.code, "AltRight"); assert.equal(s.pttSet, true);
    assert.deepEqual(settings(D, {ptt: {code: "F8", alt: false, shift: false, ctrl: true, meta: false}}, nav).ptt.code, "F8");
  }
  // recorded with pttSet: even Right Ctrl on a Mac stays
  assert.equal(settings(D, {ptt: lone("ControlRight"), pttSet: true}, MAC).ptt.code, "ControlRight");
  assert.equal(settings(D, {ptt: lone("MetaRight"), pttSet: true}, LIN).ptt.code, "MetaRight");
  // other saved settings are kept
  assert.equal(settings(D, {enabled: true}, MAC).enabled, true);
  // stored(): the default key is never written, a recorded one is
  const s = settings(D, {enabled: true}, MAC);
  assert.equal("ptt" in stored(s), false);
  s.ptt = lone("AltRight"); s.pttSet = true;
  assert.deepEqual(stored(s).ptt, lone("AltRight"));
  assert.equal(S_roundTrip(stored(settings(D, {enabled: true}, MAC)), LIN).ptt.code, "ControlRight", "a profile carried to Linux follows Linux");
});
const S_roundTrip = (saved, nav) => settings(D, JSON.parse(JSON.stringify(saved)), nav);

// a fake clock and fake key events
function rig(code = "MetaRight") {
  let now = 0, timers = [], rec = "";
  const log = [];
  const set = (f, ms) => { const t = {at: now + ms, f}; timers.push(t); return t; };
  const clear = t => { timers = timers.filter(x => x !== t); };
  const tick = ms => { now += ms; for (const t of timers.filter(t => t.at <= now)) { clear(t); t.f(); } };
  const m = holdToTalk({key: () => lone(code), mode: () => rec, set, clear,
    start: mode => { rec = mode; log.push("start"); }, stop: () => { rec = ""; log.push("stop"); }, cancel: () => { rec = ""; log.push("cancel"); }});
  const ev = (c, o = {}) => ({code: c, key: o.key || c, metaKey: !!o.meta, ctrlKey: !!o.ctrl, altKey: !!o.alt, repeat: !!o.repeat, eaten: false,
    preventDefault() { this.eaten = true; }, stopImmediatePropagation() { this.stopped = true; }});
  return {m, log, tick, ev, rec: () => rec, setRec: r => { rec = r; }};
}

test("Right ⌘ held alone: talk after 200 ms, ends on its keyup; both swallowed", () => {
  const r = rig();
  const d = r.ev("MetaRight", {meta: true});
  assert.equal(r.m.keydown(d), true);
  assert.ok(d.eaten && d.stopped, "keydown swallowed");
  r.tick(199); assert.deepEqual(r.log, []);
  r.tick(1); assert.deepEqual(r.log, ["start"]);
  const rep = r.ev("MetaRight", {meta: true, repeat: true}); r.m.keydown(rep); assert.ok(rep.eaten, "repeat swallowed too");
  const u = r.ev("MetaRight");
  assert.equal(r.m.keyup(u), true);
  assert.ok(u.eaten && u.stopped, "keyup swallowed");
  assert.deepEqual(r.log, ["start", "stop"]);
  assert.equal(r.m.held, false);
});

test("⌘ + key before talk starts: no talk, the shortcut goes through", () => {
  const r = rig();
  r.m.keydown(r.ev("MetaRight", {meta: true})); r.tick(50);
  const c = r.ev("KeyC", {meta: true});
  assert.equal(r.m.keydown(c), false);
  assert.equal(c.eaten, false, "⌘C not touched");
  r.tick(500); assert.deepEqual(r.log, [], "never starts");
  // macOS: no keyup for C while ⌘ is held; the ⌘ keyup still ends it cleanly
  const u = r.ev("MetaRight"); r.m.keyup(u); assert.ok(u.eaten);
  assert.deepEqual(r.log, []); assert.equal(r.m.held, false);
});

test("⌘ + key while talking: talk cancelled (nothing kept), the shortcut goes through", () => {
  const r = rig();
  r.m.keydown(r.ev("MetaRight", {meta: true})); r.tick(300);
  assert.deepEqual(r.log, ["start"]);
  const x = r.ev("KeyX", {meta: true});
  assert.equal(r.m.keydown(x), false); assert.equal(x.eaten, false);
  assert.deepEqual(r.log, ["start", "cancel"]);
  r.m.keydown(r.ev("KeyV", {meta: true}));               // a second shortcut in the same hold: nothing more
  r.tick(1000); r.m.keyup(r.ev("MetaRight"));
  assert.deepEqual(r.log, ["start", "cancel"], "no stop, no restart");
});

test("talk always ends: blur / hidden page (lost), a missed ⌘ keyup", () => {
  const r = rig();
  r.m.keydown(r.ev("MetaRight", {meta: true})); r.tick(50); r.m.lost(); r.tick(500);
  assert.deepEqual(r.log, [], "lost before the 200 ms: never starts");
  r.m.keydown(r.ev("MetaRight", {meta: true})); r.tick(300);
  assert.deepEqual(r.log, ["start"], "after lost(), a new hold works");
  // the ⌘ keyup went missing: the next key without metaKey says ⌘ is up
  const a = r.ev("KeyA");
  assert.equal(r.m.keydown(a), false); assert.equal(a.eaten, false);
  assert.deepEqual(r.log, ["start", "stop"]); assert.equal(r.m.held, false);
  // a ⌘ keyup with nothing held is still swallowed and harmless
  const u = r.ev("MetaRight"); r.m.keyup(u); assert.ok(u.eaten); assert.deepEqual(r.log, ["start", "stop"]);
});

test("⌘ while something else is recording (toggle): swallowed, does not stop it", () => {
  const r = rig(); r.setRec("toggle");
  const d = r.ev("MetaRight", {meta: true}); r.m.keydown(d); r.tick(300);
  r.m.keyup(r.ev("MetaRight"));
  assert.ok(d.eaten); assert.deepEqual(r.log, []); assert.equal(r.rec(), "toggle");
});

test("Right ⌥ (iPad) held alone: talk after 200 ms, ends on its keyup; keydown, repeats and keyup swallowed", () => {
  const r = rig("AltRight");
  const d = r.ev("AltRight", {alt: true});
  assert.equal(r.m.keydown(d), true); assert.ok(d.eaten && d.stopped, "keydown swallowed: no special character, no menu");
  r.tick(199); assert.deepEqual(r.log, []);
  r.tick(1); assert.deepEqual(r.log, ["start"]);
  const rep = r.ev("AltRight", {alt: true, repeat: true}); r.m.keydown(rep); assert.ok(rep.eaten, "repeat swallowed");
  const u = r.ev("AltRight"); assert.equal(r.m.keyup(u), true); assert.ok(u.eaten && u.stopped, "keyup swallowed");
  assert.deepEqual(r.log, ["start", "stop"]); assert.equal(r.m.held, false);
});

test("Right ⌥ + another key: talk cancelled and the key goes through; before 200 ms no talk at all", () => {
  const r = rig("AltRight");
  r.m.keydown(r.ev("AltRight", {alt: true})); r.tick(300);
  const a = r.ev("KeyA", {alt: true});
  assert.equal(r.m.keydown(a), false); assert.equal(a.eaten, false, "⌥A goes through");
  assert.deepEqual(r.log, ["start", "cancel"]);
  r.m.keyup(r.ev("KeyA", {alt: true})); r.tick(1000); r.m.keyup(r.ev("AltRight"));
  assert.deepEqual(r.log, ["start", "cancel"], "no stop, no restart");
  // quick ⌥1 (a baton shortcut): never starts
  r.m.keydown(r.ev("AltRight", {alt: true})); r.tick(50);
  const one = r.ev("Digit1", {alt: true}); r.m.keydown(one); assert.equal(one.eaten, false);
  r.tick(500); r.m.keyup(r.ev("AltRight"));
  assert.deepEqual(r.log, ["start", "cancel"]); assert.equal(r.m.held, false);
});

test("Right ⌥: blur / hidden page (lost) and a missed keyup end talk", () => {
  const r = rig("AltRight");
  r.m.keydown(r.ev("AltRight", {alt: true})); r.tick(300); r.m.lost();
  assert.equal(r.m.held, false, "lost() lets go (voice.js then stops talk as 'lost')");
  r.setRec("");
  r.m.keydown(r.ev("AltRight", {alt: true})); r.tick(300);
  assert.deepEqual(r.log, ["start", "start"], "a new hold works");
  const b = r.ev("KeyB"); assert.equal(r.m.keydown(b), false); assert.equal(b.eaten, false);
  assert.deepEqual(r.log, ["start", "start", "stop"], "a key without altKey: ⌥ is up");
});

test("Right Ctrl (Windows / Linux) unchanged: not swallowed, Ctrl+W before 200 ms means no talk", () => {
  const r = rig("ControlRight");
  const d = r.ev("ControlRight", {ctrl: true}); r.m.keydown(d);
  assert.equal(d.eaten, false, "Ctrl keydown not swallowed");
  const w = r.ev("KeyW", {ctrl: true}); r.m.keydown(w); assert.equal(w.eaten, false);
  r.tick(500); assert.deepEqual(r.log, []);
  const u = r.ev("ControlRight"); r.m.keyup(u); assert.equal(u.eaten, false);
  r.m.keydown(r.ev("ControlRight", {ctrl: true})); r.tick(200); r.m.keyup(r.ev("ControlRight"));
  assert.deepEqual(r.log, ["start", "stop"]);
});

test("a non-modifier key (F8): starts at once and is swallowed", () => {
  const r = rig("F8");
  const d = r.ev("F8"); r.m.keydown(d); r.tick(0);
  assert.ok(d.eaten); assert.deepEqual(r.log, ["start"]);
  r.m.keyup(r.ev("F8")); assert.deepEqual(r.log, ["start", "stop"]);
});
