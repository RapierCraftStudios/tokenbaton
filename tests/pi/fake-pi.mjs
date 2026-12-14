#!/usr/bin/env node
// A stand-in pi for tests/pi-sessions.py (never a model call). Like pi 1.0.2 it is a node process named "pi"; it loads
// extensions given with -e (so bin/tokenbaton-pi.mjs runs for real: its state file and its approval gate), writes a
// session file as pi does (~/.pi/agent/sessions/--<folder>--/<time>_<id>.jsonl, or under $PI_CODING_AGENT_DIR), draws
// pi's screen (FAKE_STYLE=frame: the rounded frame pi-glance draws; otherwise two rules) and asks with pi's list
// (→ marks the choice, ↑↓ moves, Enter picks).
// A prompt runs a turn: agent_start, then a bash tool call (`git push origin main` when the prompt says "push",
// else `npm test`) through the extensions' tool_call handlers, then a reply and agent_settled.
// --list-models prints a model table; --session <id> reopens that session; `-- prompt` is submitted at once.
// A turn fails on the provider's limit (as pi records it: stopReason "error", errorMessage) when the account is listed in
// $FAKE_LIMITED or the file $FAKE_LIMITED_FILE (comma-separated, read each turn) or the prompt says LIMIT; "OVERLOAD" fails with a transient error; "FLAKY" fails on the
// limit, then a retry gets through. --session takes an id or a session file.
// $FAKE_OUT gets one JSON line per start: argv, account, the agent dir, the number of ask rules.
import { appendFileSync, existsSync, mkdirSync, readdirSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";
import { randomUUID } from "node:crypto";

process.title = "pi";
const argv = process.argv.slice(2);
if (argv.includes("--list-models")) {
  console.log("provider      model            context  max-out  thinking  images");
  for (const [p, m] of [["openai-codex", "gpt-6-luna"], ["opencode", "big-pickle"], ["opencode", "small-pickle"], ["opencode-go", "go-model"]])
    console.log(`${p.padEnd(14)}${m.padEnd(17)}128K     128K     yes       no`);
  process.exit(0);
}
const exts = [], opt = {};
let first = "";
for (let i = 0; i < argv.length; i++) {
  const a = argv[i];
  if (a === "-e" || a === "--extension") exts.push(argv[++i]);
  else if (["--provider", "--model", "--session", "--tui-mode"].includes(a)) opt[a.slice(2)] = argv[++i];
  else if (a === "--") { first = argv.slice(i + 1).join(" "); break; }
}
const agentDir = process.env.PI_CODING_AGENT_DIR || join(homedir(), ".pi", "agent");
const cwd = process.cwd();
const sdir = join(agentDir, "sessions", "--" + cwd.replace(/^\/+|\/+$/g, "").replace(/\//g, "-") + "--");
mkdirSync(sdir, { recursive: true });
let sid = opt.session || randomUUID();
let sfile = opt.session?.endsWith(".jsonl") ? opt.session : opt.session ? readdirSync(sdir).filter(f => f.endsWith(`_${opt.session}.jsonl`)).map(f => join(sdir, f))[0] : null;
if (opt.session?.endsWith(".jsonl")) sid = opt.session.match(/_([0-9a-f-]+)\.jsonl$/)?.[1] || sid;
if (!sfile) sfile = join(sdir, `${new Date().toISOString().replace(/[:.]/g, "-")}_${sid}.jsonl`);
const rec = o => appendFileSync(sfile, JSON.stringify({ id: randomUUID().slice(0, 8), timestamp: new Date().toISOString(), ...o }) + "\n");
if (!existsSync(sfile)) rec({ type: "session", version: 3, id: sid, cwd });
const provider = opt.provider || (opt.model?.includes("/") ? opt.model.split("/")[0] : "openai-codex");
const model = (opt.model || "gpt-6-luna").split("/").pop();
if (process.env.FAKE_OUT)
  appendFileSync(process.env.FAKE_OUT, JSON.stringify({ argv, sid, resumed: !!opt.session, account: process.env.TOKENBATON_PI_ACCOUNT || "",
    agentDir: process.env.PI_CODING_AGENT_DIR || "", rules: JSON.parse(process.env.TOKENBATON_PI_RULES || "[]").length, provider, model }) + "\n");

// ── screen ──
const log = [];
let box = "", ask = null, turn = 0, working = false;
const W = Math.min(process.stdout.columns || 120, 150);
function draw() {
  const out = ["\x1b[H\x1b[2J", ...log.slice(-14).map(l => l + "\r\n")];
  if (ask) {
    out.push("─".repeat(W) + "\r\n");
    out.push(...ask.title.split("\n").map(l => " " + l + "\r\n"));
    ask.options.forEach((o, k) => out.push((k === ask.sel ? " → " : "   ") + o + "\r\n"));
    out.push(" ↑↓ navigate  enter select  escape/ctrl+c cancel\r\n");
    out.push("─".repeat(W) + "\r\n");
  } else if (process.env.FAKE_STYLE === "frame") {
    out.push(`╭─ ${cwd.split("/").pop()} ${"─".repeat(Math.max(3, W - 60))} ctx 0.0% · ai ${provider}/${model} max ─╮\r\n`);
    out.push("│ " + (box || "") + "\x1b[7m \x1b[0m" + "\r\n", "│\r\n");
    out.push(`╰${"─".repeat(W - 8)} auto ─╯\r\n`);
  } else {
    out.push("─".repeat(W) + "\r\n", (box || "") + "\x1b[7m \x1b[0m\r\n", "─".repeat(W) + "\r\n");
    out.push(cwd + "\r\n", `$0.000 (sub) 0.0%/1.1M (auto)${" ".repeat(20)}(${provider}) ${model} • max`);
  }
  process.stdout.write(out.join(""));
}

// ── a minimal extension API: events, commands, ctx.ui ──
const handlers = {}, commands = {};
const pi = { on: (e, f) => (handlers[e] ||= []).push(f), registerCommand: (n, c) => { commands[n] = c; } };
const ctx = {
  hasUI: true, model: { id: model, provider },
  sessionManager: { getSessionId: () => sid, getSessionFile: () => sfile, getCwd: () => cwd },
  ui: {
    select: (title, options) => new Promise(res => { ask = { title, options, sel: 0, res }; draw(); }),
    notify: msg => { log.push(" " + msg); draw(); },
  },
};
const emit = async (e, ev = {}) => { let r; for (const f of handlers[e] || []) { const x = await f(ev, ctx); if (x !== undefined) r = x; } return r; };
for (const p of exts) (await import(resolve(p))).default(pi);

const account = process.env.TOKENBATON_PI_ACCOUNT || "";
const limitMsg = () => provider === "openai-codex" ? "You have hit your ChatGPT usage limit (plus plan). Try again in ~42 min."
  : '429: {"type":"GoUsageLimitError","message":"5-hour usage limit reached. Resets in 41min. To continue using this model, wait."}';
async function failTurn(text, errorMessage) {
  const m = { role: "assistant", content: [], provider, model, stopReason: "error", errorMessage,
    usage: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, totalTokens: 0, cost: { total: 0 } } };
  rec({ type: "message", message: m });
  await emit("message_end", { message: m });
  log.push(" Error: " + errorMessage);
}

async function run(text) {
  turn++;
  let lim = process.env.FAKE_LIMITED || "";
  try { if (process.env.FAKE_LIMITED_FILE) lim = readFileSync(process.env.FAKE_LIMITED_FILE, "utf8"); } catch {}
  const limited = lim.split(",").map(x => x.trim()).includes(account) || /LIMIT|FLAKY/.test(text);
  const overload = /OVERLOAD/.test(text);
  if (limited || overload) {
    log.push(" > " + text);
    rec({ type: "message", message: { role: "user", content: [{ type: "text", text }], timestamp: Date.now() } });
    working = true; await emit("agent_start");
    await failTurn(text, overload ? "Codex error: Our servers are currently overloaded. Please try again later." : limitMsg());
    if (/FLAKY/.test(text)) {               // pi retries, and this time it gets through
      await new Promise(res => setTimeout(res, 300));
      const ok = { role: "assistant", content: [{ type: "text", text: `Reply ${turn}: done after a retry.` }], provider, model, stopReason: "stop",
        usage: { input: 10, output: 2, cacheRead: 0, cacheWrite: 0, totalTokens: 12, cost: { total: 0.001 } } };
      rec({ type: "message", message: ok }); await emit("message_end", { message: ok });
      log.push(" " + ok.content[0].text);
    }
    working = false; await emit("agent_settled");
    draw();
    return;
  }
  log.push(" > " + text);
  rec({ type: "message", message: { role: "user", content: [{ type: "text", text }], timestamp: Date.now() } });
  working = true; await emit("agent_start");
  const command = /push/.test(text) ? "git push origin main" : "npm test";
  const id = "call_" + turn;
  rec({ type: "message", message: { role: "assistant", content: [{ type: "toolCall", id, name: "bash", arguments: { command } }],
    provider, model, usage: { input: 100, output: 10, cacheRead: 0, cacheWrite: 0, totalTokens: 110, cost: { total: 0 } } } });
  const r = await emit("tool_call", { toolName: "bash", input: { command } });
  rec({ type: "message", message: { role: "toolResult", toolCallId: id, content: [{ type: "text", text: r?.block ? "Blocked: " + r.reason : "ok" }] } });
  log.push(r?.block ? ` ✗ bash ${command} (blocked)` : ` ✓ bash ${command}`);
  await new Promise(res => setTimeout(res, 700));
  const reply = `Reply ${turn}: ${r?.block ? "I did not push." : "done."}`;
  const fin = { role: "assistant", content: [{ type: "text", text: reply }], provider, model, stopReason: "stop",
    usage: { input: 120, output: 12, cacheRead: 0, cacheWrite: 0, totalTokens: 132, cost: { total: 0 } } };
  rec({ type: "message", message: fin });
  await emit("message_end", { message: fin });
  log.push(" " + reply, "");
  working = false; await emit("agent_settled");
  draw();
}

async function submit(text) {
  if (text.trim() === "/quit") { await emit("session_shutdown"); process.stdout.write("\r\n"); process.exit(0); }
  const m = text.match(/^\/([\w-]+)\s*(.*)$/);
  if (m && commands[m[1]]) { await commands[m[1]].handler(m[2], ctx); draw(); return; }
  await run(text);
}

process.stdin.setRawMode(true);
process.stdin.setEncoding("utf8");
await emit("session_start");
draw();
if (first) submit(first);
process.stdin.on("data", data => {
  for (const ch of data.replace(/\x1b\[A/g, "\u0001U").replace(/\x1b\[B/g, "\u0001D")) {
    if (ask) {
      if (ch === "U") ask.sel = Math.max(0, ask.sel - 1);
      else if (ch === "D") ask.sel = Math.min(ask.options.length - 1, ask.sel + 1);
      else if (ch === "\r" || ch === "\n") { const a = ask; ask = null; a.res(a.options[a.sel]); }
      draw();
      continue;
    }
    if (ch === "\u0001") continue;
    if (ch === "\r" || ch === "\n") { const t = box; box = ""; if (t.trim()) submit(t); }
    else if (ch === "\u0015") box = "";
    else if (ch === "\u007f" || ch === "\b") box = box.slice(0, -1);
    else if (ch === "\u0005") {}
    else if (ch >= " ") box += ch;
    draw();
  }
});
