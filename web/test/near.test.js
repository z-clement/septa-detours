// Tests for web/js/near.js. Run: node --test web/test/*.test.js

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  NEAR_MAX_M,
  autoLocateOutcome,
  distanceToLineM,
  mayAskForLocation,
  nearbyRows,
  routesNear,
} from "../js/near.js";

// City Hall. Expected distances are geo.py's distance_to_line_m on the
// same coordinates (the pipeline's method, which near.js follows).
const CITY_HALL = { lon: -75.1636, lat: 39.9524 };
const WEST = [[-75.17, 39.95], [-75.17, 39.956]]; // 545.534 m
const NEAR_WEST = [[-75.166, 39.948], [-75.166, 39.957]]; // 204.575 m
const EAST = [[-75.145, 39.94], [-75.145, 39.965]]; // 1585.459 m
const FAR_EAST = [[-75.143, 39.94], [-75.143, 39.965]]; // 1755.938 m
const ONE_POINT = [[-75.1636, 39.956]]; // 400.302 m
const PAST_THE_END = [[-75.15, 39.96], [-75.14, 39.97]]; // 1434.590 m

/** A network.geojson of `[key, line]` pairs, in that order. */
function network(lines) {
  return {
    type: "FeatureCollection",
    features: lines.map(([key, coordinates]) => ({
      type: "Feature",
      properties: { key },
      geometry: { type: "LineString", coordinates },
    })),
  };
}

test("distanceToLineM: matches geo.py to the millimetre", () => {
  const cases = [
    [WEST, 545.5342305892749],
    [NEAR_WEST, 204.57533647052384],
    [EAST, 1585.4588576507995],
    [FAR_EAST, 1755.9383047095694],
    [ONE_POINT, 400.30228884136574],
    [PAST_THE_END, 1434.5901579873528], // nearest is the first vertex
  ];
  for (const [line, metres] of cases) {
    assert.ok(Math.abs(distanceToLineM(CITY_HALL, line) - metres) < 0.001, `${line}: ${metres}`);
  }
});

test("distanceToLineM: the nearest segment, not the nearest vertex", () => {
  // A long line passing 204 m west, its vertices far north and south.
  const long = [[-75.166, 39.9], [-75.166, 40.0]];
  assert.ok(Math.abs(distanceToLineM(CITY_HALL, long) - 204.575) < 0.01);
  // A bend: the second segment is the near one.
  const bend = [[-75.2, 39.9], [-75.166, 39.948], [-75.166, 39.957]];
  assert.ok(Math.abs(distanceToLineM(CITY_HALL, bend) - 204.575) < 0.01);
});

test("distanceToLineM: a repeated vertex is a zero-length segment, not NaN", () => {
  const line = [[-75.1636, 39.956], [-75.1636, 39.956]];
  assert.ok(Math.abs(distanceToLineM(CITY_HALL, line) - 400.302) < 0.001);
});

test("distanceToLineM: an empty line throws (a bug, not data)", () => {
  assert.throws(() => distanceToLineM(CITY_HALL, []), RangeError);
});

test("NEAR_MAX_M is a mile", () => {
  assert.equal(NEAR_MAX_M, 1609.344);
});

test("routesNear: within a mile, nearest first, by each route's nearest line", () => {
  const near = routesNear(
    network([
      ["bus-17", WEST],
      ["bus-2", EAST],
      ["bus-48", FAR_EAST], // past a mile
      ["bus-17", NEAR_WEST], // bus-17's other direction, nearer
      ["bus-4", ONE_POINT],
      ["bus-17", PAST_THE_END], // a third line, farther: doesn't replace
    ]),
    CITY_HALL,
  );
  assert.deepEqual(
    near.map(({ key, metres }) => [key, Math.round(metres)]),
    [
      ["bus-17", 205],
      ["bus-4", 400],
      ["bus-2", 1585],
    ],
  );
});

