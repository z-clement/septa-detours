// Tests for web/js/state.js. Run: node --test web/test/*.test.js

import assert from "node:assert/strict";
import { test } from "node:test";

import { SHEET_STOPS } from "../js/sheet.js";
import {
  createState,
  formatHash,
  historyStep,
  parseHash,
  toggledDetour,
} from "../js/state.js";

const NOW = new Date("2026-11-25T12:00:00Z");
const MODES = ["metro", "trolley", "bus"];
// A phone's viewport height (iPhone 12-15), for the sheet's taps.
const PHONE = 844;
const { peek: PEEK, half: HALF, full: FULL } = SHEET_STOPS;

/** A store plus a log of every notification as [changed keys sorted, state]. */
function recorded() {
  const store = createState({ modes: MODES, now: NOW });
  const calls = [];
  store.subscribe((state, changed) => calls.push([[...changed].sort(), state]));
  return { store, calls };
}

test("createState starts on the overview with every mode on", () => {
  const state = createState({ modes: MODES, now: NOW }).get();
  assert.deepEqual(
    { ...state, modes: [...state.modes], saved: [...state.saved] },
    {
      focus: null,
      selectedDetour: null,
      search: "",
      modes: MODES,
      now: NOW,
      location: null,
      saved: [],
      showAll: true,
      sheet: HALF,
    },
  );
  assert.ok(Object.isFrozen(state));
});

test("createState: saved routes filter the list; none saved shows all", () => {
  assert.equal(createState({ modes: MODES, now: NOW, saved: ["bus-21"] }).get().showAll, false);
  assert.equal(createState({ modes: MODES, now: NOW, saved: [] }).get().showAll, true);
});

test("toggleSaved adds and removes a route with a new Set each time", () => {
  const { store, calls } = recorded();
  const before = store.get().saved;
  store.toggleSaved("bus-47");
  store.toggleSaved("bus-21");
  store.toggleSaved("bus-47");
  assert.deepEqual(
    calls.map(([keys, state]) => [keys, [...state.saved]]),
    [
      [["saved"], ["bus-47"]],
      [["saved"], ["bus-47", "bus-21"]],
      [["saved"], ["bus-21"]],
    ],
  );
  assert.deepEqual([...before], []);
  // Saving leaves the list as the rider is browsing it.
  assert.equal(store.get().showAll, true);
});

test("createState copies the modes and saved routes it's given", () => {
  const modes = new Set(MODES);
  const saved = new Set(["bus-21", "bus-47"]);
  const store = createState({ modes, now: NOW, saved });
  modes.delete("bus");
  saved.delete("bus-21");
  assert.ok(store.get().modes.has("bus"));
  assert.deepEqual([...store.get().saved], ["bus-21", "bus-47"]);
});

test("setShowAll notifies showAll; the same value again notifies no one", () => {
  const { store, calls } = recorded(); // none saved: shows all
  store.setShowAll(false);
  store.setShowAll(false);
  store.setShowAll(true);
  assert.deepEqual(
    calls.map(([keys, state]) => [keys, state.showAll]),
    [
      [["showAll"], false],
      [["showAll"], true],
    ],
  );
});

test("focus sets the route and the detour, and notifies both keys", () => {
  const { store, calls } = recorded();
  store.focus("bus-21", "5d0d22dfe7d86935");
  assert.equal(calls.length, 1);
  assert.deepEqual(calls[0][0], ["focus", "selectedDetour"]);
  assert.equal(calls[0][1], store.get());
  assert.equal(store.get().focus, "bus-21");
  assert.equal(store.get().selectedDetour, "5d0d22dfe7d86935");
});

test("focus without a detour clears the selected one", () => {
  const { store, calls } = recorded();
  store.focus("bus-21", "abc");
  store.focus("bus-2");
  assert.deepEqual(calls[1][0], ["focus", "selectedDetour"]);
  assert.equal(store.get().selectedDetour, null);
});

test("focus on the same route only changes the detour", () => {
  const { store, calls } = recorded();
  store.focus("bus-21", "abc");
  store.focus("bus-21", "def");
  assert.deepEqual(calls[1][0], ["selectedDetour"]);
});

