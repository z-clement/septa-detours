"""Lon/lat coordinate types and approximate ground distances (shared, not a stage).

Equirectangular: points are projected to flat metres around a reference
latitude (``LocalProjection``). Accurate to well under 1% within a few
kilometres, which suits both matching (crossings near a route) and export
(simplifying shapes). ``match/skipped.py`` projects to EPSG:2272 instead,
where a stretch's length along a shape matters.
"""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Self

type LonLat = Sequence[float]
"""One ``[lon, lat]`` point (GeoJSON order), as a list or a tuple."""

type Line = Sequence[LonLat]
"""``[lon, lat]`` points in order: a GTFS shape, a skipped stretch, a path."""

type Box = tuple[float, float, float, float]
"""``(west, south, east, north)`` in degrees."""

EARTH_RADIUS_M = 6_371_008.8
"""Mean Earth radius (IUGG). With the equirectangular formula below,
distances are within ~0.3% at Philadelphia's latitude: plenty for
grouping, not for surveying."""

_METRES_PER_DEGREE = EARTH_RADIUS_M * math.pi / 180

_ROUNDING_DEG = 1e-9
"""Added to ``widened_box``'s margins (~0.1 mm): rounding a latitude near
40 degrees can move it ~1e-9 m, and the box must never be too small."""


@dataclass(frozen=True)
class LocalProjection:
    """Flat metres around one place (equirectangular): ``x`` east, ``y`` north.

    Attributes:
        origin: The ``(lon, lat)`` that projects to ``(0, 0)``.
        scale_lat: The latitude (degrees) a degree of longitude is measured
            at; distances are good to well under 1% within a few kilometres
            of it.
    """

    origin: tuple[float, float]
    scale_lat: float

    @classmethod
    def around(cls, points: Sequence[LonLat]) -> Self:
        """From the first point, scaled at the points' mean latitude (not empty)."""
        mean_lat = sum(point[1] for point in points) / len(points)
        return cls((points[0][0], points[0][1]), mean_lat)

    def to_metres(self, points: Iterable[LonLat]) -> list[tuple[float, float]]:
        """``[lon, lat]`` points as ``(x, y)`` metres."""
        origin_lon, origin_lat = self.origin
        scale = math.cos(math.radians(self.scale_lat))
        return [
            (
                math.radians(point[0] - origin_lon) * scale * EARTH_RADIUS_M,
                math.radians(point[1] - origin_lat) * EARTH_RADIUS_M,
            )
            for point in points
        ]

    def to_lon_lat(self, points: Iterable[Sequence[float]]) -> list[list[float]]:
        """``(x, y)`` metres back as ``[lon, lat]`` lists (``to_metres``'s inverse)."""
        origin_lon, origin_lat = self.origin
        scale = math.cos(math.radians(self.scale_lat))
        return [
            [
                origin_lon + math.degrees(point[0] / (scale * EARTH_RADIUS_M)),
                origin_lat + math.degrees(point[1] / EARTH_RADIUS_M),
            ]
            for point in points
        ]


def metres_between(p: LonLat, q: LonLat) -> float:
    """Approximate ground distance between two ``[lon, lat]`` points, in metres.

    Equirectangular at the points' mean latitude, mean Earth radius.
    """
    mean_lat = math.radians((p[1] + q[1]) / 2)
    dx = math.radians(q[0] - p[0]) * math.cos(mean_lat)
    dy = math.radians(q[1] - p[1])
    return EARTH_RADIUS_M * math.hypot(dx, dy)


def distance_to_line_m(lon: float, lat: float, line: Line) -> float:
    """Approximate ground distance from a point to a polyline, in metres.

    Args:
        lon: The point's longitude.
        lat: The point's latitude.
        line: ``[lon, lat]`` pairs in order (a GTFS shape from
            ``gtfs.shapes.shape_coordinates``). One pair is a single point.

    Returns:
        The distance to the nearest point on any segment (not just the
        nearest vertex). Vertices are projected to flat metres centred on
        the point (equirectangular), accurate to well under 1% within a few
        kilometres: plenty for matching and simplifying.

    Raises:
        ValueError: ``line`` is empty (a bug: shapes have points).
    """
    if not line:
        raise ValueError("empty line")
    points = LocalProjection((lon, lat), lat).to_metres(line)
    if len(points) == 1:
        return math.hypot(*points[0])
    return min(distance_to_segment(a, b) for a, b in pairwise(points))


