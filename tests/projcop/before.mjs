// Screenshots only, for a before/after: the copilot panel with one project's and another session's cards in the one
// chat (what every build shows without per-project copilots). tests/projcop/e2e.sh with BEFORE=1 runs it.
import {launch, sleep, b64} from "../tray/lib.mjs";
const base = process.argv[2], cfg = JSON.parse(process.env.CFG || "{}"), [P1, P2] = cfg.p || [];
const B = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 1440, height: 900, tag: "projcop-before"});
const {ev, until, shot, cdp} = B, Q = JSON.stringify;
for (const [dev, w, h, m] of [["desktop", 1440, 900, false], ["phone", 390, 844, true]]) {
  await B.viewport(w, h, m);
  await cdp("Emulation.setTouchEmulationEnabled", m ? {enabled: true, maxTouchPoints: 5} : {enabled: false});
  await B.goto();
  await ev(`localStorage.setItem("baton.waitopen", "true"), copToggle(true), 1`);
  await until(`Array.isArray(COP.items) && !COP.loading`, 20000);
  const cards = [{do: "send", to: P1, text: `e2e proj ${dev}`, why: "Proj: next step"}, {do: "send", to: P2, text: `e2e other ${dev}`, why: "other project"}];
  const n0 = await ev(`COP.items.length`);
  await ev(`copSend(${Q(`what's next? [sflow:${b64(cards)}]`)}), 1`);
  await until(`COP.items.length >= ${n0 + 2} && !COP.busy`, 30000);
  await sleep(2500);
  await shot(`${dev}-before`);
}
B.close();
