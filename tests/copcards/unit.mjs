// Unit tests for the chat labels (bin/tokenbaton-board-web.html, "a reply's cards and questions in the chat"): the label
// module is cut out of the page and run in node with stand-ins for the page's helpers. No browser, no instance.
//   node tests/copcards/unit.mjs
import {readFileSync} from "node:fs";
const page = readFileSync(new URL("../../bin/tokenbaton-board-web.html", import.meta.url), "utf8");
const srv = readFileSync(new URL("../../bin/tokenbaton-board-web", import.meta.url), "utf8");
const a = page.indexOf("// ── a reply's cards and questions in the chat"), b = page.indexOf("// one message's cards changed (a click on one)");
let fail = 0, n = 0;
const check = (name, ok, got) => { n++; if (ok) console.log("ok  ", name); else { fail++; console.log("FAIL", name, got === undefined ? "" : JSON.stringify(got)); } };
check("label module found in the page", a > 0 && b > a);
const src = page.slice(a, b).replace(/^addEventListener\("keydown"[\s\S]*?\}, true\);\s*$/m, "") + "\n" + page.match(/const fullSaid = [^\n]+/)[0];   // the Escape listener needs a window

// stand-ins for what the module calls
const S0 = {sessions: {"%1": {id: "%1", title: "lanes"}, "%2": {id: "%2", title: "header"}, "%3": {id: "%3", title: "auth-redirect"}}};
const env = {
  COP: {qs: [], qsT: 0, items: [], qst: {}}, D: {decisions: {items: []}}, copSel: null,
  byId: id => S0.sessions[id] || null, nm: s => s.title, named: x => String(x), goalName: g => "goal " + g,
  esc: x => String(x).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"),
  askState: q => q.qst, askClosed: () => null, aaBusy: c => ["queued", "checking", "running"].includes(c.aauto) || ["page", "claimed"].includes(c.auto),
  aaWait: c => !c.done && !c.dismissed && (c.aauto === "queued" || c.auto === "queued" || c.auto === "page"),
  decSame: (x, c) => x.do === c.do && (x.to || "") === (c.to || "") && (x.text || "") === (c.text || ""), cardOutdated: () => "",
  decD: () => env.D.decisions, decItems: () => [], cardHTML: (c, mi, ci) => `<div class="card" data-card="${mi}:${ci}"></div>`, askHTML: () => `<div class="dq"></div>`,
};
const names = Object.keys(env);
const M = new Function(...names, src + "\nreturn {labInfo, labHTML, labsHTML, notesHTML, decLocal, labList, LAB_GAP};")(...names.map(k => env[k]));
const now = Date.now(), fresh = {k: "ai", doneAt: now - 1000}, old = {k: "ai", doneAt: now - 5 * 60000};
const card = (o = {}) => Object.assign({do: "send", to: "%1", text: "go", why: "ready"}, o);
const held = c => [{kind: "approval", id: "c:1", card: {do: c.do, to: c.to, text: c.text}}];
const L = (c, it = fresh, S = []) => M.labInfo(c, 0, it, S);
const T = x => `${x.head} · ${x.st}`;

