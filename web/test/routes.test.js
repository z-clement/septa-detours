// Tests for web/js/routes.js. Run: node --test web/test/*.test.js

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  clickChoices,
  detouredKeys,
  detouredNow,
  detouredRoutes,
  groupByMode,
  routesBounds,
  searchRoutes,
  timingCounts,
  MARKER_MERGE_M,
  routeMarkers,
  visibleRoutes,
  withRouteLabels,
} from "../js/routes.js";

/** A routes.json entry with just the fields routes.js reads. */
function route(key, total, placed, bounds) {
  return { key, detours: { total, placed }, bounds };
}

// Real-looking bounds ([west, south], [east, north]); every edge distinct
// so a min/max or lon/lat swap shows.
const BUS_2 = route("bus-2", 7, 7, [
  [-75.18186, 39.91357],
  [-75.15575, 40.02279],
]);
const BUS_21 = route("bus-21", 0, 0, [
  [-75.26, 39.94],
  [-75.14, 39.97],
]);
const BUS_49 = route("bus-49", 2, 0, [
  [-75.22, 39.92],
  [-75.13, 39.99],
]);
const MANN = route("bus-MANN", 1, 0, null);
const AIR = route("rail-AIR", 0, 0, [
  [-75.25, 39.87],
  [-75.16, 39.96],
]);

test("detouredKeys: any matched detour counts, placed or not; catalog order", () => {
  assert.deepEqual(detouredKeys([BUS_2, BUS_21, BUS_49, MANN, AIR]), [
    "bus-2",
    "bus-49",
    "bus-MANN",
  ]);
});

test("detouredRoutes: the routes themselves, same rule and order", () => {
  assert.deepEqual(detouredRoutes([BUS_2, BUS_21, BUS_49, MANN, AIR]), [BUS_2, BUS_49, MANN]);
});

test("detouredKeys: none", () => {
  assert.deepEqual(detouredKeys([BUS_21, AIR]), []);
  assert.deepEqual(detouredKeys([]), []);
});

test("routesBounds: one route is its own bounds", () => {
  assert.deepEqual(routesBounds([BUS_2]), BUS_2.bounds);
});

test("routesBounds: the box around several routes", () => {
  assert.deepEqual(routesBounds([BUS_2, BUS_21, AIR]), [
    [-75.26, 39.87],
    [-75.14, 40.02279],
  ]);
});

test("routesBounds: routes without bounds are skipped", () => {
  assert.deepEqual(routesBounds([MANN, BUS_49]), BUS_49.bounds);
});

test("routesBounds: no bounds at all is null", () => {
  assert.equal(routesBounds([MANN]), null);
  assert.equal(routesBounds([]), null);
});

// --- timingCounts, detouredNow ------------------------------------------------

// Route 2's real routes.json windows (snapshot 121123Z), in order. At NOW
// (Nov 25, 9 AM Philadelphia), 2 are active, 4 upcoming, 1 ended: all
// different, so a mixed-up count shows.
const ROUTE_2_WINDOWS = [
  ["2026-11-11T06:30:00-05:00", "2026-11-27T16:00:00-05:00"],
  ["2026-11-19T10:00:00-05:00", "2026-12-01T23:59:00-05:00"],
  ["2026-11-25T15:00:00-05:00", "2026-11-26T02:00:00-05:00"],
  ["2026-11-25T15:00:00-05:00", "2026-11-26T02:00:00-05:00"],
  ["2026-11-26T02:00:00-05:00", "2026-11-26T22:00:00-05:00"],
  ["2026-11-26T02:00:00-05:00", "2026-11-26T22:00:00-05:00"],
  ["2026-11-24T19:33:00-05:00", "2026-11-25T08:00:00-05:00"],
];
const NOW = new Date("2026-11-25T14:00:00Z");
const ACTIVE = ROUTE_2_WINDOWS[0];
const UPCOMING = ROUTE_2_WINDOWS[2];
const ENDED = ROUTE_2_WINDOWS[6];
const UNKNOWN = [null, "2026-11-27T16:00:00-05:00"];

