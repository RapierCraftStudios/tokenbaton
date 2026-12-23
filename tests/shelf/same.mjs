// Tabs without a shelf, on the page of an older commit and on this one: the OFF: lines two runs of page.mjs printed must
// hold the same answers.   node tests/shelf/same.mjs <older log> <this page's log>
import {readFileSync} from "node:fs";
const read = f => Object.fromEntries([...readFileSync(f, "utf8").matchAll(/^OFF:(\w+):([A-Za-z0-9+/=]+)/gm)].map(([, k, v]) => [k, JSON.parse(Buffer.from(v, "base64"))]));
const [was, now] = process.argv.slice(2).map(read);
let bad = 0;
for (const part of ["desktop", "phone"]) {
  const a = was[part], b = now[part], keys = a && b ? [...new Set([...Object.keys(a), ...Object.keys(b)])] : [], diff = keys.filter(k => JSON.stringify(a[k]) !== JSON.stringify(b[k]));
  const good = keys.length > 0 && !diff.length; if (!good) bad = 1;
  console.log(`${good ? "PASS" : "FAIL"}  tabs behave as before, ${part}: ${keys.length - diff.length} of ${keys.length} answers the same as the older commit's${diff.length ? "  · differ: " + diff : ""}`);
  for (const k of diff.slice(0, 4)) console.log("      " + k + "\n      was " + JSON.stringify(a[k])?.slice(0, 700) + "\n      now " + JSON.stringify(b[k])?.slice(0, 700));
}
process.exit(bad);