test("routesNear: another limit; exactly at it counts", () => {
  const lines = network([["bus-17", NEAR_WEST], ["bus-4", ONE_POINT]]);
  const at = distanceToLineM(CITY_HALL, ONE_POINT);
  assert.deepEqual(
    routesNear(lines, CITY_HALL, at).map(({ key }) => key),
    ["bus-17", "bus-4"],
  );
  assert.deepEqual(
    routesNear(lines, CITY_HALL, 300).map(({ key }) => key),
    ["bus-17"],
  );
});

test("routesNear: a tie goes by key, whatever the file's order", () => {
  // Identical lines: a binary-exact tie. "bus-10" sorts before "bus-9".
  const tie = (first, second) =>
    routesNear(network([[first, EAST], [second, EAST]]), CITY_HALL).map(({ key }) => key);
  assert.deepEqual(tie("bus-9", "bus-10"), ["bus-10", "bus-9"]);
  assert.deepEqual(tie("bus-10", "bus-9"), ["bus-10", "bus-9"]);
});

test("routesNear: nothing near, or no lines, is empty", () => {
  assert.deepEqual(routesNear(network([["bus-48", FAR_EAST]]), CITY_HALL), []);
  assert.deepEqual(routesNear(network([]), CITY_HALL), []);
});

test("nearbyRows: the shown routes only, in the near order", () => {
  const near = [
    { key: "bus-17", metres: 205 },
    { key: "trolley-T1", metres: 400 },
    { key: "bus-2", metres: 1585 },
  ];
  const bus2 = { key: "bus-2", mode: "bus" };
  const bus17 = { key: "bus-17", mode: "bus" };
  // Catalog order differs from near order; trolleys switched off.
  assert.deepEqual(nearbyRows(near, [bus2, bus17]), [
    { route: bus17, metres: 205 },
    { route: bus2, metres: 1585 },
  ]);
  assert.deepEqual(nearbyRows(near, []), []);
});

/** A `navigator.permissions` whose geolocation query answers `state`
 * (a PermissionStatus's states: "granted", "prompt", "denied"). */
function permissionsSaying(state) {
  const asked = [];
  return {
    asked,
    query: async (descriptor) => {
      asked.push(descriptor);
      return { state };
    },
  };
}

test("mayAskForLocation: asks unless geolocation is denied", async () => {
  for (const [state, expected] of [
    ["granted", true],
    ["prompt", true],
    ["denied", false],
  ]) {
    const permissions = permissionsSaying(state);
    assert.equal(await mayAskForLocation(permissions), expected, state);
    assert.deepEqual(permissions.asked, [{ name: "geolocation" }]);
  }
});

test("mayAskForLocation: no Permissions API, or a query that fails, asks", async () => {
  assert.equal(await mayAskForLocation(undefined), true);
  const rejecting = { query: async () => Promise.reject(new TypeError("not supported")) };
  assert.equal(await mayAskForLocation(rejecting), true);
  const throwing = {
    query: () => {
      throw new TypeError("not supported");
    },
  };
  assert.equal(await mayAskForLocation(throwing), true);
});

test("autoLocateOutcome: kept with a route near; moved only on the overview", () => {
  const near = routesNear(network([["bus-21", WEST], ["bus-42", EAST]]), CITY_HALL).length;
  assert.equal(near, 2);
  assert.deepEqual(autoLocateOutcome({ nearCount: near, focus: null }), {
    keep: true,
    move: true,
  });
  assert.deepEqual(autoLocateOutcome({ nearCount: near, focus: "bus-21" }), {
    keep: true,
    move: false,
  });
});

test("autoLocateOutcome: nothing near is neither kept nor moved", () => {
  // Pittsburgh: no SEPTA route within a mile.
  const pittsburgh = { lon: -79.9959, lat: 40.4406 };
  const near = routesNear(network([["bus-21", WEST]]), pittsburgh).length;
  assert.equal(near, 0);
  for (const focus of [null, "bus-21"]) {
    assert.deepEqual(autoLocateOutcome({ nearCount: near, focus }), {
      keep: false,
      move: false,
    });
  }
});