/** A routes.json entry with just its key and detour windows. */
function windowed(key, windows) {
  return { key, detours: { total: windows.length, placed: 0, windows } };
}

test("timingCounts: route 2's real windows", () => {
  assert.deepEqual(timingCounts(windowed("bus-2", ROUTE_2_WINDOWS), NOW), {
    active: 2,
    resting: 0,
    upcoming: 4,
    ended: 1,
    unknown: 0,
  });
});

test("timingCounts: a missing time counts as unknown", () => {
  assert.deepEqual(timingCounts(windowed("bus-9", [UNKNOWN, ACTIVE, UNKNOWN]), NOW), {
    active: 1,
    resting: 0,
    upcoming: 0,
    ended: 0,
    unknown: 2,
  });
});

test("timingCounts: no detours is all zeros", () => {
  assert.deepEqual(timingCounts(windowed("bus-21", []), NOW), {
    active: 0,
    resting: 0,
    upcoming: 0,
    ended: 0,
    unknown: 0,
  });
});

test("timingCounts: depends on now", () => {
  // The snapshot's own time: the last window hadn't ended yet.
  const atSnapshot = new Date("2026-11-25T12:11:23Z");
  assert.equal(timingCounts(windowed("bus-2", ROUTE_2_WINDOWS), atSnapshot).active, 3);
});

test("detouredNow: catalog order, not by count, inactive left out", () => {
  // Catalog order (numbers by value, not as text: 108 after 64), with the
  // most active route last, so a sort by count shows.
  const bus2 = windowed("bus-2", ROUTE_2_WINDOWS); // 2 active
  const bus19 = windowed("bus-19", [UPCOMING, ENDED, UNKNOWN]); // none active
  const bus21 = windowed("bus-21", []);
  const bus64 = windowed("bus-64", [ACTIVE, UPCOMING]); // 1 active
  const bus108 = windowed("bus-108", [ENDED, ACTIVE]); // 1 active
  const rail = windowed("rail-AIR", [ACTIVE, ACTIVE, ACTIVE]); // 3 active
  assert.deepEqual(detouredNow([bus2, bus19, bus21, bus64, bus108, rail], NOW), [
    { route: bus2, active: 2 },
    { route: bus64, active: 1 },
    { route: bus108, active: 1 },
    { route: rail, active: 3 },
  ]);
});

test("detouredNow: nothing active is empty", () => {
  assert.deepEqual(detouredNow([windowed("bus-19", [UPCOMING, ENDED])], NOW), []);
  assert.deepEqual(detouredNow([], NOW), []);
});

// --- groupByMode ------------------------------------------------------------

/** A routes.json entry with just its key and mode. */
function moded(key, mode) {
  return { key, mode };
}

// Real keys, in routes.json order (metro, trolley, trackless, bus, rail);
// unequal group sizes so a mixed-up group shows.
const L1 = moded("bus-L1", "metro");
const B1 = moded("bus-B1", "metro");
const T1 = moded("bus-T1", "trolley");
const TRACKLESS_59 = moded("bus-59", "trackless");
const BUS_2_MODED = moded("bus-2", "bus");
const BUS_21_MODED = moded("bus-21", "bus");
const BUS_K = moded("bus-K", "bus");
const AIR_MODED = moded("rail-AIR", "rail");

test("groupByMode: groups in catalog order, routes in catalog order", () => {
  const routes = [B1, L1, T1, TRACKLESS_59, BUS_2_MODED, BUS_21_MODED, BUS_K, AIR_MODED];
  assert.deepEqual(groupByMode(routes), [
    { mode: "metro", routes: [B1, L1] },
    { mode: "trolley", routes: [T1] },
    { mode: "trackless", routes: [TRACKLESS_59] },
    { mode: "bus", routes: [BUS_2_MODED, BUS_21_MODED, BUS_K] },
    { mode: "rail", routes: [AIR_MODED] },
  ]);
});

