// The usage section with Codex in it, in a real browser against a TEST instance only (tests/usage-codex/page.sh).
//   SUMMARY=<json file> BATON_TEST_TOKEN=.. node tests/usage-codex/page.mjs http://<host>:<test port>
// The summary comes from tests/usage-codex.py's synthetic rollouts, injected as /api/usage's answer would be: a Codex
// card (tokens today, 7 days, all time, plan, credits, meters), no $ for Codex anywhere, its models marked PLAN (not
// NO KNOWN PRICE), its account row 'plan'; Claude's spend cards unchanged; at 390 px nothing wider than the screen.
import {readFileSync} from "node:fs";
import {launch, checker, sleep} from "../tray/lib.mjs";
const base = process.argv[2], S = JSON.parse(readFileSync(process.env.SUMMARY, "utf8"));
const {check, ok} = checker();
const B = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 1440, height: 900, tag: "usage-codex"});
const {ev} = B, Q = JSON.stringify;
await B.goto();
await ev(`usageLoad().then(() => 1)`);      // bin/page/usage.js, fetched when Overview first opens
const render = () => ev(`(() => { USAGE = {summary: ${Q(S)}, limits: [], now: Date.now() / 1000, scanning: false, scanner: "running"};
  const d = document.createElement("div"); d.id = "ucx"; d.innerHTML = usageHtml(D.sessions || []); document.getElementById("ucx")?.remove(); document.body.appendChild(d);
  d.querySelectorAll("details").forEach(x => x.open = true); return 1; })()`);
await render();
const info = await ev(`(() => { const d = document.getElementById("ucx"), cards = [...d.querySelectorAll(".uhx .kpi")];
  const rows = sel => [...d.querySelectorAll(sel)].map(tr => [...tr.children].map(td => td.textContent.trim()));
  return {cards: cards.map(c => c.textContent.replace(/\\s+/g, " ").trim()), spend: [...d.querySelectorAll(".kpis:not(.uhx) .kpi .l")].map(e => e.textContent),
    models: rows('details[data-uk="model"] tr').slice(1), accts: rows('details[data-uk="acct"] tr').slice(1), text: d.textContent}; })()`);
const c = info.cards.find(x => /Codex/.test(x)) || "", pc = info.cards.find(x => /pi estimate/.test(x)) || "";
check("a Codex card: tokens today, 7 days, all time", info.cards.length === 2 && /Codex \(ChatGPT\) tokens · today/.test(c) && /in 7 days/.test(c) && /all time/.test(c), info.cards);
check("…with the plan, credits and meters", /plan plus/.test(c) && /credits 1,235/.test(c) && /5h 37%/.test(c) && /7d 12%/.test(c), c);
check("…and no $ on it", !/\$/.test(c), c);
check("a pi card: pi estimate in $, today, 7 days, all time", /\$0\.95\s*pi estimate · today/.test(pc) && /in 7 days/.test(pc) && /all time/.test(pc), pc);
check("…split by provider", /openai-codex \$0\.94/.test(pc) && /opencode-go \$0\.13/.test(pc), pc);
check("…and the note says what the pi estimate is", /pi estimate: the cost pi records/.test(info.text));
const pm = info.models.filter(r => r[0].includes("/"));
check("pi models are marked PI ESTIMATE, with $", pm.length === 3 && pm.every(r => /PI ESTIMATE/.test(r[0]) && !/NO KNOWN PRICE|PLAN/.test(r[0]) && /^\$/.test(r[4])), pm);
const pa = info.accts.find(r => r[0] === "pi");
check("the pi account row shows its $ (all time), not 'plan'", pa && /^\$1\.07/.test(pa[4]), pa);
check("Claude's three spend cards are as before", info.spend.join("|").startsWith("spend · today|spend · last 7 days|spend · all time"), info.spend);
const gm = info.models.filter(r => r[0].startsWith("gpt"));
check("Codex models are marked PLAN, spend 'plan'", gm.length === 2 && gm.every(r => /PLAN/.test(r[0]) && !/NO KNOWN PRICE/.test(r[0]) && r[4] === "plan"), gm);
const ca = info.accts.find(r => r[0] === "Codex (ChatGPT)");
check("the Codex account row: tokens, spend 'plan'", ca && ca[4] === "plan", ca);
check("Codex isn't listed as having no known price", !/No known price:[^.]*gpt-/.test(info.text));
await B.viewport(390, 844, true); await sleep(200); await render();
const w = await ev(`(() => { const d = document.getElementById("ucx"); return {sw: Math.max(...[...d.querySelectorAll(".uhx .kpi")].map(e => e.getBoundingClientRect().right)), vw: innerWidth}; })()`);
check("phone: the Codex and pi cards fit the screen", w.sw <= w.vw, w);
B.close();
process.exit(ok() ? 0 : 1);
