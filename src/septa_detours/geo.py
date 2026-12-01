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

EARTH_RADIUS_M = 6_371_008.8
"""Mean Earth radius (IUGG). With the equirectangular formula below,
distances are within ~0.3% at Philadelphia's latitude: plenty for
grouping, not for surveying."""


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