test("groupByMode: the order comes from the routes, not a fixed mode list", () => {
  assert.deepEqual(groupByMode([AIR_MODED, BUS_K, B1]), [
    { mode: "rail", routes: [AIR_MODED] },
    { mode: "bus", routes: [BUS_K] },
    { mode: "metro", routes: [B1] },
  ]);
});

test("groupByMode: only modes with routes get a group", () => {
  assert.deepEqual(groupByMode([BUS_2_MODED, AIR_MODED]), [
    { mode: "bus", routes: [BUS_2_MODED] },
    { mode: "rail", routes: [AIR_MODED] },
  ]);
  assert.deepEqual(groupByMode([]), []);
});

test("groupByMode: a mode in two runs is one group, at its first place", () => {
  assert.deepEqual(groupByMode([BUS_2_MODED, AIR_MODED, BUS_K]), [
    { mode: "bus", routes: [BUS_2_MODED, BUS_K] },
    { mode: "rail", routes: [AIR_MODED] },
  ]);
});

test("groupByMode: keeps the route objects themselves", () => {
  const [group] = groupByMode([BUS_K]);
  assert.equal(group.routes[0], BUS_K);
});

const CATALOG_MODES = ["metro", "trolley", "trackless", "bus", "rail"];

test("groupByMode: a mode order puts the groups in it, routes keep their order", () => {
  // Ranked search results ("k" puts K first): groups still in catalog
  // order, but K stays first among the buses.
  assert.deepEqual(groupByMode([BUS_K, L1, BUS_2_MODED, AIR_MODED, T1], CATALOG_MODES), [
    { mode: "metro", routes: [L1] },
    { mode: "trolley", routes: [T1] },
    { mode: "bus", routes: [BUS_K, BUS_2_MODED] },
    { mode: "rail", routes: [AIR_MODED] },
  ]);
});

test("groupByMode: modes in the order without routes get no group", () => {
  assert.deepEqual(groupByMode([BUS_K], CATALOG_MODES), [{ mode: "bus", routes: [BUS_K] }]);
  assert.deepEqual(groupByMode([], CATALOG_MODES), []);
});

test("groupByMode: a mode missing from the order comes after, by first route", () => {
  const ferry = moded("bus-FERRY", "ferry");
  const tram = moded("bus-TRAM", "tram");
  assert.deepEqual(groupByMode([tram, BUS_K, ferry, L1], ["metro", "bus"]), [
    { mode: "metro", routes: [L1] },
    { mode: "bus", routes: [BUS_K] },
    { mode: "tram", routes: [tram] },
    { mode: "ferry", routes: [ferry] },
  ]);
});

// --- searchRoutes -----------------------------------------------------------

/** A routes.json entry with just its key and names. */
function named(key, shortName, longName) {
  return { key, short_name: shortName, long_name: longName };
}

// Real names, in routes.json order.
const N_L1 = named("bus-L1", "L1", "Market-Frankford Line All Stops");
const N_2 = named("bus-2", "2", "20-Johnston to Pulaski-Hunting Park");
const N_5 = named("bus-5", "5", "2nd-Market to Frankford Transit Ctr");
const N_12 = named("bus-12", "12", "Columbus-Dock to 50th-Woodland");
const N_21 = named("bus-21", "21", "Columbus-Dock to 69th St TC");
const N_204 = named("bus-204", "204", "Eagleview to Paoli Train Station");
const N_B1_OWL = named("bus-B1_OWL", "B1 OWL", "Midnight-5am Service (Bus) for B1");
const N_K = named("bus-K", "K", "Ridge-Midvale to Arrott Transit Ctr");
const N_L1_OWL = named("bus-L1_OWL", "L1 OWL", "Midnight-5am Service (Bus) for L1");
const N_AIR = named("rail-AIR", "AIR", "Airport Line");
const NAMED = [N_L1, N_2, N_5, N_12, N_21, N_204, N_B1_OWL, N_K, N_L1_OWL, N_AIR];

