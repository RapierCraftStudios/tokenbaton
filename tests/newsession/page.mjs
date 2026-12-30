// Start session with a harness, an account and a model, in a real browser against a TEST instance only
// (tests/newsession/e2e.sh starts it).   BATON_TEST_TOKEN=.. node tests/newsession/page.mjs http://<host>:<test port>
// Desktop 1440: the overlay shows harness chips (Claude Code, Codex) and the chosen harness's accounts with their meters;
// Codex: the slash chips are Codex's own; the model sits under 'more'; Start sends harness, account and model. The
// choice is remembered for the next overlay. Phone 390: the chips wrap inside the overlay (nothing wider than it).
// Prints START:<label>:<pane id> lines for the shell side, which checks what the stand-in launcher was given.
import {launch, checker, sleep} from "../tray/lib.mjs";
const base = process.argv[2], DIR = process.env.DIR;
const {check, ok} = checker();
const B = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 1440, height: 900, tag: "newsession"});
const {ev, until, cdp} = B, Q = JSON.stringify;
await cdp("Page.addScriptToEvaluateOnNewDocument", {source: `window.__errs = []; addEventListener("error", e => __errs.push(String(e.message)));`});
const click = sel => ev(`(() => { const e = document.querySelector(${Q(sel)}); if (!e) return false; e.click(); return true; })()`);
const chips = () => ev(`[...document.querySelectorAll("#lhar button")].map(b => ({t: b.textContent, on: b.classList.contains("on"), har: b.dataset.har, acc: b.dataset.acc}))`);
async function open() {
  await ev(`closeOv && closeOv(), newSession().then(() => 1)`).catch(() => ev(`newSession().then(() => 1)`));
  await until(`!!document.querySelector("#lhar button") && !!document.querySelector("#lchips button")`, 15000);
  await ev(`(() => { const q = document.getElementById("lq"); q.value = ${Q(DIR)}; q.dispatchEvent(new Event("input", {bubbles: true})); return 1; })()`);
  await sleep(400);
}
async function start(label) {
  const before = await ev(`pendingNew.length`);
  await click("#ngo");
  const ok_ = await until(`pendingNew.length > ${before}`, 40000);   // a loaded box can take a while to open the window
  const id = ok_ ? await ev(`pendingNew[pendingNew.length - 1]`) : "";
  console.log(`START:${label}:${id}`);
  return id;
}

await B.goto();
// the choices are rebuilt at most every 30 s: wait for the meters the shell wrote after start
await until(`Array.isArray(D.harnesses) && D.harnesses.length >= 2 && D.harnesses[0].accounts.map(a => a.id).join() === "1,2"`, 60000, 500);
const H = await ev(`D.harnesses`);
check("the snapshot lists Claude Code and Codex with their accounts", H.map(h => h.name).join() === "claude,codex"
  && H[0].accounts.map(a => a.id).join() === "1,2" && H[1].accounts.map(a => a.id).join() === "codex:1", H);
check("meters come rounded to 5% (account 1: 40% / 70%)", H[0].accounts[0].p5 === 40 && H[0].accounts[0].p7 === 70, H[0].accounts[0]);
const n0 = B.requests.length;
await open();
let C = await chips();
check("harness chips: Claude Code (on) and Codex", C.filter(c => c.har).map(c => c.t + (c.on ? "*" : "")).join() === "Claude Code*,Codex", C);
check("Claude's accounts: auto (on), 1 and 2 with meters", C.filter(c => c.acc !== undefined).map(c => c.acc + (c.on ? "*" : "")).join() === "*,1,2"
  && C.find(c => c.acc === "1").t.includes("40%"), C);
const extra = B.requests.slice(n0).filter(r => /^\w+ \/api\//.test(r) && !/\/api\/(projects|commands|project|sessions|perf|cop\w*|copilot\/\w+)\b/.test(r));
check("opening the overlay asks nothing new (harnesses come with the snapshot)", extra.length === 0, extra);
check("the model field sits under 'more', empty by default", await ev(`!!document.querySelector(".lmore #nmo") && document.querySelector("#nmo").value === "" && !document.querySelector(".lmore").open`));
const claudeChips = await ev(`[...document.querySelectorAll("#lchips button")].map(b => b.textContent).join()`);

await click('#lhar [data-har="codex"]');
await until(`[...document.querySelectorAll("#lhar button")].some(b => b.dataset.acc === "codex:1")`);
C = await chips();
check("Codex chosen: its accounts, auto (on) and codex:1", C.filter(c => c.acc !== undefined).map(c => c.acc + (c.on ? "*" : "")).join() === "*,codex:1", C);
await until(`!!CMDS[Object.keys(CMDS).find(k => k.includes("harness=codex"))]`, 8000);
check("the slash chips come from Codex's own commands (asked with harness=codex)", await ev(`Object.keys(CMDS).some(k => k.includes("harness=codex"))`));
await click('#lhar [data-acc="codex:1"]');
await ev(`(() => { document.querySelector(".lmore").open = true; document.getElementById("nmo").value = "gpt-6.1-sol";
  const t = document.getElementById("lpr"); t.value = "hello codex"; return 1; })()`);
const p1 = await start("codex");
check("Start on Codex opens a session", /^%\d+$/.test(p1), p1);

await sleep(800);
await open();
C = await chips();
check("the next overlay remembers Codex and codex:1", C.find(c => c.har === "codex")?.on && C.find(c => c.acc === "codex:1")?.on, C);
check("…and the model field starts empty again", await ev(`document.getElementById("nmo").value === ""`));
await click('#lhar [data-har="claude"]');
await click('#lhar [data-acc="2"]');
await ev(`document.getElementById("lpr").value = "hello claude", 1`);
const p2 = await start("claude");
check("Start on Claude account 2 opens a session", /^%\d+$/.test(p2), p2);
check("Claude's slash chips were not Codex's", !claudeChips.includes("/diff") || claudeChips.includes("/review"), claudeChips);

// phone
await B.viewport(390, 844, true);
await sleep(300);
await open();
await click('#lhar [data-har="codex"]');
const fit = await ev(`(() => { const o = document.querySelector("#lhar"), r = o.getBoundingClientRect(); return {w: r.width, sw: o.scrollWidth, right: Math.max(...[...o.children].map(c => c.getBoundingClientRect().right)), vw: innerWidth}; })()`);
check("phone: the harness and account chips wrap within the screen", fit.sw <= fit.w + 1 && fit.right <= fit.vw, fit);
check("no page errors", (await ev(`__errs`)).length === 0, await ev(`__errs`));
B.close();
process.exit(ok() ? 0 : 1);
