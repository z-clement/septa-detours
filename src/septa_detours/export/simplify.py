"""Shrink GTFS shapes for the map: fewer points, shapes, and digits.

``simplify_line`` drops points, ``covering_shapes`` picks the shapes the
overview needs, ``distinct_pieces`` keeps only the parts of a direction's
shapes that aren't drawn already, ``round_line`` shortens coordinates. Pure functions on
``[lon, lat]`` lines. Distances use the shared equirectangular
approximation in ``septa_detours.geo``.
"""

import math
from collections.abc import Mapping, Sequence
from itertools import pairwise

from shapely import LineString, Point
from shapely.geometry.base import BaseGeometry
from shapely.ops import nearest_points, substring

from septa_detours.export.geojson import Position
from septa_detours.geo import (
    Line,
    LocalProjection,
    LonLat,
    NearLine,
)


def simplify_line(line: Line, tolerance_m: float) -> list[Position]:
    """Drop points that barely change a line's shape (Douglas-Peucker).

    Not shapely's ``simplify``: it agrees on real shapes at the export's
    tolerances, but at ``0`` GEOS drops points this keeps, and its rules
    could change with a GEOS release.

    Args:
        line: ``[lon, lat]`` pairs in order, at least two.
        tolerance_m: How far (metres) a point may lie from the simplified
            line and still be dropped. ``0`` drops only points exactly on
            the line (e.g. a repeated point).

    Returns:
        A new list of new ``[lon, lat]`` lists, a subset of ``line`` in
        its order. The first and last points are always kept, so a line
        never shrinks below two points. A point is kept only if it lies
        *more* than ``tolerance_m`` from the segment joining its kept
        neighbours; exactly ``tolerance_m`` is dropped. When two points
        tie for farthest, the line is split at the earlier one.

        Distances are to the *segment*, not the infinite line through its
        ends, so a loop whose first and last points are the same keeps its
        far side.

    Raises:
        ValueError: ``line`` has fewer than two points, or ``tolerance_m``
            is negative or NaN.
    """
    if len(line) < 2:
        raise ValueError(f"a line needs at least 2 points, got {len(line)}")
    if not tolerance_m >= 0:
        raise ValueError(f"tolerance_m must be >= 0, got {tolerance_m}")

    flat = LocalProjection.around(line).to_metres(line)
    keep = [False] * len(line)
    keep[0] = keep[-1] = True
    # Index ranges still to split; a stack instead of recursion, so long
    # shapes can't hit Python's recursion limit.
    pending = [(0, len(line) - 1)]
    while pending:
        first, last = pending.pop()
        farthest, farthest_m = _farthest_from_chord(flat, first, last)
        if farthest is not None and farthest_m > tolerance_m:
            keep[farthest] = True
            pending.append((first, farthest))
            pending.append((farthest, last))
    return [
        [point[0], point[1]] for point, kept in zip(line, keep, strict=True) if kept
    ]


def round_line(line: Line, decimals: int) -> list[Position]:
    """Round coordinates to ``decimals`` places, dropping repeats it creates.

    Use after ``simplify_line``: rounding first would shift the points it
    measures. 5 decimals is ~1 m, finer than the map's line widths.

    Args:
        line: ``[lon, lat]`` pairs in order, at least two.
        decimals: Places to keep (Python ``round``).

    Returns:
        A new list of new ``[lon, lat]`` lists. A point that rounds to the
        same position as the point before it is dropped (a zero-length
        segment); a repeat further along, like a loop's end, stays. If the
        whole line rounds to one position, that position is returned
        twice, so the result is still a valid two-point LineString.

    Raises:
        ValueError: ``line`` has fewer than two points.
    """
    if len(line) < 2:
        raise ValueError(f"a line needs at least 2 points, got {len(line)}")
    rounded: list[Position] = []
    for point in line:
        position = [round(point[0], decimals), round(point[1], decimals)]
        if not rounded or position != rounded[-1]:
            rounded.append(position)
    if len(rounded) == 1:
        rounded.append(rounded[0].copy())
    return rounded


