// Routes near the rider: the distance from a point to each route's
// lines, for the list's "Near you" group.
//
// PURE: no DOM, no `maplibregl`, no fetch, so `node --test` can run it.

import { METRES_PER_MILE, distanceToLineM } from "./geo.js";

/** "Near": within a mile, in metres. */
export const NEAR_MAX_M = METRES_PER_MILE;

/**
 * Routes with a line within `maxMetres` of `point`, nearest first.
 *
 * A route's distance is its nearest line's (a route has a line per
 * direction and pattern). Ties go by key, so the order never depends on
 * the file's. Routes without lines aren't in `network` and can't be near.
 *
 * @param {object} network network.geojson: LineStrings with `key`
 * @param {{lon: number, lat: number}} point
 * @param {number} [maxMetres]
 * @returns {{key: string, metres: number}[]}
 */
export function routesNear(network, point, maxMetres = NEAR_MAX_M) {
  const nearest = new Map();
  for (const feature of network.features) {
    const { key } = feature.properties;
    const metres = distanceToLineM(point, feature.geometry.coordinates);
    if (metres <= maxMetres && !(nearest.get(key) <= metres)) {
      nearest.set(key, metres);
    }
  }
  return [...nearest]
    .map(([key, metres]) => ({ key, metres }))
    .sort((a, b) => a.metres - b.metres || (a.key < b.key ? -1 : a.key > b.key ? 1 : 0));
}

/**
 * `routesNear` for one network, remembered for the last location asked:
 * the list redraws far more often than the rider moves.
 *
 * Locations compare by identity (state.js keeps one frozen object per
 * place), so the same place given again is a new measurement.
 *
 * @param {object} network network.geojson
 * @returns {(location: {lon: number, lat: number}) => {key: string, metres: number}[]}
 */
export function nearCache(network) {
  let last = { location: null, near: [] };
  return (location) => {
    if (last.location !== location) {
      last = { location, near: routesNear(network, location) };
    }
    return last.near;
  };
}

/**
 * The "Near you" rows: the near routes the list shows (its search and
 * mode chips), nearest first.
 *
 * @param {{key: string, metres: number}[]} near from `routesNear`
 * @param {object[]} shown routes.json entries the list shows
 * @returns {{route: object, metres: number}[]}
 */
export function nearbyRows(near, shown) {
  const byKey = new Map(shown.map((route) => [route.key, route]));
  return near
    .filter(({ key }) => byKey.has(key))
    .map(({ key, metres }) => ({ route: byKey.get(key), metres }));
}

/**
 * Whether the page may ask for the rider's location on load: on every
 * load, unless it's been refused.
 *
 * False only when the Permissions API says "denied": asking again would
 * fail without a prompt. With no Permissions API (older Safari), or a
 * query that throws (iOS 16 rejects it), it asks, as MapLibre's own
 * check does.
 *
 * @param {{query: (descriptor: {name: string}) => Promise<{state: string}>} | undefined} permissions
 *   `navigator.permissions`
 * @returns {Promise<boolean>}
 */
export async function mayAskForLocation(permissions) {
  if (permissions === undefined) {
    return true;
  }
  try {
    const { state } = await permissions.query({ name: "geolocation" });
    return state !== "denied";
  } catch {
    return true;
  }
}

/**
 * What a location found on load (not by the locate button) does.
 *
 * `keep`: the location goes to the store, so the list shows "Near you";
 * only with a route within a mile (someone far from the region keeps the
 * list as it was). `move`: the camera goes there too, only when the page
 * didn't open on a route (a shared route link stays on its route).
 *
 * @param {{nearCount: number, focus: string | null}} found `nearCount`:
 *   `routesNear`'s length for the location; `focus`: the focused route
 * @returns {{keep: boolean, move: boolean}}
 */
export function autoLocateOutcome({ nearCount, focus }) {
  const keep = nearCount > 0;
  return { keep, move: keep && focus === null };
}
