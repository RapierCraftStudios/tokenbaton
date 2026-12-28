// Live decision chips in a real browser, against a TEST instance only (tests/decchips/e2e.sh starts it on :7468).
//   CFG='{"p":[pane1,pane2]}' BATON_TEST_TOKEN=.. node tests/decchips/page.mjs http://<host>:<test port>
// Desktop 1440, then phone 390: a reply that says a card [[c:…]] "is still pending in your tray" shows a chip 'pending';
// the owner approves it in the tray and, without a reload, the chip reads 'approved HH:MM by you · ran: sent' and the
// stale words are struck through. A revised card supersedes the old one at once (struck 'replaced by', the new one says
// 'replaces'); approving the old one does nothing and says why; the owner retracts the new one; a reload keeps it all.
import {launch, checker, sleep, b64} from "../tray/lib.mjs";
const base = process.argv[2], cfg = JSON.parse(process.env.CFG || "{}"), [P1, P2] = cfg.p || [];
const {check, ok} = checker();
const B = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 1440, height: 900, tag: "decchips"});
const {ev, until, shot, cdp} = B, Q = JSON.stringify;
await cdp("Page.addScriptToEvaluateOnNewDocument", {source: `window.__errs = []; addEventListener("error", e => __errs.push(String(e.message)));`});
const say = async (text, cards = []) => {
  const n0 = await ev(`COP.items.length`);
  await ev(`copSend(${Q(`go [sflow:${b64(cards)}] [text:${Buffer.from(text).toString("base64")}]`)}), 1`);
  await until(`COP.items.length >= ${n0 + 2} && !COP.busy`, 30000, 100);
  return ev(`COP.items.length - 1`);
};
const held = re => `(D.decisions?.items || []).find(x => x.kind === "approval" && ${re}.test(x.card?.text || ""))`;
const api = (path, body) => ev(`fetch(${Q(path)}, {method: "POST", headers: {"Content-Type": "application/json", "X-Board": "1"}, body: JSON.stringify(${Q(body)})}).then(r => r.json())`);
async function run(dev, phone) {
  const pre = dev + ": ", tag = phone ? "ph" : "dk";
  await B.viewport(phone ? 390 : 1440, phone ? 844 : 900, phone);
  await cdp("Emulation.setTouchEmulationEnabled", phone ? {enabled: true, maxTouchPoints: 5} : {enabled: false});
  await B.goto();
  await ev(`localStorage.setItem("baton.waitopen", "false"), WAIT.open = false, copToggle(true), 1`);
  await until(`Array.isArray(COP.items) && !COP.loading && !!document.querySelector("#coplog")`, 20000);
  // 1. a card, then a reply that talks about it by reference
  await say("Proposing it.", [{do: "send", to: P1, key: `plan-${tag}`, text: `e2e chip ${tag}`, why: "next step"}]);
  const X = await until(`(${held(`/e2e chip ${tag}/`)})?.id`, 15000, 100);
  check(pre + "the card is held in the tray as a store item (c:…)", /^c:[0-9a-f]{10}$/.test(X || ""), X);
  const mi = await say(`The plan card [[${X}]] is still pending in your tray.`);
  const chip = `#coplog .dchip[data-dref="${X}"]`;

  check(pre + "the reference is a chip reading 'pending'", await until(`(e => e && e.textContent === "pending" && e.classList.contains("s-open"))(document.querySelector(${Q(chip)}))`, 10000, 100));
  check(pre + "no raw [[…]] in the reply", await ev(`!/\\[\\[/.test(document.querySelector("#coplog").children[${mi}].textContent)`));
  check(pre + "nothing struck while it is pending", await ev(`!document.querySelector("#coplog").children[${mi}].querySelector("del.dstale")`));
  await shot(`${dev}-pending`);
  // 2. the owner approves it in the tray: the chip follows, live, no reload
  if (phone) await ev(`decSheet(true), 1`); else await ev(`WAIT.open = true, DEC.v++, decDraw(), 1`);
  await sleep(300);
  const t0 = Date.now();
  await ev(`(x => decApprove(x))(${held(`/e2e chip ${tag}/`)}), 1`);
  const live = await until(`(e => e && /^approved \\d\\d:\\d\\d by you · ran: sent/.test(e.textContent) && e.classList.contains("s-done"))(document.querySelector(${Q(chip)}))`, 15000, 50);
  check(pre + "approved in the tray: the chip reads 'approved HH:MM by you · ran: sent', live", !!live, await ev(`document.querySelector(${Q(chip)})?.textContent`));
  console.log(`   ${dev}: chip updated ${Date.now() - t0} ms after the approve click`);
  check(pre + "…and 'still pending' is struck through in place", await until(`(d => d && /still pending/.test(d.textContent) && /no longer true/.test(d.title))(document.querySelector("#coplog").children[${mi}].querySelector("del.dstale"))`, 5000, 100));
  if (phone) await ev(`decSheet(false), 1`);
  await shot(`${dev}-approved`);
  // 3. supersede: a revised card replaces the old one at once
  await say("v1.", [{do: "send", to: P1, key: `rev-${tag}`, text: `superseded-or-retracted v1 ${tag}`, why: "first"}]);
  const old = await until(`(${held(`/superseded-or-retracted v1 ${tag}/`)})`, 15000, 100);
  await say("v2.", [{do: "send", to: P1, key: `rev-${tag}`, text: `superseded-or-retracted v2 ${tag}`, why: "revised"}]);
  const nw = await until(`(x => x && x.replaces ? x : null)(${held(`/superseded-or-retracted v2 ${tag}/`)})`, 15000, 100);
  check(pre + "the revision replaces the old item (one-line diff)", nw && nw.replaces === old?.id && /text:/.test(nw.diff), nw);
  const struck = await until(`(D.decisions.items.find(x => x.id === ${Q(old?.id)}) || {}).retired`, 5000, 100);
  check(pre + "the old one is struck through 'replaced by <new>'", struck && struck.reason === "replaced by " + nw?.id, struck);
  if (phone) await ev(`decSheet(true), 1`); else await ev(`WAIT.open = true, DEC.v++, decDraw(), 1`);
  await sleep(300);
  const sheet = phone ? "#decsheetb" : "#copdec";
  await ev(`DEC.rest = true, DEC.v++, decDraw(), 1`);
  check(pre + "the tray draws the old one struck, with no Approve button", await until(`(e => e && e.classList.contains("retired") && !e.querySelector('[data-dec="approve"]') && /replaced by/.test(e.textContent))(document.querySelector(${Q(`${sheet} .deci[data-id="${old?.id}"]`)}))`, 5000, 100));
  check(pre + "the new one says 'replaces' and what changed", await ev(`(e => !!e && /replaces ${old?.id}/.test(e.textContent) && /v1/.test(e.textContent) && /v2/.test(e.textContent))(document.querySelector(${Q(`${sheet} .deci[data-id="${nw?.id}"]`)}))`));
  await shot(`${dev}-superseded`);
  const r1 = await api("/api/send", {id: P1, text: old?.card?.text, cid: old?.card?.cid});
  check(pre + "approving the superseded card does nothing and says why", /replaced by/.test(r1.error || ""), r1);
  // 4. the owner retracts the new one from the tray
  await ev(`(e => e.querySelector('[data-dec="retract"]').click())(document.querySelector(${Q(`${sheet} .deci[data-id="${nw?.id}"]`)})), 1`);
  check(pre + "retracted from the tray: struck through, 'retracted by you'", await until(`(x => x && x.retired && /retracted by you/.test(x.retired.reason))(D.decisions.items.find(x => x.id === ${Q(nw?.id)}))`, 10000, 100));
  const r2 = await api("/api/send", {id: P1, text: nw?.card?.text, cid: nw?.card?.cid});
  check(pre + "approving the retracted card does nothing and says why", /retracted by you/.test(r2.error || ""), r2);
  if (phone) await ev(`decSheet(false), 1`);
  // 5. a reload, then an old reply as the history brings it back (written before the approval, the id in plain text):
  // its chip is drawn from the store, already settled, and its stale words struck
  await B.goto();
  await ev(`copToggle(true), 1`);
  await until(`Array.isArray(COP.items) && !COP.loading`, 20000);
  await ev(`COP.items.push({k: "ai", t: ${Q(`Earlier: the plan card ${X} is still pending in your tray.`)}, at: ${Math.floor(t0 / 1000) - 30}, acts: []}), copDraw(), 1`);
  check(pre + "after a reload, an old reply's plain id gets its chip: 'approved … by you · ran'", await until(`[...document.querySelectorAll(${Q(`#coplog .dchip[data-dref="${X}"]`)})].some(e => /^approved \\d\\d:\\d\\d by you/.test(e.textContent))`, 15000, 200));
  check(pre + "…and its 'still pending' is struck", await until(`[...document.querySelectorAll("#coplog del.dstale")].some(d => /still pending/.test(d.textContent))`, 5000, 100));
  await shot(`${dev}-reload`);
  check(pre + "no page errors", (await ev(`window.__errs`)).length === 0, await ev(`window.__errs`));
}
try {
  if (!P1 || !P2) throw new Error("CFG needs two panes");
  await run("desktop", false);
  await run("phone", true);
} catch (e) { check("ran without an exception", false, String(e.stack || e)); }
B.close();
process.exit(ok() ? 0 : 1);