// 1. text: verb → session · state
check("pending send: 'send → lanes · waiting'", T(L(card())) === "send → lanes · waiting", T(L(card())));
check("pending is the open class", L(card()).cls === "open");
check("exit done: 'exit → header · ended', muted", (x => T(x) === "exit → header · ended" && x.cls === "done")(L(card({do: "exit", to: "%2", done: "ended"}))), T(L(card({do: "exit", to: "%2", done: "ended"}))));
check("done: the title carries the server's whole result", /title="start → x · started in worktree fix \(fix\) · on tracker k1"/.test(M.labHTML(card({do: "new", to: "", name: "x", done: "started in worktree fix (fix) · on tracker k1"}), 0, 0, fresh, [])));
check("an exit card from before 2026-12-30, stored as blocked: waits on you like any card", T(L(card({do: "exit", to: "%2", text: undefined, blocked: "untracked files"}), fresh, null)) === "exit → header · waiting");
check("…and Approve all takes it", (x => x.length === 1 && x[0].batch)((env.COP.items = [{k: "ai", doneAt: now - 3000, acts: [card({do: "exit", to: "%2", text: undefined, blocked: "untracked files"})]}], M.decLocal([]))));
check("a card on its timer is one Approve all takes; one being run is not", [{aauto: "queued"}, {auto: "queued"}, {aauto: "running"}, {auto: "claimed"}].map(o => { env.COP.items = [{k: "ai", doneAt: now - 5 * 60000, acts: [card(o)]}]; return M.decLocal([])[0]?.batch; }).join() === "true,true,false,false");
env.COP.items = [];
check("couldn't run: the title says why", /title="exit → header · couldn&#39;t run: can&#39;t end it now|title="exit → header · couldn't run: can't end it now/.test(M.labHTML(card({do: "exit", to: "%2", invalid: "can't end it now: untracked files"}), 0, 0, fresh, [])), M.labHTML(card({do: "exit", to: "%2", invalid: "can't end it now: untracked files"}), 0, 0, fresh, []));
check("send done: 'sent', the server's long text cut at its note", T(L(card({done: "sent (it had changed: was idle, now busy)"}))) === "send → lanes · sent");
check("approved, in flight: 'sending…' is busy", (x => x.st === "sending…" && x.cls === "busy")(L(card({done: "sending…"}))));
check("approve-all queued: 'approved', busy", (x => x.st === "approved" && x.cls === "busy")(L(card({done: "approved · queued"}))));
check("auto-approved queued: 'auto in' with its due time", (x => x.st === "auto in " && x.due === 123 && x.cls === "busy")(L(card({aauto: "queued", adue: 123}))));
check("wake card running by itself: 'auto in'", L(card({auto: "page", due: 9})).due === 9);
check("auto-approved checking/running: 'auto-running…'", L(card({aauto: "running"})).st === "auto-running…");
check("dismissed: muted", (x => x.st === "dismissed" && x.cls === "done")(L(card({dismissed: true}))));
check("couldn't run: muted", (x => x.st === "couldn't run" && x.cls.includes("done"))(L(card({invalid: "gone"}))));
check("undone: muted", L(card({auto: "undone"})).st === "undone");
check("failed approve stays open with its reason", (x => x.st === "failed: boom" && x.cls.startsWith("open"))(L(card({stale: "boom"}))));
const rc = card(); check("retired by the copilot (the tray's retired item): 'retired', sticky", (x => x.st === "retired" && rc.retired === 1 && L(rc, fresh, []).st === "retired")(L(rc, fresh, [{kind: "approval", retired: {reason: "x"}, card: {do: "send", to: "%1", text: "go"}}])));
check("press key: 'press 1 → lanes'", L(card({do: "key", key: "1"})).head === "press 1 → lanes");
check("new session: 'start → <name>'", L(card({do: "new", to: "", dir: "/home/x/proj", name: "fix-cards"})).head === "start → fix-cards");
check("new session without a name: the folder", L(card({do: "new", to: "", dir: "/home/x/proj"})).head === "start → proj");

// 2. a pending card after the gap: held by the server tray → waiting; not held → no longer waiting (handled elsewhere / expired)
const c2 = card();
check("old reply, the tray holds it: waiting", L(c2, old, held(c2)).st === "waiting");
check("old reply, the tray doesn't: 'no longer waiting', muted", (x => x.st === "no longer waiting" && x.cls === "done")(L(c2, old, [])));
check("tray not loaded yet (null): no verdict, waiting", L(c2, old, null).st === "waiting");
check("snoozed in the tray: 'snoozed', muted", (x => x.st === "snoozed" && x.cls === "done")(L(c2, fresh, [Object.assign({_later: 1}, held(c2)[0])])));

