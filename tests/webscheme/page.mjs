// W=390|1440 BATON_TEST_TOKEN=.. node tests/webscheme/page.mjs <test instance> </r/<key>/> [real report's folder]
// run by tests/webscheme/e2e.sh. Contrast is read from a real screenshot: the page's own idea of its colours is not
// enough, the bug was what baton painted behind it.
import {launch, checker, sleep} from "../tray/lib.mjs";
const [, , base, reports, real] = process.argv, W = +process.env.W || 1440, PHONE = W < 820, {check, ok} = checker(), Q = JSON.stringify;
const FRAME = `[...document.querySelectorAll("iframe.ptf.web")].find(f => f.getClientRects().length)`;
// page → the background it must have (null: dark or light like baton's theme, which Chromium hands to the frame)
const PAGES = {"light-dark": null, "no-scheme": [255, 255, 255], "own-light": [255, 248, 224], "own-dark": [16, 32, 48], ...(real ? {[real]: null} : {})};
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: W, height: PHONE ? 844 : 900, mobile: PHONE, tag: "webscheme"});
const {ev, until, cdp} = b;
try {
  const eye = await b.tab();                                     // reads the pictures, so baton's page does not have to
  // the frame's commonest colour, and the best contrast any colour with a real share of it has against that
  const look = async () => {
    const r = await ev(`(() => { const r = ${FRAME}?.getBoundingClientRect(); return r && {x: r.left, y: r.top, w: r.width, h: r.height}; })()`); if (!r) return null;
    const {data} = await cdp("Page.captureScreenshot", {format: "png"});
    return eye.ev(`(async () => { const i = await createImageBitmap(await (await fetch("data:image/png;base64,${data}")).blob()), k = i.width / ${W}, c = new OffscreenCanvas(i.width, i.height), x = c.getContext("2d");
      x.drawImage(i, 0, 0); const d = x.getImageData(Math.round(${r.x + 2} * k), Math.round(${r.y + 2} * k), Math.round(${r.w - 24} * k), Math.round(${r.h - 24} * k)).data, m = new Map();
      for (let p = 0; p < d.length; p += 4) { const q = d[p] << 16 | d[p + 1] << 8 | d[p + 2]; m.set(q, (m.get(q) || 0) + 1); }
      const rgb = q => [q >> 16, q >> 8 & 255, q & 255], lin = v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4, lum = c => .2126 * lin(c[0]) + .7152 * lin(c[1]) + .0722 * lin(c[2]);
      const bg = rgb([...m].sort((a, b) => b[1] - a[1])[0][0]), L = lum(bg); let contrast = 1;
      for (const [q, n] of m) if (n * 4 / d.length > .0003) { const l = lum(rgb(q)); contrast = Math.max(contrast, (Math.max(l, L) + .05) / (Math.min(l, L) + .05)); }
      return {bg, contrast: +contrast.toFixed(1), dark: L < .2}; })()`);
  };
  await b.goto();
  check(`baton is up`, await until(`typeof booted !== "undefined" && booted && typeof ptOpen === "function"`, 25000));
  await ev(`copToggle(false), 1`).catch(() => {});
  for (const theme of ["black", "light"]) {
    await ev(`setTheme(${Q(theme)}), 1`);
    for (const [name, want] of Object.entries(PAGES)) {
      const u = `${reports}${name}/?${theme}`;
      await ev(PHONE ? `webSheet(${Q(u)}, ${Q(name)}), 1` : `!!ptOpen("web", ${Q(u)}, {init: {title: ${Q(name)}}})`);
      await until(`${FRAME}?.parentNode.classList.contains("on")`, 8000);
      const good = l => l && l.contrast >= 7 && (want ? want.every((v, i) => Math.abs(v - l.bg[i]) < 4) : l.dark === (theme === "black"));
      let l; for (const end = Date.now() + 2500; !good(l = await look()) && Date.now() < end;) await sleep(150);
      check(`${W} px, ${theme} theme: ${name === real ? "the real report" : name} is readable, on ${want ? "its own background" : "the theme's scheme"}`, good(l), l);
      if (process.env.SHOT) await b.shot(`${W}-${theme}-${name}`);
      await ev(PHONE ? `webSheet(null), 1` : `(() => { for (const p of [...document.querySelectorAll("#ws > .panel.ptile")]) p.querySelector('[data-pact="untile"]')?.click(); return 1; })()`);
      await until(`!${FRAME}`, 3000);
      if (PHONE) await sleep(550);                               // sheetOut's own history.back() settles in 500 ms
    }
  }
} catch (e) { check("the run itself: " + e.message, false); }
finally { b.close(); }
process.exit(ok() ? 0 : 1);
