// Tests for web/js/mapview.js's mapLoaded, against a stand-in for the map's
// events. Run from the repo root: node --test web/test/*.test.js

import assert from "node:assert/strict";
import { test } from "node:test";

import { mapLoaded } from "../js/mapview.js";

/** A stand-in for a MapLibre map's `on`, `once`, `off` and its events. */
function fakeMap() {
  const listeners = [];
  return {
    on(type, listener) {
      listeners.push({ type, listener, once: false });
    },
    once(type, listener) {
      listeners.push({ type, listener, once: true });
    },
    off(type, listener) {
      const at = listeners.findIndex((l) => l.type === type && l.listener === listener);
      if (at !== -1) {
        listeners.splice(at, 1);
      }
    },
    fire(type, fields = {}) {
      for (const entry of listeners.filter((l) => l.type === type)) {
        if (entry.once) {
          listeners.splice(listeners.indexOf(entry), 1);
        }
        entry.listener({ type, ...fields });
      }
    },
    listening(type) {
      return listeners.filter((l) => l.type === type).length;
    },
  };
}

/** Watch a promise: `state()` gives its state once pending callbacks have run. */
function watch(promise) {
  let current = "pending";
  promise.then(
    () => {
      current = "resolved";
    },
    (err) => {
      current = `rejected: ${err.message}`;
    },
  );
  return {
    state: async () => {
      await new Promise((resolve) => setImmediate(resolve));
      return current;
    },
  };
}

const TIMEOUT_MS = 30_000;
const STYLE_ERROR = new Error("AJAXError: Failed to fetch (0): https://tiles.openfreemap.org/styles/positron");
const TILE_ERROR = new Error("AJAXError: Failed to fetch (0): https://tiles.openfreemap.org/planet");

test("mapLoaded: resolves on load", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const map = fakeMap();
  const loaded = watch(mapLoaded(map, TIMEOUT_MS));
  map.fire("style.load");
  assert.equal(await loaded.state(), "pending");
  map.fire("load");
  assert.equal(await loaded.state(), "resolved");
});

test("mapLoaded: the style failing rejects with its error", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const map = fakeMap();
  const loaded = watch(mapLoaded(map, TIMEOUT_MS));
  map.fire("error", { error: STYLE_ERROR });
  assert.equal(await loaded.state(), `rejected: ${STYLE_ERROR.message}`);
  // MapLibre logs later errors itself only while nothing listens.
  assert.equal(map.listening("error"), 0);
});

test("mapLoaded: a tile or sprite failing after the style still loads", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const map = fakeMap();
  const loaded = watch(mapLoaded(map, TIMEOUT_MS));
  map.fire("style.load");
  assert.equal(map.listening("error"), 0);
  map.fire("error", { error: TILE_ERROR });
  map.fire("load");
  assert.equal(await loaded.state(), "resolved");
});

test("mapLoaded: no style in time rejects", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const map = fakeMap();
  const loaded = watch(mapLoaded(map, TIMEOUT_MS));
  t.mock.timers.tick(TIMEOUT_MS - 1);
  assert.equal(await loaded.state(), "pending");
  t.mock.timers.tick(1);
  assert.equal(await loaded.state(), "rejected: The basemap's style didn't load in 30000 ms");
  assert.equal(map.listening("error"), 0);
});

test("mapLoaded: the style in time leaves the rest of the load untimed", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const map = fakeMap();
  const loaded = watch(mapLoaded(map, TIMEOUT_MS));
  t.mock.timers.tick(TIMEOUT_MS - 1);
  map.fire("style.load");
  t.mock.timers.tick(TIMEOUT_MS);
  assert.equal(await loaded.state(), "pending");
  map.fire("load");
  assert.equal(await loaded.state(), "resolved");
});

test("mapLoaded: an error after the timeout changes nothing", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const map = fakeMap();
  const loaded = watch(mapLoaded(map, TIMEOUT_MS));
  t.mock.timers.tick(TIMEOUT_MS);
  map.fire("error", { error: STYLE_ERROR });
  assert.equal(await loaded.state(), "rejected: The basemap's style didn't load in 30000 ms");
});
