// The parts of the page that come when they are used, at 1440 and 390 px, against a TEST baton with 6 stand-in sessions: the same
// steps on an older commit's page (before) and on this one (after) must give the same answers (tests/shelf/same.mjs compares them).
//   BATON_TEST_TOKEN=.. node tests/lazy/page.mjs <base url> <before|after>      run by tests/lazy/e2e.sh
import {launch, sleep, checker} from "../tray/lib.mjs";
const [base, which] = process.argv.slice(2), TOK = process.env.BATON_TEST_TOKEN, J = JSON.stringify, after = which === "after";
const {check, ok} = checker(), open = [];
const end = code => { open.forEach(B => B.close()); process.exit(code); };
for (const ev of ["uncaughtException", "unhandledRejection"]) process.on(ev, e => { console.log("FAIL  " + (e?.stack || e)); end(1); });
const say = (k, v) => console.log(`OFF:${k}:${Buffer.from(J(v)).toString("base64")}`);

// what /api/work answers, the same for both pages
const T = Math.floor(Date.now() / 3600000) * 3600, iso = h => new Date((T - h * 3600) * 1000).toISOString();
const WORK = {now: T, repos: [{name: "shop", dir: "shop", path: "~/Projects/shop", slug: "acme/shop", forge: true, fd: null, fdErr: "no crawl yet",
  gh: {t: T - 60, prs: [{n: 7, title: "Faster search", branch: "search", url: "https://github.com/acme/shop/pull/7", ci: "ok", review: "APPROVED"}, {n: 8, title: "Fix totals", branch: "totals", url: "#", ci: "fail", review: ""}],
    merged: [1, 5, 30, 200].map((h, i) => ({n: i + 1, title: "Merged " + i, at: iso(h)})), runs: [1, 2, 3].map(h => ({name: "CI", at: iso(h), status: "completed", conc: h === 2 ? "failure" : "success", url: "#"})),
    issues: ["workflow:building", "workflow:in-review", "needs-human", "workflow:building", "workflow:building", "workflow:building", "workflow:building"].map((l, i) => ({n: 20 + i, title: "Issue " + i, labels: [l], updated: iso(i + 1), url: "#"}))},
  worktrees: [{path: "~/Projects/shop", branch: "main", sessions: [], active: T - 100, dirty: 0, ahead: 0, behind: 0, last: ["start"]}, {path: "~/Projects/shop-wt/search", branch: "search", sessions: [], active: T - 500, dirty: 3, ahead: 4, behind: 1, last: ["index"]}]}]};
const STUB = `(() => { const real = window.fetch; window.fetch = (u, o) => String(u).startsWith("/api/work") ? Promise.resolve(new Response(${J(J(WORK))}, {status: 200})) : real(u, o); return 1; })()`;

async function device(width, height, mobile) {
  const B = await launch(base, TOK, {width, height, mobile, tag: "lazy"}); open.push(B);
  if (mobile) await B.cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
  await B.cdp("Emulation.setFocusEmulationEnabled", {enabled: true}); await B.goto();
  await B.until(`booted && D.sessions.length >= 6`, 40000); await sleep(1500); await B.ev(STUB); return B;
}
async function mouse(B, sel, button = "left") {
  const at = await B.ev(`(() => { const r = document.querySelector(${J(sel)})?.getBoundingClientRect(); return r?.width ? {x: r.left + r.width / 2, y: r.top + r.height / 2} : null; })()`); if (!at) return false;
  await B.cdp("Input.dispatchMouseEvent", {type: "mouseMoved", ...at});
  for (const type of ["mousePressed", "mouseReleased"]) await B.cdp("Input.dispatchMouseEvent", {type, ...at, button, clickCount: 1});
  await sleep(700); return true;
}
const key = async (B, k, vk) => { for (const type of ["keyDown", "keyUp"]) await B.cdp("Input.dispatchKeyEvent", {type, key: k, code: k, windowsVirtualKeyCode: vk}); await sleep(300); };
const VIEW = `(() => { const e = document.querySelector("#ovw"); return {text: e.innerText.replace(/\\d+:\\d+:\\d+|\\d+[smh]( ago)?\\b|refreshed.*/g, ""), h: e.scrollHeight, nodes: e.querySelectorAll("*").length}; })()`;
const got = B => B.requests.filter(r => /\/page\/(work|menus|owner)\.js/.test(r)).map(r => r.split("/").pop());

