// baton on an iPad: WebKit (Playwright) as iPad Safari, at the iPad sizes in both orientations.
//   BATON_TOKEN=… node tests/ipad/audit.mjs <baton base> <out dir> [--page <html>] [--voice <dir>] [--sizes 1024x768,…]
// Read-only by construction, so it may look at the real baton's data: the page and voice files come from this
// checkout (--page/--voice), GETs go to <base>, every other request is answered here with {} and never reaches
// baton, and the terminal socket (/api/tty) is answered here too (no resize or key ever reaches a session).
// Writes <out>/<w>x<h>.png and <out>/audit.json: per size, controls under 44 px, hover-only controls, page overflow,
// the pointer/hover media the page sees, and what the iPad-specific checks found.
import {readFileSync, mkdirSync, writeFileSync} from "node:fs";
import {join, dirname} from "node:path";
import {fileURLToPath} from "node:url";

const PW = process.env.PW || `${process.env.HOME}/ux/node_modules/playwright-core/index.mjs`;
const {webkit} = await import(PW);
const here = dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const opt = (n, d) => { const i = args.indexOf(n); return i >= 0 ? args.splice(i, 2)[1] : d; };
const pagePath = opt("--page", join(here, "../../bin/tokenbaton-board-web.html"));
const voiceDir = opt("--voice", join(here, "../../bin/voice"));
const sizes = opt("--sizes", "1024x768,768x1024,1180x820,820x1180,1366x1024,1024x1366").split(",").map(s => s.split("x").map(Number));
const only = opt("--only", "");
const device = opt("--device", "ipad");               // ipad | desktop | phone: the last two check nothing tablet leaks out
// hover rules that are fine on a tablet: the selected row shows its archive button (and the session's ··· menu has it)
const HOVER_OK = [/^\.row:hover \.rarch$/];                      // a check name: just that (the shots are always taken)
const [base, out = "ipad-out"] = args;
if (!base) { console.error("usage: audit.mjs <baton base> <out dir>"); process.exit(2); }
const token = process.env.BATON_TOKEN || "";
mkdirSync(out, {recursive: true});
const UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15";   // iPad Safari asks for desktop sites
const html = readFileSync(pagePath);
const host = new URL(base).hostname;
const sleep = ms => new Promise(r => setTimeout(r, ms));

