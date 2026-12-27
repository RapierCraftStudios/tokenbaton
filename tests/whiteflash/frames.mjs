// node tests/whiteflash/frames.mjs <engine> <out dir> <name=base,token,/r/key/> ...      (run by tests/whiteflash/frames.sh)
// Films page tiles while they load, in Chromium or WebKit (Playwright), at 390 and 1440 px, in baton's black theme. Report
// pages answer late and in two parts (a proxy in here), so the wait is long enough to see. Each named baton gets a page of its
// own, side by side. A flash: a filmed frame with white over the page's part of the screen, before or while it loads.
import http from "node:http";
import {mkdirSync, writeFileSync} from "node:fs";
const PW = process.env.PW || `${process.env.HOME}/ux/node_modules/playwright-core/index.mjs`;
const pw = (await import(PW)).default ?? await import(PW);
const [, , engine, out, ...targets] = process.argv, sleep = ms => new Promise(r => setTimeout(r, ms)), Q = JSON.stringify;
const DOCS = (process.env.DOCS || "md/index.md,dark/").split(","), SCHEMES = engine === "webkit" ? ["dark", "light"] : [null];
mkdirSync(out, {recursive: true});
// baton behind a slow line: /r/ answers after 900 ms, half its body, the rest 500 ms later
const slow = base => new Promise(done => { const up = new URL(base); const s = http.createServer((q, a) => {
  const h = {...q.headers, host: up.host}; if (h.origin) h.origin = up.origin; if (h.referer) delete h.referer; delete h["accept-encoding"];
  const go = () => { const r = http.request({host: up.hostname, port: up.port, path: q.url, method: q.method, headers: h}, async b => {
    if (!q.url.startsWith("/r/")) { a.writeHead(b.statusCode, b.headers); b.pipe(a); return; }
    const c = []; for await (const x of b) c.push(x); const d = Buffer.concat(c), n = d.length >> 1;
    a.writeHead(b.statusCode, b.headers); a.write(d.subarray(0, n)); await sleep(500); a.end(d.subarray(n)); });
    r.on("error", () => a.destroy()); q.pipe(r); };
  q.url.startsWith("/r/") ? setTimeout(go, 900) : go(); });
  s.listen(0, "127.0.0.1", () => done([`http://127.0.0.1:${s.address().port}`, s])); });
