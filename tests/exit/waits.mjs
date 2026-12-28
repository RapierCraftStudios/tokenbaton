// exit cards approved while their session waits on its own job, against a TEST instance only (started by tests/exit/waits.sh).
// Prints "JOBDONE <n>" when session n's job is to end; the shell side ends it.
//   CFG='{"p":[%1,%2,%3,%4]}' BATON_TEST_TOKEN=.. node tests/exit/waits.mjs http://<host>:<test port>
import {launch, checker, sleep, b64} from "../tray/lib.mjs";
const base = process.argv[2], {p: P} = JSON.parse(process.env.CFG || "{}");
const {check, ok} = checker();
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 1440, height: 1000, tag: "exitwaits"});
const {ev, until} = b, Q = JSON.stringify;
const item = pid => `decD().items.find(x => x.kind === "approval" && x.to === ${Q(pid)} && !x.retired)`;
const el = (box, pid) => `document.querySelector(${Q(box)} + ' .deci[data-id="' + CSS.escape(${item(pid)}?.id || "none") + '"]')`;
const text = async (box, pid) => (await ev(`${el(box, pid)}?.innerText || ""`)).replace(/\s+/g, " ");
const click = (box, pid, what) => ev(`(() => { const x = ${el(box, pid)}?.querySelector('[data-dec="${what}"]'); if (!x) return false; x.click(); return true; })()`);
const label = pid => `([...document.querySelectorAll("#coplog .clab")].find(x => { const [m, c] = x.dataset.lab.split(":").map(Number); return COP.items[m].acts[c].to === ${Q(pid)}; })?.title || "")`;
const propose = pid => ev(`copSend(${Q("[sflow:" + b64([{do: "exit", to: pid, why: "its work is shipped"}]) + "]")}), 1`)
  .then(() => until(`!!${item(pid)} && !COP.busy`, 25000));
const SAYS = /approved: exits when its job is done…/;
try {
  await b.goto();
  await ev(`(WAIT.open = true), localStorage.setItem("baton.waitopen", "true"), copToggle(true), 1`);
  check("the stand-ins read as waiting on their own job", await until(`${Q(P)}.every(p => byId(p)?.state === "job")`, 25000), await ev(`D.sessions.map(s => [s.id, s.state])`));

  await ev(`DEC.rest = true, 1`);                            // approved and waiting: it needs nothing from you, so it is behind the fold
  const D = "#copdec", n0 = await ev(`decLive().length`);
  check("desktop: the card arrives", await propose(P[0]));
  await until(`!!${el(D, P[0])}`, 8000);
  let t = await text(D, P[0]);
  check("desktop: it says what it waits for, before you approve", /it is waiting on its own job: once you approve, it exits when its job is done/.test(t), t);
  check("desktop: Approve is there, and it counts as yours", await ev(`!!${el(D, P[0])}?.querySelector('[data-dec="approve"]') && decLive().length === ${n0 + 1}`));
  await click(D, P[0], "approve");
  check("desktop: approved, it stays and says it exits when its job is done", await until(`/approved: exits when its job is done…/.test(${el(D, P[0])}?.innerText || "")`, 8000), await text(D, P[0]));
  check("desktop: the chat's label says so too, nothing failed", await until(`/approved: exits when its job is done…/.test(${label(P[0])})`, 5000), await ev(label(P[0])));
  await sleep(2500);                                        // polls in between
  t = await text(D, P[0]);
  check("desktop: still so after a few polls, without Approve, out of the count", SAYS.test(t) && await ev(`!${el(D, P[0])}?.querySelector('[data-dec="approve"]') && decLive().length === ${n0}`), t);
  check("desktop: the session still runs", await ev(`byId(${Q(P[0])})?.state === "job"`));
  console.log("JOBDONE 1");
  check("desktop: its job done, the session ends and the card leaves the tray", await until(`!byId(${Q(P[0])}) && !${item(P[0])}`, 30000), await text(D, P[0]));
  check("desktop: the label ends as 'sent /exit'", await until(`/sent \\/exit/.test(${label(P[0])})`, 10000), await ev(label(P[0])));

  // a message sent after the approval: not ended, the card is back with the reason
  await propose(P[2]); await until(`!!${el(D, P[2])}`, 8000); await click(D, P[2], "approve");
  await until(`/approved: exits/.test(${el(D, P[2])}?.innerText || "")`, 8000);
  await ev(`api("/api/reply", {id: ${Q(P[2])}, text: "keep going please"}).catch(() => api("/api/send", {id: ${Q(P[2])}, text: "keep going please"})).then(() => 1)`);
  await sleep(2500); console.log("JOBDONE 3");
  check("desktop: something was sent to it meanwhile: back in the tray with the reason and Approve",
    await until(`/something was sent to it after you approved/.test(${el(D, P[2])}?.innerText || "") && !!${el(D, P[2])}?.querySelector('[data-dec="approve"]')`, 30000), await text(D, P[2]));
  check("desktop: its session is still there", await ev(`!!byId(${Q(P[2])})`));

  // the phone
  await propose(P[1]); await propose(P[3]);
  await b.viewport(390, 844, true); await b.goto();
  await until(`!!document.querySelector("#decbtn")`, 15000);
  await ev(`DEC.rest = true, decSheet(true), 1`);
  const S = "#decsheetb";
  await until(`!!${el(S, P[1])} && !!${el(S, P[3])}`, 10000);
  t = await text(S, P[1]);
  check("390 px: the card says what it waits for", /once you approve, it exits when its job is done/.test(t), t);
  await click(S, P[1], "approve");
  check("390 px: approved, it stays and says so", await until(`/approved: exits when its job is done…/.test(${el(S, P[1])}?.innerText || "")`, 8000), await text(S, P[1]));
  check("390 px: it fits the screen", await ev(`(() => { const e = ${el(S, P[1])}, r = e.getBoundingClientRect(); return document.documentElement.scrollWidth <= 390 && r.right <= 390 && e.scrollWidth <= e.clientWidth + 1; })()`));
  await click(S, P[3], "approve");
  await until(`/approved: exits/.test(${el(S, P[3])}?.innerText || "")`, 8000);
  await sleep(700);                                         // past the double-tap hold on that card
  check("390 px: an approved one can still be dismissed", await click(S, P[3], "dismiss") && await until(`!${item(P[3])}`, 8000));
  console.log("JOBDONE 2"); console.log("JOBDONE 4");
  check("390 px: its job done, the session ends and the card leaves the sheet", await until(`!byId(${Q(P[1])}) && !${item(P[1])}`, 30000), await text(S, P[1]));
  await sleep(5000);
  check("390 px: the dismissed one's session is still there", await ev(`!!byId(${Q(P[3])})`));
} catch (e) { check("no exception: " + e.message, false); }
b.close();
console.log(ok() ? "\nall passed" : "\nsome failed");
process.exit(ok() ? 0 : 1);