test("searchRoutes: a number matches route numbers from the start", () => {
  // Not 12 (a 2 inside), not 5 ("2nd-Market": a long name starting with 2).
  assert.deepEqual(searchRoutes(NAMED, "2"), [N_2, N_21, N_204]);
  assert.deepEqual(searchRoutes(NAMED, "20"), [N_204]);
});

test("searchRoutes: a number never matches inside a long name", () => {
  // "69th St TC" and "50th-Woodland" are street numbers, not routes.
  assert.deepEqual(searchRoutes(NAMED, "69"), []);
  assert.deepEqual(searchRoutes(NAMED, "50"), []);
});

test("searchRoutes: text matches anywhere in either name", () => {
  assert.deepEqual(searchRoutes(NAMED, "owl"), [N_B1_OWL, N_L1_OWL]); // short name
  assert.deepEqual(searchRoutes(NAMED, "columbus"), [N_12, N_21]); // long name start
  assert.deepEqual(searchRoutes(NAMED, "transit"), [N_5, N_K]); // long name middle
  assert.deepEqual(searchRoutes(NAMED, "air"), [N_AIR]); // both names
});

test("searchRoutes: letters and digits together are text, matched anywhere", () => {
  // L1 itself, and the owl bus whose long name ends "for L1".
  assert.deepEqual(searchRoutes(NAMED, "L1"), [N_L1, N_L1_OWL]);
  // "5am" is text, so it matches inside "Midnight-5am".
  assert.deepEqual(searchRoutes(NAMED, "5am"), [N_B1_OWL, N_L1_OWL]);
});

test("searchRoutes: case and surrounding spaces are ignored", () => {
  assert.deepEqual(searchRoutes(NAMED, "  AiRpOrT "), [N_AIR]);
  assert.deepEqual(searchRoutes(NAMED, " 2 "), [N_2, N_21, N_204]);
  assert.deepEqual(searchRoutes(NAMED, "l1 owl"), [N_L1_OWL]);
});

test("searchRoutes: a blank query keeps every route, in a new list", () => {
  for (const query of ["", "   "]) {
    const result = searchRoutes(NAMED, query);
    assert.deepEqual(result, NAMED);
    assert.notEqual(result, NAMED); // the caller may sort it; NAMED stays put
  }
});

test("searchRoutes: no match is empty", () => {
  assert.deepEqual(searchRoutes(NAMED, "ferry"), []);
  assert.deepEqual(searchRoutes([], "2"), []);
});

test("searchRoutes: a route with no long name matches on its short name only", () => {
  const noLong = named("bus-X9", "X9", null);
  assert.deepEqual(searchRoutes([noLong, N_K], "x9"), [noLong]);
  assert.deepEqual(searchRoutes([noLong, N_K], "null"), []); // not the text "null"
});

test("searchRoutes: a short name starting with the text comes first", () => {
  // Route K, then every "k" inside a name (Frankford, Hunting Park, Dock).
  assert.deepEqual(searchRoutes(NAMED, "k"), [N_K, N_L1, N_2, N_5, N_12, N_21]);
});

test("searchRoutes: both parts keep catalog order", () => {
  // Starting with "l": L1, L1 OWL. Then the rest with an "l" anywhere
  // (Pulaski, Columbus, Paoli, owl, Midvale, Line), in catalog order.
  assert.deepEqual(searchRoutes(NAMED, "l"), [
    N_L1,
    N_L1_OWL,
    N_2,
    N_12,
    N_21,
    N_204,
    N_B1_OWL,
    N_K,
    N_AIR,
  ]);
});

/** A routes.json entry with its key, names and mode. */
function full(key, shortName, longName, mode) {
  return { key, short_name: shortName, long_name: longName, mode };
}

