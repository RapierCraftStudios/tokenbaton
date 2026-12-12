// screenshots of the phone views (copilot closed / open), for looking at; no checks.
import {launch, sleep} from "../tray/lib.mjs";
const b = await launch(process.argv[2], process.env.BATON_TEST_TOKEN || "", {width: 390, height: 844, mobile: true, tag: "phoneprobe"});
try {
  await b.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await b.goto(); await b.ev(`localStorage.clear(), 1`); await b.goto(); await sleep(2500);
  await b.shot("home"); console.log("home: " + JSON.stringify(await b.ev(`({mode: ws.mode, tabs: ws.tabs.map(t => t.name), vis: [...document.querySelectorAll("nav, .mtabs, .rtabs, header.top")].filter(e => e.getClientRects().length && e.getBoundingClientRect().height).map(e => e.id || e.className)})`)));
  await b.ev(`setMode && setMode("term"), 1`).catch(() => {}); await sleep(1500); await b.shot("term");
  await b.ev(`copToggle(true), 1`); await sleep(2500); await b.shot("cop");
} catch (e) { console.log("probe error " + e.message); }
b.close();
