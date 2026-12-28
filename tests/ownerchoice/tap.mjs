// Tapping an option of a session's choice, in a real browser: tap.mjs <test instance> <width> <pane> <option index>. Started by
// e2e.py, which checks what reached the session. First what must not send: text in the session's box, an unsent reply here,
// "approve all"; then the tap itself, three times in a row.
import {launch, checker, sleep} from "../tray/lib.mjs";
const [base, W, pane, opt] = [process.argv[2], +process.argv[3], process.argv[4], +process.argv[5]], phone = W < 821;
const {check, ok} = checker();
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: W, height: phone ? 844 : 900, mobile: phone, tag: "tap" + W});
const {ev, until, shot, cdp, requests} = b, say = (n, c, i) => check(`${W} px: ${n}`, c, i);
const I = `${phone ? "#decsheet" : "#copdec"} .deci[data-kind="choice"]`, B = i => `${I} [data-dec="pick"][data-o="${i}"]`;
const posts = () => requests.filter(r => r === "POST /api/choice").length;
const status = `document.querySelector('${I} [role="status"]')?.innerText || ""`;
const spot = i => ev(`(() => { const e = document.querySelector('${B(i)}'); e.scrollIntoView({block: "center"}); const r = e.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2}; })()`);
async function press(i, n = 1) {
  const p = await spot(i);
  for (let k = 0; k < n; k++) {
    if (phone) { await cdp("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [p]}); await cdp("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []}); }
    else for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", {type, ...p, button: "left", clickCount: k + 1});
  }
}
try {
  if (phone) await cdp("Emulation.setTouchEmulationEnabled", {enabled: true});
  await b.goto();
  await until(`document.querySelector("#decbtn .decn")?.textContent.trim() === "1"`, 20000);
  await ev(`document.querySelector("#decbtn").click(), 1`);
  if (!phone) await ev(`(WAIT.open = true, COP.open || copToggle(true), DEC.v++, decDraw(), copWaitSync(), 1)`);
  say("the options are buttons", await until(`document.querySelectorAll('${I} [data-dec="pick"]').length === 3`, 8000), await ev(`document.querySelector('${I}')?.innerText`));
  await sleep(400);
  const r = await ev(`(() => { const e = document.querySelector('${I}'); return {over: e.scrollWidth - e.clientWidth, list: [...e.querySelectorAll('[data-dec="pick"]')].map(x => { const q = x.getBoundingClientRect();
    return {l: q.left, r: q.right, h: q.height, cut: Math.max(x.scrollWidth - x.clientWidth, x.scrollHeight - x.clientHeight), kids: [...x.querySelectorAll("span")].some(s => s.getBoundingClientRect().right > q.right + 1), text: x.innerText}; })}; })()`);
  say("long options wrap whole inside their button", r.over <= 1 && r.list.every(x => x.l >= 0 && x.r <= W && x.cut <= 1 && !x.kids && (!phone || x.h >= 44)) && r.list[0].h > (phone ? 90 : 40), r);
  await shot(`tap-${W}`);

  say("approve all has nothing to do with it", await ev(`decRecN(decItems()) === 0 && (decApproveAll(), true)`));
  await sleep(300);
  await ev(`draftSet(${JSON.stringify(pane)}, "half a reply"), 1`);
  await press(opt);
  say("an unsent reply here: a note, nothing sent", await until(`/unsent reply/.test(${status})`, 5000) && posts() === 0, [await ev(status), posts()]);
  await ev(`draftDrop(${JSON.stringify(pane)}), api("/api/draft", {id: ${JSON.stringify(pane)}, text: "half a thought"}).then(() => 1)`);
  await sleep(2500);
  await press(opt);
  say("text in the session's box: a note, nothing sent", await until(`/reply box already has text/.test(${status})`, 9000), await ev(status));
  await shot(`tap-${W}-note`);
  say("…and its text is untouched", await ev(`api("/api/draft", {id: ${JSON.stringify(pane)}, text: " "}).then(() => 1, e => e.message)`) === 1);
  await sleep(1500);
  await ev(`api("/api/input", {id: ${JSON.stringify(pane)}, keys: [{key: "BSpace"}, {key: "BSpace"}]}).then(() => 1)`);
  await sleep(1500);

  // every state the item goes through, with its time after the press
  await ev(`(() => { window._log = []; const t0 = performance.now(), at = () => { const e = document.querySelector('${B(opt)}'); _log.push([Math.round(performance.now() - window._t0), !e ? "gone" : e.disabled && e.classList.contains("tap") ? "sending" : e.classList.contains("tap") ? "pressed" : "plain", ${status}]); };
    window._t0 = t0; document.addEventListener("pointerdown", () => { window._t0 = performance.now(); requestAnimationFrame(at); }, {once: true, capture: true}); new MutationObserver(at).observe(document.body, {subtree: true, childList: true, attributes: true, attributeFilter: ["class", "disabled"]}); return 1; })()`);
  const n0 = posts();
  await press(opt, 3);
  say("it shows Sending at once", await until(`_log.some(x => x[1] === "sending" && /Sending/.test(x[2]))`, 3000), await ev(`_log.slice(0, 8)`));
  await shot(`tap-${W}-sending`);
  say("sent: it leaves the tray", await until(`!document.querySelector('${I}')`, 20000), await ev(status));
  await until(`/^Sent to /.test(document.querySelector("#toast").innerText)`, 3000);      // a poll may take the item out just before the tap's own answer is back
  const L = await ev(`({log: _log.filter((x, i, a) => !i || x[1] !== a[i - 1][1]).slice(0, 8), toast: document.querySelector("#toast").innerText})`);
  say("the first frame after the press shows it pressed", ["pressed", "sending"].includes(L.log[0][1]) && L.log[0][0] < 250, L);
  say("it says what was sent", /^Sent to launch plan: /.test(L.toast), L.toast);
  say("three taps, one request", posts() - n0 === 1, posts() - n0);
  await sleep(4000);
  say("it doesn't come back", await ev(`!document.querySelector('${I}')`));
} catch (e) { check(`${W} px: ${e.message}`, false); }
b.close();
process.exit(ok() ? 0 : 1);
