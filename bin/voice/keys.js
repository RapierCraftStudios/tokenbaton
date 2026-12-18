// baton voice: which key is hold-to-talk by default, and the hold-to-talk key itself. No DOM here, so node can test it
// (tests/voice/keys.test.mjs). voice.js wires it to the window's key events.

// macOS, and iPadOS (iPhone too) with a hardware keyboard: Right ⌘ is the hold-to-talk key there; Right Ctrl elsewhere.
// iPadOS Safari says it is a Mac ("MacIntel"), so that case needs nothing of its own.
export function isApple(nav = globalThis.navigator) {
  if (!nav) return false;
  const p = nav.userAgentData?.platform;
  if (p) return /^(macOS|iOS|iPadOS)$/i.test(p);
  return /^(Mac|iPhone|iPad|iPod)/.test(nav.platform || "") || /\b(Macintosh|Mac OS X|iPhone|iPad|iPod)\b/.test(nav.userAgent || "");
}

const lone = code => ({code, alt: false, shift: false, ctrl: false, meta: false});
export const defaultPtt = (nav = globalThis.navigator) => lone(isApple(nav) ? "MetaRight" : "ControlRight");

// Settings: the saved ones over the defaults. A hold-to-talk key the user recorded (pttSet) always wins. Before pttSet
// existed every save wrote the then-default Right Ctrl along with whatever was changed, so a saved lone Right Ctrl
// without pttSet is that old default, not a choice: it gives way to this platform's default. Any other saved key was
// recorded (the only way to get one), so it stays.
export function settings(defaults, saved, nav = globalThis.navigator) {
  const s = Object.assign({}, defaults, {ptt: defaultPtt(nav)}, saved || {});
  if (!s.pttSet) {
    const p = saved?.ptt;
    const oldDefault = !p || (p.code === "ControlRight" && !p.alt && !p.shift && !p.ctrl && !p.meta);
    if (oldDefault) s.ptt = defaultPtt(nav); else s.pttSet = true;
  }
  return s;
}
// what is stored: the hold-to-talk key only once the user picked one, so the default keeps following the platform
export function stored(s) { const o = Object.assign({}, s); if (!o.pttSet) delete o.ptt; return o; }

const MOD = /^(Control|Alt|Shift|Meta)/;
export const isModifier = code => MOD.test(code);
const eat = e => { e.preventDefault(); e.stopImmediatePropagation(); };

// The hold-to-talk key. A modifier must be held alone for 200 ms (Ctrl+W, ⌘C... still work); any other key starts at once.
// ⌘ as the key: its own keydown and keyup are swallowed, so the page never sees half a ⌘ press (a stuck modifier) and the
// browser never reads it as the start of a shortcut. Another key while it is held is a real shortcut: talk is cancelled
// (nothing kept) and that key goes through untouched. Talk ends on the key's keyup; macOS sends no keyup for other keys
// while ⌘ is held, so nothing here waits for one. A ⌘ keyup that never comes (focus lost) is lost(); a later key event
// without metaKey also says ⌘ is up.
//   key(): the hold-to-talk key ({code...}); mode(): what is recording ("ptt", "toggle", "hold"..., "" for nothing)
export function holdToTalk({key, mode, start, stop, cancel, set = setTimeout, clear = clearTimeout, delay = 200}) {
  let down = false, combo = false, timer = null;
  const reset = () => { clear(timer); timer = null; down = false; combo = false; };
  const meta = () => /^Meta/.test(key().code);
  function release() { const talking = mode() === "ptt"; reset(); if (talking) stop(); }
  return {
    get held() { return down; },
    keydown(e) {                                  // true: the event was the hold-to-talk key
      const k = key();
      if (e.code === k.code) {
        if (meta()) eat(e);
        if (e.repeat || down) return true;
        if (!mode()) {
          down = true; combo = false; clear(timer);
          timer = set(() => { timer = null; if (down && !combo && !mode()) start("ptt"); }, isModifier(k.code) ? delay : 0);
          if (!isModifier(k.code)) eat(e);
        }
        return true;
      }
      if (!down) return false;
      if (meta()) {
        if (!e.metaKey) { release(); return false; }        // ⌘'s keyup went missing: it is up
        clear(timer); timer = null; combo = true;
        if (mode() === "ptt") cancel();                     // ⌘ + a key: a shortcut, not talk; the key goes through
      } else if (!mode()) { reset(); }                      // a combination (Ctrl+W...) before talk started: not talking
      return false;
    },
    keyup(e) {
      if (e.code !== key().code) return false;
      if (meta()) eat(e);
      if (down || mode() === "ptt") release();
      return true;
    },
    lost: reset,
  };
}
