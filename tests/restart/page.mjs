// The owner's page stays open while baton restarts in the middle of a copilot message's delivery (tests/restart/e2e.py
// starts and restarts the TEST instance: "RESTART" on stdout asks for it, a line on stdin says it is done):
//   BATON_TEST_TOKEN=.. node tests/restart/page.mjs http://127.0.0.1:<test port> <receiving copilot's key> <width> <height>
import {launch, checker, b64} from "../tray/lib.mjs";
const [base, TO] = process.argv.slice(2), [W, H] = process.argv.slice(4).map(Number), Q = JSON.stringify;
const {check, ok} = checker();
const B = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: W, height: H, mobile: W < 700, tag: "restart"});
const {ev, until} = B;
try {
  await B.goto();
  await ev(`window.TOASTS = []; { const t0 = toast; toast = (m, e) => { TOASTS.push(String(m)); return t0(m, e); }; } COP.open || copToggle(true), 1`);
  await until(`COP.open && !COP.loading`, 20000);
  if (await ev(`COP.cur`)) { await ev(`copSwitch(""), 1`); await until(`COP.cur === "" && !COP.loading`, 10000); }
  await ev(`copSend(${Q(`go [sflow:${b64([{do: "copilot", op: "message", to: TO, text: `page-${W} hold the release`}])}]`)}), 1`);
  const line = () => ev(`(e => e ? {t: e.textContent, bad: e.classList.contains("bad"), r: e.getBoundingClientRect().right, w: innerWidth} : null)([...document.querySelectorAll("#coplog .cmsg")].pop())`);
  check("the message line shows under the reply", await until(`!!document.querySelector("#coplog .cmsg")`, 20000));
  let L = await line();
  check("... on its way", L && /on its way/.test(L.t) && !L.bad, L);
  const back = new Promise(r => process.stdin.once("data", r));
  console.log("RESTART");
  await back;
  check("after the restart it turns to delivered", await until(`/delivered \\d\\d:\\d\\d/.test([...document.querySelectorAll("#coplog .cmsg")].pop()?.textContent || "")`, 60000, 300), await line());
  L = await line();
  check("... not in red, within the width", L && !L.bad && L.r <= L.w + 1, L);
  const T = await ev(`TOASTS`);
  check("no 'failed' toast", !T.some(t => /failed/.test(t)), T);
} catch (e) { check("page: " + e.message, false); }
B.close(); process.exit(ok() ? 0 : 1);
