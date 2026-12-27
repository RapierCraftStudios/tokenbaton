// A session's choice in the Decisions tray, in a real browser: page.mjs <test instance> <width> <pane>. Started by e2e.py.
import {launch, checker, sleep} from "../tray/lib.mjs";
const [base, W, pane] = [process.argv[2], +process.argv[3], process.argv[4]], phone = W < 821;
const {check, ok} = checker();
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: W, height: phone ? 844 : 900, mobile: phone, tag: "choice" + W});
const {ev, until, shot} = b, say = (n, c, i) => check(`${W} px: ${n}`, c, i);
const I = `${phone ? "#decsheet" : "#copdec"} .deci[data-kind="choice"]`;
try {
  await b.goto();
  say("the badge counts it", await until(`document.querySelector("${phone ? "#decbtn" : "#decbtn"} .decn")?.textContent.trim() === "1"`, 20000), await ev(`document.querySelector("#decbtn")?.outerHTML`));
  await ev(`document.querySelector("#decbtn").click(), 1`);
  if (!phone) await ev(`(WAIT.open = true, COP.open || copToggle(true), DEC.v++, decDraw(), copWaitSync(), 1)`);
  say("the item is in the tray", await until(`!!document.querySelector('${I}')`, 8000));
  await sleep(400);
  const r = await ev(`(() => { const e = document.querySelector('${I}'), q = s => e.querySelector(s), R = e.getBoundingClientRect(), g = [...e.querySelectorAll("button")].map(x => x.getBoundingClientRect());
    return {x: R.left, right: R.right, w: R.width, h: R.height, text: e.innerText, li: [...e.querySelectorAll('[data-dec="pick"]')].map(l => l.innerText.replace(/\\s+/g, " ")), rec: [...e.querySelectorAll('[data-dec="pick"].rec')].length,
      go: q('.deca [data-dec="go"]')?.innerText, goH: q('.deca [data-dec="go"]')?.getBoundingClientRect().height, over: e.scrollWidth - e.clientWidth, out: g.filter(x => x.right > innerWidth + 1 || x.left < -1).length,
      retract: !!q('[data-dec="retract"]'), dismiss: !!q('[data-dec="dismiss"]'), edit: !!q('[data-dec="edit"]')}; })()`);
  say("on screen, nothing sticks out sideways", r.w > 200 && r.h > 80 && r.x >= -1 && r.right <= W + 1 && r.over <= 1 && !r.out, r);
  say("it names the session and what it asked", /launch plan/i.test(r.text) && /The owner can choose one of these/.test(r.text), r.text);
  say("the three options are quoted, each on a button", r.li.length === 3 && /^a ?Allow that one override/.test(r.li[0]) && /^b ?Keep the advisory/.test(r.li[1]) && /^c ?Approve patching/.test(r.li[2]), r.li);
  say("only (a) is marked recommended", r.rec === 1 && /recommended/i.test(r.li[0]), r.li);
  say("it says the copilot leaves it to the owner, who is in that session", /You are in this session: the copilot leaves it to you/.test(r.text), r.text);
  say("it can be opened, dismissed and snoozed, not retracted or edited", /Open session/.test(r.go) && r.dismiss && !r.retract && !r.edit && (!phone || r.goH >= 34), r);
  await shot(`choice-${W}`);
  await ev(`document.querySelector('${I} .deca [data-dec="go"]').click(), 1`);
  say("Open session shows that session", await until(phone ? `!document.querySelector("#decsheet")?.classList.contains("on") && [...document.querySelectorAll("[data-key='${pane}'],[data-id='${pane}'],#mob,.mobile")].some(e => e.getBoundingClientRect().height > 200)`
    : `[...document.querySelectorAll("#ws [data-key='${pane}']")].some(e => e.getBoundingClientRect().height > 100)`, 8000), await ev(`[...document.querySelectorAll("[data-key],[data-id]")].map(e => e.id + "." + e.className + ":" + (e.dataset.key || e.dataset.id) + ":" + Math.round(e.getBoundingClientRect().height)).slice(0, 12)`));
  await sleep(500);
  await shot(`choice-${W}-open`);
} catch (e) { check(`${W} px: ${e.message}`, false); }
b.close();
process.exit(ok() ? 0 : 1);
