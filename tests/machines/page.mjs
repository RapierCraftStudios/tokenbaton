// a linked machine's session in a real browser, on the TEST hub of tests/machines/e2e.sh only.
//   BATON_TEST_TOKEN=.. BO=<the paired device's cookie> node tests/machines/page.mjs http://<host>:<test port>
import {launch, checker, sleep} from "../tray/lib.mjs";
const base = process.argv[2], {check, ok} = checker();
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: 1440, height: 900, tag: "machines"});
const {ev, until, shot, viewport, cdp, goto, requests} = b;
// the machine's name beside the session's: small, in the same bar, over nothing
const chip = where => ev(`(() => { const c = document.querySelector(${JSON.stringify(where)} + " .farm"), t = c?.previousElementSibling || c?.parentElement; if (!c) return null;
  const a = c.getBoundingClientRect(), p = c.closest(".ph, .row, .wr").getBoundingClientRect(), x = c.previousElementSibling?.getBoundingClientRect();
  return {w: a.width, h: a.height, in: a.left >= p.left && a.right <= p.right + 1 && a.top >= p.top - 1 && a.bottom <= p.bottom + 1, after: !x || x.width > 0 && a.left >= x.right - 1}; })()`);
const chipOk = c => c && c.w > 20 && c.w < 160 && c.h > 10 && c.h < 26 && c.in && c.after;
try {
  await cdp("Network.setCookie", {name: "bo", value: process.env.BO, url: base, httpOnly: true, sameSite: "Strict"});
  for (const [w, h, name] of [[1440, 900, "desktop"], [390, 844, "phone"]]) {
    await viewport(w, h, name === "phone");
    if (name === "phone") await cdp("Emulation.setTouchEmulationEnabled", {enabled: true, maxTouchPoints: 5});
    await goto();
    requests.length = 0;
    const id = await until(`D.sessions.find(s => s.mach)?.id`, 15000);
    check(`${name}: the machine's session is in the page`, id, id);
    await until(`OWNER.paired`, 6000);
    const I = JSON.stringify(id);
    if (name === "desktop") {
      check("desktop: nothing of the Machines dialog is loaded yet", !requests.some(r => r.includes("/page/machines.js")), requests);
      await ev(`setMode("inbox"), 1`);
      check("Waiting: its row has the machine's name", await until(`document.querySelector(".wr .farm")?.textContent === "desk"`, 8000));
      check("Waiting: what its screen says is there", await until(`/hello from the hub/.test([...document.querySelectorAll(".wr")].map(r => r.textContent).join())`, 8000));
      check("Waiting: it can't be archived from here", await ev(`!document.querySelector(".wr:has(.farm) [data-wx=arch]")`));
      const cw = await chip(".wr"); check("Waiting: the name sits beside the session's", chipOk(cw), cw);
      await shot("waiting-desktop");
      await ev(`setMode("term"), place(${I}), 1`);
      check("a tile: its screen is live", await until(`/Do you want to proceed/.test(document.querySelector('.panel[data-key="${id}"] pre.scr')?.textContent || "")`, 12000));
      check("a tile: the machine's name is in its bar", await ev(`document.querySelector('.panel[data-key="${id}"] .ph .farm')?.textContent === "desk"`));
      const ct = await chip(".panel .ph"), cr = await chip("#rlist .row"); check("tile and list: the name sits beside the session's", chipOk(ct) && chipOk(cr), {ct, cr});
      await shot("tile-desktop");
      await ev(`queueKey(${I}, {text: "1"}), 1`);
      check("the prompt is answered from the tile", await until(`byId(${I}).state === "idle"`, 25000), await ev(`byId(${I}).state`));
      const t0 = Date.now();
      await ev(`queueKey(${I}, {text: "typed in a tile"}), 1`);
      check("typed text shows in the tile", await until(`/typed in a tile/.test(screens[${I}]?.text || "")`, 5000, 20));
      console.log(`      key to screen: ${Date.now() - t0} ms`);
      await ev(`queueKey(${I}, {key: "Enter"}), 1`);
      check("tabs: a machine is a rule of its own, and folder tabs leave it out", await ev(`(() => { const s = byId(${I}), m = s.id.split(".")[0];
        return tabMatch({kind: "machine", rule: m}, s) && !tabMatch({kind: "project", rule: s.cwd}, s) && tabMatch({kind: "group", rule: s.group || "Ungrouped"}, s); })()`));
      await ev(`import("/page/fill.js").then(m => m.open(ws.tabs[0].id))`);
      check("What fills this tab: offers the machine", await until(`[...document.querySelectorAll(".fill .fh span")].some(e => e.textContent === "Machines") && [...document.querySelectorAll(".fill .fn")].some(e => e.textContent === "desk")`, 5000));
      await ev(`closeOv()`);
    } else {
      await ev(`openMobile(${I}), 1`);
      await sleep(1500);
      const g = await ev(`({pw: document.documentElement.scrollWidth, W: innerWidth, name: !!document.querySelector(".ph .farm")?.offsetWidth})`);
      check("phone: the session opens with the machine's name, nothing sideways", g.pw <= g.W && g.name, g);
      const cp = await chip(".panel .ph"); check("phone: the name sits beside the session's", chipOk(cp), cp);
      await shot("tile-phone");
    }
    await ev(`menu(byId(${I}), document.querySelector(".panel")), 1`);
    check(`${name}: its menu says where it runs, and offers no close or restart`, await until(`/Runs on desk/.test(document.querySelector("#ov").textContent) && !document.querySelector("#mclose, #mrestart")`, 5000));
    await ev(`closeOv(), hmOpen(true), 1`);
    check(`${name}: More has Devices and machines`, await until(`!!document.querySelector('[data-hm="mach"]')?.offsetWidth`, 5000));
    await ev(`document.querySelector('[data-hm="mach"]').click(), hmOpen(false), 1`);
    check(`${name}: it lists the machine, this baton and this device`, await until(`/desk/.test(document.querySelector(".mdl")?.textContent) && /this baton/.test(document.querySelector(".mdl").textContent) && /this device/.test(document.querySelector(".mdl").textContent)`, 6000));
    const g = await ev(`(() => { const d = document.querySelector(".dlg").getBoundingClientRect(); return {l: d.left, r: d.right, W: innerWidth, small: [...document.querySelectorAll(".mdl button, .mdl input")].filter(e => e.offsetHeight && e.offsetHeight < ${name === "phone" ? 44 : 28}).map(e => e.textContent || e.id)}; })()`);
    check(`${name}: the dialog fits, its buttons are big enough`, g.l >= 0 && g.r <= g.W && !g.small.length, g);
    await shot(`dialog-${name}`);
    await ev(`document.querySelector(".mdl [data-m]").click()`);
    check(`${name}: one machine's settings`, await until(`/see and type/.test(document.querySelector(".mdl")?.textContent) && !!document.querySelector("[data-un]")`, 4000));
    await shot(`machine-${name}`);
    await ev(`closeOv()`);
  }
} catch (e) { check("no exception", false, String(e && e.stack || e)); }
finally { b.close(); }
process.exit(ok() ? 0 : 1);