test("focus(null) returns to the overview, dropping any detour given", () => {
  const { store } = recorded();
  store.focus("bus-21", "abc");
  store.focus(null, "def");
  assert.equal(store.get().focus, null);
  assert.equal(store.get().selectedDetour, null);
});

test("an action that changes nothing notifies no one", () => {
  const { store, calls } = recorded();
  store.focus(null);
  store.setSearch("");
  store.setNow(new Date(NOW.getTime())); // same instant, new object
  assert.equal(calls.length, 0);
});

test("setSearch and setNow notify their own key", () => {
  const { store, calls } = recorded();
  store.setSearch("21");
  const later = new Date("2026-11-25T12:01:00Z");
  store.setNow(later);
  assert.deepEqual(
    calls.map(([changed]) => changed),
    [["search"], ["now"]],
  );
  assert.equal(store.get().search, "21");
  assert.equal(store.get().now, later);
});

test("setLocation keeps a frozen copy; the same place again is no change", () => {
  const { store, calls } = recorded();
  const point = { lon: -75.1652, lat: 39.9526, accuracy: 20 };
  store.setLocation(point);
  assert.deepEqual(store.get().location, { lon: -75.1652, lat: 39.9526 });
  assert.ok(Object.isFrozen(store.get().location));
  point.lon = 0; // the caller's object isn't kept
  assert.equal(store.get().location.lon, -75.1652);
  store.setLocation({ lon: -75.1652, lat: 39.9526 });
  store.setLocation({ lon: -75.1652, lat: 39.9601 }); // moved north
  store.setLocation({ lon: -75.17, lat: 39.9601 }); // and west
  assert.deepEqual(
    calls.map(([changed]) => changed),
    [["location"], ["location"], ["location"]],
  );
  assert.deepEqual(store.get().location, { lon: -75.17, lat: 39.9601 });
});

test("toggleMode switches a mode off and on with a new Set each time", () => {
  const { store, calls } = recorded();
  const before = store.get();
  store.toggleMode("trolley");
  assert.deepEqual([...store.get().modes], ["metro", "bus"]);
  assert.deepEqual([...before.modes], MODES, "the old snapshot is untouched");
  store.toggleMode("trolley");
  assert.deepEqual([...store.get().modes].sort(), [...MODES].sort());
  assert.deepEqual(
    calls.map(([changed]) => changed),
    [["modes"], ["modes"]],
  );
});

test("cycleSheet steps half -> full -> peek -> half, notifying sheet", () => {
  const { store, calls } = recorded();
  const seen = [];
  for (let i = 0; i < 3; i += 1) {
    store.cycleSheet(PHONE);
    seen.push(store.get().sheet);
  }
  assert.deepEqual(seen, [FULL, PEEK, HALF]);
  assert.deepEqual(
    calls.map(([changed]) => changed),
    [["sheet"], ["sheet"], ["sheet"]],
  );
});

test("cycleSheet goes by pixels: on a short phone peek is half, so full", () => {
  // 180 px tall: peek and half are both 90 px (sheet.js).
  const { store } = recorded();
  store.setSheet(PEEK);
  store.cycleSheet(180);
  assert.equal(store.get().sheet, FULL);
});

test("cycleSheet from a dragged height goes to the next stop up", () => {
  const { store } = recorded();
  store.setSheet(0.6);
  store.cycleSheet(PHONE);
  assert.equal(store.get().sheet, FULL);
});

test("setSheet sets any height; the same one again notifies no one", () => {
  const { store, calls } = recorded();
  store.setSheet(0.37);
  store.setSheet(0.37);
  assert.equal(store.get().sheet, 0.37);
  assert.deepEqual(
    calls.map(([changed]) => changed),
    [["sheet"]],
  );
});

test("raiseSheet raises, and a raise that doesn't change it notifies no one", () => {
  const { store, calls } = recorded();
  store.raiseSheet(HALF); // already half
  store.raiseSheet(PEEK); // never lowers
  assert.equal(calls.length, 0);
  store.raiseSheet(FULL);
  assert.equal(store.get().sheet, FULL);
  assert.deepEqual(calls[0][0], ["sheet"]);
});

test("raiseSheet keeps a dragged height above the stop", () => {
  const { store } = recorded();
  store.setSheet(0.7);
  store.raiseSheet(HALF);
  assert.equal(store.get().sheet, 0.7);
  store.setSheet(0.3);
  store.raiseSheet(HALF);
  assert.equal(store.get().sheet, HALF);
});

