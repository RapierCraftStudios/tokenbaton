// baton voice: fix how speech-to-text spells your own words. Pure functions, no I/O (tested with node).
//   correct(text, {vocab: ["ForgeDock", "marcode2"], replace: [["forge dock", "ForgeDock"]]})
// 1) spoken forms of vocabulary terms ("forge dock", "mar code two", "legion") become the term ("ForgeDock", "marcode2", "Legion")
// 2) "issue 42" / "PR number 7" → "issue #42" / "PR #7"
// 3) the replacement table, in order: plain text or /regex/ (case-insensitive)
const UNITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
  "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"];
const TENS = {twenty: 20, thirty: 30, forty: 40, fifty: 50, sixty: 60, seventy: 70, eighty: 80, ninety: 90};

export function numberWords(words) {           // ["forty", "two", "x"] → ["42", "x"]
  const out = [];
  for (let i = 0; i < words.length; i++) {
    const w = words[i].toLowerCase();
    if (w in TENS) {
      const u = UNITS.indexOf((words[i + 1] || "").toLowerCase());
      if (u > 0 && u < 10) { out.push(String(TENS[w] + u)); i++; } else out.push(String(TENS[w]));
    } else if (UNITS.includes(w)) out.push(String(UNITS.indexOf(w)));
    else out.push(words[i]);
  }
  return out;
}
export const squash = s => numberWords(String(s).split(/[\s\-_.]+/).filter(Boolean)).join("").toLowerCase().replace(/[^a-z0-9]/g, "");

function lev(a, b) {
  if (Math.abs(a.length - b.length) > 3) return 99;
  let prev = Array.from({length: b.length + 1}, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i];
    for (let j = 1; j <= b.length; j++) cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    prev = cur;
  }
  return prev[b.length];
}
const close = (a, b) => a === b || (b.length >= 6 && lev(a, b) <= Math.floor(b.length / 7));

export function applyVocab(text, terms) {
  const T = [...new Set(terms.map(t => String(t).trim()).filter(t => t.length >= 2))].map(t => ({t, k: squash(t)})).filter(x => x.k.length >= 2);
  if (!T.length) return text;
  const toks = text.split(/(\s+)/);              // keep the spacing
  const words = [];                              // indexes of word tokens
  toks.forEach((x, i) => { if (x.trim()) words.push(i); });
  const out = [];
  for (let w = 0; w < words.length;) {
    let hit = null;
    for (let n = Math.min(4, words.length - w); n >= 1 && !hit; n--) {
      const span = words.slice(w, w + n).map(i => toks[i]);
      const lead = span[0].match(/^[^\w#]*/)[0], trail = span[n - 1].match(/[^\w]*$/)[0];
      const k = squash(span.join(" "));
      const m = T.find(x => close(k, x.k));
      if (m) hit = {n, s: lead + m.t + trail};
    }
    if (hit) { out.push(hit.s); w += hit.n; } else { out.push(toks[words[w]]); w++; }
  }
  return out.join(" ");
}

export function issueRefs(text) {
  return text.replace(/\b(issue|issues|PR|pull request|ticket)\s+(?:number\s+|no\.?\s+)?#?(\d{1,6})\b/gi, (_, w, n) => `${w} #${n}`);
}

export function applyReplace(text, table) {
  for (const [from, to] of table || []) {
    if (!from) continue;
    try {
      const re = /^\/(.+)\/$/.test(from) ? new RegExp(from.slice(1, -1), "gi") : new RegExp(from.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi");
      text = text.replace(re, to ?? "");
    } catch (e) { /* a broken pattern is skipped; the settings page flags it */ }
  }
  return text;
}

export function correct(text, {vocab = [], replace = []} = {}) {
  return applyReplace(issueRefs(applyVocab(text, vocab)), replace).replace(/\s+/g, " ").trim();
}

// terms baton already knows: only names that look like names (a capital, digit, - or _), never plain words like "fix"
export function autoTerms(names) {
  return [...new Set(names.flatMap(n => String(n || "").split(/[\s/·:,]+/)))].filter(n => n.length >= 3 && /[A-Z0-9_\-]/.test(n.slice(1)) && !/^\d+$/.test(n));
}
