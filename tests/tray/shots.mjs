// screenshots of the copilot panel with decisions buried (before) and the tray (after), TEST instance only.
//   CFG='{"p":[pane,...],"mode":"before|after","dir":"/home/dev/reports/..."}' node tests/tray/shots.mjs http://<host>:<port>
// Several copilot turns (stand-in copilot) propose cards and ask two questions, then plain turns push them out of sight.
import {launch, checker, b64, sleep} from "./lib.mjs";
import {SEL} from "./sel.mjs";
const base = process.argv[2], cfg = JSON.parse(process.env.CFG || "{}"), P = cfg.p || [], mode = cfg.mode || "before";
const {check, ok} = checker();
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 1440, height: 900, tag: "trayshots"});
const {ev, until, shot} = b;
const MSG = `[...document.querySelectorAll("#coplog .cm.ai")].filter(x => x.querySelector(".card")).at(-1)`;
async function say(text, cards, want) {
  const n0 = await ev(`COP.items.length`);
  const msg = cards ? `[sflow:${b64(cards)}] ${text}` : text;
  await ev(`copSend(${JSON.stringify(msg)}), 1`);
  return until(`COP.items.length > ${n0} && !COP.busy && !COP.items.at(-1).live`, 30000, 200);
}
try {
  await b.goto();
  await until(`D.sessions.some(s => s.id === ${JSON.stringify(P[0])})`, 30000);
  await ev(`copToggle(true), 1`);
  await until(`!!document.getElementById("coplog") && !COP.loading`, 10000);
  const t = (x) => ({why: x});
  await say("check the migrations", [{do: "send", to: P[0], text: "run the migration dry-run and paste the diff", why: "it said it was ready for the check"},
    {do: "label", to: P[1], label: "Billing fix", group: "billing", why: "name it so it is findable"}]);
  await say("what about the login branch", [{do: "ask", id: "q1", title: "Merge the login branch before the release cut?", context: "auth-redirect is green on CI, one review comment is open on the cookie flags.",
    options: [{label: "Merge now", desc: "squash into main, then deploy to staging"}, {label: "Wait for review", desc: "hold until the comment is resolved"}, {label: "Split the cookie change", desc: "merge the redirect fix, move the cookie flags to a follow-up"}],
    recommend: "Split the cookie change", cards: [{do: "send", to: P[2], text: "split the cookie flag change into its own PR", for: "Split the cookie change", why: "keeps the fix shippable"}]}]);
  await say("anything on the invoices", [{do: "send", to: P[1], text: "rebase on main and re-run the invoice tests", why: "main moved under it"},
    {do: "ask", id: "q2", title: "Which account should the nightly import use?", context: "two profiles have quota left tonight.",
     options: ["Profile 2", "Profile 4"], recommend: "Profile 4", cards: []}]);
  if (mode !== "before") {   // the updatable tray: a keyed card revised, a question re-asked, one retired
    await say("run the invoice export", [{do: "send", to: P[2], key: "invoice-export", text: "run the invoice export for November", why: "month end is close"},
      {do: "ask", id: "q3", title: "Keep the old CSV format for the export?", context: "two customers still import it.", options: ["Keep it", "Drop it"], recommend: "Keep it", cards: []}]);
    await say("actually December too", [{do: "send", to: P[2], key: "invoice-export", text: "run the invoice export for November and December, one file each", why: "month end is close"}]);
    await say("the owner dropped the csv idea", [{do: "retire", item: "q3", reason: "superseded: owner changed direction"}]);
  }
  for (const m of ["how is the build doing", "and the docs session", "thanks, anything else", "status of the exports"]) await say(m);
  await sleep(1500);
  await until(`document.querySelector("#coplog")`, 5000);
  await ev(`(() => { const l = document.getElementById("coplog"); if (l) l.scrollTop = l.scrollHeight; return 1; })()`);
  await sleep(600);
  if (mode === "before") {
    await shot("desktop-copilot-panel");
    await b.viewport(390, 844, true); await b.goto(); await ev(`copToggle(true), 1`); await sleep(1200);
    await ev(`(() => { const l = document.getElementById("coplog"); if (l) l.scrollTop = l.scrollHeight; return 1; })()`);
    await shot("phone-copilot-panel");
  } else {
    await ev(`(WAIT.open = true), localStorage.setItem("baton.waitopen", "true"), copToggle(true), 1`);
    await until(`document.querySelectorAll(${JSON.stringify(SEL.item)}).length >= 5`, 15000); await sleep(800);
    await ev(`document.querySelector("#copdec")?.scrollIntoView(), 1`);
    check("tray shows items", await ev(`document.querySelectorAll(${JSON.stringify(SEL.item)}).length`) >= 5);
    check("an updated marker shows", await ev(`!!document.querySelector(${JSON.stringify(SEL.upd)})`));
    await ev(`DEC.rest = true, DEC.v++, decDraw(), 1`);
    check("a retired row shows, behind the fold", await ev(`!!document.querySelector(${JSON.stringify(SEL.retired)})`));
    await shot("desktop-tray-open");
    await ev(`document.querySelector('.deci[data-kind="approval"] [data-dec="edit"]')?.click(), 1`); await sleep(500);
    check("an item in edit mode", await ev(`!!document.querySelector(".deci.editing")`));
    await shot("desktop-tray-editing");
    await ev(`document.querySelector('[data-dec="cancel"]')?.click(), 1`);
    await ev(`ptOpen("decisions", "tray"), 1`); await sleep(1500);
    await shot("desktop-tray-tile");
    await b.viewport(390, 844, true); await b.goto(); await sleep(1000);
    await ev(`document.querySelector(${JSON.stringify(SEL.badge)})?.click(), 1`); await sleep(1200);
    await shot("phone-tray");
  }
} catch (e) { check("shots run", false, String(e && e.stack || e)); }
b.close();
process.exit(ok() ? 0 : 1);
