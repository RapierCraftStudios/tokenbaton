// the desktop app's side of "open full size": app/main.js loaded with Electron stubbed, its window-open handler asked
// about each kind of address. A report page (baton's /r/<key>/…) goes to the system browser at baton's plain address;
// other sites go there as they are; baton's own pages and other schemes go nowhere.   node tests/fullopen/app.test.mjs
import {createRequire} from "node:module";
import {mkdtempSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join, dirname} from "node:path";
import {fileURLToPath} from "node:url";

const require = createRequire(import.meta.url), Module = require("node:module");
const main = join(dirname(fileURLToPath(import.meta.url)), "../../app/main.js");
const data = mkdtempSync(join(tmpdir(), "baton-app-test-"));
writeFileSync(join(data, "config.json"), JSON.stringify({url: "http://100.64.0.1:7461/", httpsUrl: "https://box.tail0.ts.net:7465/"}));
let handler = null; const opened = [];
const wc = {setUserAgent() {}, getUserAgent: () => "UA", on() {}, setWindowOpenHandler: f => { handler = f; }, executeJavaScript: () => Promise.resolve()};
class BrowserWindow { constructor() { this.webContents = wc; } loadURL() {} on() {} maximize() {} }
const electron = {
  app: {setPath() {}, getPath: () => data, commandLine: {appendSwitch() {}}, setAppUserModelId() {}, requestSingleInstanceLock: () => true,
    on() {}, whenReady: () => ({then: f => f()}), getVersion: () => "0.5.1"},
  BrowserWindow, Menu: {setApplicationMenu() {}}, shell: {openExternal: u => opened.push(u)},
  session: {defaultSession: {setPermissionRequestHandler() {}, setPermissionCheckHandler() {}, fetch: () => Promise.reject(new Error("offline"))}},
  Notification: class {},
};
const load = Module._load;
Module._load = function (req, ...a) { return req === "electron" ? electron : load.call(this, req, ...a); };
const realTimeout = globalThis.setTimeout, realInterval = globalThis.setInterval;
globalThis.setTimeout = () => 0; globalThis.setInterval = () => 0;      // no update checks
let ok = true;
const check = (name, cond, info) => { if (!cond) ok = false; console.log(`${cond ? "PASS" : "FAIL"}  ${name}${!cond ? "  · " + JSON.stringify(info) : ""}`); };
try {
  require(main);
  globalThis.setTimeout = realTimeout; globalThis.setInterval = realInterval;
  check("the app sets a window-open handler", typeof handler === "function");
  const ask = url => { opened.length = 0; const r = handler({url}); return {deny: r.action === "deny", opened: [...opened]}; };
  const K = "0123456789abcdef0123";
  let r = ask(`https://box.tail0.ts.net:7465/r/${K}/alterlab-deploy-audit/`);
  check("a report on baton's HTTPS address opens in the browser at baton's plain address", r.deny && r.opened[0] === `http://100.64.0.1:7461/r/${K}/alterlab-deploy-audit/`, r);
  r = ask(`http://100.64.0.1:7461/r/${K}/deep/kept.html?x=1#y`);
  check("a report on baton's plain address opens as it is (its query kept)", r.deny && r.opened[0] === `http://100.64.0.1:7461/r/${K}/deep/kept.html?x=1`, r);
  r = ask("http://100.64.0.1:7460/alterlab-deploy-audit/");
  check("the report server's address opens in the browser", r.opened[0] === "http://100.64.0.1:7460/alterlab-deploy-audit/", r);
  r = ask("https://github.com/x/y");
  check("another site opens in the browser", r.opened[0] === "https://github.com/x/y", r);
  r = ask("http://100.64.0.1:7461/api/sessions");
  check("baton's own pages are not handed out", r.deny && r.opened.length === 0, r);
  r = ask(`http://100.64.0.1:7461/r/short/x`);
  check("nor anything that only looks like a report", r.deny && r.opened.length === 0, r);
  r = ask("file:///etc/passwd");
  check("nor other schemes", r.deny && r.opened.length === 0, r);
} catch (e) { ok = false; console.log("FAIL  " + (e.stack || e)); }
finally { rmSync(data, {recursive: true, force: true}); }
process.exit(ok ? 0 : 1);
