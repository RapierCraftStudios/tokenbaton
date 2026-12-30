// What a session's choice looks like without a list of options: card.mjs <test instance> <width> text|yes|prep. Started by e2e.py.
import {launch, checker, sleep} from "../tray/lib.mjs";
const [base, W, kind] = [process.argv[2], +process.argv[3], process.argv[4]], phone = W < 821;
const {check, ok} = checker();
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: W, height: phone ? 844 : 900, mobile: phone, tag: kind + W});
const {ev, until, shot} = b, say = (n, c, i) => check(`${W} px: ${n}`, c, i);
const I = `${phone ? "#decsheet" : "#copdec"} .deci[data-kind="choice"]`;
try {
  await b.goto();
  await until(`document.querySelector("#decbtn .decn")?.textContent.trim() === "1"`, 20000);
  await ev(`document.querySelector("#decbtn").click(), 1`);
  if (!phone) await ev(`(WAIT.open = true, COP.open || copToggle(true), DEC.v++, decDraw(), copWaitSync(), 1)`);
  say("the item is in the tray", await until(`!!document.querySelector('${I}')`, 8000));
  await sleep(400);
  const r = await ev(`(() => { const e = document.querySelector('${I}'), t = e.querySelector(".dectx"), R = e.getBoundingClientRect(); return {l: R.left, r: R.right, over: e.scrollWidth - e.clientWidth, text: e.innerText,
    tx: t && {lines: t.innerText.split("\\n").length, over: t.scrollWidth - t.clientWidth, h: t.getBoundingClientRect().height}, title: e.querySelector(".dectt").innerText, say: [...e.querySelectorAll(".decc")].map(x => x.innerText),
    picks: [...e.querySelectorAll('[data-dec="pick"]')].map(x => ({t: x.innerText.replace(/\\s+/g, " ").trim(), rec: x.classList.contains("rec"), h: x.getBoundingClientRect().height}))}; })()`);
  say("nothing sticks out sideways", r.l >= -1 && r.r <= W + 1 && r.over <= 1 && (!r.tx || r.tx.over <= 1), r);
  if (kind === "prep") say("it says choices are being prepared, nothing of the raw message, and the session can be opened", /Preparing choices/.test(r.title) && !r.tx && !r.picks.length && !/merged|switch/.test(r.text) && /Open session/.test(r.text), r);
  else say("the title says more than 'Your call:'", r.title.length > 20, r.title);
  if (kind === "text") say("the message's three last lines are there as plain text, with no option buttons", r.tx?.lines === 3 && /full CI has not run/.test(r.text) && /the switch \(ASK_NEW/.test(r.text) && !r.picks.length, r);
  else if (kind === "yes") say("Yes and No are buttons, Yes is recommended, and it says why", !r.tx && r.picks.length === 2 && /^Yes ?Recommended$/i.test(r.picks[0].t) && r.picks[0].rec && r.picks[1].t === "No" && !r.picks[1].rec && r.picks.every(x => !phone || x.h >= 44) && r.say.some(x => /only runs when someone starts it/.test(x)), r);
  await shot(`card-${kind}-${W}`);
} catch (e) { check(`${W} px: ${e.message}`, false); }
b.close();
process.exit(ok() ? 0 : 1);
