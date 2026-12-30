// Reopening a conversation by its ID in a real browser, against a TEST instance only (tests/winboard.py, test_resume, starts
// it).   BATON_TEST_TOKEN=.. FOUND=<id> OPEN=<id> PANE=%N node tests/resume/page.mjs http://127.0.0.1:<test port>
// The New dialog: an ID says what it is and where it goes, a wrong or unknown one why not, an open one leads to its session.
// The approval card: names the conversation, its ID, folder and account. Nothing is started here.
import {launch, checker} from "../tray/lib.mjs";
const {FOUND, OPEN, PANE} = process.env, {check, ok} = checker(), Q = JSON.stringify;
const B = await launch(process.argv[2], process.env.BATON_TEST_TOKEN || "", {tag: "resume"}), {ev, until} = B;
try {
  await B.cdp("Page.addScriptToEvaluateOnNewDocument", {source: `window.__errs = []; addEventListener("error", e => __errs.push(String(e.message)));`});
  await B.goto();
  const type = id => ev(`(() => { const e = $("#nre"); e.value = ${Q(id)}; e.dispatchEvent(new Event("input", {bubbles: true})); return 1; })()`);
  await ev(`newSession().then(() => 1)`);
  await type(FOUND);
  check("a saved one: what was asked first, its folder, Reopen", await until(`$("#nrs").textContent.includes("sweep the deck") && $("#lpdir").textContent.includes("app one") && $("#ngo").textContent.startsWith("Reopen")`), await ev(`[$("#nrs").textContent, $("#lpdir").textContent, $("#ngo").textContent]`));
  await type("12345");
  check("not an ID: said", await until(`$("#nrs").textContent.includes("is not a conversation ID")`), await ev(`$("#nrs").textContent`));
  await type("99999999-aaaa-4000-8000-00000000000a");
  check("unknown: said", await until(`$("#nrs").textContent.includes("no saved Claude Code conversation")`));
  await type("");
  check("emptied: a new session again", await until(`$("#ngo").textContent.startsWith("Start") && !$("#nrs").textContent`));
  await type(OPEN);
  check("an open one: says so, with a button", await until(`$("#nrs").textContent.includes("already open in") && $("#nrs [data-show]")?.dataset.show === ${Q(PANE)}`), await ev(`$("#nrs").textContent`));
  await ev(`$("#nrs [data-show]").click(), 1`);
  check("…which shows that session", await until(`!$("#lpr") && W().slots.some(s => s.cur === ${Q(PANE)} || s.pin === ${Q(PANE)})`), await ev(`JSON.stringify(W().slots)`));
  await ev(`newSession().then(() => 1)`); await type(OPEN); await ev(`$("#ngo").click(), 1`);
  check("Reopen on an open one: refused, a tap shows it", await until(`$("#toast").classList.contains("act") && $("#toast").textContent.includes("tap to show it")`), await ev(`$("#toast").textContent`));
  await ev(`(window.__api = api, api = async (p, b) => { if (b) window.__sent = p; throw new Error("not found"); }, closeOv(), newSession().then(() => 1))`); await type(FOUND);
  await ev(`$("#ngo").click(), 1`);
  check("a board from before this: says it needs a restart, starts nothing", await until(`$("#toast").textContent.includes("has to be restarted")`) && !(await ev(`window.__sent || ""`)), await ev(`[$("#toast").textContent, window.__sent]`));
  await ev(`(api = window.__api, closeOv(), 1)`);
  const card = {do: "new", dir: "~/x/app one", prompt: "", resume: FOUND, resumes: {first: "paint the boat", at: Date.now() / 1000 - 7230}};
  const txt = await ev(`(() => { const d = document.createElement("div"); d.innerHTML = cardHTML(${Q(card)}, -1, 0) + decCardMeta(${Q(card)}); return d.textContent; })()`);
  check("the card: Reopen conversation, which, its ID, where, on what", ["Reopen conversation", "“paint the boat”", FOUND, "in ~/x/app one", "last active 2h ago", "on an account with room", "sends nothing"].every(x => txt.includes(x)), txt);
  check("no page errors", (await ev(`__errs`)).length === 0, await ev(`__errs`));
} finally { B.close(); }
process.exit(ok() ? 0 : 1);
