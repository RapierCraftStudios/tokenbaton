// The production approval card on the page, on a TEST baton whose GitHub is made up (hub.py, moved on through ctl.py), in Chromium
// or WebKit (Playwright). github.com itself is never reached: every request to it is answered here. Run by e2e.sh:
//   BATON_TEST_TOKEN=.. CTL=.. CTL_SECRET=.. node tests/prodact/page.mjs <base url> <desktop|phone> <chromium|webkit> <shot dir>
import {mkdirSync} from "node:fs";
const PW = process.env.PW || `${process.env.HOME}/ux/node_modules/playwright-core/index.mjs`;
const pw = (await import(PW)).default ?? await import(PW);
const [base, kind, engine, out] = process.argv.slice(2), phone = kind === "phone", TOK = process.env.BATON_TEST_TOKEN, sleep = ms => new Promise(r => setTimeout(r, ms));
if (!base || /:(7461|7465|7471)\b/.test(base)) { console.error("give a test instance's address, never the real baton"); process.exit(2); }
mkdirSync(out, {recursive: true});
let bad = 0;
const check = (name, cond, info) => { if (!cond) bad++; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${!cond && info !== undefined ? "  · " + JSON.stringify(info).slice(0, 700) : ""}`); return !!cond; };
const ctl = async (path, body = {}) => { const r = await fetch(process.env.CTL + path, {method: "POST", headers: {"X-Ctl": process.env.CTL_SECRET}, body: JSON.stringify(body)}), t = await r.text(); if (!r.ok) throw Error("ctl: " + t); return t; };
const browser = await pw[engine].launch();
const ctx = await browser.newContext({viewport: phone ? {width: 390, height: 844} : {width: 1440, height: 900}, ...(phone ? {isMobile: true, hasTouch: true} : {})});
const reqs = [], away = [], errs = [];
await ctx.route(/^https:\/\/(?!127\.)/, r => { away.push([r.request().method(), r.request().url()]); return r.fulfill({contentType: "text/html", body: "<title>stand-in</title>GitHub, made up"}); });
const p = await ctx.newPage();
p.setDefaultTimeout(9000);
p.on("pageerror", e => /due to access control checks/.test(e) || errs.push(String(e)));
p.on("request", r => reqs.push([r.method(), new URL(r.url()).pathname]));
const ev = (f, a) => p.evaluate(f, a), until = (f, ms = 20000) => p.waitForFunction(f, null, {timeout: ms, polling: 100}).then(() => true, () => false);
const shot = n => p.screenshot({path: `${out}/${n}-${kind}-${engine}.png`});
const C = ".pra[data-run]", text = () => ev(s => document.querySelector(s)?.innerText.replace(/\s+/g, " ") || "", C);
const has = t => p.waitForFunction(([s, t]) => { document.dispatchEvent(new Event("visibilitychange")); return [...document.querySelectorAll(s)].some(e => e.innerText.replace(/\s+/g, " ").includes(t)); }, [C, t], {timeout: 25000, polling: 700}).then(() => true, () => false);
const links = n => ev(s => [...document.querySelectorAll(s + " a")].map(a => a.getAttribute("href")), n ? `.pra[data-run="${n}"]` : C);      // a finished run's card stays below
const boot = async () => { await p.goto(`${base}/?t=${TOK}`); await until(`typeof booted !== "undefined" && booted && !!D.decisions`, 30000); await ev(`setTheme("black"), COP.open || copToggle(true), 1`); await until(`!!COP.items && !COP.loading`); };
const press = async s => { const l = p.locator(s).first(); await l[phone ? "tap" : "click"](); };
const over = () => ev(s => [...(document.documentElement.scrollWidth > innerWidth ? [["page", document.documentElement.scrollWidth]] : []), ...[...document.querySelectorAll(`${s},${s} *`)].filter(e => e.offsetParent && (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== "inline" && e.tagName !== "TEXTAREA" || e.getBoundingClientRect().right > innerWidth + 1)).map(e => [e.tagName, e.className, e.scrollWidth, e.clientWidth])], C);
const small = () => ev(s => [...document.querySelectorAll(s + " :is(a,button)")].filter(e => e.offsetParent && e.getBoundingClientRect().height < 43.5).map(e => [e.textContent.slice(0, 30), Math.round(e.getBoundingClientRect().height)]), C);
const fits = async w => { const o = await over(); check(`…${w}: it fits`, !o.length, o); if (phone) { const s = await small(); check(`…${w}: what a finger presses is at least 44 px high`, !s.length, s); } };
const popup = async s => { const [q] = await Promise.all([ctx.waitForEvent("page", {timeout: 9000}).catch(() => null), press(s)]); if (!q) return ""; await q.waitForLoadState().catch(() => {}); const u = q.url(); await q.close(); return u; };
// the number over the list is the number of cards in it: production cards and tray items alike
const same = (n, w) => p.waitForFunction(([s, n, phone]) => { const box = document.querySelector(phone ? "#decsheetb" : "#copdec"), k = box.querySelectorAll(s + ",.deci").length, h = phone ? +document.querySelector("#decsheet .dst").textContent.split("· ")[1] : +document.querySelector("#copwait .cn").textContent; return k === n && h === n; }, [C, n, phone], {timeout: 25000}).then(() => true, () => false)
  .then(async r => check(`${w}: ${n} card${n === 1 ? "" : "s"}, and the header says ${n}`, r, await ev(`[document.querySelector("#decsheet .dst")?.textContent, document.querySelector("#copwait .cwbar")?.innerText, [...document.querySelectorAll("${C},.deci")].map(e => e.innerText.slice(0, 80))]`)));
const gone = n => p.waitForFunction(n => { document.dispatchEvent(new Event("visibilitychange")); return !document.querySelector(`.pra[data-run="${n}"]`); }, n, {timeout: 25000, polling: 700}).then(() => true, () => false);
const list = async on => { if (phone) await ev(`decSheet(${on}), 1`); else if (on) await ev(`WAIT.open || decOpen(), 1`); };
const REPO = "https://github.com/RapierCraftStudios/AlterLab", ISSUE = REPO + "/issues/101", RUN = n => REPO + "/actions/runs/" + n;

try {
  await boot();
  check("nothing waits: no card, and none of its code is loaded", !await ev(s => !!document.querySelector(s), C) && !reqs.some(r => /prodact/.test(r[1])), reqs.filter(r => /prodact/.test(r[1])));

  // ── comment kept ──
  await ctl("/state", {s: "comment", run: 7001});
  check("a run waits: the copilot panel says so in one line", await until(phone ? `/Production approval, #101/.test(document.querySelector("#copbar").innerText)` : `/Production approval, #101/.test(document.querySelector("#copwait").innerText)`, 30000), await ev(`[JSON.stringify(D.prod), document.querySelector("#copwait").innerText]`));
  await sleep(600);
  check("…and its code still isn't loaded", !reqs.some(r => /prodact/.test(r[1])), reqs.filter(r => /prodact/.test(r[1])));
  await shot("line");
  await press(phone ? `#copbar [data-sheet="dec"]` : "#copwait [data-wait]");
  check("the list opens on the card", await has("needs your comment"), await text());
  let t = await text();
  check("issue, action, digest, expiry and run are on it", ["#101 The example switch", "0a1b2c3d-1111-4222-8333-444455556666", "ab".repeat(32), "23 hours after", "7001"].every(x => t.includes(x)), t);
  check("the executor's plan comes first, the agent's words after it, labelled", t.indexOf("What the executor will do") < t.indexOf("The agent's own words, not checked") && t.includes("doesn't publish the executor's plan yet") && t.includes("Raise the example switch to 100%"), t);
  check("…and the repository", t.includes("RapierCraftStudios/AlterLab"), t); await same(1, "one run waits");
  check("no way to the run yet", JSON.stringify(await links()) === JSON.stringify([ISSUE]), await links());
  check("one that can be approved: nothing on it answers, dismisses or approves", !await ev(s => document.querySelectorAll(`${s} [data-dec],${s} [data-ap],${s} button`).length, C) && !await ev(s => !!document.querySelector(s).closest(".deci,.card"), C));
  await fits("comment"); await shot("comment");
  await ev(`(() => { window.took = []; const real = document.execCommand.bind(document); document.execCommand = (c, ...a) => { const e = document.activeElement; if (c === "copy") took.push(e.value.slice(e.selectionStart, e.selectionEnd)); return real(c, ...a); }; })(), 1`);
  const url = await popup("[data-pacopy]"), took = await ev(`took`), m = /^<!-- ALTERLAB:PRODUCTION_ACTION_APPROVAL action_id=0a1b2c3d-1111-4222-8333-444455556666 digest=(ab){32} expires=(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) -->\nApproved: Raise the example switch to 100%$/.exec(took[0] || "");
  check("the press opens that issue on GitHub", url === ISSUE, url);
  check("…with the exact comment copied, good for 23 hours", took.length === 1 && m && Math.abs(Date.parse(m[2]) - Date.now() - 23 * 36e5) < 9e4, took);
  if (engine === "chromium") {
    await ev(`(() => { const x = document.createElement("textarea"); x.id = "pastehere"; x.style.cssText = "position:fixed;top:0;left:0;z-index:9999"; document.body.append(x); x.focus(); })(), 1`);
    await p.keyboard.press("Control+V"); check("…and it pastes as that", await ev(`document.querySelector("#pastehere").value`) === took[0], await ev(`document.querySelector("#pastehere").value`)); await ev(`document.querySelector("#pastehere").remove(), 1`);
  }
  check("the card says it was copied, and until when it is good", /Copied at \d\d:\d\d, good until \d\d:\d\d/.test(await text()), await text());
  await ev(`document.execCommand = () => false, 1`);
  const none = await popup("[data-pacopy]");
  check("copying is refused by the browser: GitHub isn't opened, the comment is there to select", none === "" && /^<!-- ALTERLAB:.*\nApproved: /.test(await ev(`document.querySelector(".pra textarea")?.value || ""`)) && (await links()).at(-1) === ISSUE, [none, await text()]);
  await fits("copying refused"); await shot("nocopy");

  await ctl("/state", {s: "slip", run: 7001});
  check("posted on another issue: it says which, and still no way to the run", await has("it is on #102, not #101") && !(await links()).includes(RUN(7001)), [await text(), await links()]);
  await fits("wrong issue"); await shot("slip");
  await ctl("/state", {s: "placeholder", run: 7001});
  check("the placeholder left in: said, no way to the run", await has("its digest or expiry isn't filled in") && !(await links()).includes(RUN(7001)), await text());
  // the comment is still selected to copy by hand: that must not keep an old card, with its old button, on screen
  await ev(`(t => { t.focus(); t.select(); })(document.querySelector(".pra textarea")), 1`); await sleep(6000);
  check("the comment stays selected while it is still the thing to do", await ev(`document.activeElement.matches(".pra textarea") && document.activeElement.selectionEnd > 50`));
  await ctl("/state", {s: "posted", run: 7001});
  check("a valid comment on the right issue: now the run's link", await has("Your comment on #101 is valid") && (await links()).includes(RUN(7001)) && !await ev(`!!document.querySelector("[data-pacopy]")`), [await text(), await links()]);
  await fits("review"); await shot("posted");
  check("…which opens the run's page", await popup(".pra a.btn") === RUN(7001));
  await ctl("/state", {s: "approved", run: 7001});
  check("approved on GitHub: the card leaves", await gone(7001), await text()); await same(0, "approved"); await shot("approved");
  await ctl("/state", {s: "failed", run: 7001});
  await sleep(3000); check("failed: no card comes back", await gone(7001), await text()); await same(0, "failed");
  await list(false); await ev(`api("/api/topic", {op: "flow", on: true}).then(() => 1)`); await until(`D.topics.flow != null`);
  await press("#coptopicsb");
  const L = `.flw .tp[data-id="run:7001"]`;
  check("…it is one line in the flow: repository, action and why", await until(`/^AlterLab: “Raise the example switch to 100%” failed: Preconditions failed: fresh_backup_within/.test(document.querySelector('${L}')?.innerText || "") && document.querySelectorAll('.flw [data-id^="run:"]').length === 1`), await ev(`document.querySelector(".flw")?.innerText.slice(0, 500)`));
  check("…all of it can be read", await ev(`(() => { const e = document.querySelector('${L}'), b = e.querySelector("b"), r = e.getBoundingClientRect(); return b.scrollWidth <= b.clientWidth + 1 && r.right <= innerWidth && r.height >= ${phone ? 43.5 : 20} && document.documentElement.scrollWidth <= innerWidth; })()`)); await shot("flow-failed");
  await press(L); check("…pressed, it names the run and leads there", await until(`/Action 0a1b2c3d-1111-4222-8333-444455556666, #101, run 7001/.test(document.querySelector(".flw .line, .flw .cols").innerText)`) && await popup(".flw a.bt") === RUN(7001), await ev(`document.querySelector(".flw")?.innerText.slice(0, 500)`));
  check("…a finger's height there too", !phone || await ev(`document.querySelector(".flw a.bt").getBoundingClientRect().height >= 43.5`)); await shot("flow-failed-open");
  await ev(`TP.m.close(), 1`); await list(true);

  // ── review only ──
  await ctl("/state", {s: "review", run: 7002});
  check("review only: the executor's own plan", await has("Set example_switch from 25% to 100% for every task"), await text());
  check("…and one button, to the run", JSON.stringify(await links(7002)) === JSON.stringify([RUN(7002)]) && await ev(`document.querySelectorAll(".pra .btn").length`) === 1, await links());
  await fits("review only"); await shot("review");
  check("…it opens the run", await popup(".pra a.btn") === RUN(7002));
  for (const th of ["graphite", "midnight", "light", "amber", "black"]) { await ev(t => { setTheme(t); }, th); await sleep(300);
    const faint = await ev(`(() => { const x = new OffscreenCanvas(1, 1).getContext("2d", {willReadFrequently: true}), px = c => { x.clearRect(0, 0, 1, 1); x.fillStyle = c; x.fillRect(0, 0, 1, 1); return [...x.getImageData(0, 0, 1, 1).data]; };
      const lum = c => { const f = v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); }, out = {}; let n = 0;
      for (const e of document.querySelector(".pra").querySelectorAll("*")) { if (!e.offsetParent || ![...e.childNodes].some(k => k.nodeType === 3 && k.data.trim())) continue; n++;
        let b = e; while (px(getComputedStyle(b).backgroundColor)[3] < 255) b = b.parentElement; const [h, l] = [lum(px(getComputedStyle(e).color)), lum(px(getComputedStyle(b).backgroundColor))].sort((m, n) => n - m), r = (h + .05) / (l + .05); if (r < 4.5) out[e.tagName + "." + e.className] = +r.toFixed(2); }
      return n > 10 ? out : {measured: n}; })()`);
    check(`${th}: all text reads at 4.5 to 1 or better`, !Object.keys(faint).length, faint); if (th === "light") await shot("light"); }
  await ctl("/state", {s: "done", run: 7002});
  check("done: the card leaves", await gone(7002), await text()); await same(0, "done"); await shot("done");
  check("…and it is no line in the flow", !await ev(`api("/api/flow").then(j => j.runs.some(r => r.id === 7002))`));

  // ── left waiting for two weeks: a card each, however old ──
  await ctl("/state", {s: "old", run: 7010}); await list(true);
  check("an old run that can't be approved any more: its own card, why, and what to do", await has("doesn't use the executor that main pins now") && (await text()).includes("cancel run 7010") && !(await links(7010)).length, await text());
  await ctl("/state", {s: "olddry", run: 7011, keep: true});
  check("…a second one: its own card too", await has("cancel run 7011"), await text()); await same(2, "two old runs");
  check("…each names repository, action and run", await ev(s => [...document.querySelectorAll(s)].every(e => ["RapierCraftStudios/AlterLab", "0a1b2c3d-1111-4222-8333-444455556666", e.dataset.run].every(x => e.innerText.includes(x))), C), await text());
  await fits("two old runs"); await shot("old");
  // dismissed (owner 2026-12-28: "those notifications, they're just standing there"): off the list at once, and for good
  check("…each has one Dismiss, and nothing that approves", await ev(s => [...document.querySelectorAll(s)].every(e => e.querySelectorAll("[data-padrop]").length === 1 && e.querySelectorAll("button,a.btn").length === 1), C), await text());
  await press('[data-padrop="7010"]');
  check("Dismiss: that card is gone within a second, the other stays", await until(`!document.querySelector('.pra[data-run="7010"]') && !!document.querySelector('.pra[data-run="7011"]')`, 1000), await text());
  await same(1, "one dismissed"); await sleep(6500); await same(1, "…still, after baton looked at GitHub again"); await shot("dismissed");
  await boot(); await list(true);
  check("the page loaded again: it stays gone", await has("cancel run 7011") && !await ev(`document.querySelector('.pra[data-run="7010"]')`), await text()); await same(1, "loaded again");
  await press('[data-padrop="7011"]'); await same(0, "both dismissed");
  check("…and no line about a production approval is left", await until(`!D.prod.n && !/Production approval/.test(document.querySelector("#copbar").innerText + document.querySelector("#copwait .cwbar").innerText)`), await ev(`D.prod`));

  await ctl("/state", {s: "old", run: 7012}); await list(true);
  check("another old run comes", await has("cancel run 7012"), await text()); await same(1, "another old run");
  await ctl("/state", {s: "oldcancel", run: 7012});
  await same(0, "cancelled on GitHub, nothing pressed here: its card leaves by itself");

  // ── refused, and hostile words ──
  await ctl("/state", {s: "mismatch", run: 7003}); await list(true);
  check("a forged approval.json: the reasons, no link at all, and none of what it claims", await has("The digest doesn't match") && (await text()).includes("The issue doesn't match") && !(await links(7003)).length && !/Set example_switch|Production approval, #/.test(await text()), [await text(), await links()]);
  await fits("refused"); await shot("refused");
  await ctl("/state", {s: "expired", run: 7004});
  check("expired: said, no link", await has("It needs a new run") && !(await links(7004)).length, [await text(), await links()]); await shot("expired");
  await ctl("/state", {s: "hostile", run: 7005});
  check("words that hold code are only words", await has("<script>window.pwned=1</script>") && !await ev(`window.pwned || document.querySelectorAll(".pra :is(img,script)").length`), await text());
  await fits("hostile words"); await shot("hostile");

  // ── what the page itself did ──
  check("the page only read it, but for the two dismissals", reqs.filter(r => /prodact/.test(r[1]) && r[0] !== "GET").map(r => r.join(" ")).join() === "POST /api/prodact,POST /api/prodact", reqs.filter(r => /prodact/.test(r[1]) && r[0] !== "GET"));
  check("…and on GitHub it opened pages, nothing else", away.length >= 3 && away.every(([m, u]) => m === "GET" && (u === ISSUE || /\/actions\/runs\/\d+$/.test(u) || !u.startsWith(REPO))), away);
  const refusals = await ev(`Promise.all(["/api/prodact", "/api/prodact/approve"].map(u => fetch(u, {method: "POST", headers: {"X-Board": "1", "Content-Type": "application/json"}, body: "{}"}).then(r => r.status)))`);
  check("asking baton to approve one is refused, signed in too", refusals.every(s => s === 405), refusals);
  const calls = JSON.parse(await ctl("/calls"));
  check("baton asked its GitHub only for paths to read", calls.length > 10 && calls.every(c => /^repos\/RapierCraftStudios\/AlterLab\//.test(c)), calls.filter(c => !/^repos\//.test(c)));
  await ctl("/state", {s: "none", run: 7006});
  check("nothing waits any more: its line is gone, and every card", await until(`D.prod.n === 0 && !/Production approval/.test(document.querySelector("#copbar").innerText + document.querySelector("#copwait .cwbar").innerText) && !document.querySelector("${C}")`, 30000), [await ev(`D.prod`), await text()]);
  check("no error on the page", !errs.length, errs);
} catch (e) { bad++; console.log("FAIL  the run itself: " + String(e?.stack || e).slice(0, 900)); await shot("stopped").catch(() => {}); }
await browser.close();
process.exit(bad ? 1 : 0);