class NearLine:
    """A line prepared to tell quickly whether a point is near it.

    ``is_near`` gives the same answer as ``distance_to_line_m(lon, lat,
    line) <= radius_m``, but measures only the parts of the line whose
    box (grown by ``radius_m``) holds the point: the line is cut into
    chunks of ``chunk_points`` segments, neighbours sharing their end
    point, so every segment is in a chunk. Prepare a line once and ask
    many points.
    """

    __slots__ = ("_box", "_chunks", "line", "radius_m")

    def __init__(self, line: Line, radius_m: float, chunk_points: int = 16) -> None:
        """Prepare ``line`` (kept, not copied) for points within ``radius_m``.

        Raises:
            ValueError: ``line`` is empty, ``radius_m`` is negative or NaN,
                or ``chunk_points`` is less than 1.
        """
        if not line:
            raise ValueError("empty line")
        if not radius_m >= 0:
            raise ValueError(f"radius_m must be >= 0, got {radius_m}")
        if chunk_points < 1:
            raise ValueError(f"chunk_points must be >= 1, got {chunk_points}")
        self.line = line
        self.radius_m = radius_m
        # One point has no segments: it is its own chunk.
        starts = range(0, max(len(line) - 1, 1), chunk_points)
        parts = [line[start : start + chunk_points + 1] for start in starts]
        self._box = widened_box(line, radius_m)
        self._chunks = [(widened_box(part, radius_m), part) for part in parts]

    def is_near(self, lon: float, lat: float) -> bool:
        """Whether the point is within ``radius_m`` of the line (inclusive)."""
        if not _in_box(lon, lat, self._box):
            return False
        return any(
            _in_box(lon, lat, box)
            and distance_to_line_m(lon, lat, part) <= self.radius_m
            for box, part in self._chunks
        )


def widened_box(line: Line, margin_m: float) -> Box:
    """The line's bounding box, grown by at least ``margin_m`` on every side.

    A degree of longitude shrinks towards the poles, so the east-west
    margin is sized at the highest latitude the box reaches: never too
    small, so a point outside the box is more than ``margin_m`` from the
    line (as ``distance_to_line_m`` measures it).
    """
    lons = [point[0] for point in line]
    lats = [point[1] for point in line]
    lat_margin = margin_m / _METRES_PER_DEGREE + _ROUNDING_DEG
    widest_lat = max(abs(lat) for lat in lats) + lat_margin
    lon_margin = lat_margin / math.cos(math.radians(widest_lat))
    return (
        min(lons) - lon_margin,
        min(lats) - lat_margin,
        max(lons) + lon_margin,
        max(lats) + lat_margin,
    )


def _in_box(lon: float, lat: float, box: Box) -> bool:
    """Whether the point is inside ``box`` or on its edge."""
    west, south, east, north = box
    return west <= lon <= east and south <= lat <= north


def nearest_along(
    point: tuple[float, float], line: Sequence[tuple[float, float]]
) -> tuple[float, float]:
    """Where a line comes nearest a point, in flat coordinates.

    Returns:
        ``(distance, along)``: the distance to the line's nearest point,
        and how far along the line (from its first point) that point is.
        When several points are equally near, the first along the line.

    Raises:
        ValueError: ``line`` is empty.
    """
    if not line:
        raise ValueError("empty line")
    px, py = point
    best_distance = math.hypot(line[0][0] - px, line[0][1] - py)
    best_along = along = 0.0
    for a, b in pairwise(line):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length > 0:
            # The point's projection along the segment, clamped to it.
            t = max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / length**2))
            distance = math.hypot(a[0] + t * dx - px, a[1] + t * dy - py)
            if distance < best_distance:
                best_distance, best_along = distance, along + t * length
        along += length
    return best_distance, best_along


def distance_to_segment(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Distance from the origin to segment ``a``-``b``, in flat coordinates.

    To measure from a point ``p``, pass ``a - p`` and ``b - p``. A
    zero-length segment (``a == b``) is just a point.
    """
    dx, dy = b[0] - a[0], b[1] - a[1]
    length_squared = dx * dx + dy * dy
    if length_squared == 0:
        return math.hypot(*a)
    # Position of the origin's projection along the segment, clamped to it.
    t = max(0.0, min(1.0, -(a[0] * dx + a[1] * dy) / length_squared))
    return math.hypot(a[0] + t * dx, a[1] + t * dy)
