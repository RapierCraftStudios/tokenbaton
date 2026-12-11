// The copilot composer's buttons (attach, mic, send) never move: a fixed size, on the input's bottom edge, in every state.
// In a real browser against a TEST baton (bin/tokenbaton-board-test, with TOKENBATON_COP_FAKE=tests/stream/fake-claude.py
// for the streaming state; never the real one).   node tests/composer/e2e.mjs <sign-in url> [shots dir] [--report]
// Desktop (1600×1000) and phone (390×844), light and black themes; per viewport and theme the states are: empty, one line,
// a multi-line draft (the box grows), attachment chips, dictation on, streaming (a reply in flight), and those together.
// Checks, per viewport and theme: each button's box is the same in every state (±0.5 px), all three are the same height,
// share one bottom edge, and that edge sits a fixed inset above the composer's bottom border.
import {spawn} from "node:child_process";
import {existsSync, mkdirSync, mkdtempSync, readdirSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const args = process.argv.slice(2), report = args.includes("--report"), [base, shots] = args.filter(a => a !== "--report");
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("a test instance only"); process.exit(2); }
const pw = `${process.env.HOME}/.cache/ms-playwright`;
const chrome = process.env.CHROME || readdirSync(pw).filter(d => /^chromium-\d+$/.test(d)).sort((a, b) => +b.split("-")[1] - +a.split("-")[1]).map(d => `${pw}/${d}/chrome-linux64/chrome`).find(existsSync);
const prof = mkdtempSync(join(tmpdir(), "baton-composer-")), port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", `--user-data-dir=${prof}`, `--remote-debugging-port=${port}`, "--hide-scrollbars", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0, fails = 0, keep; const pend = {};
const cdp = (m, p = {}) => new Promise(res => { const id = ++seq; pend[id] = res; ws.send(JSON.stringify({id, method: m, params: p})); });
const ev = async e => { const r = await Promise.race([cdp("Runtime.evaluate", {expression: e, awaitPromise: true, returnByValue: true}), sleep(20000).then(() => { throw new Error("the page did not answer in 20 s: " + e.slice(0, 80)); })]); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
const ok = (c, m) => { console.log((c ? "ok   " : "FAIL ") + m); if (!c) fails++; };
const until = async (e, ms = 10000) => { for (let t = 0; t < ms; t += 200) { if (await ev(e).catch(() => false)) return true; await sleep(200); } return false; };
const shot = async n => { if (!shots) return; mkdirSync(shots, {recursive: true});
  const c = await ev(`(() => { const r = document.querySelector("#cop .copf").getBoundingClientRect(); return {x: r.left, y: r.top, width: r.width, height: r.height}; })()`);
  const {data} = await cdp("Page.captureScreenshot", {format: "png", clip: {...c, y: c.y - 60, height: c.height + 60, scale: 2}}); writeFileSync(join(shots, n + ".png"), Buffer.from(data, "base64")); };
const BOX = `(() => { const q = s => document.querySelector(s), R = e => { if (!e) return null; const r = e.getBoundingClientRect(), i = (e.querySelector("svg") || e).getBoundingClientRect(); return {x: +r.left.toFixed(2), y: +r.top.toFixed(2), w: +r.width.toFixed(2), h: +r.height.toFixed(2), b: +r.bottom.toFixed(2), ic: +((i.top + i.bottom) / 2).toFixed(2)}; };
  const cmp = q("#cop .cmp"), cs = getComputedStyle(cmp);
  return {att: R(q("#cop .cmp [data-attach]")), mic: R(q("#cop .cmp [data-mic]")), send: R(q("#copgo")), ta: R(q("#copin")), cmp: R(cmp), inner: +(cmp.getBoundingClientRect().bottom - parseFloat(cs.borderBottomWidth) - parseFloat(cs.paddingBottom)).toFixed(2)}; })()`;
const LINES = "first line\nsecond line\nthird line\nfourth line\nfifth line\nsixth line";
const setText = t => ev(`(() => { const ta = document.getElementById("copin"); ta.value = ${JSON.stringify(t)}; ta.dispatchEvent(new Event("input", {bubbles: true})); return 1; })()`);
const chips = on => ev(`(() => { ATTS.copilot = ${on} ? [{name: "screenshot-2026-12-11.png", url: "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg'/%3E", path: "/x.png", tag: "[img]"}, {name: "notes.txt", kind: "txt", path: "/n.txt", tag: "[txt]"}] : []; attDraw("copilot"); return 1; })()`);
const dict = on => ev(`(() => { document.body.classList.toggle("vrec", ${on}); document.querySelector("#cop .cmp").classList.toggle("vtarget", ${on}); return 1; })()`);
const STATES = [
  ["empty", async () => {}],
  ["one line", () => setText("hello copilot")],
  ["multi-line", () => setText(LINES)],
  ["long text", () => setText("lorem ipsum ".repeat(120))],
  ["chips", async () => { await chips(true); }],
  ["chips + multi-line", async () => { await chips(true); await setText(LINES); }],
  ["dictation", () => dict(true)],
  ["hover + focus", async () => { await ev(`document.getElementById("copin").focus(), 1`); const r = await ev(`(() => { const r = document.querySelector("#cop .cmp [data-attach]").getBoundingClientRect(); return {x: r.left + 5, y: r.top + 5}; })()`); await cdp("Input.dispatchMouseEvent", {type: "mouseMoved", ...r}); }],
  ["dictation + one line", async () => { await dict(true); await setText("hello"); }],
  ["streaming", null],
  ["streaming + multi-line + chips + dictation", null],
];
const reset = async () => { await cdp("Input.dispatchMouseEvent", {type: "mouseMoved", x: 1, y: 1}); await dict(false); await chips(false); await setText(""); await sleep(60); };
try {
  let list; for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  ws.onmessage = m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { pend[j.id](j.result); delete pend[j.id]; } if (j.method === "Page.javascriptDialogOpening") cdp("Page.handleJavaScriptDialog", {accept: true}); };
  keep = setInterval(() => {}, 1000);
  await new Promise(r => ws.onopen = r); await cdp("Page.enable"); await cdp("Runtime.enable");
  const all = {};
  for (const [vp, w, h, mobile] of [["desktop", 1600, 1000, false], ["phone", 390, 844, true]]) {
    await cdp("Emulation.setDeviceMetricsOverride", {width: w, height: h, deviceScaleFactor: mobile ? 3 : 1, mobile});
    await cdp("Emulation.setTouchEmulationEnabled", {enabled: mobile});
    await cdp("Page.navigate", {url: base});
    await until(`typeof D === "object" && !!D.sessions`, 15000);
    await ev(`copToggle(true), 1`);
    await until(`!!document.getElementById("copin") && !COP.loading`);
    for (const theme of ["black", "light"]) {
      await ev(`setTheme(${JSON.stringify(theme)}), 1`); await sleep(150);
      const rows = [];
      for (const [name, fn] of STATES) {
        await reset();
        if (fn) await fn();
        else {         // a reply in flight; its own text goes, so draft what the state needs afterwards
          await until(`!COP.busy`, 30000);
          await ev(`copSend("streaming check"), 1`);
          if (!await until(`COP.busy`, 5000)) { ok(false, `${vp}/${theme}: the copilot never started streaming`); continue; }
          if (name !== "streaming") { await chips(true); await setText(LINES); await dict(true); }
        }
        await sleep(120);
        const m = await ev(BOX); m.state = name; m.busy = await ev(`!!COP.busy`); rows.push(m);
        await shot(`${vp}-${theme}-${name.replace(/[^a-z]+/g, "-")}`);
      }
      await reset(); await until(`!COP.busy`, 30000);
      all[`${vp}/${theme}`] = rows;
      const K = ["att", "mic", "send"], r0 = rows[0], tag = `${vp}/${theme}`;
      for (const k of K) {
        const moved = rows.filter(r => r[k] && ["x", "y", "w", "h"].some(p => Math.abs(r[k][p] - r0[k][p]) > 0.5)).map(r => `${r.state}: ${r[k].x},${r[k].y} ${r[k].w}×${r[k].h}`);
        ok(!moved.length, `${tag}: the ${k} button never moves or resizes (empty: ${r0[k].x},${r0[k].y} ${r0[k].w}×${r0[k].h})` + (moved.length ? "\n       " + moved.join("\n       ") : ""));
      }
      ok(rows.every(r => K.every(k => Math.abs(r[k].h - r.send.h) <= 0.5 && Math.abs(r[k].b - r.send.b) <= 0.5)), `${tag}: the three buttons are one height on one bottom edge`);
      ok(rows.every(r => Math.abs((r.inner - r.send.b) - (r0.inner - r0.send.b)) <= 0.5 && r.send.b <= r.inner + 0.5), `${tag}: that edge sits a fixed inset above the composer's bottom (${(r0.inner - r0.send.b).toFixed(1)} px)`);
      ok(rows.every(r => K.every(k => Math.abs(r[k].ic - r.send.ic) <= 0.5)), `${tag}: the attach and mic icons are centred on the send button's line (empty: att ${(r0.att.ic - r0.send.ic).toFixed(1)} px, mic ${(r0.mic.ic - r0.send.ic).toFixed(1)} px off)`);
      ok(rows.every(r => Math.abs(r.ta.b - r.send.b) <= 6), `${tag}: the input's bottom edge lines up with the buttons' (±6 px)`);
      ok(rows.find(r => r.state === "multi-line").ta.h > r0.ta.h + 10, `${tag}: a multi-line draft grows the box (${r0.ta.h} → ${rows.find(r => r.state === "multi-line").ta.h})`);
    }
  }
  if (report) writeFileSync(join(shots || ".", "boxes.json"), JSON.stringify(all, null, 1));
} catch (e) { console.log("FAIL " + e.message); fails++; }
finally { clearInterval(keep); try { ws?.close(); } catch (e) {} const gone = new Promise(r => proc.exitCode !== null ? r() : proc.once("exit", r)); proc.kill(); await Promise.race([gone, sleep(5000)]);
  try { rmSync(prof, {recursive: true, force: true, maxRetries: 10, retryDelay: 200}); } catch (e) { console.log("(left the browser profile " + prof + ": " + e.code + ")"); } }
console.log(fails ? `\ncomposer e2e: ${fails} failed` : "\ncomposer e2e: all passed"); process.exit(fails ? 1 : 0);