// Real names and modes, in routes.json order.
const F_L1 = full("bus-L1", "L1", "Market-Frankford Line All Stops", "metro");
const F_T1 = full("bus-T1", "T1", "13th St to 63rd-Malvern/Overbrook", "trolley");
const F_59 = full("bus-59", "59", "Castor-Bustleton to Arrott TC", "trackless");
const F_2 = full("bus-2", "2", "20-Johnston to Pulaski-Hunting Park", "bus");
const F_5 = full("bus-5", "5", "2nd-Market to Frankford Transit Ctr", "bus");
const F_23 = full("bus-23", "23", "11th Market to Chestnut Hill", "bus");
const F_AIR = full("rail-AIR", "AIR", "Airport Line", "rail");
const FULL = [F_L1, F_T1, F_59, F_2, F_5, F_23, F_AIR];
const ALL_MODES = new Set(["metro", "trolley", "trackless", "bus", "rail"]);

test("visibleRoutes: a route must match the search and have its mode on", () => {
  assert.deepEqual(visibleRoutes(FULL, "market", new Set(["bus"])), [F_5, F_23]);
  assert.deepEqual(visibleRoutes(FULL, "market", new Set(["metro", "bus"])), [F_L1, F_5, F_23]);
});

test("visibleRoutes: blank search keeps the modes that are on, catalog order", () => {
  // The Set's own order doesn't matter: rail is listed first here.
  assert.deepEqual(visibleRoutes(FULL, "", new Set(["rail", "trolley"])), [F_T1, F_AIR]);
});

test("visibleRoutes: every mode on and a blank search is the whole catalog", () => {
  assert.deepEqual(visibleRoutes(FULL, "  ", ALL_MODES), FULL);
});

test("visibleRoutes: no modes on lists nothing", () => {
  assert.deepEqual(visibleRoutes(FULL, "", new Set()), []);
  assert.deepEqual(visibleRoutes(FULL, "market", new Set()), []);
});

test("visibleRoutes: a mode on but nothing of it matching lists nothing of it", () => {
  assert.deepEqual(visibleRoutes(FULL, "market", new Set(["rail", "trackless"])), []);
});

// --- clickChoices -------------------------------------------------------------

/** A clicked feature with just the properties clickChoices reads. */
function hit(key, sourceKey) {
  return { properties: sourceKey === undefined ? { key } : { key, source_key: sourceKey } };
}

test("clickChoices: nothing under the click, no choices", () => {
  assert.deepEqual(clickChoices([], []), []);
});

test("clickChoices: lines give one choice per route, first seen first", () => {
  // A route's directions and shapes overlap, so its key repeats.
  const lines = [hit("bus-21"), hit("bus-42"), hit("bus-21"), hit("bus-9"), hit("bus-42")];
  assert.deepEqual(clickChoices([], lines), [
    { key: "bus-21", detour: null },
    { key: "bus-42", detour: null },
    { key: "bus-9", detour: null },
  ]);
});

test("clickChoices: dots give one choice per detour, and lines don't count", () => {
  const dots = [hit("bus-2", "5d0d22dfe7d86935"), hit("bus-2", "c1"), hit("bus-49", "c2")];
  assert.deepEqual(clickChoices(dots, [hit("bus-21")]), [
    { key: "bus-2", detour: "5d0d22dfe7d86935" },
    { key: "bus-2", detour: "c1" },
    { key: "bus-49", detour: "c2" },
  ]);
});

test("clickChoices: direction twins (same source_key, same dot) are one choice", () => {
  // Route L1 OWL's real EB/WB stop closures at 5th & Market.
  const twin = () => hit("bus-L1_OWL", "a08563ebaa011c5d");
  assert.deepEqual(clickChoices([twin(), twin()], []), [
    { key: "bus-L1_OWL", detour: "a08563ebaa011c5d" },
  ]);
});

