import {test} from "node:test";
import assert from "node:assert/strict";
import {correct, squash, autoTerms} from "../../bin/voice/vocab.js";

const V = {vocab: ["ForgeDock", "Legion", "marcode2", "tokenbaton", "AlterLab", "CauseDeck"], replace: [["/\\bbaton console\\b/", "baton"]]};
const cases = [
  ["open mar code two issue 42 in forge dock", "open marcode2 issue #42 in ForgeDock"],
  ["Check Legion disk.", "Check Legion disk."],
  ["check legion disk", "check Legion disk"],
  ["Run it on Marcode 2.", "Run it on marcode2."],
  ["look at PR number 118 in token baton", "look at PR #118 in tokenbaton"],
  ["alter lab and cause deck", "AlterLab and CauseDeck"],
  ["the forged dock pipeline", "the ForgeDock pipeline"],
  ["fix the docs", "fix the docs"],
  ["open the baton console", "open the baton"],
  ["issue forty two", "issue forty two"],
];
for (const [i, o] of cases) test(i, () => assert.equal(correct(i, V), o));
test("squash", () => { assert.equal(squash("mar code two"), "marcode2"); assert.equal(squash("forty two"), "42"); });
test("autoTerms keeps names, drops plain words", () => assert.deepEqual(autoTerms(["fix docs", "AlterLab · marcode2", "ForgeDock/staging"]).sort(), ["AlterLab", "ForgeDock", "marcode2"]));
test("broken regex is skipped", () => assert.equal(correct("a b", {replace: [["/(/", "x"]]}), "a b"));
