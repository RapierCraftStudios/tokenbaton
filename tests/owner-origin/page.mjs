// who counts as the owner, in a real browser, against a TEST instance only (started by tests/owner-origin/e2e.sh).
//   BATON_TEST_TOKEN=.. [BATON_OWNER_A=bo|csrf] node tests/owner-origin/page.mjs off|dev|on http://<host>:<test port>
// off: the page's own copilot message is the owner's (no session label, on the ledger), the owner may answer, and no
//      pairing bar shows; desktop 1440x900 and phone 390x844.
// on:  an unpaired page shows the pairing bar (fits 390 px), its message is session-origin; Pair shows a code; device A
//      (BATON_OWNER_A) approves it; the page turns paired by itself, sends its CSRF token, and its message is the owner's.
import {launch, checker, sleep} from "../tray/lib.mjs";
const [mode, base] = process.argv.slice(2);
const {check, ok} = checker();
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 1440, height: 900, tag: "owner"});
const {ev, until, shot, viewport, cdp, goto} = b;
const stamp = () => String(Date.now()).slice(-10);
// send through the page's own path and wait for the turn to end; then whether the server filed it on the ledger. What
// the copilot was shown (labelled or not) is checked by e2e.sh from the fake copilot's log: each message prints
// EXPECT:<owner|session>:<stamp>
async function say(words, expect) {
  console.log(`EXPECT:${expect}:${words.slice(-10)}`);
  await ev(`(COP.open || copToggle(true), true)`);
  await ev(`copSend(${JSON.stringify(words)}).then(() => 1, () => 1)`);
  await until(`!COP.items.some(i => i.live)`, 20000, 200);
  let filed = false;
  for (let i = 0; i < 20 && !filed; i++) { filed = await ev(`api("/api/sessions").then(j => (j.asks?.lines || []).some(x => (x.words || "").includes(${JSON.stringify(words.slice(-10))})))`).catch(() => false); if (!filed) await sleep(300); }
  return {filed};
}
if (mode === "dev") {       // a browser on another device: the pairing page, its code approved by device A, then baton itself
  try {
    const root = base.replace(/\/$/, ""), [bo, csrf] = (process.env.BATON_OWNER_A || "|").split("|");
    for (const [w, h, name] of [[1440, 900, "desktop"], [390, 844, "phone"]]) {
      await viewport(w, h, name === "phone");
      await cdp("Network.clearBrowserCookies");
      await cdp("Page.navigate", {url: root + "/?t=" + (process.env.BATON_TEST_TOKEN || "")});
      check(`${name}: the pairing page, sign-in link or not`, await until(`document.querySelector("h1")?.textContent === "Pair this device"`, 8000));
      const btn = await ev(`document.getElementById("go").getBoundingClientRect().height`);
      check(`${name}: its button is at least 44 px high`, btn >= 44, btn);
      await ev(`document.getElementById("go").click()`);
      const code = await until(`document.getElementById("code").textContent`, 6000);
      check(`${name}: a code`, /^[A-Z2-9]{4}-[A-Z2-9]{4}$/.test(code || ""), code);
      const g = await ev(`({pw: document.documentElement.scrollWidth, W: innerWidth, cmd: document.getElementById("cmd").textContent})`);
      check(`${name}: nothing sideways, and the command to approve it`, g.pw <= g.W && g.cmd.startsWith("sudo ") && g.cmd.endsWith(code), g);
      await shot(`dev-${name}`);
      const ap = await fetch(root + "/api/owner/approve", {method: "POST", body: JSON.stringify({code}), headers: {"Content-Type": "application/json", "X-Board": "1",
        "X-Baton-CSRF": csrf, Cookie: `bo=${bo}`, Origin: root, "Sec-Fetch-Site": "same-origin", "User-Agent": "Mozilla/5.0 (device A) Chrome/131.0"}});
      check(`${name}: device A approves it`, ap.status === 200, [ap.status, await ap.text()]);
      check(`${name}: baton opens by itself, paired`, await until(`typeof OWNER === "object" && OWNER.paired && OWNER.csrf.length === 32 && typeof D === "object" && D.sessions?.length >= 0`, 15000));
    }
  } catch (e) { check("no exception", false, String(e && e.stack || e)); }
  finally { b.close(); }
  process.exit(ok() ? 0 : 1);
}
try {
  for (const [w, h, name] of [[1440, 900, "desktop"], [390, 844, "phone"]]) {
    await viewport(w, h, name === "phone");
    if (name === "phone") await cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
    await goto();
    await until(`typeof OWNER === "object"`, 8000);
    await sleep(800);
    if (mode === "off") {
      check(`${name}: pairing off, no pairing bar`, await ev(`!document.getElementById("ownerbar") && OWNER.flag === false`));
      const r = await say(`owner from the page ${name} ${stamp()}`, "owner");
      check(`${name}: the page's own message lands on the ledger as the owner's words`, r.filed, r);
      const q = await ev(`fetch("/api/copilot/question", {method: "POST", headers: BH(), body: JSON.stringify({id: "qnone", op: "dismiss"})}).then(r => r.status)`);
      check(`${name}: the owner's browser may answer/dismiss the copilot's questions`, q === 200, q);
      await shot(`off-${name}`);
      continue;
    }
    // pairing on
    if (name === "desktop") {
      check("unpaired: the pairing bar shows", await until(`document.querySelector("#ownerbar [data-op=pair]")`, 5000) && await ev(`OWNER.flag && !OWNER.paired`));
      const r = await say(`unpaired page message ${stamp()}`, "session");
      check("unpaired: its message is not filed on the ledger", !r.filed, r);
      await ev(`document.querySelector("#ownerbar [data-op=pair]").click()`);
      const code = await until(`document.querySelector("#ownerbar .ownercode")?.textContent`, 6000);
      check("Pair shows a code to approve", /^[A-Z2-9]{4}-[A-Z2-9]{4}$/.test(code || ""), code);
      await shot("on-code");
      const [bo, csrf] = (process.env.BATON_OWNER_A || "|").split("|");
      const ap = await fetch(base.replace(/\/$/, "") + "/api/owner/approve", {method: "POST", body: JSON.stringify({code}), headers: {
        "Content-Type": "application/json", "X-Board": "1", "X-Baton-CSRF": csrf, Cookie: `bt=${process.env.BATON_TEST_TOKEN}; bo=${bo}`,
        Origin: base.replace(/\/$/, ""), "Sec-Fetch-Site": "same-origin", "User-Agent": "Mozilla/5.0 (device A) Chrome/131.0"}});
      check("device A approves the code", ap.status === 200, [ap.status, await ap.text()]);
      check("the page turns paired by itself", await until(`OWNER.paired && OWNER.csrf.length === 32`, 10000));
      check("its bar becomes the small owner chip", await until(`document.querySelector("#ownerbar.paired [data-op=devices]")`, 3000));
      check("the cookie is HttpOnly (the page can't read it)", await ev(`!/\\bbo=/.test(document.cookie)`));
      const r2 = await say(`paired page message ${stamp()}`, "owner");
      check("paired: the page's message is on the ledger as the owner's", r2.filed, r2);
      await ev(`document.querySelector("#ownerbar [data-op=devices]").click()`);
      check("the owner chip opens Owner devices (two paired, this one marked)", await until(`/this device/.test(document.querySelector(".ov, #ov, .overlay")?.textContent || document.body.textContent) && document.querySelectorAll("[data-rev]").length === 2`, 4000));
      await shot("on-devices");
      await ev(`closeOv()`);
    } else {
      check("phone: still paired after a reload (cookie)", await until(`OWNER.paired`, 6000));
      const g = await ev(`(() => { const r = document.getElementById("ownerbar").getBoundingClientRect(); return {l: r.left, r: r.right, b: r.bottom, W: innerWidth, H: innerHeight, pw: document.documentElement.scrollWidth}; })()`);
      check("phone: the owner chip fits on screen, nothing sideways", g.l >= 0 && g.r <= g.W && g.b <= g.H && g.pw <= g.W, g);
      // an unpaired phone: a fresh profile has no cookie
      await cdp("Network.clearBrowserCookies"); await goto(); await until(`typeof OWNER === "object" && OWNER.flag`, 6000); await sleep(500);
      const u = await ev(`(() => { const e = document.getElementById("ownerbar"); const r = e.getBoundingClientRect(); const p = e.querySelector("[data-op=pair]").getBoundingClientRect();
        return {l: r.left, r: r.right, b: r.bottom, W: innerWidth, H: innerHeight, pw: document.documentElement.scrollWidth, btn: p.height}; })()`);
      check("phone: the unpaired bar fits 390 px, button at least 36 px", u.l >= 0 && u.r <= u.W && u.b <= u.H && u.pw <= u.W && u.btn >= 36, u);
      await shot("on-phone-unpaired");
    }
  }
} catch (e) { check("no exception", false, String(e && e.stack || e)); }
finally { b.close(); }
process.exit(ok() ? 0 : 1);
