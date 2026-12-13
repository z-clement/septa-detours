// Detour logic: whether a detour is in effect.
//
// PURE: no DOM, no `maplibregl`, no fetch, so `node --test` can run it.

import { SEPTA_TIME_ZONE } from "./format.js";

/**
 * Whether a detour is in effect at `now`, by its overall start and end.
 *
 * "active" from `start` to `end` inclusive, "upcoming" before, "ended"
 * after. "unknown" when a time is missing (`null` from plain JSON,
 * `undefined` from a clicked feature), when `end` is before `start` (bad
 * data: "upcoming" and "ended" could both be wrong), or when a time
 * doesn't parse. Daily hours aren't considered: `detourState` adds them.
 *
 * @param {string | null | undefined} start ISO 8601 with an offset
 * @param {string | null | undefined} end ISO 8601 with an offset
 * @param {Date} now
 * @returns {"active" | "upcoming" | "ended" | "unknown"}
 * @throws {TypeError} `now` isn't a valid Date (a bug, not bad data)
 */
export function detourTiming(start, end, now) {
  if (!(now instanceof Date) || Number.isNaN(now.getTime())) {
    throw new TypeError(`now must be a valid Date, got ${now}`);
  }
  // Date.parse gives NaN for null, undefined and unparseable text alike.
  // (Not `new Date(null)`: that's Jan 1, 1970, a real-looking time.)
  const startMs = Date.parse(start);
  const endMs = Date.parse(end);
  if (Number.isNaN(startMs) || Number.isNaN(endMs) || endMs < startMs) {
    return "unknown";
  }
  const nowMs = now.getTime();
  if (nowMs < startMs) {
    return "upcoming";
  }
  if (nowMs > endMs) {
    return "ended";
  }
  return "active";
}

const WEEKDAY_INDEX = Object.freeze({ Mon: 0, Tue: 1, Wed: 2, Thu: 3, Fri: 4, Sat: 5, Sun: 6 });

let localClockFormat = null;

/** The formatter behind `localClock`, made on first use (so a test's TZ
 * change, made after imports, applies to it as it would to a page's). */
