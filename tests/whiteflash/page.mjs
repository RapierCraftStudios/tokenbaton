// W=390|1440 BATON_TEST_TOKEN=.. node tests/whiteflash/page.mjs <test instance> <slow pages> </r/<key>/shot/>
// run by tests/whiteflash/e2e.sh. Every frame the browser draws while a page loads is looked at (a screencast), not a few
// screenshots: a flash is a frame where the page's part of the screen is pure white.
import {launch, checker, sleep} from "../tray/lib.mjs";
const [, , base, pages, report] = process.argv, W = +process.env.W || 1440, PHONE = W < 820, {check, ok} = checker();
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: W, height: PHONE ? 844 : 900, mobile: PHONE, tag: "whiteflash"});
const {ev, until, cdp} = b, Q = JSON.stringify;
const PAGE = [16, 48, 80];                                         // #103050, the slow pages' own colour
const FRAME = `[...document.querySelectorAll("iframe.ptf:not(.skf)")].find(f => f.getClientRects().length)`;
const rect = () => ev(`(() => { const r = ${FRAME}?.getBoundingClientRect(); return r && {x: r.left, y: r.top, w: r.width, h: r.height}; })()`);
// the share of rect r that is pure white, the page's colour, and the theme's background, in a PNG. The pictures are read
// in a blank tab of the same browser: reading them in baton's page would make it draw
const eye = await b.tab();
const look = (data, r, bg) => eye.ev(`(async () => { const i = await createImageBitmap(await (await fetch("data:image/png;base64,${data}")).blob()), k = i.width / ${W}, c = new OffscreenCanvas(i.width, i.height), x = c.getContext("2d");
  x.drawImage(i, 0, 0); const d = x.getImageData(Math.round(${r.x + 2} * k), Math.round(${r.y + 2} * k), Math.round(${r.w - 4} * k), Math.round(${r.h - 16} * k)).data, o = {white: 0, page: 0, bg: 0, ink: 0}, near = (p, c, t) => Math.abs(d[p] - c[0]) + Math.abs(d[p + 1] - c[1]) + Math.abs(d[p + 2] - c[2]) < t;
  for (let p = 0; p < d.length; p += 4) { if (near(p, [255, 255, 255], 3)) o.white++; if (near(p, ${Q(PAGE)}, 12)) o.page++; if (near(p, ${Q(bg)}, 6)) o.bg++; if (near(p, [0, 0, 0], 60)) o.ink++; }
  for (const k in o) o[k] = +(o[k] * 4 / d.length).toFixed(4); return o; })()`);
const bgOf = () => ev(`(() => { const c = new OffscreenCanvas(1, 1).getContext("2d"); c.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--bg"); c.fillRect(0, 0, 1, 1); return [...c.getImageData(0, 0, 1, 1).data].slice(0, 3); })()`);
const now = async bg => look((await cdp("Page.captureScreenshot", {format: "png"})).data, await rect(), bg);
let cast = null;
b.onEvent(j => { if (j.method !== "Page.screencastFrame") return; cast?.push({t: Date.now(), data: j.params.data}); cdp("Page.screencastFrameAck", {sessionId: j.params.sessionId}).catch(() => {}); });
// act, then record every frame until done(look) holds for the screen; → {frames, r, drawn}
async function record(act, done, bg, ms = 9000) {
  cast = []; await cdp("Page.startScreencast", {format: "png", everyNthFrame: 1});
  const t0 = Date.now(); await act(); const r = await until(`(() => { const f = ${FRAME}, r = f?.getBoundingClientRect(); return r?.width ? {x: r.left, y: r.top, w: r.width, h: r.height} : null; })()`, 4000, 30);
  const from = Date.now(); let drawn = 0, wait = null;
  while (r && Date.now() - t0 < ms) { const l = await now(bg); if (done(l)) { drawn = Date.now() - t0; break; } if (Date.now() - from > 600) wait ||= {...l, t: await ev(`(() => { const f = ${FRAME}; return f ? getComputedStyle(f.parentNode, "::before").content : ""; })()`)}; await sleep(100); }
  await sleep(500); await cdp("Page.stopScreencast"); const F = cast; cast = null;
  const seen = []; for (const f of F) if (r) seen.push({ms: f.t - t0, ...await look(f.data, r, bg)});
  return {seen, drawn, wait, n: seen.length};
}
const close = () => ev(PHONE ? `webSheet(null), 1` : `(() => { for (const p of [...document.querySelectorAll("#ws > .panel.ptile")]) p.querySelector('[data-pact="untile"]')?.click(); return 1; })()`);
const open = (u, title) => ev(PHONE ? `webSheet(${Q(u)}, ${Q(title)}), 1` : `!!ptOpen("web", ${Q(u)}, {init: {title: ${Q(title)}}})`);
const flash = R => R.seen.filter(s => s.white > .02);
try {
  await b.goto();
  check("baton is up", await until(`typeof booted !== "undefined" && booted && typeof ptOpen === "function"`, 25000));
  await ev(`copToggle(false), 1`).catch(() => {});
  for (const theme of ["black", "light"]) {
    const T = `${W} px, ${theme}: `; await ev(`setTheme(${Q(theme)}), 1`); await sleep(400); const bg = await bgOf();
    let R = await record(() => open(`${pages}/slow?${theme}`, "Slow report"), l => l.page > .9, bg);
    check(T + `a slow page is never a white block, in any of the ${R.n} frames drawn`, R.n > 1 && R.drawn > 2000 && !flash(R).length, {drawn: R.drawn, white: flash(R).slice(0, 4)});
    check(T + "while it loads, the theme's background and the page's title", R.wait?.bg > .9 && /Slow report/.test(R.wait.t), R.wait);
    if (!PHONE) for (let k = 1; k < 4; k++) {                      // three times: the frame after load is a race
      R = await record(async () => { await ev(`document.querySelector('#ws > .panel.ptile [data-pact="reload"]:not(.ptupd)').click()`); await sleep(300); }, l => l.page > .9, bg);
      check(T + `nor when its tile is reloaded (${k})`, R.n > 1 && R.drawn > 2000 && !flash(R).length, {drawn: R.drawn, white: flash(R).slice(0, 4)});
    }
    await close(); await sleep(300);
    R = await record(() => open(`${pages}/plain?${theme}`, "Plain"), l => l.white > .8, bg);
    const l = await now(bg);
    check(T + "a page with no background gets white behind its black text once loaded, not before", R.drawn > 2000 && l.white > .8 && l.ink > .001 && !R.seen.some(s => s.ms < 2000 && s.white > .02), {drawn: R.drawn, l});
    await close(); await sleep(300);
    R = await record(() => open(`${report}?${theme}`, "Report"), l => l.page > .9, bg);
    check(T + `a report shows as soon as it has drawn, without waiting for a slow image (${R.drawn} ms)`, R.drawn > 0 && R.drawn < 5000 && !flash(R).length, {drawn: R.drawn, white: flash(R).slice(0, 4)});
    await close(); await sleep(300);
  }
  await ev(`setTheme("black"), 1`); const bg = await bgOf();
  const R = await record(() => open(`${pages}/hang`, "Hang"), l => l.page > .9, bg, 16000);
  check(`${W} px: another site's page that never finishes loading shows after 10 s`, R.drawn > 8000 && R.drawn < 15000 && !flash(R).length, {drawn: R.drawn, white: flash(R).slice(0, 4)});
} catch (e) { check("the run itself: " + e.message, false); }
finally { b.close(); }
process.exit(ok() ? 0 : 1);
