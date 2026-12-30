// Reply-box drafts in a real browser, two windows of it, at 390 px and 1440 px side by side (a session each); TEST only:
//   CFG='{"390": pane, "1440": pane}' BATON_TEST_TOKEN=.. node tests/drafts/page.mjs http://<host>:<test port>
// Started by tests/drafts/e2e.sh, which checks what the sessions got.
import {launch, checker, sleep} from "../tray/lib.mjs";
const cfg = JSON.parse(process.env.CFG), Q = JSON.stringify, {check, ok} = checker();
async function run(w) {
  const phone = w === 390, id = cfg[w], K = Q(id), at = `@${w}: `, HINT = "sent the report, check it";
  const b = await launch(process.argv[2], process.env.BATON_TEST_TOKEN || "", {width: w, height: phone ? 844 : 900, mobile: phone, tag: "drafts" + w});
  try {
    const A = b, B = await b.tab();
    const host = phone ? `document.querySelector('.panel.mob[data-key="${id}"]')` : `document.querySelector('.wr[data-k="${id}"]')`, box = `${host}?.querySelector("textarea:not(.kin)")`;
    const show = async x => { await x.until(`booted && !!byId(${K})`, 15000);
      for (let i = 0; i < 3; i++) {
        await x.ev(phone ? `COP.open && copToggle(false), setMode("inbox"), openMobile(${K}), 1` : `setMode("inbox"), wlToggle(${K}, true, true), 1`);
        if (await x.until(`!!${box}`, 4000)) return true; }
      return false; };
    const load = async x => { await x.goto(); return show(x); };
    const type = (x, t) => x.ev(`(() => { const ta = ${box}; ta.focus(); ta.value = ${Q(t)}; ta.dispatchEvent(new Event("input", {bubbles: true})); return 1; })()`);
    const val = x => x.ev(`${box}?.value ?? null`), kept = x => x.ev(`JSON.parse(localStorage.getItem("baton.drafts") || "{}")[${K}] || ""`);
    const idle = x => x.until(`byId(${K})?.state === "idle"`, 15000);
    const back = async x => { await idle(x); await show(x); return val(x); };      // a working session's row leaves the Waiting list: look again when it is back
    const sendBtn = x => x.ev(`${host}.querySelector(".send, .wsend").click(), 1`);
    const sentToast = x => x.until(`/^(Sent to|Queued for)/.test(document.querySelector("#toast")?.textContent || "")`, 12000);
    check(at + "both windows show the session's reply box", (await Promise.all([load(A), load(B)])).every(Boolean));
    // 1. Claude's own dim suggestion is not a draft
    await A.until(`byId(${K}).suggest === ${Q(HINT)}`, 10000);
    check(at + "a dim suggestion is no draft, and the box is empty", await A.ev(`byId(${K}).suggest === ${Q(HINT)} && !byId(${K}).draft`) && await val(A) === "", await A.ev(`({s: byId(${K}).suggest, d: byId(${K}).draft})`));
    // 2. sent in one window: gone from the other, whose box is in use, and from storage
    await type(A, `first @${w}`);
    await B.until(`drafts[${K}] === ${Q(`first @${w}`)}`, 4000); await type(B, `first @${w}`);
    await sendBtn(A); check(at + "the send is confirmed", await sentToast(A));
    await B.until(`${box}?.value === ""`, 3000);
    check(at + "the box in the other window empties too", await val(B) === "", await val(B));
    check(at + "…and nothing is stored", await kept(B) === "", await kept(B));
    await show(A); check(at + "back in the session, the box is empty", await val(A) === "", await val(A));
    // 2b. a reply box in use stays, focused and in its place, when its session starts working
    await idle(A); await show(A);
    const use = await A.ev(`(() => { const ta = ${box}; ta.focus(); const y = ta.getBoundingClientRect().top, s = byId(${K}), was = s.state; s.state = "busy"; render(); s.state = "busy"; render();
      const r = {same: ${box} === ta, focus: document.activeElement === ta, moved: Math.abs(ta.getBoundingClientRect().top - y)}; s.state = was; render(); return r; })()`);
    check(at + "a reply box in use stays when its session starts working", use.same && use.focus && use.moved < 40, use);
    // 2c. a box in use here that holds nothing of its own follows what is typed in the other window; one with words of its own keeps them
    await show(B); await B.ev(`document.hasFocus = () => true, ${box}.focus(), 1`); await type(A, `shared @${w}`);
    check(at + "a box in use follows the other window", await B.until(`${box}?.value === ${Q(`shared @${w}`)}`, 4000), await val(B));
    await B.ev(`(e => { e.value = "my own"; return 1; })(${box})`); await type(A, `shared more @${w}`); await B.until(`drafts[${K}] === ${Q(`shared more @${w}`)}`, 4000);
    check(at + "…but words of its own stay", await val(B) === "my own", await val(B));
    await type(A, ""); await B.until(`drafts[${K}] === ""`, 4000); await B.ev(`(e => { delete document.hasFocus; e.value = ""; return 1; })(${box})`);
    // 3. a window that was frozen meanwhile (it hears nothing) never writes the sent text back
    await idle(A); await type(A, `second @${w}`); await B.until(`${box}?.value === ${Q(`second @${w}`)} || drafts[${K}] === ${Q(`second @${w}`)}`, 4000);
    await type(B, `second @${w}`); await B.ev(`(window.keepBC = BC.onmessage, BC.onmessage = null), 1`);
    await A.ev(`document.querySelector("#toast").textContent = "", 1`); await sendBtn(A); await sentToast(A); await sleep(300);
    const before = await back(B);
    await B.ev(`document.querySelectorAll(".panel").forEach(saveDraft), draftSet("%other", "x"), 1`);
    check(at + "a frozen window still has the sent text on screen, but doesn't store it again", before === `second @${w}` && await kept(A) === "", [before, await kept(A)]);
    await B.ev(`document.dispatchEvent(new Event("visibilitychange")), BC.onmessage = keepBC, 1`);
    check(at + "…and drops it when it is back in view", await val(B) === "", await val(B));
    // 4. a real unsent draft survives other sends and a reload
    await show(A); await idle(A); await type(A, `half a thought @${w}`);
    await A.ev(`batonVoiceHost.send({kind: "session", id: ${K}}, "by voice @${w}").then(() => 1)`);
    const left = await back(A);
    check(at + "a voice send leaves the unsent draft alone", left === `half a thought @${w}` && await kept(A) === left, [left, await kept(A)]);
    await Promise.all([load(A), load(B)]);
    check(at + "…and a reload keeps it, in both windows", await val(A) === `half a thought @${w}` && await val(B) === `half a thought @${w}`, [await val(A), await val(B)]);
    // 5. a card that sends the very text left in the box empties it
    await idle(A); await type(A, `by card @${w}`); await B.until(`drafts[${K}] === ${Q(`by card @${w}`)}`, 4000);
    await A.ev(`(WAIT.open = true), copToggle(true), ${phone} && decSheet(true), 1`);
    const btn = `[...document.querySelectorAll('.deci [data-dec="approve"]')].find(e => decItems().some(x => String(x.id) === e.closest(".deci").dataset.id && x.to === ${K}))`;
    await A.until(`!!(${btn})`, 10000);
    check(at + "the card is approved", await A.ev(`(() => { const e = ${btn}; e?.click(); return !!e; })()`));
    await A.until(`!(JSON.parse(localStorage.getItem("baton.drafts"))[${K}])`, 12000);
    await B.until(`!(${box}?.value)`, 3000);
    check(at + "…and its text leaves the reply box everywhere", await kept(A) === "" && !(await val(B)), [await kept(A), await val(B)]);
    await load(B); check(at + "after a reload the box is still empty", await val(B) === "", await val(B));
  } catch (e) { check(at + "the page ran: " + (e.stack || e), false); } finally { b.close(); }
}
await Promise.all([run(390), run(1440)]);
process.exit(ok() ? 0 : 1);
