// node --test tests/freeze/watchdog.test.mjs : app/main.js with electron stubbed: the watchdog's log, and "accessibility": "off"
import test from "node:test"; import assert from "node:assert/strict"; import {execFileSync} from "node:child_process";
import fs from "node:fs"; import os from "node:os"; import path from "node:path"; import {fileURLToPath} from "node:url";
const main = path.join(path.dirname(fileURLToPath(import.meta.url)), "../../app/main.js");
const run = (conf, body) => { const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "baton-wd-")); fs.mkdirSync(tmp + "/baton", {recursive: true}); fs.writeFileSync(tmp + "/config.json", JSON.stringify({url: "http://localhost:7461/", ...conf}));
  const src = `const M = require("module"), o = M._load, sw = []; const electron = {app: {setPath() {}, getPath: () => ${JSON.stringify(tmp)}, commandLine: {appendSwitch: s => sw.push(s)}, setAppUserModelId() {}, requestSingleInstanceLock: () => true, on() {}, quit() {}, getVersion: () => "0", whenReady: () => new Promise(() => {}), getAppMetrics: () => [], getAccessibilitySupportFeatures: () => ["webContents"]},
    BrowserWindow: {getAllWindows: () => []}, Menu: {setApplicationMenu() {}}, shell: {}, session: {}, screen: {}, contentTracing: {}};
    M._load = function (r, ...a) { return r === "electron" ? electron : o.call(this, r, ...a); }; process.env.BATON_APP_TEST = "1"; const m = require(${JSON.stringify(main)}); ${body}`;
  const out = execFileSync(process.execPath, ["-e", src], {encoding: "utf8", timeout: 20000}); const f = tmp + "/diag/diag.jsonl", log = fs.existsSync(f) ? fs.readFileSync(f, "utf8").trim().split("\n").map(l => JSON.parse(l)) : [];
  fs.rmSync(tmp, {recursive: true, force: true}); return {out, log}; };
const block = `m.watchdog(); const hold = ms => { const e = Date.now() + ms; while (Date.now() < e); }; setTimeout(() => hold(600), 1500); setTimeout(() => process.exit(0), 3500);`;
test("a block over 200 ms is logged while it lasts and when it ends, with the state", () => {
  const {log} = run({}, block), b = log.filter(e => e.e === "block"), end = log.filter(e => e.e === "end" && e.ms > 450);
  assert.ok(b.length >= 1 && b.some(e => e.ms >= 200 && e.ms < 600), "seen while it lasted: " + JSON.stringify(log)); assert.equal(end.length, 1); assert.ok(end[0].ms < 900, "about 600 ms: " + end[0].ms); assert.deepEqual(end[0].ax, ["webContents"]); });
test('"diag": false writes nothing', () => assert.equal(run({diag: false}, block).log.length, 0));
test('"accessibility": "off" is a switch, and only then', () => { assert.match(run({accessibility: "off"}, "console.log(sw.join())").out, /disable-renderer-accessibility/); assert.doesNotMatch(run({}, "console.log(sw.join())").out, /accessib/); });
