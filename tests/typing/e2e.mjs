// typing straight into a session's terminal tile, in a real browser, against a TEST instance only. Run by
// tests/typing/e2e.sh, which starts the instance and a session in it, then runs this (headless Chromium) on the test runner:
//   node tests/typing/e2e.mjs http://<host>:<port>/?t=<token> <pane id>
// Types into the tile key by key the way a person does, then sits through several polls and screen updates and checks
// the text is still in the pane (tmux), still on screen, and that each key showed on screen within the budget.
import {spawn} from "node:child_process";
import {existsSync, mkdtempSync, readdirSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = process.argv[2], pane = process.argv[3];
if (!base || /:(7461|7465|7471)\b/.test(base) || !/^%\d+$/.test(pane || "")) { console.error("give a test instance's address and pane id, never the real baton"); process.exit(2); }
const BUDGET = +(process.env.TYPE_BUDGET_MS || 30);
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || (existsSync(pw) ? readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1])
  .map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync) : "") || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-typing-e2e-"));
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--window-size=1500,950", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params}));
  setTimeout(() => { if (pend[id]) { delete pend[id]; rej(new Error("no answer to " + method)); } }, 30000); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 100) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info !== undefined && !cond ? "  · " + JSON.stringify(info).slice(0, 600) : ""}`); };
const P = `document.querySelector('#ws > .panel.tile[data-key="${pane}"]')`;
const SCREEN = `[...(${P}?.querySelector("pre.scr")?.children || [])].map(d => d.textContent.replace(/\u200b/g, "")).join("\\n")`;
const TMUX = `fetch("/api/screen?id=" + encodeURIComponent(${JSON.stringify(pane)}), {headers: {"X-Board": "1"}}).then(r => r.json()).then(j => j.text || "")`;
const inputLine = t => (t.split("\n").filter(l => l.startsWith("❯")).pop() || "");
// a key the way the keyboard sends it: keydown (+ the character), keyup
async function key(ch) {
  const special = {Backspace: [8, "Backspace"], Enter: [13, "Enter"]}[ch];
  if (special) { await cdp("Input.dispatchKeyEvent", {type: "rawKeyDown", key: special[1], code: special[1], windowsVirtualKeyCode: special[0]}); await cdp("Input.dispatchKeyEvent", {type: "keyUp", key: special[1], code: special[1], windowsVirtualKeyCode: special[0]}); return; }
  await cdp("Input.dispatchKeyEvent", {type: "keyDown", key: ch, text: ch, unmodifiedText: ch});
  await cdp("Input.dispatchKeyEvent", {type: "keyUp", key: ch});
}
// how long from a key to the character on the tile's screen (rAF-timed, in the page)
// timed from the key's own event (its timeStamp, when the browser got it) to the first frame that shows it
const WATCH = `window.__kt = []; document.addEventListener("keydown", e => __kt.push(e.timeStamp), true);
window.__seen = (want, n) => new Promise(res => { const t0 = performance.now(); const f = () => {
  const l = (${SCREEN}.split("\\n").filter(l => l.startsWith("❯")).pop() || "");
  if (l.includes(want) && __kt[n] !== undefined) return res(performance.now() - __kt[n]); if (performance.now() - t0 > 3000) return res(-1); requestAnimationFrame(f); }; requestAnimationFrame(f); }); true`;

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej : pend[j.id].res)(j.result || j.error); delete pend[j.id]; } };
  await new Promise(r => ws.onopen = r);
  await cdp("Page.enable"); await cdp("Runtime.enable");
  // other baton tabs in the same browser (the owner keeps several open): each holds its own screen and copilot streams
  const TABS = +(process.env.TYPE_TABS ?? 2);
  await cdp("Page.navigate", {url: base}); await until(`typeof COP === "object"`, 20000, 250);
  await ev(`localStorage.setItem("baton.cop", "true"); true`);   // the copilot panel open, as the owner keeps it: its live stream too
  for (let i = 0; i < TABS; i++) await cdp("Target.createTarget", {url: base + "#term"});
  await sleep(TABS ? 6000 : 0);
  await cdp("Page.navigate", {url: base});
  await cdp("Page.bringToFront");
  await until(`typeof D === "object" && !!D.sessions && booted && COP.open && D.sessions.some(s => s.id === ${JSON.stringify(pane)})`, 30000, 250);
  await ev(`setMode("term"); place(${JSON.stringify(pane)}, W().focus); true`);
  await until(`${SCREEN}.includes("❯")`, 20000).catch(async e => {
    console.log("   page:", JSON.stringify(await ev(`({mode: ws.mode, tiles: [...document.querySelectorAll("#ws > .panel")].map(p => p.dataset.key + ":" + p.className), esIds, es: es?.readyState, scr: Object.keys(screens)})`)));
    const t0 = Date.now(); const r = await ev(`Promise.race([fetch("/api/screen?id=%251", {headers: {"X-Board": "1"}}).then(r => r.status), new Promise(r => setTimeout(() => r("stalled"), 5000))])`);
    console.log("   a fetch now:", r, Date.now() - t0, "ms"); throw e; });
  await sleep(1500);                                                   // the window settles at the tile's size
  await ev(`${P}.querySelector(".kin").focus(); true`);
  await until(`${P}.classList.contains("typing")`, 3000);
  await ev(WATCH);

  // 1. type a phrase key by key, ~12 keys/s, timing each key to the tile (what you see: local echo or the program's own)
  //    and to the program's own echo (the screen baton gets from tmux)
  await ev(`window.__echo = (want) => new Promise(res => { const t0 = performance.now(); const f = () => {
    const l = ((screens[${JSON.stringify(pane)}]?.text || "").replace(/\\x1b\\[[0-9;:?]*[A-Za-z]/g, "").split("\\n").filter(l => l.startsWith("❯")).pop() || "");
    if (l.includes(want)) return res(performance.now() - t0); if (performance.now() - t0 > 3000) return res(-1); setTimeout(f, 2); }; f(); }); true`);
  const phrase = "hello from the typing test";
  const lat = [], echo = [];
  // every frame from here on: once a key has shown, the text typed so far must stay on the tile
  await ev(`window.__guard = {want: "", dips: [], since: 0}; (function g() {
    const G = __guard, l = (${SCREEN}.split("\\n").filter(l => l.startsWith("❯")).pop() || ""), now = performance.now();
    if (G.want && !l.includes(G.want)) { if (!G.since) G.since = now; G.line = l; }
    else if (G.since) { G.dips.push({ms: Math.round(now - G.since), want: G.want, saw: G.line}); G.since = 0; }
    if (!G.stop) requestAnimationFrame(g); })(); true`);
  const waits = [];                              // typed at a steady ~12 keys/s, as a person does: no key waits for the last one's echo
  for (const [i, ch] of [...phrase].entries()) {
    const want = JSON.stringify(phrase.slice(0, i + 1).trimEnd().slice(-8));
    await ev(`window.__w${i} = Promise.all([__seen(${want}, __kt.length).then(ms => (__guard.want = ${want}, ms)), __echo(${want})]); true`);
    await key(ch);
    waits.push(i);
    await sleep(80);
  }
  for (const i of waits) { const [a, b] = await ev(`__w${i}`); lat.push(Math.round(a)); echo.push(Math.round(b)); }
  const stat = xs => { const o = xs.filter(x => x >= 0).sort((a, b) => a - b); return {med: o[Math.floor(o.length / 2)], p90: o[Math.floor(o.length * 0.9)], max: o.at(-1), lost: xs.filter(x => x < 0).length}; };
  const L = stat(lat), E = stat(echo);
  console.log(`   key to tile: median ${L.med} ms, p90 ${L.p90} ms, max ${L.max} ms, never shown ${L.lost}`);
  console.log(`   key to the program's own echo: median ${E.med} ms, p90 ${E.p90} ms, max ${E.max} ms, never ${E.lost}`);
  console.log(`   keys went over: ${await ev(`typeof TTY === "object" && TTY.up ? "the terminal socket" : "HTTP"`)}`);
  check(`every key shows on the tile within ${BUDGET} ms and stays (p90 ${L.p90} ms, max ${L.max} ms)`, !L.lost && L.p90 <= BUDGET && L.max <= 3 * BUDGET, lat);
  check(`every key reaches the program, none held back (echo max ${E.max} ms <= 1500 ms; this box's load and the tailnet relay set most of it)`, !E.lost && E.max <= 1500, echo);

  // 2. stop typing and sit through several polls, screen updates and redraws
  const samples = [];
  for (let i = 0; i < 16; i++) {
    await sleep(500);
    samples.push({t: (i + 1) * 500, scr: inputLine(await ev(SCREEN)), tmux: inputLine(await ev(TMUX))});
  }
  const lost = samples.filter(s => !s.scr.includes(phrase) || !s.tmux.includes(phrase));
  const G = await ev(`__guard.stop = true; __guard.since && __guard.dips.push({ms: Math.round(performance.now() - __guard.since), want: __guard.want, saw: __guard.line, open: true}); __guard`);
  check("typed text never vanished from the tile, while typing or after (frame by frame)", !G.dips.some(d => d.ms > 50), G.dips);
  check("8 s after the last key the text is still in the pane (tmux)", samples.at(-1).tmux.includes(phrase), samples.at(-1));
  check("and on the tile's screen the whole time", !lost.length, lost.slice(0, 3));

  // 3. keep going after a pause: more keys land after the old ones, Backspace deletes one
  for (const ch of " again") { await key(ch); await sleep(60); }
  await key("Backspace");
  await sleep(2500);
  const t3 = inputLine(await ev(TMUX));
  check("typing after a pause adds to it; Backspace takes one key", t3.includes(phrase + " agai") && !t3.includes(phrase + " again"), t3);

  // the copilot hears of it in its next snapshot
  const typed = await ev(`fetch("/api/test/typed").then(r => r.json())`);
  const line = (typed.lines || []).find(l => l.includes(`YOU TYPED in ${pane}`));
  check("the copilot's next snapshot says YOU TYPED in the session, at HH:MM, with the text", !!line && /at \d\d:\d\d: hello from the typing test agai/.test(line), typed);

  // 4. a re-render of the page (poll, tab switch back and forth) doesn't touch the pane's input
  await ev(`render(); true`); await sleep(1200);
  const t4 = inputLine(await ev(TMUX));
  check("a redraw of the page leaves the text alone", t4.includes(phrase + " agai"), t4);
  // clean up: empty the input box (Ctrl+U a few times)
  for (let i = 0; i < 3; i++) await ev(`queueKey(${JSON.stringify(pane)}, {key: "C-u"}); true`);
} catch (e) { ok = false; console.log("FAIL  " + (e.stack || e)); }
finally { try { ws?.close(); } catch {} proc.kill("SIGKILL"); }
console.log(ok ? "typing e2e: all passed" : "typing e2e: FAILED");
process.exit(ok ? 0 : 1);
