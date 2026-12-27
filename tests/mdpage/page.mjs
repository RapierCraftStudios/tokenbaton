// node tests/mdpage/page.mjs <engine> <out dir> <reports server> <name=base,token,/r/key/> ...      (run by tests/mdpage/e2e.sh)
// Markdown reports in baton's web tile (the page sheet at 390 px) and on the report server, in Chromium or WebKit
// (Playwright), at 390 and 1440 px, in the black and the light theme. The target "old" is only photographed.
import {mkdirSync} from "node:fs";
const PW = process.env.PW || `${process.env.HOME}/ux/node_modules/playwright-core/index.mjs`;
const pw = (await import(PW)).default ?? await import(PW);
const [, , engine, out, reports, ...targets] = process.argv, sleep = ms => new Promise(r => setTimeout(r, ms)), Q = JSON.stringify;
const DOCS = (process.env.DOCS || "all,hostile").split(","), BAD = [];
mkdirSync(out, {recursive: true});
let bad = 0;                                         // (a beforeunload dialog is baton's own "leave the page?")
const check = (name, ok, info) => { if (!ok) bad++; console.log(`${ok ? "PASS" : "FAIL"}  ${engine} ${name}${ok ? "" : "  · " + (Q(info) || "").slice(0, 500)}`); };
const FRAME = `[...document.querySelectorAll("iframe.ptf.web")].find(f => f.getClientRects().length)`;
// what the page is: its size against the window's, what it holds, its colours
const facts = f => f.evaluate(() => { const d = document, c = s => d.querySelectorAll(s).length, bg = getComputedStyle(d.documentElement).backgroundColor;
  return {over: d.documentElement.scrollWidth - innerWidth, h: c("h1,h2,h3"), table: c("table"), li: c("li"), pre: c("pre"), img: [...d.images].map(i => [i.getAttribute("src"), i.naturalWidth, i.getBoundingClientRect().width <= innerWidth]),
    raw: /^#{1,6} |^\|[ :-]+\|/m.test([...d.body.children].filter(e => e.tagName !== "PRE").map(e => e.innerText).join("\n")), scheme: getComputedStyle(d.documentElement).colorScheme, bg,
    live: c("iframe,object,embed,form,base,svg,script:not(:first-of-type),[onerror],[onload],[onclick],[onmouseover]"), pwned: window.pwned || 0, js: [...d.querySelectorAll("[href],[src]")].filter(e => /^\s*(javascript|data|vbscript)/i.test(e.href || e.src)).length,
    font: getComputedStyle(d.body).fontFamily.includes("mono"), size: parseFloat(getComputedStyle(d.body).fontSize)}; });
const good = (x, doc) => x && x.over <= 1 && !x.raw && !x.live && !x.pwned && !x.js && x.size >= 15 && !x.font && (doc !== "all" || x.h >= 3 && x.table && x.li > 3 && x.pre && x.img.length === 1 && x.img.every(i => i[1] > 0 && i[2]));
const browser = await pw[engine].launch();
async function baton(name, base, token, key, W) {
  const PHONE = W < 820, tag = `${name} ${W} px`;
  const ctx = await browser.newContext({viewport: {width: W, height: PHONE ? 844 : 900}, colorScheme: "light", ...(PHONE ? {isMobile: true, hasTouch: true} : {})}), p = await ctx.newPage();
  p.on("dialog", d => { if (d.type() !== "beforeunload") BAD.push([d.type(), d.message(), p.url().replace(/\?.*/, "")]); d.dismiss(); });
  try {
    await p.goto(`${base}/?t=${token}`);
    await p.waitForFunction(`typeof booted !== "undefined" && booted && typeof ptOpen === "function"`, null, {timeout: 25000});
    await p.evaluate(`typeof copToggle === "function" && copToggle(false), 1`).catch(() => {});
    for (const theme of ["black", "light"]) for (const doc of DOCS) {
      await p.evaluate(`setTheme(${Q(theme)}), 1`);
      await p.evaluate(PHONE ? `webSheet(${Q(key + doc + "/index.md")}, ${Q(doc)}), 1` : `!!ptOpen("web", ${Q(key + doc + "/index.md")}, {init: {title: ${Q(doc)}}})`);
      await p.waitForFunction(`${FRAME}?.parentNode.classList.contains("on")`, null, {timeout: 9000});
      await sleep(400);
      const f = await (await p.evaluateHandle(FRAME)).asElement().contentFrame();
      await p.screenshot({path: `${out}/${name}-${doc}-${W}-${theme}-${engine}.png`});
      if (name !== "old") {
        const x = await facts(f), dark = theme === "black";
        check(`${tag} ${theme}: ${doc} is a formatted page that fits, with nothing live in it`, good(x, doc) && x.scheme === (dark ? "dark" : "light"), x);
        if (doc === "all" && dark) {                                // a link to the next file keeps to baton's theme
          await f.click('a[href^="next.md"]'); await f.waitForSelector("#next"); const y = await facts(f);
          check(`${tag}: a link to another .md opens it as a page in the same theme`, y.h === 1 && y.scheme === "dark" && y.bg === x.bg, y);
        }
      }
      await p.evaluate(PHONE ? `webSheet(null), 1` : `(() => { for (const p of [...document.querySelectorAll("#ws > .panel.ptile")]) p.querySelector('[data-pact="untile"]')?.click(); return 1; })()`);
      await p.waitForFunction(`!${FRAME}`, null, {timeout: 4000}); await sleep(600);
    }
  } catch (e) { check(`${tag}: the run itself`, false, String(e.message)); }
  await ctx.close();
}
async function server(W, scheme) {
  const PHONE = W < 820, ctx = await browser.newContext({viewport: {width: W, height: PHONE ? 844 : 900}, colorScheme: scheme, ...(PHONE ? {isMobile: true, hasTouch: true} : {})}), p = await ctx.newPage();
  p.on("dialog", d => { if (d.type() !== "beforeunload") BAD.push([d.type(), d.message(), p.url().replace(/\?.*/, "")]); d.dismiss(); });
  try {
    for (const doc of DOCS) {
      await p.goto(`${reports}/${doc}/index.md`); const x = await facts(p);
      await p.screenshot({path: `${out}/server-${doc}-${W}-${scheme}-${engine}.png`});
      check(`report server ${W} px ${scheme}: ${doc} is a formatted page that fits, with nothing live in it`, good(x, doc) && (+x.bg.match(/[\d.]+/)[0] < (x.bg.startsWith("rgb") ? 90 : .4)) === (scheme === "dark"), x);
    }
    if (DOCS.includes("all")) { await p.goto(`${reports}/all/index.md?raw=1`); const t = await p.evaluate(() => document.body.innerText); check(`report server ${W} px: ?raw=1 is the file's text`, /^# /.test(t) && t.includes("|---"), t.slice(0, 80)); }
  } catch (e) { check(`report server ${W} px ${scheme}: the run itself`, false, String(e.message)); }
  await ctx.close();
}
for (const W of [390, 1440]) {
  for (const t of targets) { const [name, rest] = t.split("="), [base, token, key] = rest.split(","); await baton(name, base, token, key, W); }
  if (!process.env.NOSERVER) for (const s of ["dark", "light"]) await server(W, s);
}
check("no dialog was ever opened", !BAD.length, BAD);
await browser.close();
process.exit(bad ? 1 : 0);