test("clickChoices: the same source_key on two routes is two choices", () => {
  const dots = [hit("bus-2", "abc"), hit("bus-21", "abc")];
  assert.deepEqual(
    clickChoices(dots, []).map((c) => c.key),
    ["bus-2", "bus-21"],
  );
});

// --- withRouteLabels --------------------------------------------------------

/** A start dot as starts.geojson has it. */
function startDot(key, sourceKey) {
  return {
    type: "Feature",
    geometry: { type: "Point", coordinates: [-75.1716, 39.9385] },
    properties: { key, source_key: sourceKey, color: "#1A1818", start: null, end: null },
  };
}

test("withRouteLabels: each dot gets its route's short name", () => {
  const routes = [
    { key: "bus-49", short_name: "49" },
    { key: "bus-L1_OWL", short_name: "L1 OWL" },
  ];
  const starts = {
    type: "FeatureCollection",
    features: [startDot("bus-L1_OWL", "a"), startDot("bus-49", "b"), startDot("bus-49", "c")],
  };
  const labelled = withRouteLabels(starts, routes);
  assert.deepEqual(
    labelled.features.map((f) => [f.properties.source_key, f.properties.label]),
    [
      ["a", "L1 OWL"],
      ["b", "49"],
      ["c", "49"],
    ],
  );
  // Everything else is kept.
  assert.deepEqual(labelled.features[1], {
    ...startDot("bus-49", "b"),
    properties: { ...startDot("bus-49", "b").properties, label: "49" },
  });
  assert.equal(labelled.type, "FeatureCollection");
});

test("withRouteLabels: an unknown route is labelled with its key", () => {
  const starts = { type: "FeatureCollection", features: [startDot("bus-99", "a")] };
  assert.equal(withRouteLabels(starts, []).features[0].properties.label, "bus-99");
});

test("withRouteLabels: the input isn't changed", () => {
  const starts = { type: "FeatureCollection", features: [startDot("bus-49", "a")] };
  const before = structuredClone(starts);
  withRouteLabels(starts, [{ key: "bus-49", short_name: "49" }]);
  assert.deepEqual(starts, before);
});

test("timingCounts: off-hours detours count as resting, not active", () => {
  // NOW is 9:00 on a Wednesday in Philadelphia: a weekday 7-4 detour runs,
  // an evening one rests.
  const weekdays = { days: [0, 1, 2, 3, 4], start: "07:00", end: "16:00" };
  const evenings = { days: [0, 1, 2, 3, 4], start: "19:00", end: "23:00" };
  const windows = [
    [...ACTIVE, weekdays],
    [...ACTIVE, evenings],
    [...UNKNOWN, evenings],
    [...UPCOMING, evenings], // not yet in its dates: upcoming, whatever the hour
  ];
  assert.deepEqual(timingCounts(windowed("bus-79", windows), NOW), {
    active: 1,
    resting: 2,
    upcoming: 1,
    ended: 0,
    unknown: 0,
  });
  assert.deepEqual(detouredNow([windowed("bus-79", windows)], NOW), [
    { route: windowed("bus-79", windows), active: 1 },
  ]);
});

// --- routeMarkers ------------------------------------------------------------

/** A start dot at [lon, lat]. */
function dotAt(key, sourceKey, lon, lat) {
  return {
    type: "Feature",
    geometry: { type: "Point", coordinates: [lon, lat] },
    properties: { key, source_key: sourceKey, color: null, start: null, end: null },
  };
}

const MARKER_ROUTES = [
  { key: "bus-19", short_name: "19" },
  { key: "bus-31", short_name: "31" },
];
// 0.001 deg of latitude is ~111 m.
const LAT0 = 40.06;

