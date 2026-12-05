// Tests for web/js/saved.js. Run: node --test web/test/*.test.js

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  formatSaved,
  initialSaved,
  parseSaved,
  savedFilter,
  savedOnly,
  updatedSearch,
} from "../js/saved.js";

/** routes.json entries in catalog order (metro, trolley, bus, rail), with
 * just a key and short name. */
const CATALOG = [
  ["bus-B1", "B1"],
  ["bus-B1_OWL", "B1 OWL"],
  ["bus-L1", "L1"],
  ["bus-T3", "T3"],
  ["bus-2", "2"],
  ["bus-21", "21"],
  ["bus-47", "47"],
  ["bus-124", "124"],
  ["rail-AIR", "AIR"],
].map(([key, short_name]) => ({ key, short_name }));

const keys = (set) => [...set];

// --- parseSaved ---------------------------------------------------------------

test("parseSaved: short names to keys, in catalog order, not the link's", () => {
  assert.deepEqual(keys(parseSaved("?routes=124,21,L1", CATALOG)), [
    "bus-L1",
    "bus-21",
    "bus-124",
  ]);
});

test("parseSaved: case and spaces around names don't matter", () => {
  assert.deepEqual(keys(parseSaved("?routes=l1, air ,t3", CATALOG)), [
    "bus-L1",
    "bus-T3",
    "rail-AIR",
  ]);
});

test("parseSaved: a name with a space, encoded either way", () => {
  assert.deepEqual(keys(parseSaved("?routes=B1%20OWL,2", CATALOG)), ["bus-B1_OWL", "bus-2"]);
  assert.deepEqual(keys(parseSaved("?routes=b1+owl", CATALOG)), ["bus-B1_OWL"]);
});

test("parseSaved: a whole name only: 2 isn't 21, B1 isn't B1 OWL", () => {
  assert.deepEqual(keys(parseSaved("?routes=2,B1", CATALOG)), ["bus-B1", "bus-2"]);
});

test("parseSaved: unknown names, repeats and empty items are ignored", () => {
  assert.deepEqual(keys(parseSaved("?routes=999,,47,47,", CATALOG)), ["bus-47"]);
  assert.deepEqual(keys(parseSaved("?routes=15,101", CATALOG)), []);
});

test("parseSaved: no parameter, an empty one, or no query saves nothing", () => {
  for (const search of ["", "?", "?routes=", "?other=21"]) {
    assert.deepEqual(keys(parseSaved(search, CATALOG)), [], search);
  }
});

test("parseSaved: the leading '?' is optional, other parameters ignored", () => {
  assert.deepEqual(keys(parseSaved("x=1&routes=47", CATALOG)), ["bus-47"]);
});

// --- initialSaved -------------------------------------------------------------

test("initialSaved: the link's routes win over the stored ones", () => {
  assert.deepEqual(keys(initialSaved("?routes=47", "?routes=21,L1", CATALOG)), ["bus-47"]);
});

test("initialSaved: a link that names none means none, not the stored", () => {
  assert.deepEqual(keys(initialSaved("?routes=", "?routes=21", CATALOG)), []);
});

test("initialSaved: without the parameter, the stored routes", () => {
  assert.deepEqual(keys(initialSaved("", "?routes=21,L1", CATALOG)), ["bus-L1", "bus-21"]);
  assert.deepEqual(keys(initialSaved("?x=1", "?routes=AIR", CATALOG)), ["rail-AIR"]);
});

test("initialSaved: nothing stored (or storage blocked) is none", () => {
  assert.deepEqual(keys(initialSaved("", null, CATALOG)), []);
  assert.deepEqual(keys(initialSaved("", "", CATALOG)), []);
});

// --- formatSaved --------------------------------------------------------------

test("formatSaved: names in catalog order, commas left readable", () => {
  const saved = new Set(["rail-AIR", "bus-21", "bus-L1"]);
  assert.equal(formatSaved("", saved, CATALOG), "?routes=L1,21,AIR");
});

test("formatSaved: a name with a space is encoded", () => {
  assert.equal(formatSaved("", new Set(["bus-B1_OWL"]), CATALOG), "?routes=B1%20OWL");
});

test("formatSaved: replaces the old list and keeps other parameters", () => {
  assert.equal(
    formatSaved("?x=1&routes=2,47", new Set(["bus-124"]), CATALOG),
    "?x=1&routes=124",
  );
});

test("formatSaved: none saved drops the parameter, and an empty query is ''", () => {
  assert.equal(formatSaved("?routes=21", new Set(), CATALOG), "");
  assert.equal(formatSaved("?x=1&routes=21", new Set(), CATALOG), "?x=1");
});

test("formatSaved and parseSaved round-trip", () => {
  const saved = new Set(["bus-B1_OWL", "bus-T3", "bus-124", "rail-AIR"]);
  assert.deepEqual(keys(parseSaved(formatSaved("", saved, CATALOG), CATALOG)), [...saved]);
});

// --- updatedSearch ------------------------------------------------------------

test("updatedSearch: null when the link already names the saved routes", () => {
  const saved = new Set(["bus-L1", "bus-47"]);
  // Its own case and order, and a name the catalog lacks: all left as typed.
  assert.equal(updatedSearch("?routes=47,l1,15", saved, CATALOG), null);
  assert.equal(updatedSearch("", new Set(), CATALOG), null);
});

test("updatedSearch: a route added, removed or swapped rewrites the list", () => {
  const search = "?routes=47,l1";
  assert.equal(
    updatedSearch(search, new Set(["bus-L1", "bus-47", "bus-2"]), CATALOG),
    "?routes=L1,2,47",
  );
  assert.equal(updatedSearch(search, new Set(["bus-47"]), CATALOG), "?routes=47");
  // Same count, a different route.
  assert.equal(updatedSearch(search, new Set(["bus-L1", "bus-21"]), CATALOG), "?routes=L1,21");
  assert.equal(updatedSearch(search, new Set(), CATALOG), "");
});

// --- savedOnly ----------------------------------------------------------------

test("savedOnly: the saved keys while they filter, else null", () => {
  const saved = new Set(["bus-21", "rail-AIR"]);
  assert.equal(savedOnly(saved, false), saved);
  assert.equal(savedOnly(saved, true), null);
  assert.equal(savedOnly(new Set(), false), null);
});

// --- savedFilter --------------------------------------------------------------

test("savedFilter: the saved routes, in catalog order", () => {
  const saved = new Set(["rail-AIR", "bus-21"]);
  assert.deepEqual(savedFilter(CATALOG, saved, false), [CATALOG[5], CATALOG[8]]);
});

test("savedFilter: every route with none saved, or when showing all", () => {
  assert.equal(savedFilter(CATALOG, new Set(), false), CATALOG);
  assert.equal(savedFilter(CATALOG, new Set(["bus-21"]), true), CATALOG);
});