def _farthest_from_chord(
    flat: Sequence[tuple[float, float]], first: int, last: int
) -> tuple[int | None, float]:
    """The point strictly between ``first`` and ``last`` farthest from their chord.

    Returns:
        ``(index, metres)``, the earlier index on a tie; ``(None, -1.0)``
        when no point lies between.
    """
    # geo.distance_to_segment inlined, the same operations in the same
    # order (so the same floats): a call per point is most of the cost.
    first_x, first_y = flat[first]
    last_x, last_y = flat[last]
    farthest, farthest_m = None, -1.0
    for index in range(first + 1, last):
        x, y = flat[index]
        ax, ay = first_x - x, first_y - y
        dx, dy = (last_x - x) - ax, (last_y - y) - ay
        length_squared = dx * dx + dy * dy
        if length_squared == 0:
            distance = math.hypot(ax, ay)
        else:
            t = -(ax * dx + ay * dy) / length_squared
            t = t if t < 1.0 else 1.0
            t = t if t > 0.0 else 0.0
            distance = math.hypot(ax + t * dx, ay + t * dy)
        if distance > farthest_m:
            farthest, farthest_m = index, distance
    return farthest, farthest_m


def covering_shapes(lines: Mapping[str, Line], tolerance_m: float = 20.0) -> list[str]:
    """Choose the shapes the overview map needs to draw one route-direction.

    Longest first, a shape is kept unless every one of its points is
    within ``tolerance_m`` of some shape already kept. Short-turns and
    shapes stitched together from kept branches add nothing to the drawn
    map and are dropped; real branches are kept.

    Args:
        lines: ``shape_id`` -> ``[lon, lat]`` line, for one route-direction.
            Only points are checked, not the stretches between them, so
            pass densely-pointed lines: ``simplify_line`` output at a few
            metres (also much faster than raw shapes).
        tolerance_m: How far (metres) a point may be from a kept shape and
            still count as drawn. Exactly ``tolerance_m`` counts as drawn.

    Returns:
        The kept ``shape_id``s, longest (in metres) first. Shapes of equal
        length keep their order in ``lines``, so the first is kept and an
        identical copy after it is dropped. ``[]`` for no lines.

    Raises:
        ValueError: ``tolerance_m`` is negative or NaN, or a line has fewer
            than two points (the message names its ``shape_id``).
    """
    if not tolerance_m >= 0:
        raise ValueError(f"tolerance_m must be >= 0, got {tolerance_m}")
    for shape_id, line in lines.items():
        if len(line) < 2:
            raise ValueError(f"shape {shape_id!r} has {len(line)} point(s), needs 2")

    longest_first = sorted(
        lines, key=lambda shape_id: _length_m(lines[shape_id]), reverse=True
    )
    kept: list[tuple[str, NearLine]] = []
    for shape_id in longest_first:
        line = lines[shape_id]
        if not all(_is_drawn(point, kept) for point in line):
            kept.append((shape_id, NearLine(line, tolerance_m)))
    return [shape_id for shape_id, _ in kept]


