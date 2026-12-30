// the terminals stay out of the accessibility tree, the controls stay in it (headless Chromium, a TEST baton: tests/freeze/ax.sh)
//   node tests/freeze/ax.mjs <sign-in url>
import {spawn} from "node:child_process"; import {mkdtempSync, readdirSync, rmSync} from "node:fs"; import {tmpdir} from "node:os"; import {join} from "node:path";
const url = process.argv[2]; if (!url || /:(7461|7465|7471)\b/.test(url)) { console.error("a test instance only"); process.exit(2); }
const pw = `${process.env.HOME}/.cache/ms-playwright`, chrome = process.env.CHROME || readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1]).map(d => `${pw}/${d}/chrome-linux64/chrome`)[0];
const prof = mkdtempSync(join(tmpdir(), "baton-ax-")), port = 9300 + Math.floor(Math.random() * 600), sleep = ms => new Promise(r => setTimeout(r, ms));
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-sandbox", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, "--window-size=1880,1000", url], {stdio: "ignore"});
let fails = 0; const ok = (c, m) => { console.log((c ? "ok   " : "FAIL ") + m); if (!c) fails++; };
try {
  let t; for (let i = 0; i < 60 && !t; i++) { await sleep(250); t = (await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => [])).find(t => t.type === "page" && /^http/.test(t.url)); }
  const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r); let n = 0, blocked = 0; const p = {}; ws.onmessage = m => { const d = JSON.parse(m.data); if (d.method === "Log.entryAdded" && /Blocked aria-hidden/.test(d.params.entry.text)) blocked++; p[d.id]?.(d.result); };
  const cdp = (method, params = {}) => new Promise(r => { p[++n] = r; ws.send(JSON.stringify({id: n, method, params})); }), ev = async e => (await cdp("Runtime.evaluate", {expression: e, returnByValue: true, awaitPromise: true})).result?.value;
  // a headless browser never takes the shared layout (WS_SYNC): the working sessions are tiled here
  for (let i = 0; i < 60 && await ev(`D.sessions.length >= 29 && (() => { const ids = D.sessions.map(s => s.id).sort((a, b) => a.slice(1) - b.slice(1)).slice(0, 6); ws.tabs = [{id: "t1", name: "Main", kind: "manual", layout: "auto", slots: ids.map(p => ({pin: p, cur: p})), focus: 0, max: null, cols: {}}]; ws.tab = "t1"; render(true); return true; })()`) !== true; i++) await sleep(250);
  let live = 0; for (let i = 0; i < 80 && live < 4; i++) { await sleep(250); live = await ev(`[...document.querySelectorAll("pre.scr")].filter(p => p.textContent.length > 200).length`) || 0; }
  ok(live >= 4, `terminals are drawn (${live})`);
  await cdp("Accessibility.enable");
  const inTerm = async () => { const ns = (await cdp("Accessibility.getFullAXTree")).nodes, say = v => String(v?.value ?? "");
    return {text: ns.filter(x => !x.ignored && /Working…|bypass permissions on|passed \(\d+ ms\)/.test(say(x.name))).length, buttons: ns.filter(x => !x.ignored && say(x.role) === "button" && say(x.name)).length, boxes: ns.filter(x => !x.ignored && /Type into the terminal/.test(say(x.name))).length}; };
  let a = await inTerm();
  ok(a.text === 0, `no terminal text in the tree (${a.text} nodes)`); ok(a.buttons >= 20, `buttons are in it by name (${a.buttons})`); ok(a.boxes >= 4, `so is each terminal's typing box (${a.boxes})`);
  const f = await ev(`(async () => { for (let i = 0; i < 80; i++) { const l = document.querySelector("pre.scr a.ul"); if (l) { l.focus(); return document.activeElement === l ? "kept" : "let go"; } await new Promise(r => setTimeout(r, 250)); } return "no link seen"; })()`);
  ok(f === "let go", `a link in a terminal doesn't keep the focus (${f})`); a = await inTerm(); ok(a.text === 0, `and the terminals are still out of the tree (${a.text})`);
  // a real click: were the link still focused when the browser next updates its tree, it would ignore that terminal's aria-hidden for good, with this warning
  await cdp("Log.enable"); await ev(`document.addEventListener("click", e => { if (e.target.closest("a.ul")) { e.preventDefault(); window.LC = (window.LC || 0) + 1; } }, true)`);
  for (let i = 0; i < 40 && !(await ev("window.LC >= 3")); i++) { const r = await ev(`(() => { for (const l of document.querySelectorAll("pre.scr a.ul")) { const r = l.getBoundingClientRect(), x = r.left + Math.min(20, r.width / 2), y = r.top + r.height / 2; if (document.elementFromPoint(x, y) === l) return [x, y]; } })()`);
    if (r) for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", {type, x: r[0], y: r[1], button: "left", clickCount: 1}); await sleep(300); }
  await sleep(1500); a = await inTerm(); const c = await ev("window.LC || 0");
  ok(c >= 1 && !blocked && a.text === 0, `clicked links leave the terminals out of the tree (${c} clicks, ${blocked} warnings, ${a.text} nodes)`);
  // the check itself sees the bad case: a link that keeps the focus. The terminals stream: a link is on screen for a few seconds,
  // at times there is none, and a redraw takes the focused one away before the browser looks. So: wait for one, then hold the drawing
  const kept = await ev(`(async () => { const stop = e => e.stopImmediatePropagation(), draw = flushScreens; window.addEventListener("focusin", stop, true);
    for (let i = 0; i < 240; i++) { if (document.querySelector("pre.scr a.ul")) { flushScreens = () => { drawRaf = 0; }; await new Promise(r => setTimeout(r, 100));      // a draw under way ends
        const l = document.querySelector("pre.scr a.ul"); if (l) { l.focus(); window.CL = l; return document.activeElement === l; } flushScreens = draw; }
      await new Promise(r => setTimeout(r, 250)); } return "no link seen"; })()`);
  for (let i = 0; i < 40 && !blocked; i++) { await inTerm(); await sleep(250); }
  const still = await ev("!!window.CL?.isConnected && document.activeElement === window.CL");
  ok(kept === true && still && blocked > 0, `(control) a link that keeps the focus is warned about (${blocked}; focused: ${kept}, still: ${still})`);
} finally { const gone = new Promise(r => proc.once("exit", r)); proc.kill(); await gone; try { rmSync(prof, {recursive: true, force: true, maxRetries: 5}); } catch (e) {} }
console.log(fails ? `${fails} FAILED` : "all passed"); process.exit(fails ? 1 : 0);