test("routeMarkers: a route's detours close together share one marker", () => {
  // Route 19's NB and SB at one corner (~111 m apart), and one 3.3 km away.
  const dots = [
    dotAt("bus-19", "nb", -75.07, LAT0),
    dotAt("bus-19", "sb", -75.07, LAT0 + 0.001),
    dotAt("bus-19", "far", -75.07, LAT0 + 0.03),
  ];
  const markers = routeMarkers(dots, new Set(["nb", "sb", "far"]), MARKER_ROUTES);
  assert.deepEqual(
    markers.features.map((f) => [f.geometry.coordinates, f.properties]),
    [
      [[-75.07, LAT0], { key: "bus-19", source_key: "nb", label: "19", count: 2 }],
      [[-75.07, LAT0 + 0.03], { key: "bus-19", source_key: "far", label: "19", count: 1 }],
    ],
  );
  assert.equal(markers.type, "FeatureCollection");
});

test("routeMarkers: different routes never merge", () => {
  const dots = [dotAt("bus-19", "a", -75.07, LAT0), dotAt("bus-31", "b", -75.07, LAT0)];
  const labels = routeMarkers(dots, new Set(["a", "b"]), MARKER_ROUTES).features.map(
    (f) => f.properties.label,
  );
  assert.deepEqual(labels, ["19", "31"]);
});

test("routeMarkers: only detours in effect", () => {
  const dots = [dotAt("bus-19", "a", -75.07, LAT0), dotAt("bus-19", "b", -75.07, LAT0)];
  const markers = routeMarkers(dots, new Set(["b"]), MARKER_ROUTES);
  assert.deepEqual(
    markers.features.map((f) => [f.properties.source_key, f.properties.count]),
    [["b", 1]],
  );
  assert.deepEqual(routeMarkers(dots, new Set(), MARKER_ROUTES).features, []);
});

test("routeMarkers: stop closures get no marker", () => {
  const closure = dotAt("bus-19", "closed", -75.07, LAT0);
  closure.properties.kind = "stop_closure";
  const detour = dotAt("bus-19", "a", -75.07, LAT0 + 0.03);
  detour.properties.kind = "detour";
  const keys = new Set(["closed", "a"]);
  assert.deepEqual(
    routeMarkers([closure, detour], keys, MARKER_ROUTES).features.map(
      (f) => f.properties.source_key,
    ),
    ["a"],
  );
  // Alone, a closure makes no marker (and joins none: its detour's count is 1).
  assert.deepEqual(routeMarkers([closure], keys, MARKER_ROUTES).features, []);
  const near = dotAt("bus-19", "b", -75.07, LAT0);
  assert.deepEqual(
    routeMarkers([near, closure], new Set(["b", "closed"]), MARKER_ROUTES).features.map(
      (f) => f.properties.count,
    ),
    [1],
  );
});

test("routeMarkers: the merge distance, measured in metres from the marker", () => {
  assert.equal(MARKER_MERGE_M, 800);
  // ~778 m north merges, ~834 m doesn't; 0.0093 deg east merges: ~792 m
  // with longitude scaled by the latitude, ~1034 m if it weren't.
  const at = (dLon, dLat) => [
    dotAt("bus-19", "a", -75.07, LAT0),
    dotAt("bus-19", "b", -75.07 + dLon, LAT0 + dLat),
  ];
  const count = (dots) => routeMarkers(dots, new Set(["a", "b"]), MARKER_ROUTES).features.length;
  assert.equal(count(at(0, 0.007)), 1);
  assert.equal(count(at(0, 0.0075)), 2);
  assert.equal(count(at(0.0093, 0)), 1);
  // Diagonal: ~511 m east, ~445 m north is ~677 m apart (straight line).
  assert.equal(count(at(0.006, 0.004)), 1);
  // A custom distance.
  assert.equal(
    routeMarkers(at(0, 0.001), new Set(["a", "b"]), MARKER_ROUTES, 50).features.length,
    2,
  );
});

test("routeMarkers: an unknown route is labelled with its key", () => {
  const dots = [dotAt("bus-99", "a", -75.07, LAT0)];
  assert.equal(routeMarkers(dots, new Set(["a"]), []).features[0].properties.label, "bus-99");
});