test("focus on a route raises the sheet to half in the same notification", () => {
  const { store, calls } = recorded();
  store.setSheet(PEEK);
  store.focus("bus-21");
  assert.deepEqual(calls.at(-1)[0], ["focus", "sheet"]);
  assert.equal(store.get().sheet, HALF);
});

test("focus never lowers the sheet, and Back leaves it as it is", () => {
  const { store } = recorded();
  store.setSheet(0.7);
  store.focus("bus-21", "abc");
  assert.equal(store.get().sheet, 0.7);
  store.setSheet(PEEK);
  store.focus(null);
  assert.equal(store.get().sheet, PEEK);
});

test("selecting a detour on the focused route raises a peeking sheet", () => {
  const { store, calls } = recorded();
  store.focus("bus-21");
  store.setSheet(PEEK);
  store.focus("bus-21", "abc");
  assert.deepEqual(calls.at(-1)[0], ["selectedDetour", "sheet"]);
  assert.equal(store.get().sheet, HALF);
});

test("every snapshot is frozen and earlier ones don't change", () => {
  const { store } = recorded();
  const first = store.get();
  store.setSearch("market");
  assert.ok(Object.isFrozen(store.get()));
  assert.equal(first.search, "");
  assert.notEqual(store.get(), first);
});

test("unsubscribe stops notifications; other listeners still get them", () => {
  const store = createState({ modes: MODES, now: NOW });
  const a = [];
  const b = [];
  const stopA = store.subscribe(() => a.push(1));
  store.subscribe(() => b.push(1));
  store.setSearch("x");
  stopA();
  store.setSearch("y");
  assert.deepEqual([a.length, b.length], [1, 2]);
});

test("parseHash reads the route and the detour", () => {
  assert.deepEqual(parseHash("#route=bus-21&detour=5d0d22dfe7d86935"), {
    focus: "bus-21",
    selectedDetour: "5d0d22dfe7d86935",
  });
  assert.deepEqual(parseHash("route=rail-AIR"), { focus: "rail-AIR", selectedDetour: null });
});

test("parseHash gives nulls for empty, missing or orphaned values", () => {
  const none = { focus: null, selectedDetour: null };
  assert.deepEqual(parseHash(""), none);
  assert.deepEqual(parseHash("#"), none);
  assert.deepEqual(parseHash("#route="), none);
  assert.deepEqual(parseHash("#detour=abc"), none, "no detour without a route");
  assert.deepEqual(parseHash("#route=&detour=abc"), none);
  assert.deepEqual(parseHash("#route=bus-2&detour="), { focus: "bus-2", selectedDetour: null });
});

test("formatHash writes the route, then the detour; '' on the overview", () => {
  assert.equal(formatHash({ focus: null, selectedDetour: null }), "");
  assert.equal(formatHash({ focus: "bus-21", selectedDetour: null }), "#route=bus-21");
  assert.equal(
    formatHash({ focus: "bus-21", selectedDetour: "5d0d22dfe7d86935" }),
    "#route=bus-21&detour=5d0d22dfe7d86935",
  );
});

test("formatHash and parseHash round-trip values that need encoding", () => {
  const value = { focus: "bus-a&b=c #1", selectedDetour: "x+y/z" };
  assert.deepEqual(parseHash(formatHash(value)), value);
});

test("historyStep: a new entry only when a route opens from the overview", () => {
  assert.equal(historyStep(null, "bus-21"), "push");
  assert.equal(historyStep("bus-21", "bus-2"), "replace");
  assert.equal(historyStep("bus-21", null), "replace");
  assert.equal(historyStep("bus-21", "bus-21"), "replace");
  assert.equal(historyStep(null, null), "replace");
});

test("toggledDetour: a click selects; the selected one again unselects", () => {
  // source_keys as in routes/<key>.json (16 hex digits).
  const a = "5d0d22dfe7d86935";
  const b = "0c1e8f4ab2d37f60";
  assert.equal(toggledDetour(null, a), a);
  assert.equal(toggledDetour(b, a), a);
  assert.equal(toggledDetour(a, a), null);
});
