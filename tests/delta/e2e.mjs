// The page following baton by deltas, at one width, against a test baton (tests/delta/run.sh): what it shows is what the whole
// /api/sessions says, through lost, repeated and shuffled pushes, a dropped socket and a restart; heavy parts only when on
// screen; the kept copy.   tests/delta/run.sh tests/delta/e2e.mjs <width> [screenshot dir]
import {browser, sleep} from "./cdp.mjs";
const [url, W, shots] = process.argv.slice(2), w = +W || 1280, phone = w < 700, base = url.split("/?")[0]; let fails = 0;
const check = (n, ok, got) => { console.log((ok ? "ok   " : "FAIL ") + `${w}px: ` + n + (ok ? "" : "  · " + JSON.stringify(got)?.slice(0, 500))); if (!ok) fails++; };
const B = await browser();
const INIT = `try { localStorage.setItem("baton.sktile", "false"); localStorage.setItem("baton.cop", "false"); } catch (e) {}
  window.__F = []; const f0 = window.fetch; window.fetch = (u, o) => { __F.push(String(u)); if (window.__cut && String(u).startsWith("/api/sessions")) return Promise.reject(new TypeError("Failed to fetch")); return f0(u, o); };
  // what the page holds against the whole answer: every section, the light fields of the lists, the heavy ones it asked for
  window.__same = async () => { const j = await (await f0("/api/sessions", {cache: "no-store"})).json(), bad = [], L = {trackers: ["id","title","status","ended"], asks: ["id","state","stale","upd","seen_upd","upd_by"], coptasks: ["id","to","label","user","t","state","ta","tc"]};
    const S = (a, b, n) => { const k = x => JSON.stringify(x, (q, v) => v && typeof v === "object" && !Array.isArray(v) ? Object.fromEntries(Object.entries(v).sort()) : v); if (k(a) !== k(b)) bad.push(n + ": " + (k(a) || "").slice(0, 120) + " | " + (k(b) || "").slice(0, 120)); };
    for (const k of Object.keys(j)) { if (["now", "events", "arts", "clients"].includes(k)) continue;
      const mine = DLT.view(SY, k), key = DLT.KEY[k]; if (key === undefined) { S(mine, j[k], k); continue; }
      const a = key ? mine[key] : mine, b = key ? j[k][key] : j[k], lite = x => k === "sessions" ? {...x, paras: 0} : L[k] ? Object.fromEntries(Object.entries(x).filter(([q]) => L[k].includes(q))) : x;
      S(a.map(lite), b.map(lite), k); const want = syWants();
      b.forEach((x, i) => { if (want.includes(DLT.group(k, x.id))) S(a[i], x, k + " whole " + x.id); }); }
    return bad; };
  window.__settle = async (ms = 6000) => { let b; for (const t = Date.now(); Date.now() - t < ms; await new Promise(r => setTimeout(r, 250))) { b = await __same(); if (!b.length) return []; } return b; };`;
