// tokenbaton's pi extension (harness layer, step 7). Loaded by `tokenbaton pi` (bin/tokenbaton-agent run) only:
// your own pi windows never load it. It does three things:
// 1. State for baton: $TOKENBATON_PI_STATE/<pid>.json says what pi is doing (working, your move, or asking you, with
//    the question and its options), its session id and file, model, provider and account. pi keeps no session file
//    open, so baton reads this instead of guessing from the screen.
// 2. Approvals, as Codex's command rules do for baton-started Codex sessions (owner decision 2026-12-14): before a bash
//    command that matches baton's ask list (git push, gh pr merge, gh release, gh workflow run, deploy commands and
//    this repo's deploy scripts; $TOKENBATON_PI_RULES) or an rm of a path outside the working folder, and before a
//    write or edit outside it, pi stops and asks; baton shows that as 'needs you' with the options. pi has no sandbox:
//    this gate is the whole of it.
// 3. The brief ($TOKENBATON_PI_BRIEF, bin/tokenbaton-brief: peers, hosts, shared folders) as a section of the system prompt,
//    set at each run, so a resumed session has it too. Not --append-system-prompt: that hides the user's APPEND_SYSTEM.md.
// Nothing is sent anywhere; the state file holds no prompt text beyond the question asked.
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { isAbsolute, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const PEERGATE = fileURLToPath(new URL("./tokenbaton-peergate", import.meta.url));

// where baton marks this pane while a peer's message is what it works on (as bin/tokenbaton-peergate's mark_path)
export function peerMark(env) {
  const pane = (env.TMUX_PANE || "").match(/^%(\d+)$/), srv = (env.TMUX || "").split(",")[1];
  return pane && /^\d+$/.test(srv || "") ? join(env.TOKENBATON_HOME || join(homedir(), ".tokenbaton"), "peer-turn", `${pane[1]}.${srv}`) : "";
}

// baton's note that a message waits, once (bin/peermsg.py note): it goes out with a tool's result
export function peerNote(env) {
  const f = peerMark(env).replace(/peer-turn(?=\/[^/]+$)/, "peer-note");
  if (!f || !existsSync(f)) return "";
  const mine = `${f}.${process.pid}`;
  try {
    renameSync(f, mine);
    return String(JSON.parse(readFileSync(mine, "utf8")).hookSpecificOutput.additionalContext || "");
  } catch { return ""; } finally { rmSync(mine, { force: true }); }
}

const YES = "Yes, run it";

// a provider's limit or quota (seen in pi sessions here: opencode-go's GoUsageLimitError "5-hour usage limit reached.
// Resets in 41min", ChatGPT's "You have hit your ChatGPT usage limit ... Try again in ~12 min", opencode's CreditsError
// "Insufficient balance"); not a transient error (overloaded, fetch failed, WebSocket error)
export const LIMIT_RE = /usage limit|UsageLimitError|CreditsError|Insufficient balance|insufficient_quota|exceeded your current quota|quota exceeded/i;

// seconds until the limit lifts, from the message ("Resets in 1hr 5min", "Try again in ~12 min"), or 0 when it doesn't say
export function resetsIn(msg) {
  const m = String(msg || "").match(/(?:resets?|try again) in ~?\s*(?:(\d+)\s*(?:hr|hours?|h)\b)?\s*(?:(\d+)\s*(?:min|minutes?|m)\b)?/i);
  if (!m || (!m[1] && !m[2])) return 0;
  return (+(m[1] || 0)) * 3600 + (+(m[2] || 0)) * 60;
}
const NO = "No, and tell pi what to do instead";

// the ask list: [[words...], why] (from tokenbaton-agent, the same list Codex gets as command rules)
export function rulesFrom(env) {
  try {
    const r = JSON.parse(env.TOKENBATON_PI_RULES || "[]");
    return Array.isArray(r) ? r.filter(x => Array.isArray(x) && Array.isArray(x[0]) && x[0].length) : [];
  } catch {
    return [];
  }
}

const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

function outside(p, cwd) {
  if (!p || p.startsWith("-")) return false;
  const q = p.replace(/^~(?=\/|$)/, homedir()).replace(/^["']|["']$/g, "");
  const abs = isAbsolute(q) ? q : resolve(cwd, q);
  const rel = relative(cwd, abs);
  return rel === ".." || rel.startsWith("../") || (isAbsolute(rel) && rel !== "");
}

// why this tool call needs the owner's OK, or "" when it doesn't
export function needsApproval(tool, input, cwd, rules) {
  input = input || {};
  if (tool === "bash") {
    const cmd = String(input.command || "");
    // a rule's words at the start of the command or after a shell separator, also inside bash -c '...'
    for (const [words, why] of rules) {
      const re = new RegExp(`(^|[;&|(\\n'"\`]|\\$\\()\\s*(?:sudo\\s+|env\\s+(?:\\w+=\\S*\\s+)*)?${words.map(esc).join("\\s+")}(?=$|[\\s;&|)'"\`])`);
      if (re.test(cmd)) return why || `${words.join(" ")} needs your OK`;
    }
    for (const seg of cmd.split(/[;&|\n]+|\$\(|`/)) {
      const w = seg.trim().replace(/^(?:sudo\s+)/, "").split(/\s+/);
      if (w[0] === "rm" && w.slice(1).some(a => outside(a, cwd))) return "rm of a path outside the working folder";
    }
    return "";
  }
  if (tool === "write" || tool === "edit") {
    const p = input.path || input.file_path || input.filePath || "";
    if (outside(String(p), cwd)) return `${tool} outside the working folder`;
  }
  return "";
}

function describe(tool, input) {
  if (tool === "bash") return `$ ${String(input?.command || "").slice(0, 400)}`;
  return `${tool} ${String(input?.path || input?.file_path || input?.filePath || "")}`;
}

export default function (pi) {
  const dir = process.env.TOKENBATON_PI_STATE;
  if (!dir) return;                              // not started by tokenbaton: do nothing
  const rules = rulesFrom(process.env);
  const file = join(dir, `${process.pid}.json`);
  let st = { pid: process.pid, gate: 1, state: "idle", since: Date.now() / 1000, account: process.env.TOKENBATON_PI_ACCOUNT || "" };
  const save = (patch, ctx) => {
    const sm = ctx?.sessionManager;
    st = { ...st, ...patch,
      sid: sm?.getSessionId?.() || st.sid || "", file: sm?.getSessionFile?.() || st.file || "", cwd: sm?.getCwd?.() || st.cwd || process.cwd(),
      model: ctx?.model?.id || st.model || "", provider: ctx?.model?.provider || st.provider || "" };
    try {
      mkdirSync(dir, { recursive: true });
      writeFileSync(file + ".tmp", JSON.stringify(st));
      renameSync(file + ".tmp", file);
    } catch {}
  };
  const now = () => Date.now() / 1000;

  pi.on("session_start", async (_e, ctx) => save({ state: "idle", since: now(), ask: null }, ctx));
  pi.on("before_agent_start", async e => {
    const brief = process.env.TOKENBATON_PI_BRIEF, sections = e?.systemPromptOptions?.sections;
    if (brief && sections) sections.tokenbaton = brief;
  });
  pi.on("agent_start", async (_e, ctx) => save({ state: "busy", since: now(), ask: null, limit: null }, ctx));
  // a turn that ended on the provider's limit: baton moves the session to a pi account with room (another pool)
  pi.on("message_end", async (e, ctx) => {
    const m = e?.message;
    if (m?.role === "assistant" && m.stopReason !== "error" && st.limit) save({ limit: null }, ctx);   // a retry got through
    if (m?.role === "assistant" && m.stopReason === "error" && LIMIT_RE.test(String(m.errorMessage || ""))) {
      const secs = resetsIn(m.errorMessage);
      save({ limit: { message: String(m.errorMessage).slice(0, 240), provider: m.provider || ctx?.model?.provider || "",
                      at: now(), until: secs ? now() + secs : 0 } }, ctx);
    }
  });
  pi.on("agent_settled", async (_e, ctx) => save({ state: "idle", since: now(), ask: null }, ctx));
  pi.on("session_shutdown", async () => { try { rmSync(file, { force: true }); } catch {} });

  // a turn another session's message started: what it may not do is refused, not asked (bin/tokenbaton-peergate)
  const peer = (mode, ev) => {
    const mark = peerMark(process.env);
    if (!mark || !existsSync(mark)) return "";
    const r = spawnSync("python3", ["-I", PEERGATE, mode], { input: JSON.stringify(ev), encoding: "utf8", timeout: 20000 });
    if (r.status !== 0) return "baton couldn't check this call, and another session's message started this turn";
    try { return r.stdout ? JSON.parse(r.stdout).hookSpecificOutput.permissionDecisionReason : ""; } catch { return "baton couldn't check this call"; }
  };
  pi.on("input", async e => { peer("prompt", { prompt: String(e?.text || "") }); });

  async function gate(tool, input, ctx) {
    const no = peer("pre", { tool_name: tool === "bash" ? "Bash" : tool, tool_input: input || {}, cwd: st.cwd || process.cwd() });
    if (no) return { block: true, reason: no };
    const why = needsApproval(tool, input, st.cwd || ctx?.sessionManager?.getCwd?.() || process.cwd(), rules);
    if (!why) return undefined;
    if (!ctx?.hasUI) return { block: true, reason: `tokenbaton: ${why}; no one to ask` };
    const question = `tokenbaton: ${why}\n\n  ${describe(tool, input)}\n\nRun it?`;
    const was = st.state;
    save({ state: "ask", since: now(), ask: { question, options: [YES, NO], why } }, ctx);
    let choice;
    try {
      choice = await ctx.ui.select(question, [YES, NO]);
    } finally {
      save({ state: was === "ask" ? "busy" : was, since: now(), ask: null }, ctx);
    }
    if (choice !== YES) return { block: true, reason: `The user did not approve this (${why}). Ask them what to do instead.` };
    return undefined;
  }

  pi.on("tool_call", async (event, ctx) => gate(event.toolName, event.input, ctx));
  pi.on("tool_result", async event => {
    const text = peerNote(process.env);
    return text ? { content: [...(event.content || []), { type: "text", text }] } : undefined;
  });

  if (process.env.TOKENBATON_PI_SELFTEST === "1") {   // tests only: ask as the gate would, without a model call
    pi.registerCommand("tokenbaton-selftest", {
      description: "tokenbaton test: run the approval gate on a command",
      handler: async (args, ctx) => {
        const r = await gate("bash", { command: String(args || "git push origin main") }, ctx);
        ctx.ui.notify(r?.block ? "selftest: blocked" : "selftest: allowed", "info");
      },
    });
  }
}
