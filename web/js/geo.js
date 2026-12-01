// Ground distances for `[lon, lat]` geometry, as the pipeline's `geo.py`
// computes them: equirectangular, with the same Earth radius; within well
// under 1% over a few kilometres.
//
// PURE: no DOM, no `maplibregl`, no fetch, so `node --test` can run it.

/** Mean Earth radius (IUGG), as in `geo.py`. */
export const EARTH_RADIUS_M = 6_371_008.8;

/** Metres in a mile. */
export const METRES_PER_MILE = 1609.344;

/**
 * Approximate metres between two `[lon, lat]` points, scaled at their mean
 * latitude. As `geo.py`'s `metres_between`.
 *
 * @param {[number, number]} p
 * @param {[number, number]} q
 * @returns {number}
 */
export function metresBetween([lon1, lat1], [lon2, lat2]) {
  const radians = Math.PI / 180;
  const x = (lon2 - lon1) * radians * Math.cos(((lat1 + lat2) / 2) * radians);
  const y = (lat2 - lat1) * radians;
  return EARTH_RADIUS_M * Math.hypot(x, y);
}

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