const P = await B.page(w, phone ? 844 : 860, INIT);
const rename = (i, l) => P.ev(`api("/api/meta", {id: D.all[${i}].id, label: ${JSON.stringify(l)}}).then(() => 1)`);
const shown = (l, ms = 5000) => P.until(`(D.all || []).some(s => s.label === ${JSON.stringify(l)})`, ms);
const settle = async n => { const b = await P.ev("__settle()"); check(n, !b.length, b); };
try {
  await P.cdp("Page.navigate", {url});
  check("it starts", await P.until("booted && D.sessions.length >= 30", 20000));
  await settle("what it holds is the whole /api/sessions");
  await P.ev(`setMode("term"), 1`); await sleep(600);
  check("nothing heavy is here while nothing shows it", await P.ev(`!D.trackers[0].hist && !D.asks.lines[0].words && !SY.got.trackers`));
  check("the socket carries it", await P.until("pushLive()", 8000));
  // ── pushes ──
  await P.ev("__F.length = 0, PUSH.bytes = PUSH.n = 0, 1"); const t0 = Date.now(); await rename(2, "Push one");
  check("a change shows by itself", await shown("Push one"), await P.ev("D.all[2].label")); const took = Date.now() - t0;
  await sleep(4000);
  const F = await P.ev(`__F.filter(u => u.startsWith("/api/sessions")).length`), by = await P.ev("PUSH.bytes");
  check(`… in ${took} ms, with ${by} bytes pushed and ${F} request(s) in ${Math.round((Date.now() - t0) / 1000)} s`, F <= 1 && by < 20000, {F, by});
  const list = `$$("#rlist .row .t").some(x => x.textContent.includes("Push one"))`;
  if (!phone) { await P.ev(`railView = "all", ws.rail || toggleRail(), renderRail(), 1`); check("… on screen", await P.until(list, 3000)); }
  // ── lost, repeated, out of order ──
  await P.ev(`window.__h = [], window.__p0 = syPushed, syPushed = (m, b) => { if (!m.v || m.same || m.big) return __p0(m, b); if (__mode === "lose") { __mode = ""; __h.push("lost"); return; } if (__mode === "dup") { __p0(m, b); __h.push(DLT.apply(SY, JSON.parse(JSON.stringify(m)))); return; }
    if (__mode === "hold") { __q.push([m, b]); return; } __p0(m, b); }, window.__mode = "", window.__q = [], 1`);
  await P.ev(`__mode = "lose", 1`); await rename(3, "Lost one"); await P.until(`__h.includes("lost")`, 6000); await rename(4, "After it");
  check("a lost push: the next one shows both", await shown("After it") && await shown("Lost one", 3000), await P.ev("__h")); await settle("… and nothing is missing");
  await P.ev(`__h.length = 0, __mode = "dup", 1`); await rename(3, "Twice"); check("a repeated push", await shown("Twice") && await P.until(`__h.length`, 3000) && await P.ev(`__h.every(x => x === "dup")`), await P.ev("__h"));
  await P.ev(`__mode = "hold", 1`); await rename(3, "Order A"); await P.until(`__q.length >= 1`, 6000); await rename(4, "Order B"); await P.until(`JSON.stringify(__q).includes("Order B")`, 6000);
  await P.ev(`__mode = "", __q.reverse().forEach(x => __p0(...x)), 1`); check("out of order", await shown("Order A") && await shown("Order B")); await settle("… ends right");
  // ── the socket goes, comes back; baton restarts ──
  await P.ev(`window.__open = ttyOpen, ttyOpen = () => {}, __F.length = 0, TTY.ws.close(), 1`); await P.until("!TTY.up", 3000); await rename(5, "By request");
  check("without the socket: small requests take over", await shown("By request", 7000) && await P.ev(`__F.some(u => /sessions\\?d=1.*v=[1-9]/.test(u))`));
  await P.ev(`ttyOpen = __open, clearTimeout(TTY.t), TTY.t = null, ttyOpen(), 1`); check("the socket comes back and follows on", await P.until("pushLive()", 8000));
  const e0 = await P.ev("SY.e"); console.log("RESTART");
  check("baton restarts: marked offline", await P.until(`$("#live").classList.contains("off")`, 15000));
  check("… then the new one's state, whole", await P.until(`SY.e !== ${JSON.stringify(e0)} && pushLive() && !$("#live").classList.contains("off")`, 40000), await P.ev("[SY.e, SY.v, syOld]")); await settle("… equal to it");
  // ── heavy parts when shown ──
  await P.ev(`setMode("inbox"), 1`); check("the waiting list has its lines", await P.until(`$$(".wll .wsu").length > 10 && $$(".wll .wr.idle .wsu").every(x => x.textContent.trim())`, 6000), await P.ev(`$$(".wll .wsu").map(x => x.textContent).slice(0, 5)`));
  if (shots) await P.shot(`${shots}/waiting-${w}.png`);
  await P.ev(`copToggle(true), 1`); await sleep(500);
  await P.ev(`api("/api/topic", {op: "old", on: true}).then(() => poll()), 1`); await P.until("oldV()", 8000);     // hidden unless asked for
  if (phone) await P.ev(`bsOpen("status"), 1`); else await P.ev(`WAIT.stat || $("#copstat .csbar").click(), 1`);
  check("the status block opens with trackers, asks and tasks", await P.until(`$$("#coptrack .tk").length > 5 && $$("#copasks .ak").length > 5 && $("#coptasks .trn")`, 6000), await P.ev(`[$$("#coptrack .tk").length, $$("#copasks .ak").length, statOpen(), SY.hv]`));
  await P.ev(`$("#coptrack [data-tk] .tkh").click(), 1`); check("a tracker opens with its history", await P.until(`$$("#coptrack .tkhist > div").length === 20`, 3000));
  await sleep(300); if (shots) await P.shot(`${shots}/status-${w}.png`); await settle("… all as in the whole answer");
  check("and draws exactly what the whole answer draws", await P.ev(`(async () => { const html = () => ["#coptrack", "#copasks", "#coptasks", "#copgoals", "#copwatches"].map(q => $(q).innerHTML.replace(/\\d+[smh]( \\d+[sm])? ago|just now/g, "")).join("|"); statDraw(); const a = html(), t = await (await fetch("/api/sessions", {cache: "no-store"})).text(); took(t, ""); statDraw(); const b = html(); poll(); return a === b; })()`));
  await P.until("!syOld", 5000); await P.ev(phone ? `bsClose(), 1` : `$("#copstat .csbar").click(), 1`); await sleep(400);
  check("closed again: no longer sent", await P.until(`!syWants().includes("trackers") && !PUSH.sent.includes("trackers")`, 4000)); await P.ev(`copToggle(false), 1`);
  // ── the kept copy ──
  await P.ev(`setMode("inbox"), 1`); await sleep(500);
  const put = await P.ev(`(async () => { snapV = ""; snapT = 0; const t = performance.now(); snapSave(true); const ms = performance.now() - t; await new Promise(r => setTimeout(r, 500)); const s = await IDB.get("snap"); return {ms, kb: JSON.stringify(s).length / 1024, ls: localStorage.getItem("baton.snap"), n: s.col.sessions.o.length}; })()`);
  check(`kept in IndexedDB, trimmed: ${Math.round(put.kb)} kB, ${put.ms.toFixed(1)} ms; nothing in localStorage`, put.kb < 250 && put.ms < 50 && put.ls === null && put.n >= 30, put);
  await P.ev(`localStorage.setItem("baton.snap", "{}"), 1`);
  await P.cdp("Page.addScriptToEvaluateOnNewDocument", {source: `window.__cut = !sessionStorage.getItem("uncut"); window.__t = 0;
    // no answer on any way in: requests (INIT's fetch), and the sockets and event streams, which carry the state as well
    for (const k of ["WebSocket", "EventSource"]) { const C = window[k]; window[k] = new Proxy(C, {construct(T, a) { if (!window.__cut) return new T(...a);
      const x = {readyState: T.CLOSED ?? 3, send() {}, close() {}}; setTimeout(() => { x.onerror?.({}); x.onclose?.({}); }, 20); return x; }}); }
    const tk = () => { if (document.querySelector(".wll .wr .wsu")) __t = performance.now(); else requestAnimationFrame(tk); }; requestAnimationFrame(tk);
    if (sessionStorage.getItem("slowidb")) { const o = IDBFactory.prototype.open; IDBFactory.prototype.open = function (...a) { const q = o.apply(this, a), f = {get result() { return q.result; }, get error() { return q.error; }};
      q.onupgradeneeded = () => f.onupgradeneeded?.(); q.onerror = () => f.onerror?.(); q.onsuccess = () => setTimeout(() => f.onsuccess?.(), 900); return f; }; }`});
  // the store slow to open (a busy machine, a phone waking up): the copy comes late and still shows, as no answer came first
  await P.ev(`sessionStorage.setItem("slowidb", "1"), 1`); await P.cdp("Page.reload");
  check("a fresh page shows the kept copy also when the device is slow to read it", await P.until(`!booted && $$(".wll .wr.idle .wsu").length > 5 && $("#live").classList.contains("off")`, 8000) && await P.until("__t > 900", 2000), await P.ev("[booted, SY.e, __t]"));
  await P.ev(`sessionStorage.removeItem("slowidb"), localStorage.setItem("baton.snap", "{}"), 1`);
  await P.cdp("Page.reload");
  check("a fresh page with no answer shows the kept state, offline", await P.until(`!booted && $$(".wll .wr.idle .wsu").length > 5 && $$(".wll .wr.idle .wsu").every(x => x.textContent.trim()) && $("#live").classList.contains("off")`, 8000), await P.ev("[booted, SY.e, $$('.wll .wr').length]"));
  console.log(`     (${w}px: rows ${Math.round(await P.ev("__t"))} ms into the page)`); check("the old copy in localStorage is gone", await P.ev(`localStorage.getItem("baton.snap") === null`));
  await P.ev(`__F.length = 0, __cut = false, clearTimeout(TTY.t), TTY.t = null, ttyOpen(), poll(), 1`); check("… and goes on from there with what changed since", await P.until("booted && pushLive()", 8000) && await P.ev(`__F.filter(u => u.startsWith("/api/sessions")).every(u => /v=[1-9]/.test(u))`), await P.ev("__F.slice(0, 4)")); await settle("… to the current state");
  // ── a second window follows on its own ──
  if (!phone) { await P.ev(`sessionStorage.setItem("uncut", "1"), 1`); const Q = await B.page(w, 800, INIT); await Q.cdp("Page.navigate", {url: base + "/"}); await Q.until("booted && pushLive()", 10000); await rename(6, "Both");
    check("a hidden window follows while another is in view", await Q.until(`D.all.some(s => s.label === "Both")`, 6000) && await shown("Both", 6000)); check("no errors in it", !Q.errs.length, Q.errs); await Q.close(); }
  // ── voice models ──
  const v = await P.ev(`(async () => { const {prune} = await import("/voice/cache.js"), c = await caches.open("transformers-cache"), d = await caches.open("baton-stt-live"), put = (x, u, n) => x.put(u, new Response(new Uint8Array(n), {headers: {"content-length": String(n)}}));
    await put(c, "/stt/models/onnx-community/whisper-tiny.r00000000/onnx/encoder_model_q4.onnx", 5000); await put(d, "/stt/stream/live-en/encoder.onnx", 3000); const n = await prune(["live-en"]); return [n, (await c.keys()).length, (await d.keys()).length]; })()`);
  check("an old speech model's files go, the one in use stays", JSON.stringify(v) === "[5000,0,1]", v);
  check("no page errors", !P.errs.length, P.errs);
} catch (e) { check("ran to the end", false, String(e.stack || e)); }
await B.close(); console.log(fails ? `delta e2e ${w}px: ${fails} failed` : `delta e2e ${w}px: all passed`); process.exit(fails ? 1 : 0);