const browser = await webkit.launch();
const report = {base, when: new Date().toISOString(), sizes: {}};
let ok = true;
const check = (r, name, cond, info) => { r.checks.push({name, pass: !!cond, info}); if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${r.size}  ${name}${info !== undefined ? "  · " + (typeof info === "string" ? info : JSON.stringify(info)) : ""}`); };

async function ctxFor(w, h) {
  const drafts = {};
  const D = {ipad: {hasTouch: true, isMobile: false, userAgent: UA}, desktop: {hasTouch: false, isMobile: false},
    phone: {hasTouch: true, isMobile: true, userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Mobile/15E148 Safari/604.1"}}[device];
  const ctx = await browser.newContext({viewport: {width: w, height: h}, screen: {width: w, height: h}, deviceScaleFactor: 2, ...D});
  await ctx.addCookies([{name: "bt", value: token, domain: host, path: "/"}]);
  if (device === "ipad") await ctx.addInitScript(() => {            // what iPad Safari says about itself
    Object.defineProperty(navigator, "platform", {get: () => "MacIntel"});
    Object.defineProperty(navigator, "maxTouchPoints", {get: () => 5});
  });
  await ctx.routeWebSocket(/\/api\/tty/, () => {});     // answered here: no terminal ever sees this browser
  await ctx.route("**/*", async route => {
    const r = route.request(), u = new URL(r.url());
    if (u.hostname !== host) return route.continue();
    if (u.pathname === "/api/copilot/draft") {          // a stand-in draft store: the copilot box's text survives a reload here too
      const key = r.method() === "POST" ? (r.postDataJSON() || {}).cop || "main" : u.searchParams.get("cop") || "main";
      if (r.method() === "POST") drafts[key] = {text: (r.postDataJSON() || {}).text || "", version: (drafts[key]?.version || 0) + 1};
      return route.fulfill({status: 200, contentType: "application/json", body: JSON.stringify(drafts[key] || {text: "", version: 0})});
    }
    if (r.method() !== "GET" && r.method() !== "HEAD") return route.fulfill({status: 200, contentType: "application/json", body: "{}"});
    if (u.pathname === "/") return route.fulfill({status: 200, contentType: "text/html; charset=utf-8", body: html});
    const vm = u.pathname.match(/^\/voice\/([\w.-]+\.js)$/);
    if (vm) { try { return route.fulfill({status: 200, contentType: "text/javascript", body: readFileSync(join(voiceDir, vm[1]))}); } catch (e) {} }
    return route.continue();
  });
  return ctx;
}

// every visible control: its box, and whether it is shown only while hovered (CSS rules with :hover that reveal it)
const MEASURE = () => {
  const vis = el => { const r = el.getBoundingClientRect(); if (r.width < 1 || r.height < 1) return null; const s = getComputedStyle(el);
    if (s.visibility === "hidden" || s.display === "none" || +s.opacity === 0) return null; if (r.bottom < 0 || r.top > innerHeight || r.right < 0 || r.left > innerWidth) return null; return r; };
  const name = el => (el.id ? "#" + el.id : el.tagName.toLowerCase()) + (el.className && typeof el.className === "string" ? "." + el.className.trim().split(/\s+/).slice(0, 2).join(".") : "") + (el.title || el.getAttribute("aria-label") ? ` "${(el.title || el.getAttribute("aria-label")).slice(0, 40)}"` : el.textContent.trim() ? ` "${el.textContent.trim().slice(0, 30)}"` : "");
  const ctl = [...document.querySelectorAll("button, a[href], [role=button], [role=tab], [role=menuitem], select, summary, input[type=checkbox], .tab, .row, [data-mic]")];
  const small = [], seen = new Set();
  for (const el of ctl) {
    if (seen.has(el)) continue; seen.add(el);
    const r = vis(el); if (!r) continue;
    if (el.closest("[inert], [aria-hidden=true]")) continue;
    const h = Math.round(r.height), w = Math.round(r.width);
    if (h < 44 || w < 44) small.push({el: name(el), w, h});
  }
  // hover-only: an element hidden now that a :hover rule would show
  const hoverOnly = [];
  for (const sh of document.styleSheets) { let rules; try { rules = sh.cssRules; } catch (e) { continue; }
    const walk = rs => { for (const r of rs) { if (r.cssRules && !r.selectorText) { if (!r.media || matchMedia(r.media.mediaText).matches) walk(r.cssRules); continue; }
      if (!r.selectorText || !/:hover/.test(r.selectorText)) continue;
      if (!/visibility\s*:\s*visible|display\s*:\s*(block|flex|grid|inline)|opacity\s*:\s*1/.test(r.style.cssText)) continue;
      for (const sel of r.selectorText.split(",")) { const plain = sel.replace(/:hover/g, ""); let els = []; try { els = [...document.querySelectorAll(plain)]; } catch (e) {}
        const hidden = els.filter(e => { const b = e.getBoundingClientRect(); const s = getComputedStyle(e); return b.width > 0 && (s.visibility === "hidden" || s.display === "none" || +s.opacity === 0); });
        if (hidden.length) hoverOnly.push({rule: sel.trim(), hidden: hidden.length, eg: name(hidden[0])}); } } };
    walk(rules); }
  return {small, hoverOnly, overflowX: document.documentElement.scrollWidth - innerWidth,
    media: {coarse: matchMedia("(pointer:coarse)").matches, hoverNone: matchMedia("(hover:none)").matches, phone: matchMedia("(max-width:820px)").matches},
    layout: {body: document.body.className, mode: window.ws?.mode, tab: window.ws?.tab}};
};

// keys an iPad keyboard sends: Option composes a character (Option+O is "ø"), the physical key is in e.code
async function keys(page, r) {
  await page.evaluate(() => document.activeElement?.blur());
  const press = (key, code, mods = {}) => page.evaluate(([key, code, mods]) => dispatchEvent(new KeyboardEvent("keydown", {key, code, bubbles: true, cancelable: true, ...mods})), [key, code, mods]);
  await press("ø", "KeyO", {altKey: true}); await sleep(900);
  const ov = await page.evaluate(() => !document.querySelector("#ovw").classList.contains("hidden"));
  check(r, "Option+O (ø) opens Overview", ov);
  await press("†", "KeyT", {altKey: true}); await sleep(900);
  const term = await page.evaluate(() => document.querySelector("#ovw").classList.contains("hidden"));
  check(r, "Option+T (†) back to Terminals", term);
  await press("k", "KeyK", {ctrlKey: true}); await sleep(400);
  const pal = await page.evaluate(() => { const a = document.activeElement; return a && a.tagName === "INPUT" && !!a.closest("#ov") ? true : (a?.tagName || "none") + "#" + (a?.id || ""); });
  check(r, "Ctrl+K: the palette's search box has the keys", pal === true, pal);
  await press("Escape", "Escape"); await sleep(200);
}
// coming back after iOS discarded the tab: a reload resumes where it was
async function resume(page, r, narrow) {
  if (!narrow) {
    await page.evaluate(() => [...document.querySelectorAll(".rtab")].find(b => /Archived/.test(b.textContent))?.click()); await sleep(600);
    await page.evaluate(() => { document.querySelector("#copbtn")?.click(); }); await sleep(1500);
    const before = await page.evaluate(() => { const l = document.querySelector(".rlist"); l.scrollTop = Math.min(300, l.scrollHeight - l.clientHeight - 40);
      const c = document.querySelector("#copin"); if (!c) return {rail: l.scrollTop, cop: null};
      c.focus(); c.value = "half-written note"; c.dispatchEvent(new Event("input", {bubbles: true})); c.setSelectionRange(4, 4);
      return {rail: l.scrollTop, cop: c.value}; });
    await page.evaluate(() => dispatchEvent(new PageTransitionEvent("pagehide")));
    await page.reload({waitUntil: "domcontentloaded"}); await sleep(5000);
    const after = await page.evaluate(() => { const l = document.querySelector(".rlist"), c = document.querySelector("#copin"), a = document.activeElement;
      return {rail: l?.scrollTop, cop: c?.value, focused: a?.id, caret: c?.selectionStart}; });
    check(r, "reload: rail scroll kept", before.rail > 0 && Math.abs(after.rail - before.rail) < 4, {before: before.rail, after: after.rail});
    check(r, "reload: copilot draft, focus and caret kept", after.cop === before.cop && after.focused === "copin" && after.caret === 4, after);
  } else {
    const id = await page.evaluate(() => { const row = document.querySelector(".rlist .row[data-id], .rlist .row"); row?.click(); return row?.dataset.id || row?.dataset.key || ""; });
    await sleep(1200);
    const open1 = await page.evaluate(() => document.querySelector(".panel.mob")?.dataset.key || "");
    await page.evaluate(() => dispatchEvent(new PageTransitionEvent("pagehide")));
    await page.reload({waitUntil: "domcontentloaded"}); await sleep(5000);
    const open2 = await page.evaluate(() => document.querySelector(".panel.mob")?.dataset.key || "");
    check(r, "reload: the open session comes back", open1 && open1 === open2, {row: id, before: open1, after: open2});
  }
  await page.screenshot({path: join(out, `${r.size}-resumed.png`)});
}

for (const [w, h] of sizes) {
  const size = `${w}x${h}`, r = report.sizes[size] = {size, checks: []};
  const ctx = await ctxFor(w, h), page = await ctx.newPage();
  const errors = [], bad = []; page.on("pageerror", e => errors.push(String(e.message || e)));
  page.on("response", x => { if (x.status() >= 400) bad.push(x.status() + " " + new URL(x.url()).pathname); });
  await page.goto(base + "/?nosync", {waitUntil: "domcontentloaded"});
  await page.waitForFunction(() => document.querySelector(".panel, .row"), null, {timeout: 20000}).catch(() => {});
  await sleep(2500);
  await page.screenshot({path: join(out, `${size}.png`)});
  const m = await page.evaluate(MEASURE).catch(async e => { await sleep(3000); return page.evaluate(MEASURE); });
  Object.assign(r, m, {errors, bad});
  if (bad.length) console.log(`      ${size} non-OK replies: ${[...new Set(bad)].slice(0, 8).join(", ")}`);
  check(r, "no horizontal page overflow", m.overflowX <= 0, m.overflowX);
  m.hoverOnly = m.hoverOnly.filter(x => !HOVER_OK.some(re => re.test(x.rule)));
  if (device !== "ipad") {
    const t = await page.evaluate(() => ({tablet: document.documentElement.classList.contains("tablet"), talk: getComputedStyle(document.querySelector("#talk")).display}));
    check(r, `${device}: no tablet mode, no talk button`, !t.tablet && t.talk === "none", t);
    check(r, "no page errors", errors.length === 0, errors.slice(0, 2).join(" | "));
    await ctx.close(); continue;
  }
  check(r, "touch targets ≥ 44 px", m.small.length === 0, `${m.small.length} small` + (m.small.length ? ": " + m.small.slice(0, 6).map(s => `${s.el} ${s.w}×${s.h}`).join(" | ") : ""));
  check(r, "nothing only on hover", m.hoverOnly.length === 0, m.hoverOnly.slice(0, 5).map(x => x.rule).join(" | "));
  check(r, "no page errors", errors.length === 0, errors.slice(0, 2).join(" | "));
  const v = await page.evaluate(() => {
    const big = document.querySelector("#talk"); const b = big?.getBoundingClientRect();
    return {talk: b ? {w: Math.round(b.width), h: Math.round(b.height), shown: b.width > 0 && getComputedStyle(big).display !== "none"} : null};
  });
  r.voice = v;
  check(r, "one big hold-to-talk button", v.talk?.shown && v.talk.w >= 56 && v.talk.h >= 56, v.talk);
  if (!only || only === "keys") await keys(page, r);
  if (!only || only === "resume") await resume(page, r, w < 821);
  await ctx.close();
}
writeFileSync(join(out, "audit.json"), JSON.stringify(report, null, 1));
await browser.close();
console.log(ok ? "ALL PASS" : "SOME FAILED");
process.exit(ok ? 0 : 1);
