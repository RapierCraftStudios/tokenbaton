// The copilot panel's header with the ⚡ button's "waiting on you" badge (n·age) showing: no two header controls (or the
// badge) overlap, all inside the panel, one line. Live 2026-12-13: the badge, absolutely placed on ⚡'s corner, ran
// across AUTO at 390 and 1440 px. Runs on the copmode mock; shots of the header as SHOTB64 lines.
//   node tests/copcards/header.mjs http://127.0.0.1:7547 [prefix]
import {launch, sleep} from "../tray/lib.mjs";
const [base, pre = "after"] = process.argv.slice(2);
const B = await launch(base, "", {width: 1440, height: 900, tag: "copheader"});
let bad = 0; const check = (n, ok, info) => { if (!ok) bad++; console.log(`   ${ok ? "PASS" : "FAIL"}  ${n}${ok ? "" : "  · " + JSON.stringify(info)}`); };
for (const [dev, w, h, ph] of [["desktop", 1440, 900, false], ["phone", 390, 844, true], ["phone-360", 360, 780, true]]) {
  await B.viewport(w, h, ph); await B.cdp("Emulation.setTouchEmulationEnabled", ph ? {enabled: true, maxTouchPoints: 5} : {enabled: false});
  await B.cdp("Page.navigate", {url: base + "/?theme=black"}); await B.until("window.COPMODE_READY === true", 30000, 150); await sleep(600);
  for (const [tag, age] of [["", 6000], ["-long", 3 * 86400 + 7200]]) {
    await B.ev(`(AUTO.stamp = Object.assign({}, AUTO.stamp || {}, {on: true, quiet: false, waiting: 1, stale: 12, stale_t: now - ${age}}), autoBtn(), 1)`); await sleep(200);
    const r = await B.ev(`(() => { const hd = document.querySelector("#cop .coph"), P = document.getElementById("cop").getBoundingClientRect();
      const els = [...hd.querySelectorAll(":scope > *")].filter(e => e.offsetWidth && !e.classList.contains("sp") && !e.classList.contains("hidden"));
      const parts = els.flatMap(e => [e, ...e.querySelectorAll(".cstale")]).map(e => ({n: (e.id || e.className || e.tagName) + "", r: e.getBoundingClientRect()}));
      const hit = []; for (let i = 0; i < parts.length; i++) for (let j = i + 1; j < parts.length; j++) { const a = parts[i].r, b = parts[j].r;
        if (parts[j].n === "cstale" && parts[i].n === "copautob") continue;   // the badge sits in its own button
        if (a.left < b.right - .5 && b.left < a.right - .5 && a.top < b.bottom - .5 && b.top < a.bottom - .5) hit.push(parts[i].n + " × " + parts[j].n); }
      const k = document.querySelector("#copautob .cstale"), kb = k?.getBoundingClientRect(), ab = document.getElementById("copautob").getBoundingClientRect();
      return {hit, badge: k?.textContent, inBtn: !!kb && kb.left >= ab.left - .5 && kb.right <= ab.right + .5 && kb.top >= ab.top - .5 && kb.bottom <= ab.bottom + .5,
        out: parts.filter(p => p.r.left < P.left - .5 || p.r.right > P.right + .5).map(p => p.n), oneLine: hd.scrollHeight <= hd.clientHeight + 1 && hd.scrollWidth <= hd.clientWidth + 1, y: Math.round(hd.getBoundingClientRect().top), hh: Math.round(hd.getBoundingClientRect().height), px: Math.round(P.left)}; })()`);
    check(`${dev}${tag}: the badge '${r.badge}' shows, inside the ⚡ button`, !!r.badge && r.inBtn, r);
    check(`${dev}${tag}: no two header controls overlap`, !r.hit.length, r.hit);
    check(`${dev}${tag}: all inside the panel, on one line`, !r.out.length && r.oneLine, r);
    const {data} = await B.cdp("Page.captureScreenshot", {format: "png", clip: {x: r.px, y: Math.max(0, r.y - 4), width: Math.min(w - r.px, 420), height: r.hh + 8, scale: 2}});
    for (let i = 0; i < data.length; i += 4000) console.log(`SHOTB64:${pre}-header-${dev}${tag}:${data.slice(i, i + 4000)}`);
  }
}
B.close(); console.log(bad ? `header: ${bad} failed` : "header: all passed"); process.exit(bad ? 1 : 0);
