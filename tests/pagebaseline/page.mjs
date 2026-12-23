// W=390|1440 BATON_TEST_TOKEN=.. node tests/pagebaseline/page.mjs <test instance> <report server> <http.server> <r key>
// run by tests/pagebaseline/e2e.sh. The same pages (make_pages.py) from the report server, from python's http.server (as
// they were made) and from baton, at 390 px and 1440 px.
import {launch, checker, sleep} from "../tray/lib.mjs";
const [, , base, rep, plain, key] = process.argv, W = +process.env.W || 1440, PHONE = W < 820, {check, ok} = checker(), Q = JSON.stringify;
const b = await launch(base, process.env.BATON_TEST_TOKEN || "", {width: W, height: PHONE ? 844 : 900, mobile: PHONE, tag: "pagebaseline"});
const {ev, until, cdp} = b, T = `${W} px: `;
const show = async url => { await cdp("Page.navigate", {url}); await until(`location.href === ${Q(url)} && document.readyState === "complete"`, 10000); await sleep(200); };
// every element's box, and what the checks below need
const LOOK = `(() => { const q = i => document.getElementById(i), r = i => { const e = q(i), x = e?.getBoundingClientRect(); return x && {w: Math.round(x.width), h: Math.round(x.height), sw: e.scrollWidth, d: getComputedStyle(e).display}; }, d = document.documentElement;
  return {iw: innerWidth, sw: d.scrollWidth, mode: document.compatMode, t: r("t"), pre: r("pre"), big: r("big"), short: r("short"), icon: r("icon"), bar: r("bar"),
    fig: (f => f && {bar: f.offsetHeight - f.clientHeight, over: getComputedStyle(f).overflowX})(q("fig")), nav: [...document.querySelectorAll("nav a, .strip a")].map(a => Math.round(a.getBoundingClientRect().height)),
    boxes: [...document.body.querySelectorAll("*")].filter(e => !e.matches("script,style")).map(e => { const x = e.getBoundingClientRect(); return [e.tagName, x.x, x.y, x.width, x.height].join(" "); }).join("\\n")}; })()`;
const look = async (from, page) => { await show(`${from}/${page}/`); return ev(LOOK); };
const narrow = l => l.iw === 390 && l.sw <= 390;
try {
  const was = await look(plain, "wide"), R = `${base}/r/${key}`;
  for (const [name, from] of [["report server", rep], ["baton", R]]) {
    const l = await look(from, "wide"), N = T + name + ": ";
    check(N + "the page is drawn by its own doctype", l.mode === "CSS1Compat", l.mode);
    if (PHONE) {
      check(N + `a page wider than the screen (${was.iw} px) fits it`, was.iw > 390 && narrow(l), {iw: l.iw, sw: l.sw});
      check(N + "the table and the code scroll inside themselves", l.t.w <= 390 && l.t.sw > l.t.w && l.pre.w <= 390 && l.pre.sw > l.pre.w, l);
      check(N + "a big picture fits and keeps its shape", l.big.w <= 390 && Math.abs(l.big.w / l.big.h - 2) < .05, l.big);
      check(N + "a picture with only a height, an icon and a bar keep their size", l.short.h === 40 && l.short.w === 80 && l.icon.w === 16 && l.icon.h === 16 && l.bar.h === 60, l);
      check(N + "menu words stay whole", l.nav.length === 12 && l.nav.every(h => h < 30), l.nav);
      check(N + "three pictures side by side fit, with no scrollbar of their own", l.fig.bar === 0 && l.fig.over === "visible", l.fig);
    } else check(N + "nothing moves: every box is where http.server's copy has it", l.boxes === was.boxes && l.sw === was.sw, {iw: l.iw, sw: l.sw, was: was.sw});
    const off = await look(from, "off"), offWas = await look(plain, "off");
    check(N + "a page that opted out is as it was made", off.boxes === offWas.boxes && off.iw === offWas.iw, {iw: off.iw, was: offWas.iw});
    const own = await look(from, "own");
    check(N + "a page's own rules win", own.t.d === "table" && own.big.w === 200 && own.big.h === 90, own);
  }
  // the page in a report's own frame, on the report server (one origin, so the test can look inside)
  const inner = `(() => { const d = document.getElementById("f").contentDocument; return d.readyState === "complete" && d.getElementById("t") ? {t: Math.round(d.getElementById("t").getBoundingClientRect().width), d: getComputedStyle(d.getElementById("t")).display} : null; })()`;
  await show(`${rep}/design/`); const f = await until(inner, 5000);
  check(T + "a design in a narrow frame stays as it was made", f?.t === 600 && f.d === "table", f);
  // new pages: the template with page.css
  const n = await look(rep, "new"), css = await ev(`({bg: getComputedStyle(document.body).backgroundColor, w: [...new Set([...document.querySelectorAll("body, body *")].map(e => getComputedStyle(e).fontWeight))], small: [...document.querySelectorAll("body *")].filter(e => parseFloat(getComputedStyle(e).fontSize) < 13).length})`);
  check(T + "a new page from the template: page.css is loaded, it fits, two weights, no text under 13 px", n.sw <= W && css.bg === "rgb(11, 11, 11)" && css.w.length <= 2 && !css.small, {sw: n.sw, ...css});
  const n2 = await look(R, "new");
  check(T + "... and in baton the same", n2.boxes === n.boxes && n2.sw <= W, {sw: n2.sw});
  await b.shot(`new-${W}`);
  // inside baton: a tile, or the phone's page sheet. The page says its size itself (make_pages.py)
  await b.goto();
  check(T + "baton is up", await until(`typeof booted !== "undefined" && booted && typeof ptOpen === "function"`, 25000));
  await ev(`(window.PB = [], addEventListener("message", e => e.data?.pb && PB.push(e.data)), copToggle(false), 1)`);
  await ev(PHONE ? `webSheet(${Q(`/r/${key}/wide/`)}, "Wide"), 1` : `!!ptOpen("web", ${Q(`/r/${key}/wide/`)}, {init: {title: "Wide"}})`);
  const m = await until(`PB[0]`, 15000);
  check(T + (PHONE ? "in the page sheet it fits" : "in a wide tile its table is left alone"), m && (PHONE ? m.sw <= m.w && m.table === "block" : m.w > 600 && m.table === "table"), m);
} catch (e) { check("the run itself: " + e.message, false); }
finally { b.close(); }
process.exit(ok() ? 0 : 1);