def distinct_pieces(
    lines: Sequence[Line], tolerance_m: float = 20.0
) -> list[tuple[int, list[Position]]]:
    """Draw one route-direction once: each line minus what's drawn before it.

    Shapes of one direction overlap: branches share a trunk, and copies of
    a street are digitized a metre or so apart, which shows as doubled
    lines when zoomed in. The first line is kept whole; of
    each later one, only its parts farther than ``tolerance_m`` from every
    earlier line are kept (shapely: the line minus a buffer around the
    earlier ones, in local metres), and each part that stops at that
    buffer's edge is joined to the nearest point of the earlier lines, so
    a branch meets its trunk.

    Args:
        lines: ``[lon, lat]`` lines in priority order (e.g. covering
            shapes, longest first).
        tolerance_m: How far (metres) a line may stray from earlier ones
            and still count as drawn.

    Returns:
        ``(index into lines, piece)`` pairs, in line order then along each
        line (travel order kept), as new ``[lon, lat]`` lists. A line
        wholly drawn before it gives none.

    Raises:
        ValueError: ``tolerance_m`` isn't more than 0 (or is NaN), or a line
            has fewer than two points.
    """
    if not tolerance_m > 0:
        raise ValueError(f"tolerance_m must be > 0, got {tolerance_m}")
    for index, line in enumerate(lines):
        if len(line) < 2:
            raise ValueError(f"line {index} has {len(line)} point(s), needs 2")
    if not lines:
        return []
    projection = LocalProjection.around([point for line in lines for point in line])

    def to_metres(line: Line) -> LineString:
        return LineString(projection.to_metres(line))

    pieces: list[tuple[int, list[Position]]] = [
        (0, [[point[0], point[1]] for point in lines[0]])
    ]
    kept = to_metres(lines[0])
    for index, line in enumerate(lines[1:], start=1):
        shape = to_metres(line)
        outside = shape.difference(kept.buffer(tolerance_m))
        parts = [p for p in getattr(outside, "geoms", [outside]) if not p.is_empty]
        parts.sort(key=lambda part: shape.project(Point(part.coords[0])))
        for part in parts:
            coords = list(part.coords)
            first, last = Point(coords[0]), Point(coords[-1])
            if _at_edge(kept, last, tolerance_m):
                coords.append(_nearest_xy(kept, last))
            if _at_edge(kept, first, tolerance_m):
                coords.insert(0, _nearest_xy(kept, first))
            pieces.append((index, projection.to_lon_lat(coords)))
        kept = kept.union(shape)
    return pieces


def cut_along(
    lines: Sequence[Line],
    start: LonLat,
    end: LonLat,
    max_gap_m: float = 5.0,
) -> list[Position] | None:
    """The part of a drawn line from ``start`` to ``end``, on its own points.

    A skipped stretch is cut from the detour's GTFS shape; the line drawn
    under it is a piece of the route (``distinct_pieces``), simplified and
    rounded separately, so the two can differ by a metre's fraction, which
    shows as a sliver of route beside the fade when zoomed far in. Cutting
    the stretch from the drawn line itself makes them coincide.

    Args:
        lines: Drawn ``[lon, lat]`` lines of one route-direction, in order.
        start: Where the stretch starts (``[lon, lat]``).
        end: Where it ends.
        max_gap_m: How far both ends may be from a line (metres).

    Returns:
        From the first line with both ends within ``max_gap_m`` and ``end``
        after ``start`` along it: the nearest point to ``start``, the
        line's points between, the nearest point to ``end``. ``None`` when
        no line has both.
    """
    for line in lines:
        projection = LocalProjection.around([*line, start, end])
        drawn = LineString(projection.to_metres(line))
        first, last = (Point(xy) for xy in projection.to_metres([start, end]))
        if max(drawn.distance(first), drawn.distance(last)) > max_gap_m:
            continue
        from_along, to_along = drawn.project(first), drawn.project(last)
        if to_along <= from_along:
            continue
        return projection.to_lon_lat(substring(drawn, from_along, to_along).coords)
    return None


def _at_edge(kept: BaseGeometry, end: Point, tolerance_m: float) -> bool:
    """Whether a part's end was cut at the buffer's edge (not its line's end)."""
    return kept.distance(end) <= tolerance_m * (1 + 1e-9)


def _nearest_xy(kept: BaseGeometry, end: Point) -> tuple[float, float]:
    """The point of ``kept`` nearest ``end``: where a part joins it."""
    joint = nearest_points(kept, end)[0]
    return (joint.x, joint.y)


def _length_m(line: Line) -> float:
    """A line's length in metres (projected once, like ``simplify_line``)."""
    return sum(
        math.hypot(b[0] - a[0], b[1] - a[1])
        for a, b in pairwise(LocalProjection.around(line).to_metres(line))
    )


def _is_drawn(point: LonLat, kept: Sequence[tuple[str, NearLine]]) -> bool:
    """Whether ``point`` is near (``NearLine.is_near``) any kept line."""
    return any(line.is_near(point[0], point[1]) for _, line in kept)
