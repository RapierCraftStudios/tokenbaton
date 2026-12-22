// each suspect on its own, 8 s, far harder than baton does it, in the running test app (no assistive tech): the main process's CPU
//   node suspects.mjs <main pid> [port]
import {execFileSync} from "node:child_process";
const pid = process.argv[2], port = process.argv[3] || 9333, sleep = ms => new Promise(r => setTimeout(r, ms));
const t = (await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json())).find(t => t.type === "page" && !/view=/.test(t.url));
const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r); let n = 0; const p = {}; ws.onmessage = m => { const d = JSON.parse(m.data); p[d.id]?.(d); };
const ev = e => new Promise(r => { const id = ++n; p[id] = d => r(d.result?.exceptionDetails ? "ERR " + d.result.exceptionDetails.exception?.description : d.result?.result?.value); ws.send(JSON.stringify({id, method: "Runtime.evaluate", params: {expression: e, returnByValue: true, awaitPromise: true}})); });
const cpu = () => +execFileSync("powershell", ["-NoProfile", "-Command", `(Get-Process -Id ${pid}).CPU.ToString([Globalization.CultureInfo]::InvariantCulture)`]).toString();
const loop = (every, body) => `(async () => { const end = Date.now() + 8000; let k = 0; while (Date.now() < end) { ${body}; k++; await new Promise(r => setTimeout(r, ${every})); } return k; })()`;
for (const [name, e] of [
  ["nothing extra", loop(1000, "")],
  ["localStorage: 1.6 MB, 4 a second", loop(250, `localStorage.setItem("baton.freeze", String(k) + "x".repeat(800000))`)],
  ["BroadcastChannel: 800 KB, 10 a second", `(() => { window._fb = new BroadcastChannel("freeze-test"); return ${loop(100, `_fb.postMessage({txt: String(k) + "x".repeat(800000)})`)}; })()`],
  ["console messages: 1000 a second", loop(100, `for (let i = 0; i < 100; i++) console.info("freeze test " + i)`)],
  ["pop-outs: one opened and closed every 2 s", loop(1000, `console.info("baton-app:" + (k % 2 ? "dock " : "pop ") + JSON.stringify({view: "tab:t3", x: 10, y: 10, w: 800, h: 600}))`)],
]) { const c = cpu(), at = new Date().toISOString().slice(11, 19), k = await ev(e); console.log(`${at}  ${name.padEnd(44)} n=${k}  main process CPU ${(100 * (cpu() - c) / 8).toFixed(0)}% of one core`); await sleep(500); }
await ev(`localStorage.removeItem("baton.freeze"); 1`); process.exit(0);
