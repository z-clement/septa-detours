"""Turn ``DetourNotice`` objects into ``Detour`` objects by matching to GTFS."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

import polars as pl

from septa_detours.geo import Line, NearLine
from septa_detours.gtfs.load import Feed
from septa_detours.gtfs.routes import route_shape_ids
from septa_detours.gtfs.shapes import shape_coordinates
from septa_detours.match.directions import find_direction_id
from septa_detours.match.path import DetourPath, detour_path
from septa_detours.match.place import (
    REJOIN_RADIUS_M,
    find_rejoin_point,
    find_start_point,
    find_turn_off_point,
)
from septa_detours.match.routes import find_gtfs_route
from septa_detours.match.skipped import skipped_stretch
from septa_detours.match.streets import street_key_table, street_matches
from septa_detours.match.walk import street_graph
from septa_detours.model import (
    AffectedShape,
    Detour,
    DetourNotice,
    Direction,
    RejoinBy,
    RouteMatch,
    RoutePoint,
    SkippedStretch,
)

type ShapeLines = Mapping[tuple[Feed, str], Line]
"""``(feed, shape_id)`` -> the shape's ``[lon, lat]`` points, in order."""


@dataclass(frozen=True, kw_only=True)
class MatchReference:
    """Everything matching reads besides the notice; built once per run.

    Keyword-only, so five frames of the same type can't be passed in the
    wrong order. Build it with ``build_match_reference``, which derives
    ``street_keys`` and ``shape_lines``.

    Attributes:
        routes: Output of ``load.load_routes``.
        trips: Output of ``load.load_trips``.
        directions: Output of ``load.load_directions``.
        ways: The street cache (``streets.cache.read_street_cache``).
        street_keys: ``streets.street_key_table(ways)``.
        shape_lines: Every loaded shape's points.
    """

    routes: pl.DataFrame
    trips: pl.DataFrame
    directions: pl.DataFrame
    ways: pl.DataFrame
    street_keys: pl.DataFrame
    shape_lines: ShapeLines
    _near_lines: dict[tuple[Feed, str], NearLine] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )

    def near_line(self, feed: Feed, shape_id: str) -> NearLine:
        """A shape's line prepared at ``REJOIN_RADIUS_M``, once per reference.

        Raises ``KeyError`` for a shape missing from ``shape_lines``.
        """
        key = (feed, shape_id)
        if key not in self._near_lines:
            self._near_lines[key] = NearLine(self.shape_lines[key], REJOIN_RADIUS_M)
        return self._near_lines[key]


def build_match_reference(
    *,
    routes: pl.DataFrame,
    trips: pl.DataFrame,
    directions: pl.DataFrame,
    shapes: pl.DataFrame,
    ways: pl.DataFrame,
) -> MatchReference:
    """Derive the per-run lookups once, so matching each notice is cheap.

    Args:
        routes: Output of ``load.load_routes``.
        trips: Output of ``load.load_trips``.
        directions: Output of ``load.load_directions``.
        shapes: Output of ``load.load_shapes`` (the bus feed is enough:
            the rail feed has no detours).
        ways: The street cache.

    Nothing is checked against ``trips`` here: a matched route whose shape
    is missing from ``shapes`` fails later, as a bug (wrong feed loaded).
    """
    shape_lines = {
        (feed, shape_id): coordinates
        for feed, shape_id, coordinates in shape_coordinates(shapes).iter_rows()
    }
    return MatchReference(
        routes=routes,
        trips=trips,
        directions=directions,
        ways=ways,
        street_keys=street_key_table(ways),
        shape_lines=shape_lines,
    )


def match_notice(notice: DetourNotice, reference: MatchReference) -> Detour:
    """Match a notice to its GTFS route, its shapes and its places.

    Every notice is matched whatever its ``status`` (filtering is the
    consumer's job). Only a failed lookup (``ValueError``) becomes an
    issue; anything else is a bug and propagates.

    Returns:
        A ``Detour`` with ``notice`` unchanged. If the API route has no
        GTFS route: ``match=None`` and a ``"route: ..."`` issue. Otherwise
        a ``RouteMatch``:

        - ``shapes``: every shape of the route in the notice's direction
          (branches and short-turns included); if they can't be found,
          none and a ``"shapes: ..."`` issue. Never both directions.
        - ``start_point``: ``place.find_start_point`` against every shape
          of the route (both directions: the start doesn't depend on the
          direction), or ``None`` and a ``"start: ..."`` issue. A notice
          whose ``location_start`` isn't a place at all (``"PNC
          Center"``) starts where its steps leave the route
          (``place.find_turn_off_point``), if they say.
        - ``rejoin_point``: the last two streets' crossing on the
          affected shapes (``place.find_rejoin_point``), else where
          ``path`` gets back on them; ``rejoin_by`` says which.
        - ``path``: ``path.detour_path`` from the start point, walked
          back to the route only when the message states the rejoin
          (``_path``).
        - ``skipped``: the route between start and rejoin
          (``_skipped``).

        ``rejoin_point``, ``path`` and ``skipped`` are ``None`` with no
        issue when not found. Issues: shapes first, then start.
    """
    try:
        feed, route_id = find_gtfs_route(notice.source.route_id, reference.routes)
    except ValueError as err:
        return Detour(notice=notice, match=None, issues=(f"route: {err}",))

    shapes, shape_issues = _affected_shapes(
        notice.direction, feed, route_id, reference.trips, reference.directions
    )
    start_point, start_issues = find_start_point(
        notice.start_place,
        reference.ways,
        reference.street_keys,
        _route_lines(feed, route_id, reference),
    )
    affected_lines = [reference.shape_lines[(feed, shape.shape_id)] for shape in shapes]
    turn_off = find_turn_off_point(
        notice.route_steps, reference.ways, reference.street_keys, affected_lines
    )
    if notice.start_place is None:
        start_point = turn_off
    rejoin_point = find_rejoin_point(
        notice.route_steps, reference.ways, reference.street_keys, affected_lines
    )
    rejoin_by: RejoinBy | None = None if rejoin_point is None else "crossing"
    path = _path(notice, start_point, turn_off, rejoin_point, feed, shapes, reference)
    if path is not None and rejoin_point is None:
        rejoin_point, rejoin_by = path.rejoin, "walk"
    skipped = _skipped(feed, shapes, start_point, rejoin_point, reference)
    return Detour(
        notice=notice,
        match=RouteMatch(
            feed=feed,
            route_id=route_id,
            shapes=shapes,
            start_point=start_point,
            rejoin_point=rejoin_point,
            skipped=skipped,
            path=None if path is None else path.line,
            rejoin_by=rejoin_by,
        ),
        issues=shape_issues + start_issues,
    )