const eyeB = await pw.chromium.launch(), browser = engine === "chromium" ? eyeB : await pw[engine].launch();
const FRAME = `[...document.querySelectorAll("iframe.ptf.web")].find(f => f.getClientRects().length)`;
let bad = 0;
async function film(name, base, token, key, W, scheme) {
  const PHONE = W < 820, [url, srv] = await slow(base), tag = [name, engine, W, scheme].filter(Boolean).join("-");
  const ctx = await browser.newContext({viewport: {width: W, height: PHONE ? 844 : 900}, colorScheme: scheme, ...(PHONE ? {isMobile: true, hasTouch: true} : {})});
  const p = await ctx.newPage(), eye = await (await eyeB.newContext()).newPage();
  const look = (jpg, r) => eye.evaluate(async ([d, r, W]) => { const i = await createImageBitmap(await (await fetch("data:image/jpeg;base64," + d)).blob()), k = i.width / W, c = new OffscreenCanvas(i.width, i.height), x = c.getContext("2d"); x.drawImage(i, 0, 0);
    const a = x.getImageData((r.x + 4) * k, (r.y + 4) * k, (r.w - 24) * k, (r.h - 24) * k).data; let w = 0; for (let j = 0; j < a.length; j += 4) if (a[j] > 235 && a[j + 1] > 235 && a[j + 2] > 235) w++; return +(w * 4 / a.length).toFixed(3); }, [jpg.toString("base64"), r, W]);
  try {
    await p.goto(`${url}/?t=${token}`);
    await p.waitForFunction(`typeof booted !== "undefined" && booted && typeof ptOpen === "function"`, null, {timeout: 25000});
    await p.evaluate(`setTheme("black"), typeof copToggle === "function" && copToggle(false), 1`).catch(() => {});
    await sleep(500);
    for (const doc of DOCS) {
      if (process.env.OWN && scheme === "light" && !doc.endsWith(".md")) continue;      // a page of your own may well be white on a light device
      const dn = doc.replace(/\W+/g, "-").replace(/-$/, ""), u = key + doc;
      const steps = {open: PHONE ? `webSheet(${Q(u)}, "Page"), 1` : `!!ptOpen("web", ${Q(u)}, {init: {title: "Page"}})`};
      if (!PHONE) { steps.reload = `document.querySelector('#ws > .panel.ptile [data-pact="reload"]').click()`;
        // two tiles change places: the second one's element moves to the front, and its frame loads again
        steps.moved = `(() => { const s = W().slots; [s[0], s[1]] = [s[1], s[0]]; render(true); return 1; })()`; }
      const list = Object.entries(steps); for (let k = 1; k < (+process.env.MOVES || 1) && steps.moved; k++) list.push(["moved" + k, steps.moved]);
      for (const [step, act] of list) {
        if (step === "moved") { await p.evaluate(`!!ptOpen("web", ${Q(key + doc.replace("/", "/./"))}, {init: {title: "Second"}})`); await sleep(2600); }
        const F = [], t0 = Date.now(); await p.screencast.start({onFrame: f => { F.push([Date.now() - t0, f.data]); }, size: {width: W, height: PHONE ? 844 : 900}, quality: 80});
        await p.evaluate(act); await sleep(3000); await p.screencast.stop();
        const r = await p.evaluate(`(() => { const r = ${FRAME}?.getBoundingClientRect(); return r && {x: r.left, y: r.top, w: r.width, h: r.height, on: ${FRAME}.parentNode.className}; })()`);
        if (!r) { console.log(`FAIL  ${tag} ${dn} ${step}: no frame on screen`); bad++; continue; }
        const L = []; for (const [ms, d] of F) L.push([ms, await look(d, r), d]);
        const white = L.filter(l => l[1] > .3), end = L.at(-1), pick = {first: L[0], gap: L.find(l => l[0] > 600) || L[0], white: white[0], end};
        for (const [k, l] of Object.entries(pick)) if (l) writeFileSync(`${out}/${tag}-${dn}-${step}-${k}.jpg`, l[2]);
        if (white.length) bad++;
        console.log(`${white.length ? "FAIL" : "PASS"}  ${tag} ${dn} ${step}: ${L.length} frames, ${white.length} white${white.length ? ` (${white[0][0]}..${white.at(-1)[0]} ms)` : ""}, at the end ${end?.[1]}`);
      }
      if (doc.endsWith(".md")) {                                    // the theme changes while it is open: the page follows
        const shot = async t => { await p.evaluate(`setTheme(${Q(t)}), 1`); await sleep(2600); const r = await p.evaluate(`(() => { const r = ${FRAME}.getBoundingClientRect(); return {x: r.left, y: r.top, w: r.width, h: r.height}; })()`); return look(await p.screenshot({type: "jpeg"}), r); };
        const l = await shot("light"), k = await shot("black"), good = l > .7 && k < .3; if (!good) bad++;
        console.log(`${good ? "PASS" : "FAIL"}  ${tag} ${dn} follows the theme: white share ${l} in light, ${k} in black`);
      }
      await p.evaluate(PHONE ? `webSheet(null), 1` : `(() => { for (const p of [...document.querySelectorAll("#ws > .panel.ptile")]) p.querySelector('[data-pact="untile"]')?.click(); return 1; })()`); await sleep(600);
    }
  } catch (e) { bad++; console.log(`FAIL  ${tag}: the run itself: ${String(e.message).slice(0, 300)}`); }
  await ctx.close(); srv.close(); srv.closeAllConnections?.();
}
await Promise.all(targets.flatMap(t => { const [name, rest] = t.split("="), [base, token, key] = rest.split(",");
  return [390, 1440].flatMap(W => SCHEMES.map(s => film(name, base, token, key, W, s))); }));
await browser.close(); await eyeB.close().catch(() => {});
process.exit(bad ? 1 : 0);
