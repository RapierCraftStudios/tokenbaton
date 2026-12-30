// A session's message with two yes-or-no questions, in a real browser: many.mjs <test instance> <width> <the reply expected>.
// Started by e2e.py, which checks what reached the session. A tap only marks an answer; Send answers sends both, once.
import {launch, checker, sleep} from "../tray/lib.mjs";
const [base, W, want] = [process.argv[2], +process.argv[3], process.argv[4]], phone = W < 821;
const {check, ok} = checker();
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: W, height: phone ? 844 : 900, mobile: phone, tag: "many" + W});
const {ev, until, shot, cdp, requests} = b, say = (n, c, i) => check(`${W} px: ${n}`, c, i);
const I = `${phone ? "#decsheet" : "#copdec"} .deci[data-kind="choice"]`, B = (q, o) => `${I} [data-dec="qpick"][data-q="${q}"][data-o="${o}"]`, S = `${I} [data-dec="picks"]`;
const posts = () => requests.filter(r => r === "POST /api/choice").length;
const on = () => ev(`[...document.querySelectorAll('${I} [data-dec="qpick"]')].map(e => e.getAttribute("aria-pressed") === "true" ? 1 : 0).join("")`);
async function press(sel, n = 1) {
  const p = await ev(`(() => { const e = document.querySelector('${sel}'); e.scrollIntoView({block: "center"}); const r = e.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2}; })()`);
  for (let k = 0; k < n; k++) {
    if (phone) { await cdp("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [p]}); await cdp("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []}); }
    else for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", {type, ...p, button: "left", clickCount: k + 1});
  }
}
try {
  if (phone) await cdp("Emulation.setTouchEmulationEnabled", {enabled: true});
  await b.goto();
  await until(`document.querySelector("#decbtn .decn")?.textContent.trim() === "1"`, 20000);
  say("the code that draws it isn't loaded before the tray is open", !phone || !requests.some(r => /page\/choice\.js/.test(r)), requests.filter(r => /choice/.test(r)));
  await ev(`document.querySelector("#decbtn").click(), 1`);
  if (!phone) await ev(`(WAIT.open = true, COP.open || copToggle(true), DEC.v++, decDraw(), copWaitSync(), 1)`);
  say("both questions have their buttons", await until(`document.querySelectorAll('${I} [data-dec="qpick"]').length === 4`, 8000), await ev(`document.querySelector('${I}')?.innerText`));
  await sleep(400);
  const r = await ev(`(() => { const e = document.querySelector('${I}'), R = e.getBoundingClientRect(); return {l: R.left, r: R.right, over: e.scrollWidth - e.clientWidth, raw: !!e.querySelector(".dectx"),
    asks: [...e.querySelectorAll("[data-ask]")].map(a => ({text: a.innerText, picks: [...a.querySelectorAll("button")].map(x => { const q = x.getBoundingClientRect(); return {t: x.innerText.trim(), l: q.left, r: q.right, h: q.height}; })})), send: document.querySelector('${S}').disabled}; })()`);
  say("a block for each, with its question, what it says about it, Yes and No", r.asks.length === 2 && /^1\. Can I close the 6 finished/.test(r.asks[0].text) && /own tickets/.test(r.asks[0].text) && /^2\. Can I start work/.test(r.asks[1].text) && /leave out #21/.test(r.asks[1].text)
    && r.asks.every(a => a.picks.map(p => p.t).join() === "Yes,No") && !r.raw, r);
  say("it fits, and the buttons are big enough", r.l >= -1 && r.r <= W + 1 && r.over <= 1 && r.asks.every(a => a.picks.every(p => p.l >= 0 && p.r <= W && (!phone || p.h >= 44))), r);
  say("nothing can be sent yet, and the button looks it", r.send && await ev(`(s => !s.classList.contains("pri") && +getComputedStyle(s).opacity < 1)(document.querySelector('${S}'))`));
  await shot(`many-${W}`);
  const [p, q] = want.match(/Yes|No/g).map(x => x === "Yes" ? 0 : 1);
  await press(B(0, 1 - p)); await press(B(1, q)); await press(B(0, p));        // the first answer changed, faster than the tray's double-tap guard
  say("each tap marks its answer, and can be changed", await until(`!document.querySelector('${S}').disabled`, 3000) && await on() === [p, q].map(o => o ? "01" : "10").join(""), await on());
  say("nothing was sent by that", posts() === 0, posts());
  await shot(`many-${W}-picked`);
  await sleep(1500);
  say("the answers stay when the tray is drawn again", await ev(`(DEC.v++, decDraw(), 1)`) && await on() === [p, q].map(o => o ? "01" : "10").join(""), await on());
  await press(S, 3);
  say("sent: it leaves the tray", await until(`!document.querySelector('${I}')`, 20000), await ev(`document.querySelector('${I}')?.innerText`));
  say("it says what was sent", await until(`document.querySelector("#toast").innerText.endsWith(${JSON.stringify(want)})`, 3000), await ev(`document.querySelector("#toast").innerText`));
  say("three taps, one request", posts() === 1, posts());
} catch (e) { check(`${W} px: ${e.message}`, false); }
b.close();
process.exit(ok() ? 0 : 1);