def _route_lines(feed: Feed, route_id: str, reference: MatchReference) -> list[Line]:
    """Every shape of the route, both directions, each once, in trip order.

    Both directions: where a detour starts doesn't depend on which way the
    bus goes, and this works when the notice has no direction. A shape
    missing from ``shape_lines`` raises ``KeyError`` (wrong feed loaded).
    """
    shape_ids = route_shape_ids(reference.trips, feed, route_id)["shape_id"]
    return [reference.shape_lines[(feed, s)] for s in dict.fromkeys(shape_ids)]


def _path(
    notice: DetourNotice,
    start: RoutePoint | None,
    turn_off: RoutePoint | None,
    rejoin: RoutePoint | None,
    feed: Feed,
    shapes: Sequence[AffectedShape],
    reference: MatchReference,
) -> DetourPath | None:
    """The detour's path (``path.detour_path``), from the start if it can.

    From ``turn_off`` (``place.find_turn_off_point``) instead when there's
    no start, or the start isn't on the first street turned onto
    (``location_start`` names somewhere other than where the steps
    begin). ``None`` without either, with fewer than two steps, or when
    the message doesn't state the rejoin (no ``Reg Rt``) and no crossing
    gave one: its last street may not lead back to the route, so walking
    it there would be a guess.
    """
    steps = notice.route_steps
    if len(steps) < 2 or (rejoin is None and not notice.rejoin_stated):
        return None
    first_turn = street_matches(reference.street_keys, steps[1].street)
    if start is not None and start.node_id in street_graph(reference.ways, first_turn):
        origin = start
    elif turn_off is not None:
        origin = turn_off
    else:
        return None
    lines = [reference.near_line(feed, shape.shape_id) for shape in shapes]
    return detour_path(
        steps, origin, rejoin, reference.ways, reference.street_keys, lines
    )


def _skipped(
    feed: Feed,
    shapes: Sequence[AffectedShape],
    start: RoutePoint | None,
    rejoin: RoutePoint | None,
    reference: MatchReference,
) -> SkippedStretch | None:
    """The skipped stretch on the first affected shape that gives one.

    Shapes are tried in their (first-appearance) order; branches of one
    route mostly agree. ``None`` without both points, or when no shape
    gives one.
    """
    if start is None or rejoin is None:
        return None
    for shape in shapes:
        line = skipped_stretch(
            reference.shape_lines[(feed, shape.shape_id)],
            (start.lon, start.lat),
            (rejoin.lon, rejoin.lat),
        )
        if line is not None:
            points = tuple((lon, lat) for lon, lat in line)
            return SkippedStretch(shape_id=shape.shape_id, line=points)
    return None


def _affected_shapes(
    direction: Direction | None,
    feed: Feed,
    route_id: str,
    trips: pl.DataFrame,
    directions: pl.DataFrame,
) -> tuple[tuple[AffectedShape, ...], tuple[str, ...]]:
    """Return ``(shapes, issues)`` for one direction of a matched route.

    Exactly one of the two is non-empty.
    """
    if direction is None:
        return (), ("shapes: no direction in notice",)
    try:
        direction_id = find_direction_id(directions, feed, route_id, direction)
    except ValueError as err:
        return (), (f"shapes: {err}",)

    in_direction = route_shape_ids(trips, feed, route_id).filter(
        pl.col("direction_id") == direction_id
    )
    shapes = tuple(
        AffectedShape(shape_id=shape_id, direction_id=shape_direction_id)
        for shape_id, shape_direction_id in in_direction.select(
            "shape_id", "direction_id"
        ).iter_rows()
    )
    if not shapes:
        issue = (
            f"shapes: {feed} route '{route_id}' has no shapes"
            f" with direction_id {direction_id}"
        )
        return (), (issue,)
    return shapes, ()


def match_notices(
    notices: Iterable[DetourNotice], reference: MatchReference
) -> list[Detour]:
    """Match every notice: one ``Detour`` per notice, in input order.

    Unmatched notices are kept (``match=None`` plus an issue), never
    dropped, so the output always has as many items as the input. Catches
    nothing itself: like ``match_notice``, only a failed lookup becomes an
    issue, and anything else propagates.

    Args:
        notices: E.g. the output of ``parse.notice.parse_snapshot``.
        reference: From ``build_match_reference``, built once for all.
    """
    return [match_notice(notice, reference) for notice in notices]
