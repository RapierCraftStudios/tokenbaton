// Copilot 'new' cards for Codex and pi, approved in a real browser against a TEST instance only (tests/newcard/e2e.sh
// starts it, with a stand-in copilot that answers [sflow:<base64 cards>] with those cards).
//   BATON_TEST_TOKEN=.. CFG='{"dir":..}' node tests/newcard/page.mjs http://<host>:<test port>
// One reply proposes three cards: the card of the 2026-12-14 bug ({"do":"new","harness":"codex",...}), a pi card
// ("account": "pi:opencode", a model), a Codex card on a login that does not exist (codex:7) and the 22:41 card
// ({"do":"new","account":"codex",...}). The first is approved on its own (/api/new), the pi and account-form cards with
// Approve all (/api/copilot/batch). Checks: each card shows its
// harness; approving answers 'started Codex' / 'started pi on pi:opencode'; the codex:7 card can't be approved and
// says why (not logged in, and that Claude Code won't start instead); approving one prompt-less card leaves the other
// in the tray; approval is answered quickly.
// Prints START:codex:<pane id> (the single approve) for the shell side, which checks which binary runs in every pane.
import {launch, checker, b64, sleep} from "../tray/lib.mjs";
const base = process.argv[2], cfg = JSON.parse(process.env.CFG || "{}");
const {check, ok} = checker();
const B = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 1400, height: 2000, tag: "newcard"});
const {ev, until, cdp} = B, Q = JSON.stringify;
await cdp("Page.addScriptToEvaluateOnNewDocument", {source: `window.__errs = []; addEventListener("error", e => __errs.push(String(e.message)));`});
const MSG = `[...document.querySelectorAll("#coplog .cm.ai")].filter(x => x.querySelector(".clab")).at(-1)`;
const IDX = n => `(() => { const mi = COP.items.findLastIndex(it => it.k === "ai" && (it.acts || []).length); return [mi, ${n}]; })()`;
const LAB = n => `((m) => document.querySelector('#coplog .clab[data-lab="' + m[0] + ":" + m[1] + '"]'))(${IDX(n)})`;
const CARD = n => `((m) => { const x = labItem(m[0], m[1]); return x ? document.querySelector('#copdec .deci[data-id="' + CSS.escape(x.id) + '"]') : null; })(${IDX(n)})`;
const title = n => ev(`${LAB(n)}?.title || ""`);
const text = async n => (await ev(`${CARD(n)}?.innerText || ""`)).replace(/\s+/g, " ");
const click = sel => ev(`(() => { const b = ${sel}; if (!b) return false; b.click(); return true; })()`);
try {
  await B.goto();
  await ev(`copToggle(true), WAIT.open = true, 1`);
  await until(`!!document.getElementById("coplog") && !COP.loading`, 15000);
  const cards = [
    {do: "new", dir: cfg.dir, harness: "codex", name: "Codex", group: "Copilot"},             // the 22:40 card, as sent
    {do: "new", dir: cfg.dir, account: "pi:opencode", model: "big-pickle", name: "Pi", group: "Copilot", prompt: "say hi"},
    {do: "new", dir: cfg.dir, account: "codex:7", name: "Nope", prompt: "x"},
    {do: "new", dir: cfg.dir, account: "codex", name: "Codex 2", group: "Copilot"}];          // the 22:41 card (renamed:
    // a second "Codex" in one reply would be taken as a revision of the first)
  const n0 = await ev(`COP.items.length`);
  await ev(`copSend(${Q("[sflow:" + b64(cards) + "] start these")}), 1`);
  check("the reply with four new cards arrived", await until(`COP.items.length > ${n0} && !COP.busy && !COP.items.at(-1).live && ${MSG}?.querySelectorAll(".clab").length >= 4 && (DEC.v++, decDraw(), true)`, 30000));
  await until(`!!${CARD(0)} && !!${CARD(1)} && !!${CARD(3)}`, 10000);
  let t = await text(0);
  check("the Codex card says Codex", /\bCodex\b/.test(t) && /name Codex/.test(t), t);
  t = await text(3);
  check("the account-form card (\"account\": \"codex\") says Codex on codex", /\bCodex\b on codex\b/.test(t), t);
  t = await text(1);
  check("the pi card says pi on pi:opencode with its model", /pi on pi:opencode · model big-pickle/.test(t), t);
  const t2 = await title(2);
  check("the codex:7 card couldn't run: not logged in, and not Claude Code instead",
    /couldn't run: .*codex:7 is not logged in.*not starting Claude Code/.test(t2) && !(await ev(`!!${CARD(2)}`)), t2);

  const before = await ev(`pendingNew.length`);
  const inTray = () => ev(`decItems().filter(x => x.kind === "approval" && !x.retired).map(x => x.card?.name).sort().join()`);
  const t0 = Date.now();
  await click(`${CARD(0)}?.querySelector('[data-dec="approve"], [data-cx="ok"]')`);
  const done0 = await until(`/started Codex/.test(${LAB(0)}?.title || "") && pendingNew.length > ${before}`, 40000);
  const ms = Date.now() - t0;
  check("approve: the Codex card's label reads 'started Codex'", !!done0, await title(0));
  check(`approve answers quickly (${ms} ms, < 5000)`, ms < 5000, ms);
  console.log(`START:codex:${await ev(`pendingNew[pendingNew.length - 1]`)}`);

  await sleep(500);
  check("after approving the 22:40 card, the 22:41 card (no prompt either, same folder) is still waiting in the tray", (await inTray()) === "Codex 2,Pi", await inTray());
  const b1 = await ev(`pendingNew.length`);
  await ev(`window.__f = []; const of = window.fetch; window.fetch = function (u, o) { try { window.__f.push(typeof u === "string" ? u : u.url); } catch {} return of.apply(this, arguments); }, 1`);
  await until(`!!document.querySelector('#copdec [data-dec="all"]')`, 8000);
  await click(`document.querySelector('#copdec [data-dec="all"]')`);
  check("approve all: the pi card's label reads 'started pi on pi:opencode'", await until(`/started pi on pi:opencode/.test(${LAB(1)}?.title || "") && pendingNew.length > ${b1}`, 40000), await title(1));
  check("approve all: the account-form card's label reads 'started Codex on codex'", await until(`/started Codex on codex( |$)/.test(${LAB(3)}?.title || "")`, 40000), await title(3));
  check("approve all went through /api/copilot/batch", (await ev(`window.__f`)).some(u => /\/api\/copilot\/batch/.test(u)), await ev(`window.__f`));

  check("no page errors", (await ev(`__errs`)).length === 0, await ev(`__errs`));
} catch (e) { check("page run", false, String(e && e.stack || e)); }
B.close();
process.exit(ok() ? 0 : 1);