function clockFormat() {
  localClockFormat ??= new Intl.DateTimeFormat("en-US", {
    timeZone: SEPTA_TIME_ZONE,
    weekday: "short",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
  return localClockFormat;
}

/**
 * The weekday and time of day at `now` in SEPTA's time zone, whatever the
 * browser's own zone (daily hours are local times).
 *
 * @param {Date} now
 * @returns {{day: number, minutes: number}} `day`: Monday = 0;
 *   `minutes`: since local midnight
 */
export function localClock(now) {
  const parts = Object.fromEntries(
    clockFormat()
      .formatToParts(now)
      .map(({ type, value }) => [type, value]),
  );
  return {
    day: WEEKDAY_INDEX[parts.weekday],
    minutes: Number(parts.hour) * 60 + Number(parts.minute),
  };
}

/** "07:30" -> 450. */
function minutesOf(hhmm) {
  const [hours, minutes] = hhmm.split(":").map(Number);
  return hours * 60 + minutes;
}

/**
 * Whether `now` is inside a detour's daily hours (contract `hours`).
 *
 * From `start` (inclusive) to `end` (exclusive), on its `days`. An `end`
 * before `start` is overnight: the evening part counts on its `days`, the
 * morning part on the day after each.
 *
 * @param {{days: number[], start: string, end: string} | null} hours
 *   null: all day (true)
 * @param {Date} now
 * @returns {boolean}
 */
export function inHours(hours, now) {
  if (hours === null) {
    return true;
  }
  const { day, minutes } = localClock(now);
  const start = minutesOf(hours.start);
  const end = minutesOf(hours.end);
  if (start < end) {
    return hours.days.includes(day) && minutes >= start && minutes < end;
  }
  const yesterday = (day + 6) % 7;
  return (
    (hours.days.includes(day) && minutes >= start) ||
    (hours.days.includes(yesterday) && minutes < end)
  );
}

/**
 * A detour feature's daily hours, from its flat `hours_*` properties, in
 * the detour object's shape; null without hours.
 *
 * @param {object} properties
 * @returns {{days: number[], start: string, end: string} | null}
 */
export function hoursOf(properties) {
  if (properties.hours_days == null) {
    return null;
  }
  return {
    days: [...properties.hours_days].map(Number),
    start: properties.hours_start,
    end: properties.hours_end,
  };
}

/**
 * Whether the map draws a detour now: `detourTiming` "active", or
 * "unknown" (shown rather than hidden: a detour with odd dates may well
 * be running), and inside its daily hours if it has any (outside them
 * it's hidden like an upcoming one). Upcoming, ended and off-hours
 * detours stay in the route panel.
 *
 * @param {string | null | undefined} start
 * @param {string | null | undefined} end
 * @param {Date} now
 * @param {{days: number[], start: string, end: string} | null} [hours]
 * @returns {boolean}
 */
export function isInEffect(start, end, now, hours = null) {
  const state = detourState(start, end, hours, now);
  return state === "active" || state === "unknown";
}

/**
 * A detour's state at `now` for the page's lists and groups:
 * `detourTiming`'s, except that a detour within its dates (active, or
 * unknown) but outside its daily hours is "resting": not running now
 * (the map hides it, so "In effect" doesn't list it).
 *
 * @param {string | null | undefined} start
 * @param {string | null | undefined} end
 * @param {{days: number[], start: string, end: string} | null | undefined} hours
 *   null or missing: all day
 * @param {Date} now
 * @returns {"active" | "resting" | "upcoming" | "ended" | "unknown"}
 */
export function detourState(start, end, hours, now) {
  const timing = detourTiming(start, end, now);
  if ((timing === "active" || timing === "unknown") && !inHours(hours ?? null, now)) {
    return "resting";
  }
  return timing;
}

/**
 * The `source_key`s of the detour features in effect at `now`, for the
 * map's filters (starts, skipped, paths: each feature carries its
 * detour's `start`, `end` and `hours_*`).
 *
 * @param {object[]} features GeoJSON features (properties `source_key`,
 *   `start`, `end`)
 * @param {Date} now
 * @returns {Set<string>}
 */
export function inEffectKeys(features, now) {
  const keys = new Set();
  for (const { properties } of features) {
    if (isInEffect(properties.start, properties.end, now, hoursOf(properties))) {
      keys.add(properties.source_key);
    }
  }
  return keys;
}

/**
 * Whether two sets hold the same keys, in any order.
 *
 * @param {Set<string>} a
 * @param {Set<string>} b
 * @returns {boolean}
 */
export function sameKeys(a, b) {
  if (a.size !== b.size) {
    return false;
  }
  for (const key of a) {
    if (!b.has(key)) {
      return false;
    }
  }
  return true;
}

/**
 * Whether the map draws a stop closure: one in effect (`keys`), on a
 * route it draws (the focused route, or the saved ones). The map key
 * lists "Stop closed" only then.
 *
 * @param {object[]} features starts.geojson features (`key`,
 *   `source_key`, `kind`)
 * @param {Set<string>} keys `inEffectKeys`
 * @param {Set<string> | null} routes the routes drawn, or null for every
 *   route
 * @returns {boolean}
 */
export function showsClosure(features, keys, routes) {
  return features.some(
    ({ properties }) =>
      properties.kind === "stop_closure" &&
      keys.has(properties.source_key) &&
      (routes === null || routes.has(properties.key)),
  );
}

/** The route panel's group order: in effect first, ended last. */
export const TIMING_ORDER = Object.freeze(["active", "resting", "upcoming", "unknown", "ended"]);

/**
 * A route's detours grouped by `detourState`, for the route panel.
 *
 * Groups come in `TIMING_ORDER`; a group with no detours is left out.
 * Within a group, detours keep the order given (snapshot order).
 *
 * @param {object[]} detours detour objects (a route detail's `detours`)
 * @param {Date} now
 * @returns {{timing: string, detours: object[]}[]}
 */
export function groupByTiming(detours, now) {
  const groups = new Map(TIMING_ORDER.map((timing) => [timing, []]));
  for (const detour of detours) {
    groups.get(detourState(detour.start, detour.end, detour.hours, now)).push(detour);
  }
  return TIMING_ORDER.filter((timing) => groups.get(timing).length > 0).map((timing) => ({
    timing,
    detours: groups.get(timing),
  }));
}

/**
 * The focused route's rejoin points, for the map: where each detour in
 * effect gets back on its route.
 *
 * In effect = `isInEffect`, the same rule as the map's other layers.
 * Detours without a `rejoin_point` are left out. Feature properties:
 * `key` (the route), `source_key` (the detour: the map's feature id, as
 * for start dots), `color` (the route's, or null).
 *
 * @param {object} detail a route detail file (`key`, `detours`)
 * @param {string | null} color the route's color (routes.json)
 * @param {Date} now
 * @returns {{type: "FeatureCollection", features: object[]}}
 */
export function rejoinCollection(detail, color, now) {
  const features = [];
  for (const detour of detail.detours) {
    const point = detour.rejoin_point;
    if (point === null || !isInEffect(detour.start, detour.end, now, detour.hours)) {
      continue;
    }
    features.push({
      type: "Feature",
      geometry: { type: "Point", coordinates: [point.lon, point.lat] },
      properties: { key: detail.key, source_key: detour.source_key, color },
    });
  }
  return { type: "FeatureCollection", features };
}

/**
 * The focused route's stops, for the map: each stop once, though a stop
 * both directions call at is listed in each.
 *
 * In the order the directions list them (the first listing wins).
 * Feature properties: `key` (the route), `stop_id`, `name`, `wheelchair`
 * (`StopObject`'s), `color` (the route's, or null), `bypassed`
 * (`bypassedStops`).
 *
 * @param {object} detail a route detail file (`key`, `directions`,
 *   `detours`)
 * @param {string | null} color the route's color (routes.json)
 * @param {Date} now
 * @returns {{type: "FeatureCollection", features: object[]}}
 */
export function stopCollection(detail, color, now) {
  const bypassed = bypassedStops(detail, now);
  const seen = new Set();
  const features = [];
  for (const direction of detail.directions) {
    for (const stop of direction.stops) {
      if (seen.has(stop.stop_id)) {
        continue;
      }
      seen.add(stop.stop_id);
      features.push({
        type: "Feature",
        geometry: { type: "Point", coordinates: [stop.lon, stop.lat] },
        properties: {
          key: detail.key,
          stop_id: stop.stop_id,
          name: stop.name,
          wheelchair: stop.wheelchair,
          color,
          bypassed: bypassed.has(stop.stop_id),
        },
      });
    }
  }
  return { type: "FeatureCollection", features };
}

/**
 * The `stop_id`s the route's detours in effect take every bus past: each
 * direction that calls at the stop is bypassed there.
 *
 * A detour's `bypassed_stops` are its direction's (`direction_id`). With
 * no `direction_id` (shapes that disagree), they count only for a stop
 * one direction alone lists, which must be that one; a stop both
 * directions share stays served, since which one skips it is unknown.
 * In effect = `isInEffect`, as for the map's other layers.
 *
 * @param {object} detail a route detail file (`directions`, `detours`)
 * @param {Date} now
 * @returns {Set<string>}
 */
export function bypassedStops(detail, now) {
  // stop_id -> the directions that list it, and those bypassed there.
  const listedIn = new Map();
  for (const { direction_id: id, stops } of detail.directions) {
    for (const { stop_id: stopId } of stops) {
      listedIn.set(stopId, (listedIn.get(stopId) ?? new Set()).add(id));
    }
  }
  const bypassedIn = new Map();
  for (const detour of detail.detours) {
    if (
      detour.bypassed_stops == null ||
      !isInEffect(detour.start, detour.end, now, detour.hours)
    ) {
      continue;
    }
    for (const stopId of detour.bypassed_stops) {
      const listed = listedIn.get(stopId);
      if (listed === undefined) {
        continue;
      }
      const id = detour.direction_id ?? (listed.size === 1 ? [...listed][0] : null);
      if (id !== null) {
        bypassedIn.set(stopId, (bypassedIn.get(stopId) ?? new Set()).add(id));
      }
    }
  }
  const stops = new Set();
  for (const [stopId, listed] of listedIn) {
    const skipped = bypassedIn.get(stopId);
    if (skipped !== undefined && [...listed].every((id) => skipped.has(id))) {
      stops.add(stopId);
    }
  }
  return stops;
}

/**
 * The box around some detours' drawn geometry: start and rejoin points,
 * skipped stretches, paths. For the camera: a focused route's detours in
 * effect, or one selected detour.
 *
 * @param {object[]} detours detour objects (route detail)
 * @returns {[[number, number], [number, number]] | null}
 *   `[[west, south], [east, north]]` as fitBounds takes; null when none
 *   has any geometry (unplaced detours only, or none)
 */
export function detourBounds(detours) {
  let west = Infinity;
  let south = Infinity;
  let east = -Infinity;
  let north = -Infinity;
  const add = ([lon, lat]) => {
    west = Math.min(west, lon);
    south = Math.min(south, lat);
    east = Math.max(east, lon);
    north = Math.max(north, lat);
  };
  for (const detour of detours) {
    for (const point of [detour.start_point, detour.rejoin_point]) {
      if (point != null) {
        add([point.lon, point.lat]);
      }
    }
    for (const line of [detour.skipped, detour.path]) {
      for (const position of line ?? []) {
        add(position);
      }
    }
  }
  return west === Infinity ? null : [
    [west, south],
    [east, north],
  ];
}
