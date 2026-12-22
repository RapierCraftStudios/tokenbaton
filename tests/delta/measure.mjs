// What following the state costs a page, for any version of baton: bytes received and main-thread time over 20 s while one
// session's name changes every 2 s; what is kept in localStorage.   tests/delta/run.sh tests/delta/measure.mjs
import {browser, sleep} from "./cdp.mjs";
const url = process.argv[2], out = {};
  await Promise.all([["desktop", 1440, 900], ["phone", 390, 844]].map(async ([name, w, h]) => {
    const B = await browser(), P = await B.page(w, h, `try { localStorage.setItem("baton.sktile", "false"); } catch (e) {}
      const jp = JSON.parse; window.__parse = 0; JSON.parse = function (t, r) { const t0 = performance.now(), v = jp(t, r); if (t && t.length > 2000) __parse += performance.now() - t0; return v; };`);
    const kind = {}; let http = 0, sock = 0, polls = 0, on = false;
    P.on((m, p) => { if (m === "Network.requestWillBeSent") kind[p.requestId] = p.request.url;
      if (!on) return;
      if (m === "Network.loadingFinished" && /\/api\/sessions/.test(kind[p.requestId])) { http += p.encodedDataLength; polls++; }
      if (m === "Network.webSocketFrameReceived" && /^\{"t": "d"/.test(p.response.payloadData)) sock += p.response.payloadData.length; });
    await P.cdp("Page.navigate", {url}); await P.until("booted && D.sessions.length > 20", 20000); await sleep(4000);
    await P.ev(`(() => { const id = D.sessions[${w < 700 ? 4 : 3}].id; let n = 0; window.__iv = setInterval(() => api("/api/meta", {id, label: "Renamed " + ++n}), 2000);
      window.__r = 0; const r0 = render0; render0 = f => { const t = performance.now(); r0(f); __r += performance.now() - t; }; window.__parse = 0; return 1; })()`);
    await P.cdp("Performance.enable"); const M = async () => Object.fromEntries((await P.cdp("Performance.getMetrics")).metrics.map(x => [x.name, x.value]));
    const a = await M(); on = true; await sleep(20000); on = false; const b = await M();
    out[name] = {polls, http_bytes: Math.round(http), ws_bytes: sock, bytes_per_2_5s: Math.round((http + sock) / 8), json_parse_ms: Math.round(await P.ev("__parse")), render_ms: Math.round(await P.ev("__r")),
      script_ms: Math.round((b.ScriptDuration - a.ScriptDuration) * 1000), main_thread_ms: Math.round((b.TaskDuration - a.TaskDuration) * 1000), heap_mb: +(b.JSHeapUsedSize / 1e6).toFixed(1),
      snap_localStorage_kb: Math.round(await P.ev(`(localStorage.getItem("baton.snap") || "").length / 1024`))};
    const id = await P.ev(`typeof SY === "undefined" ? 0 : (snapT = 0, snapV = "", snapSave(true), new Promise(r => setTimeout(r, 800)).then(() => IDB.get("snap")).then(s => Math.round(JSON.stringify(s).length / 1024)))`); if (id) out[name].snap_indexedDB_kb = id;
    await P.ev("clearInterval(__iv), 1"); await B.close();
  }));
console.log(JSON.stringify(out, null, 1));
