// Tests for web/js/geo.js. Run: node --test web/test/*.test.js

import assert from "node:assert/strict";
import { test } from "node:test";

import { EARTH_RADIUS_M, METRES_PER_MILE, distanceToLineM, metresBetween } from "../js/geo.js";

// City Hall. Expected distances are geo.py's on the same coordinates.
const CITY_HALL = { lon: -75.1636, lat: 39.9524 };
const WEST = [[-75.17, 39.95], [-75.17, 39.956]]; // 545.534 m
const NEAR_WEST = [[-75.166, 39.948], [-75.166, 39.957]]; // 204.575 m
const EAST = [[-75.145, 39.94], [-75.145, 39.965]]; // 1585.459 m
const FAR_EAST = [[-75.143, 39.94], [-75.143, 39.965]]; // 1755.938 m
const ONE_POINT = [[-75.1636, 39.956]]; // 400.302 m
const PAST_THE_END = [[-75.15, 39.96], [-75.14, 39.97]]; // 1434.590 m

test("the constants are geo.py's and an international mile", () => {
  assert.equal(EARTH_RADIUS_M, 6_371_008.8);
  assert.equal(METRES_PER_MILE, 1609.344);
});

test("metresBetween: matches geo.py to the millimetre", () => {
  const from = [CITY_HALL.lon, CITY_HALL.lat];
  const cases = [
    [[-75.1716, 39.9385], 1689.3849869586682], // 17th & Washington
    [[-75.0636, 40.0524], 14006.973910976583], // 0.1 deg each way: the mean latitude
    [[-75.1636, 39.9604], 889.5606418685603], // due north
    [[-75.1536, 39.9524], 852.397235296272], // due east: shorter, scaled by latitude
  ];
  for (const [to, metres] of cases) {
    assert.ok(Math.abs(metresBetween(from, to) - metres) < 0.001, `${to}: ${metres}`);
  }
});

test("metresBetween: zero for one point, the same both ways", () => {
  const a = [CITY_HALL.lon, CITY_HALL.lat];
  const b = [-75.1606, 39.9504];
  assert.equal(metresBetween(a, a), 0);
  assert.equal(metresBetween(a, b), metresBetween(b, a));
});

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
