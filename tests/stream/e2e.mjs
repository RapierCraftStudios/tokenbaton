// the copilot's answers stream into the panel, in a real browser, against a TEST instance only (never :7461/:7465 or live).
// The instance runs with TOKENBATON_COP_FAKE=tests/stream/fake-claude.py (a scripted, slowly streamed answer with
// one tool call and one card) and is seeded by tests/stream/seed (prints the stand-in session's pane id).
//   BATON_TEST_TOKEN=<token> CHROME=... node tests/stream/e2e.mjs http://100.105.62.23:<port> <pane id> [shots dir]
// At 1440, 390 and 360 px, for a turn you send and for an automatic (wake) turn: the text grows while it streams,
// with a blinking cursor; the card's fence shows only "preparing card…" and the card appears once the reply is
// parsed; the tool call is one muted line; scrolling up stops the auto-scroll, scrolling back to the end resumes it.
import {spawn} from "node:child_process";
import {mkdtempSync, mkdirSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const base = (process.argv[2] || "").replace(/\/$/, ""), pane = process.argv[3], shots = process.argv[4] || "stream-shots";
if (!base || /:(7461|7465|7471)\b/.test(base) || !pane) { console.error("give a test instance's address and the seeded pane id, never the real baton"); process.exit(2); }
const token = process.env.BATON_TEST_TOKEN || "";
const chrome = process.env.CHROME || "/opt/google/chrome/chrome";
const prof = mkdtempSync(join(process.env.TMPDIR || tmpdir(), "baton-stream-e2e-"));
mkdirSync(shots, {recursive: true});
const port = 9300 + Math.floor(Math.random() * 600);
const proc = spawn(chrome, ["--headless=new", "--no-first-run", "--no-default-browser-check", "--no-sandbox", `--user-data-dir=${prof}`,
  `--remote-debugging-port=${port}`, "--hide-scrollbars", "about:blank"], {stdio: "ignore"});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, seq = 0; const pend = {};
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend[id] = {res, rej}; ws.send(JSON.stringify({id, method, params})); });
const ev = async expr => { const r = await cdp("Runtime.evaluate", {expression: expr, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
async function until(expr, ms, every = 100) { const end = Date.now() + ms; while (Date.now() < end) { const v = await ev(expr).catch(() => null); if (v) return v; await sleep(every); } throw new Error("timed out: " + expr); }
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info ? "  · " + info : ""}`); };
const size = (w, h, mobile) => cdp("Emulation.setDeviceMetricsOverride", {width: w, height: h, deviceScaleFactor: mobile ? 2 : 1, mobile: !!mobile});
const shot = async name => { const r = await cdp("Page.captureScreenshot", {format: "png"}); writeFileSync(join(shots, name + ".png"), Buffer.from(r.data, "base64")); console.log("   shot", name); };

// what the streaming reply looks like right now (it: the item, found by the page's own state)
const SAMPLE = pick => `(() => {
  const it = (${pick})(COP.items); if (!it) return null;
  const node = document.querySelector("#coplog").children[COP.items.indexOf(it)]; if (!node) return null;
  const txt = [...node.querySelectorAll(".ctext")].map(e => e.textContent).join("\\n");
  const log = document.querySelector("#coplog");
  return {t: Date.now(), live: !!it.live, len: txt.replace(/preparing card…/g, "").trim().length, txt,
    cursor: !!node.querySelector(".ccur"), prep: !!node.querySelector(".cprep"), cards: node.querySelectorAll(".clab[data-lab]").length,
    tool: [...node.querySelectorAll(".ctool")].map(e => e.textContent).join("|"), raw: /baton-action|"do"\\s*:/.test(node.textContent),
    top: log.scrollTop, gap: log.scrollHeight - log.scrollTop - log.clientHeight};
})()`;

async function watch(pick, label, opt = {}) {
  const s = [], t0 = Date.now(); let scrolled = null, back = null;
  for (;;) {
    const x = await ev(SAMPLE(pick)).catch(() => null);
    if (x) {
      s.push(x);
      if (opt.scroll && x.live && x.len > 60 && !scrolled) {           // scroll up mid-stream: the log must stay put
        await ev(`(() => { const l = document.querySelector("#coplog"); l.scrollTop = 0; l.dispatchEvent(new Event("scroll")); })()`);
        scrolled = s.length;
      }
      if (opt.scroll && scrolled && !back && s.length > scrolled + 6 && x.live) {   // back to the end: following resumes
        await ev(`(() => { const l = document.querySelector("#coplog"); l.scrollTop = l.scrollHeight; l.dispatchEvent(new Event("scroll")); })()`);
        back = s.length;
      }
      if (opt.mid && x.live && x.prep && !opt.midDone) { opt.midDone = true; await shot(opt.mid); }
      if (!x.live && x.cards > 0) break;
    }
    if (Date.now() - t0 > 60000) throw new Error(label + ": no finished reply in 60 s; last: " + JSON.stringify(s[s.length - 1] || null) + " " + await ev(`JSON.stringify(COP.items.slice(-1).map(it => ({live: it.live, n: (it.acts || []).length, err: it.err, st: it.status})))`).catch(e => e.message));
    await sleep(70);
  }
  const live = s.filter(x => x.live), fin = s[s.length - 1];
  const lens = [...new Set(live.map(x => x.len))];
  check(`${label}: text grows while streaming`, lens.length >= 8 && lens.every((v, i) => !i || v >= lens[i - 1]), `${lens.length} distinct lengths: ${lens.slice(0, 6).join(",")}…`);
  check(`${label}: blinking cursor while streaming, gone after`, live.filter(x => x.len).every(x => x.cursor) && !fin.cursor);
  check(`${label}: no card while streaming`, live.every(x => x.cards === 0), live.map(x => x.cards).join(""));
  check(`${label}: "preparing card…" while the fence is open, gone after`, live.some(x => x.prep) && !fin.prep);
  check(`${label}: the card's JSON never shows`, s.every(x => !x.raw));
  check(`${label}: card shown once the reply is parsed`, fin.cards === 1);
  check(`${label}: tool call is one muted line in the stream`, live.some(x => x.tool === "gh pr checks 44037…") && fin.tool === "gh pr checks 44037", fin.tool);
  if (opt.scroll) {
    const held = s.slice(scrolled, back - 1);
    check(`${label}: scrolled up, the log stays where you put it`, held.length > 3 && held.every(x => x.top < 5), held.map(x => x.top).join(","));
    check(`${label}: back at the end, it follows again`, s.slice(back + 2).every(x => x.gap < 40), s.slice(back + 2).map(x => x.gap).join(","));
  }
  const first = s.find(x => x.len > 0);
  return {first: first ? first.t - t0 : -1, total: fin.t - t0};
}

const api = (path, body) => ev(`fetch(${JSON.stringify(path)}, {method: "POST", headers: {"Content-Type": "application/json", "X-Board": "1"}, body: ${JSON.stringify(JSON.stringify(body))}}).then(r => r.json())`);

try {
  let list;
  for (let i = 0; i < 40 && !list; i++) { await sleep(250); list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()).catch(() => null); }
  ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise(r => ws.addEventListener("open", r));
  ws.addEventListener("message", m => { const j = JSON.parse(m.data); if (j.id && pend[j.id]) { (j.error ? pend[j.id].rej(new Error(j.error.message)) : pend[j.id].res(j.result)); delete pend[j.id]; } });
  await cdp("Page.enable"); await cdp("Runtime.enable");
  await cdp("Emulation.setEmulatedMedia", {features: [{name: "prefers-color-scheme", value: "dark"}]});
  for (const [w, h, mobile, tag] of [[1440, 900, false, "desktop"], [390, 844, true, "390px"], [360, 780, true, "360px"]]) {
    await size(w, h, mobile);
    await cdp("Page.navigate", {url: base + "/" + (token ? "?t=" + token : "")});
    await until(`typeof D === "object" && typeof COP === "object"`, 20000);
    await ev(`COP.open || document.querySelector("#copbtn").click(); 1`);
    await until(`Array.isArray(COP.items) && LIVE.es && LIVE.es.readyState === 1`, 15000);
    // enough earlier conversation that the log scrolls
    await ev(`COP.items.push(...Array.from({length: 24}, (_, i) => ({k: i % 2 ? "ai" : "you", t: "earlier message " + i + " ".repeat(3) + "filler text so the log scrolls", acts: []}))); copDraw(); 1`);

    // a turn you send
    await ev(`copSend("how are things?"); 1`);
    const you = await watch(`items => [...items].reverse().find(it => it.k === "ai")`, `${tag} · your turn`, {scroll: true, mid: `${tag}-your-turn-streaming`});
    await shot(`${tag}-your-turn-done`);
    check(`${tag} · your turn: first words on screen quickly`, you.first >= 0 && you.first < 4000, `${you.first} ms to first word, ${you.total} ms to the card`);
    if (mobile) {
      const ov = await ev(`(() => { const l = document.querySelector("#coplog"); return {sw: l.scrollWidth, cw: l.clientWidth}; })()`);
      check(`${tag}: nothing wider than the panel`, ov.sw <= ov.cw + 1, JSON.stringify(ov));
    }

    // an automatic update: a session finished its turn; the wake streams in over /api/copilot/live
    const before = await ev(`COP.items.filter(it => it.k === "wake").length`);
    const r = await api("/api/copilot/auto/inject", {id: pane, from: "busy", to: "idle"});
    check(`${tag} · wake: event queued`, r.ok, JSON.stringify(r));
    await until(`COP.items.filter(it => it.k === "wake").length > ${before}`, 30000);
    const wk = await watch(`items => { const i = items.map(x => x.k).lastIndexOf("wake"); return items[i + 1]; }`, `${tag} · wake`, {mid: `${tag}-wake-streaming`});
    await shot(`${tag}-wake-done`);
    const card = await ev(`(() => { const i = COP.items.map(x => x.k).lastIndexOf("wake"), it = COP.items[i + 1]; return {wake: it.acts[0]?.wake, auto: it.acts[0]?.auto || "", streamed: !!it.streamed}; })()`);
    check(`${tag} · wake: its card is the feed's (automatic state attached)`, card.wake > 0 && card.auto && !card.streamed, JSON.stringify(card));
    check(`${tag} · wake: first words on screen quickly`, wk.first >= 0 && wk.first < 4000, `${wk.first} ms after the item appeared`);
  }
} catch (e) { ok = false; console.log("FAIL  " + e.message); }
proc.kill();
console.log(ok ? "ALL PASS" : "SOME FAILED");
process.exit(ok ? 0 : 1);
