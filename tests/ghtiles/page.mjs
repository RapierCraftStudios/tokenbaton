// The page's GitHub link parsing agrees with the server's (shared cases), and the gh tile CSS keeps the anti-slop
// rules (square, 1px lines, the status colours only, weights 400/600, no motion).   node tests/ghtiles/page.mjs
import {readFileSync} from "node:fs";
import {execFileSync} from "node:child_process";
const page = readFileSync(new URL("../../bin/tokenbaton-board-web.html", import.meta.url), "utf8");
let n = 0, fail = 0;
const check = (name, c, info) => { n++; if (!c) fail++; console.log(`${c ? "PASS" : "FAIL"}  ${name}${c || info === undefined ? "" : "  · " + JSON.stringify(info).slice(0, 300)}`); };
const src = page.slice(page.indexOf("const GH_NAME ="), page.indexOf("const GH_LIVE ="));
const {ghTarget, ghUrl} = new Function(src + "; return {ghTarget, ghUrl};")();
const CASES = ["https://github.com/acme/shop/actions/runs/7001", "https://github.com/acme/shop/actions/runs/7001/job/900003", "https://github.com/acme/shop/actions/runs/7001/attempts/2",
  "https://github.com/acme/shop/pull/88", "https://github.com/acme/shop/pull/88/files", "https://github.com/acme/shop/pull/88#issuecomment-1", "https://www.github.com/a.b/c-d/pull/1?x=1",
  "acme/shop#run/7001", "acme/shop#pr/88", "https://github.com/acme/shop/issues/3", "https://github.com/acme/shop/issues/3#issuecomment-9", "acme/shop#issue/3", "https://github.com/acme/shop/wiki/Home", "https://github.com/acme/shop/commit/5be4c2d0a1f3e9b8c7d6e5f4a3b2c1d0e9f8a7b6", "https://github.com/acme/shop/pull/88/commits/5be4c2d0a1",
  "https://github.com/acme/shop/compare/main...feature/x", "https://github.com/acme/shop/compare/v1.2..v1.3?expand=1", "https://github.com/acme/shop/blob/main/app/cart.py#L12-L20",
  "https://github.com/acme/shop/blob/main/app/cart.py#L7", "https://github.com/acme/shop/blob/release/2026-12/a%20b.md", "https://github.com/acme/shop/tree/main/app/", "https://github.com/acme/shop/tree/main",
  "https://github.com/acme/shop", "https://github.com/acme/shop/commit/xyz", "acme/shop#compare/main...feature/x", "acme/shop#blob/main/app/cart.py", "https://github.com/acme/shop/blob/main/x.md?plain=1", "https://github.com/acme/shop", "https://example.com/acme/shop/pull/1",
  "http://github.com/acme/shop/pull/9", "https://github.com/acme/shop/pull/x", "javascript:alert(1)"];
const py = JSON.parse(execFileSync("python3", ["-c", `
import importlib.machinery as M, importlib.util as U, json, os, sys, tempfile
os.environ.update(TOKENBATON_HOME=tempfile.mkdtemp(), TOKENBATON_COPILOT_HOME=tempfile.mkdtemp(), TOKENBATON_TMUX_SOCKET="x")
L = M.SourceFileLoader("bw", "bin/tokenbaton-board-web"); m = U.module_from_spec(U.spec_from_loader("bw", L)); L.exec_module(m)
print(json.dumps([[t, e.get("sel", 0), e.get("ghtab", "")] if t else None for t, e, _ in (m.ght_target(c) for c in json.loads(sys.argv[1]))]))`, JSON.stringify(CASES)], {encoding: "utf8"}));
CASES.forEach((c, i) => { const js = ghTarget(c); check(`page and server agree: ${c}`, JSON.stringify(js) === JSON.stringify(py[i]), {js, py: py[i]}); });
check("back to github.com", ghUrl("acme/shop#run/7001") === "https://github.com/acme/shop/actions/runs/7001" && ghUrl("acme/shop#pr/88") === "https://github.com/acme/shop/pull/88");
const css = page.slice(page.indexOf("/* GitHub tiles (gh)"), page.indexOf(".ghlog{max-height:none;font-size:12px}}") + 40).replace(/\.toast\.act\{[^}]*\}/, "");
check("gh CSS: no gradient, blur, glow or shadow", !/gradient|blur|box-shadow|text-shadow|filter:/.test(css));
check("gh CSS: square (no radius but 0)", !/border-radius:(?!0[;}])/.test(css));
check("gh CSS: weights 400/600 only", !/font-weight:(?!400|600)\d+/.test(css) && !/font:\s*(?!400|600)\d{3}\s/.test(css.replace(/font:(400|600) /g, "")));
check("gh CSS: no motion (no transition or animation)", !/transition|animation|@keyframes/.test(css));
check("gh CSS: no new colours (variables only, no hex/rgb/oklch literals)", !/#[0-9a-f]{3,6}\b|rgb\(|oklch\((?!from var\()/i.test(css));
check("gh CSS: 1px lines (no thicker borders but the 2px failure rule)", (css.match(/border[^:;{]*:\s*(\d+)px/g) || []).every(b => /1px/.test(b) || /border-left:2px/.test(b)), css.match(/border[^:;{]*:\s*(\d+)px/g));
check("touch: 44 px rows and a 44 px close", /@media \(pointer:coarse\)\{\.ghc,\.ghpj,\.ghsteps li\{min-height:44px\}/.test(css) && /\.ghstages \.ghn\{[^}]*height:44px/.test(css) && /\.wfh \.ib\{width:44px;height:44px/.test(page));
check("every github.com view keeps Open on GitHub (data-ghout, never intercepted)", (page.match(/data-ghout/g) || []).length >= 5 && /a\.hasAttribute\("data-ghout"\)/.test(page));
check("ctrl/cmd/shift/alt/middle click are left to the browser", /e\.button !== 0 \|\| e\.ctrlKey \|\| e\.metaKey \|\| e\.shiftKey \|\| e\.altKey/.test(page));
check("read-only: no POST from the gh code", !/api\(`\/api\/gh[^`]*`,\s*\{/.test(page));
console.log(`\n${n - fail}/${n} passed`); process.exit(fail ? 1 : 0);
