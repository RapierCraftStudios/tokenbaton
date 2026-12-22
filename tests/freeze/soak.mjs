// uses the page the way the owner does, for <seconds>, over the test app's devtools port: every few seconds another view, tab,
// tile or chat, a terminal link clicked, the copilot opened.   node soak.mjs <seconds> [port]
const secs = +process.argv[2], port = process.argv[3] || 9333, sleep = ms => new Promise(r => setTimeout(r, ms));
const list = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json()), t = list.find(t => t.type === "page" && /^http:\/\/127\.0\.0\.1:\d+\/(\?t=|$)/.test(t.url)) || list.find(t => t.type === "page");
const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let n = 0; const pend = {}; ws.onmessage = m => { const d = JSON.parse(m.data); pend[d.id]?.(d); delete pend[d.id]; };
const ev = expression => new Promise(r => { const id = ++n; pend[id] = d => r(d.result?.exceptionDetails ? "ERR " + d.result.exceptionDetails.exception?.description : d.result?.result?.value); ws.send(JSON.stringify({id, method: "Runtime.evaluate", params: {expression, returnByValue: true, awaitPromise: true}})); });
// the test window never has the focus, and without it a.focus() fires no focusin: the page couldn't let go of the link, and the
// browser put that terminal back into the accessibility tree for good (it did in the 2026-12-22 runs). A click gives the focus first.
await new Promise(r => { const id = ++n; pend[id] = r; ws.send(JSON.stringify({id, method: "Emulation.setFocusEmulationEnabled", params: {enabled: true}})); });
const steps = [
  `setMode("inbox"); "chat"`, `setMode("term"); ws.tab = "t3"; saveWs(); render(true); "tab 3"`, `setMode("work"); "work"`, `setMode("term"); ws.tab = "t1"; saveWs(); render(true); "tab 1"`,
  `copToggle(true); "copilot"`, `copToggle(false); "copilot closed"`, `setMode("overview"); "overview"`, `setMode("term"); "term"`,
  `place(D.sessions[Math.floor(Math.random() * D.sessions.length)].id, 3); "another session in tile 4"`,
  `(() => { const a = document.querySelector("pre.scr a.ul"); if (!a) return "no link"; a.focus(); return "link focus: " + document.activeElement.tagName; })()`,
];
const end = Date.now() + secs * 1000; let i = 0; const errs = {}, did = {};
while (Date.now() < end) { const r = String(await ev(steps[i++ % steps.length])); if (r.startsWith("ERR")) errs[r.slice(0, 160)] = (errs[r.slice(0, 160)] || 0) + 1; else did[r] = (did[r] || 0) + 1; await sleep(6000); }
console.log("soak: " + JSON.stringify(did), Object.keys(errs).length ? "ERRORS " + JSON.stringify(errs) : ""); process.exit(0);