async function desktop() {
  const B = await device(1440, 900, false), r = {}, first = got(B);
  await mouse(B, `.md[data-mode="work"]`); await B.until(`!!document.querySelector("#ovw .mcbar")`, 8000); r.work = await B.ev(VIEW);
  r.more = await mouse(B, "[data-pbmore]"); r.workMore = await B.ev(VIEW); await mouse(B, "[data-rtoggle]"); r.shut = await B.ev(VIEW); await mouse(B, "[data-rtoggle]");
  await mouse(B, `.md[data-mode="overview"]`); await mouse(B, `.md[data-mode="work"]`); r.again = await B.ev(VIEW);
  await B.ev(`(() => { const e = document.querySelector("#ovw [data-tip]"); e.dispatchEvent(new MouseEvent("mousemove", {bubbles: true, clientX: 300, clientY: 300})); return 1; })()`); r.tip = await B.ev(`[document.querySelector("#mctip")?.style.display, document.querySelector("#mctip")?.textContent]`);
  await mouse(B, `.md[data-mode="term"]`);
  await B.ev(`addTab({name: "Proj", kind: "project", rule: "~/Projects/shop"}), addTab({name: "Infra", kind: "group", rule: "Infra"}), 1`); await sleep(500);
  const menuOf = async n => { const id = await B.ev(`ws.tabs.find(t => t.name === ${J(n)}).id`); await mouse(B, `#tabs .tab[data-tab="${id}"]`, "right"); return B.ev(`[...document.querySelectorAll("#ov .dlg h2, #ov .menu button, #ov .menu hr")].map(e => e.textContent)`); };
  const plain = l => l.filter(x => !/^What fills this tab/.test(x));
  r.tabMenu = plain(await menuOf("Proj")); await key(B, "Escape", 27); r.escaped = await B.ev(`!document.querySelector("#ov").innerHTML`);
  r.groupMenu = plain(await menuOf("Infra")); await mouse(B, `#ov [data-tc="rename"]`); r.rename = await B.ev(`document.querySelector("#ov h2")?.textContent`); await key(B, "Escape", 27);
  await menuOf("Proj"); await mouse(B, `#ov [data-tc="close"]`); r.closed = await B.ev(`ws.tabs.map(t => t.name)`);
  const MORE = `[...document.querySelectorAll("#hmenu button, #hmenu .hml")].filter(e => e.offsetParent && e.dataset.hm !== "msgs").map(e => { const b = e.getBoundingClientRect(); return [e.textContent.trim().replace(/[\\d.]+ ?m?s.*/, ""), ...[b.left, b.top, b.width, b.height].map(Math.round)].join(); })`;
  await mouse(B, "#hmore"); r.moreMenu = await B.ev(MORE); r.focus = await B.ev(`document.activeElement.textContent.trim()`);
  await key(B, "End", 35); if (await B.ev(`document.activeElement.dataset.hm === "msgs"`)) await key(B, "ArrowUp", 38);      // "Messages between sessions" came later (tests/msgs)
  r.last = await B.ev(`document.activeElement.textContent.trim().slice(0, 12)`); await key(B, "Escape", 27); r.back = await B.ev(`document.activeElement.id`);
  r.owner = await B.ev(`!!document.querySelector("#ownerbar")`);
  say("desktop", r);
  check("the Work view, a tab's menu and the More menu open", !!r.work.text.includes("MISSION CONTROL") && r.tabMenu.length > 6 && r.moreMenu.some(x => /Main \+ list/.test(x)) && r.closed.length === 2, r);
  if (after) check("their code: at the start only the menus', in an idle moment; Work's once when used; none for owner pairing, which is off", first.every(f => f === "menus.js") && J(got(B).sort()) === J(["menus.js", "work.js"]), [first, got(B)]);
  await mouse(B, `.md[data-mode="work"]`); await B.shot(which + "-work-1440");
  // started in the Work view
  await B.ev(`wsFlush(), 1`); await B.goto(); const came = await B.until(`!!document.querySelector("#ovw .mcbar, #ovw .wkload")`, 20000); check("baton started in the Work view shows it", !!came);
}
async function failing() {                       // the file can't be had, then it can
  const B = await device(1440, 900, false); await B.cdp("Network.setBlockedURLs", {urls: ["*/page/work.js*"]});
  await mouse(B, `.md[data-mode="work"]`); check("Work's code can't be loaded: the view says so", !!await B.until(`/didn't load/.test(document.querySelector("#ovw").textContent)`, 8000));
  await B.cdp("Network.setBlockedURLs", {urls: []}); check("…and it comes by itself once it can", !!await B.until(`!!document.querySelector("#ovw .mcbar")`, 25000));
}
async function phone() {
  const B = await device(390, 844, true), r = {}, first = got(B);
  await B.ev(`setMode("work"), 1`); await B.until(`!!document.querySelector("#ovw .mcbar")`, 8000); r.work = await B.ev(VIEW); r.wide = await B.ev(`document.documentElement.scrollWidth`); await B.ev(`setMode("term"), 1`);
  say("phone", r); check("@390: the Work view opens", r.work.text.includes("MISSION CONTROL"), r); if (after) check("@390: none of it at the start", !first.length, first);
}
await Promise.all([desktop(), phone(), ...(after ? [failing()] : [])]);
console.log(ok() ? "\nlazy: all passed" : "\nlazy: failed"); end(ok() ? 0 : 1);