// 3. asks: question title, open → answered with the pick
const ask = (o = {}) => Object.assign({do: "ask", q: "q7", t: 1, title: "free disk?", options: ["yes", "no"]}, o);
env.COP.qs = [{id: "q7"}];
check("open ask: 'ask: free disk? · open'", T(L(ask())) === "ask: free disk? · open", T(L(ask())));
check("answered here: 'answered: yes', muted", (x => x.st === "answered: yes" && x.cls === "done")(L(ask({answered: "yes"}))));
env.COP.qst = {"q7@99": {qid: "q7", st: "done", pick: "Yes", t0: now}};
check("answered from the tray under the record's id@t: shows the pick", L(ask()).st === "answered: Yes", L(ask()));
env.COP.qst = {};
check("answered from the tray (qst done): shows the pick", L(ask({qst: {st: "done", pick: "no"}})).st === "answered: no");
check("answer sending: busy", L(ask({qst: {st: "sending"}})).cls === "busy");
check("answer failed: open, says so", (x => x.cls.startsWith("open") && /didn't/.test(x.st))(L(ask({qst: {st: "error"}}))));
check("dismissed question: muted", L(ask({qdismissed: true})).st === "dismissed");
check("snoozed question: 'snoozed'", L(ask(), fresh, [{_later: 1, kind: "question", q: "q7"}]).st === "snoozed");
env.COP.qs = [];
check("closed elsewhere (not in the open list after the reply): 'closed'", L(ask(), {k: "ai", doneAt: 0}).st === "closed");

// 4. markup: one button per card/question, never the option cards, one line, title = full text, no buttons inside
const it = {k: "ai", doneAt: now, acts: [card(), ask(), card({q: "q7", for: "yes", text: "opt"}), card({do: "exit", to: "%2", done: "ended"})]};
env.COP.qs = [{id: "q7"}];
const h = M.labsHTML(it, 4, []);
check("one label per card and question; a question's option cards get none", (h.match(/class="clab /g) || []).length === 3, h);
check("labels carry data-lab mi:ci", /data-lab="4:0"/.test(h) && /data-lab="4:1"/.test(h) && /data-lab="4:3"/.test(h) && !/data-lab="4:2"/.test(h));
check("title and aria-label hold the full text", /title="send → lanes · waiting"/.test(h) && /aria-label="send → lanes · waiting: open in Decisions"/.test(h));
check("no actionable markup in a label row (no data-cx, data-qo, textarea, nested button)", !/data-cx|data-qo|data-all|<textarea|<button[^>]*>[^<]*<button/.test(h));
check("a label is head + state spans (each ellipsised by CSS)", /<span class="clh">send → lanes<\/span><span class="cls">waiting<\/span>/.test(h), h);
const hd = M.labHTML(card({aauto: "queued", adue: now / 1000 + 42}), 1, 0, fresh, []);
check("countdown label: 'auto in <b data-due>42</b> s' (the page's ticker updates it)", /auto in <b data-due="[\d.]+">4[12]<\/b> s/.test(hd), hd);
check("no labels for a reply without cards", M.labsHTML({k: "ai", acts: []}, 0, []) === "");
check("escaped: a session name with markup", !/<b>x/.test(M.labHTML(card({do: "new", to: "", name: "<b>x"}), 0, 0, fresh, [])));

// 5. notes: one muted line
const nt = M.notesHTML({mem: [{op: "remembered", name: "release-window"}], trk: [{op: "updated", title: "2.8 release"}], ret: ["retired c:ab12: superseded"]});
check("notes: one line, remember · tracker · retire", /^<div class="cnotes" title="[^"]+">remembered release-window · updated tracker 2.8 release · retired: superseded<\/div>$/.test(nt), nt);
check("notes: a failure marks the line", /class="cnotes bad"/.test(M.notesHTML({mem: [{op: "failed", name: "x", error: "disk"}]})));
check("no notes: nothing", M.notesHTML({}) === "");

// 6. decLocal: this page's own tray items, only in the gap or the undo window
env.COP.items = [{k: "you"}, {k: "ai", doneAt: now - 3000, acts: [card(), card({to: "%2", text: "b"}), ask(), card({done: "sent"})]}, {k: "ai", doneAt: now - 5 * 60000, acts: [card({to: "%3", text: "c"}), card({to: "%3", text: "d", aauto: "queued", adue: 1})]}];
env.COP.qs = [{id: "q7"}];
let loc = M.decLocal([]);
check("fresh reply: its pending cards and open ask are local tray items", ["1:0", "1:1", "1:2"].every(k => loc.some(x => `${x.mi}:${x.ci}` === k)), loc.map(x => x.id));
check("handled card: not in the tray", !loc.some(x => x.id === "l:1:3"));
check("old reply's pending card: not local (the server's tray is the truth)", !loc.some(x => x.id === "l:2:0"));
check("a card in its undo window is local, whatever its age (its Undo lives in the tray)", loc.some(x => x.id === "l:2:1" && x.busy));
loc = M.decLocal([{kind: "approval", card: {do: "send", to: "%1", text: "go"}}, {kind: "question", q: "q7"}]);
check("the server holds it: no local copy (no duplicate)", !loc.some(x => x.id === "l:1:0" || x.id === "l:1:2") && loc.some(x => x.id === "l:1:1"));
// the tray stays still (owner, 2026-12-28): the server's copy comes first, and a card auto mode checks doesn't leave and come back
env.COP.items = [{k: "ai", doneAt: Date.now(), acts: [card(), ask(), card({to: "%2", text: "b", stale: "boom"}), card({to: "%3", text: "c", aauto: "queued", adue: 1})]}];
check("a reply just in: its cards wait for the server's copy, a refused one and one about to run don't", M.decLocal([]).map(x => x.id).join() === "l:0:2,l:0:3", M.decLocal([]).map(x => x.id));
check("a card auto mode is checking or running stays in the tray", ["queued", "checking", "running"].every(aauto => { env.COP.items = [{k: "ai", doneAt: now - 5 * 60000, acts: [card({aauto})]}]; return M.decLocal([]).length === 1 && M.decLocal([])[0].busy; }));
check("local ids are l:<mi>:<ci> with kind", loc.every(x => /^l:\d+:\d+$/.test(x.id) && ["approval", "question"].includes(x.kind)));

// 6b. approve-all on this page's own items (copApproveAll): a refused or unanswered card is back in the tray, and in its
// count, with the answer; its click's "gone" mark (3 s or more) must not hide it (sessionflow page e2e, 2026-12-28)
{
  const fn = page.slice(page.indexOf("async function copApproveAll("), page.indexOf("const fullNote ="));
  const failFn = page.match(/^function decFail\(.*$/m)[0];
  const run = async lines => {
    const acts = [card({do: "exit", text: undefined}), card({do: "exit", to: "%2", text: undefined}), card({do: "exit", to: "%3", text: undefined})];
    const COP = {items: [{k: "you", t: "go"}, {k: "ai", doneAt: Date.now(), acts}]}, toasts = [];
    const DEC = {gone: new Map([0, 1, 2].map(i => [`l:1:${i}`, Date.now()])), v: 0}, atFail = [];
    const bytes = new TextEncoder().encode(lines.map(l => JSON.stringify(l) + "\n").join("")); let sent = false;
    const g = {COP, DEC, D: {tmux: ["t"]}, $: () => null, byId: env.byId, aaWait: () => false, aaBusy: () => false, BATCH_DO: new Set(["exit"]), TAG: {}, labSync() {}, copDraw() {},
      requestAnimationFrame: f => f(), copApprove() {}, draftDrop() {}, draftSent() {}, pendingNew: [], BH: () => ({}), poll() {}, named: String, decTr: x => x, labTarget: c => c.to, LAB_VERB: {exit: "exit"},
      toast: m => toasts.push(m), decDraw: () => atFail.push([...DEC.gone.keys()].join()),
      fetch: async () => ({ok: true, body: {getReader: () => ({read: async () => sent ? {done: true} : (sent = true, {done: false, value: bytes})})}})};
    await new Function(...Object.keys(g), `${failFn}\n${fn}\nreturn copApproveAll;`)(...Object.values(g))(1, null);
    return {acts, gone: [...DEC.gone.keys()], toasts, atFail};
  };
  const r = await run([{i: 0, done: "ended"}, {i: 1, error: "not ending it: it is showing a prompt"}]);
  check("approve-all: the card that ran keeps its mark (it stays out of the tray)", r.acts[0].done === "ended" && r.gone.join() === "l:1:0", r.gone);
  check("approve-all: the refused card is unmarked and the tray redrawn at once, with its reason", !r.acts[1].done && r.acts[1].stale === "not ending it: it is showing a prompt" && r.atFail[0] === "l:1:0,l:1:2" && r.toasts.some(m => /not ending it: it is showing a prompt/.test(m)), r);
  check("approve-all: a card with no answer is back too", !r.acts[2].done && /didn't go through/.test(r.acts[2].stale) && !r.gone.includes("l:1:2"), r);
}

// 6c. Run now (aaNow, aaTake) and the page's own timer (aaRun), as they are in the page
{
  const cut = (from, to) => page.slice(page.indexOf(from), page.indexOf(to));
  const fns = cut("const aaWait = c =>", "const aaWhy = a =>") + cut("async function aaRun(", "setInterval(() => { if (!COP.items) return; const now");
  const make = (c, {take = {ok: true}, slowCheck = 0} = {}) => {
    const runs = [], calls = [], toasts = [], COP = {items: [{acts: [c]}]};
    const g = {COP, AA: {on: true, data: {}}, aaLoad() {}, aaLog() {}, copDraw() {}, $: () => null, toast: m => toasts.push(m),
      api: async (path, b) => { calls.push(path); await new Promise(r => setTimeout(r, path.endsWith("/check") ? slowCheck : 5)); return path.endsWith("/now") ? take : {why: ""}; },
      copApprove: async () => { runs.push(c.aauto === "running" ? "timer" : "click"); c.done = "sending…"; await new Promise(r => setTimeout(r, 5)); c.done = "sent"; }};
    return {...new Function(...Object.keys(g), fns + "\nreturn {aaNow, aaRun, aaWait};")(...Object.values(g)), runs, calls, toasts, c};
  };
  const btn = () => ({disabled: false});
  let m = make(card({aauto: "queued", adue: 1}));
  await Promise.all([m.aaNow(0, 0, btn()), m.aaNow(0, 0, btn())]);
  check("Run now on the page's own timer, clicked twice: runs once, as a click", m.runs.join() === "click" && !m.calls.length, m);
  await m.aaRun(0, 0);
  check("…and the timer's end runs nothing more", m.runs.join() === "click", m.runs);
  m = make(card({aauto: "queued", adue: 1}), {slowCheck: 20});
  const timer = m.aaRun(0, 0); await m.aaNow(0, 0, btn()); await timer;
  check("a click right as the timer ends (it is checking the card): once, as a click", m.runs.join() === "click", m.runs);
  m = make(card({aauto: "queued", adue: 1})); const t2 = m.aaRun(0, 0); await new Promise(r => setTimeout(r, 3)); await t2; await m.aaNow(0, 0, btn());
  check("a click after the timer ran it: nothing again", m.runs.join() === "timer", m.runs);
  m = make(card({auto: "queued", due: 1, wake: 3, wi: 0}));
  await Promise.all([m.aaNow(0, 0, btn()), m.aaNow(0, 0, btn())]);
  check("Run now on the server's timer, clicked twice: taken off it once, then run once", m.runs.join() === "click" && m.calls.join() === "/api/copilot/auto/now", m);
  m = make(card({auto: "queued", due: 1, wake: 3, wi: 0}), {take: {done: "sent"}}); await m.aaNow(0, 0, btn());
  check("the server's timer was first: its result, nothing run, no error", !m.runs.length && m.c.done === "sent" && m.c.auto === "done" && !m.toasts.length, m);
  m = make(card({auto: "queued", due: 1, wake: 3, wi: 0}), {take: {why: "it was undone"}}); await m.aaNow(0, 0, btn());
  check("undone on another page: said, nothing run", !m.runs.length && m.toasts.join() === "it was undone", m);
}
check("Run now stands next to both countdowns' Undo", (page.match(/">Undo<\/button>\$\{runNow\}`/g) || []).length === 2);

// 7. the page itself: nothing actionable in the chat body any more; the server sends retire notes
const ci = page.slice(page.indexOf("function copItemHTML("), page.indexOf("// ── a reply's cards and questions in the chat"));
check("copItemHTML draws labels and notes, not cards, asks or approve-all", /labsHTML\(it, mi\)/.test(ci) && /notesHTML\(it\)/.test(ci) && !/cardHTML\(|askHTML\(|data-all=/.test(ci));
check("activity line: only the card count when the reply's labels carry the states", /it\.acts\?\.length \? "" : `: \$\{Object\.entries\(cnt\)/.test(page));
const ab = page.slice(page.indexOf("function aiBody("), page.indexOf("function askRec("));
check("aiBody no longer draws asks", !/askHTML/.test(ab));
check("decItems includes this page's local items", /function decItems\(\)[\s\S]{0,300}decLocal\(\[\.\.\.S, \.\.\.\(decD\(\)\.later/.test(page));
check("tray draws a local item with the chat's own card / ask markup", /if \(x\.local\) return decLocalHTML\(x\)/.test(page));
check("decDraw keeps the labels in step (labSync)", /labSync\(\);\s*const st = \$\("#decsheet \.dst"\)/.test(page));
check("a dismiss (or retract) in the tray marks the chat's copy (no local resurrection)", /if \(op === "dismiss" || op === "retract"\) decChatMark\(x\)/.test(page) && /l\.c\.dismissed = true/.test(page));
check("a tray answer to a question whose option cards are on this page runs them here (the chat's own path)", /const S = q\.qst = \{qid: x\.q, title: x\.title, pick, oi, cards, st: "sending"/.test(page));
check("a failed approve from the tray's approve-all marks the reply's card (its label says why)", /if \(r\.error\) \{ if \(a && !a\.done\) \{ a\.stale = r\.error/.test(page));
check("the tray's approval shows a new session's name/group/worktree/tracker and an exit's condition", /function decCardMeta\(c\)/.test(page) && /\+ decCardMeta\(c\)/.test(page));
check("Escape after a jump goes back to the label", /DEC\.from = null; if \(DEC\.sheet\) decSheet\(false\);\s*\$\(`#coplog \.clab\[data-lab="\$\{k\}"\]`\)\?\.focus\(\)/.test(page));
check("server: the done event carries the retire notes", /"t": "done", "actions": acts, [^\n]*"retired": rec\.get\("retired"\) or \[\]/.test(srv));
// anti-slop: the label CSS
// the labels' own section (up to the next section's comment), and every rule elsewhere in the style sheet that names them
const cssAt = page.indexOf("/* chat labels (labsHTML)"), cssTo = page.indexOf("\n/* ", cssAt + 1);
const css = page.slice(cssAt, cssTo) + (page.slice(0, cssAt) + page.slice(cssTo, page.indexOf("</style>", cssTo))).split("\n").filter(l => /\.(clabs?|clh|cls|cnotes)\b[^{}]*\{/.test(l) && !/^\s*(\/\/|const |return )/.test(l)).join("\n");
check("labels: their CSS section found", cssAt > 0 && cssTo > cssAt && /\.clab\{/.test(css) && css.length < 6000, css.length);
check("labels: no gradient, glow, blur, shadow or radius", !/gradient|blur|box-shadow|text-shadow/.test(css) && /border-radius:0/.test(css));
check("labels: one 140 ms ease-out, none under reduced motion", /140ms ease-out/.test(css) && !/\b(?!140)\d+ms/.test(css) && /prefers-reduced-motion:reduce\)\{\.clab\{transition:none\}/.test(css));
check("labels: fixed height on desktop (26 px) and touch (44 px), one line", /\.clab\{[^}]*height:26px/.test(css) && /\.clab\{height:44px/.test(css) && /white-space:nowrap/.test(css));
check("labels: weight 400 only (the panel's two weights are 400/600)", !/font-weight:(?!400)\d+/.test(css));
console.log(`\n${n - fail}/${n} passed`);
process.exit(fail ? 1 : 0);
