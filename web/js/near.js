// Routes near the rider (mobile plan M5): the distance from a point to
// each route's lines, for the list's "Near you" group.
//
// PURE: no DOM, no `maplibregl`, no fetch, so `node --test` can run it.
// Distances are equirectangular, like the pipeline's `geo.py` (the same
// Earth radius and method): within well under 1% over a few kilometres.

/** Mean Earth radius (IUGG), as in `geo.py`. */
export const EARTH_RADIUS_M = 6_371_008.8;

/** "Near": a mile (decided), in metres. */
export const NEAR_MAX_M = 1609.344;

/**
 * Distance from the origin to segment `a`-`b`, in flat coordinates.
 *
 * A zero-length segment is just a point. As `geo.py`'s
 * `distance_to_segment`.
 *
 * @param {[number, number]} a
 * @param {[number, number]} b
 * @returns {number}
 */
function distanceToSegment(a, b) {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const lengthSquared = dx * dx + dy * dy;
  if (lengthSquared === 0) {
    return Math.hypot(a[0], a[1]);
  }
  // Where the origin projects onto the segment, clamped to it.
  const t = Math.max(0, Math.min(1, -(a[0] * dx + a[1] * dy) / lengthSquared));
  return Math.hypot(a[0] + t * dx, a[1] + t * dy);
}

/**
 * Approximate ground distance from a point to a polyline, in metres: to
 * the nearest point on any segment, not just the nearest vertex.
 *
 * As `geo.py`'s `distance_to_line_m`: vertices projected to flat metres
 * centred on the point. One vertex is a single point.
 *
 * @param {{lon: number, lat: number}} point
 * @param {[number, number][]} line `[lon, lat]` pairs (GeoJSON order)
 * @returns {number}
 * @throws {RangeError} an empty line (a bug: lines have points)
 */
export function distanceToLineM({ lon, lat }, line) {
  if (line.length === 0) {
    throw new RangeError("empty line");
  }
  const radians = Math.PI / 180;
  const scale = Math.cos(lat * radians);
  const points = line.map(([x, y]) => [
    (x - lon) * radians * scale * EARTH_RADIUS_M,
    (y - lat) * radians * EARTH_RADIUS_M,
  ]);
  if (points.length === 1) {
    return Math.hypot(points[0][0], points[0][1]);
  }
  let least = Infinity;
  for (let i = 1; i < points.length; i += 1) {
    least = Math.min(least, distanceToSegment(points[i - 1], points[i]));
  }
  return least;
}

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
 * Whether the page may ask for the rider's location on load (asked on
 * every load unless it's been refused: decided 2026-11-28).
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
