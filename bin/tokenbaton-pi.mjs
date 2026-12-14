// tokenbaton's pi extension (harness layer, step 7). Loaded by `tokenbaton pi` (bin/tokenbaton-agent run) only:
// your own pi windows never load it. It does two things:
// 1. State for baton: $TOKENBATON_PI_STATE/<pid>.json says what pi is doing (working, your move, or asking you, with
//    the question and its options), its session id and file, model, provider and account. pi keeps no session file
//    open, so baton reads this instead of guessing from the screen.
// 2. Approvals, as Codex's command rules do for baton-started Codex sessions (owner decision 2026-12-14): before a bash
//    command that matches baton's ask list (git push, gh pr merge, gh release, gh workflow run, deploy commands and
//    this repo's deploy scripts; $TOKENBATON_PI_RULES) or an rm of a path outside the working folder, and before a
//    write or edit outside it, pi stops and asks; baton shows that as 'needs you' with the options. pi has no sandbox:
//    this gate is the whole of it.
// Nothing is sent anywhere; the state file holds no prompt text beyond the question asked.
import { mkdirSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { isAbsolute, join, relative, resolve } from "node:path";

const YES = "Yes, run it";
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
  let st = { pid: process.pid, state: "idle", since: Date.now() / 1000, account: process.env.TOKENBATON_PI_ACCOUNT || "" };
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
  pi.on("agent_start", async (_e, ctx) => save({ state: "busy", since: now(), ask: null }, ctx));
  pi.on("agent_settled", async (_e, ctx) => save({ state: "idle", since: now(), ask: null }, ctx));
  pi.on("session_shutdown", async () => { try { rmSync(file, { force: true }); } catch {} });

  async function gate(tool, input, ctx) {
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
