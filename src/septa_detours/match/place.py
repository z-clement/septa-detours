"""Place a notice's start, turn-off and rejoin points on the street network.

Chains ``match/streets.py`` (alert names -> OSM ways) and
``match/crossings.py`` (ways -> crossings near the route) into one result
for ``match/notice.py``.
"""

from collections.abc import Sequence

import polars as pl

from septa_detours.geo import Line
from septa_detours.match.crossings import (
    ROUTE_RADIUS_M,
    crossings_near_route,
    find_crossings,
)
from septa_detours.match.streets import split_shared_ways, street_matches
from septa_detours.model import Intersection, Location, RoutePoint, Step

REJOIN_RADIUS_M = 30.0
"""A rejoin crossing must be this close to the detour's own shapes: the bus
is back *on* its route there, so far tighter than ``ROUTE_RADIUS_M``.
Real last-two-streets crossings are either within 15 m of the shapes or
over 60 m off (the last street isn't the route): 30 m sits in that gap.
"""


def find_start_point(
    place: Location | None,
    ways: pl.DataFrame,
    keys: pl.DataFrame,
    lines: Sequence[Line],
) -> tuple[RoutePoint | None, tuple[str, ...]]:
    """Find the one street crossing where a detour starts, near its route.

    Args:
        place: The notice's ``start_place``.
        ways: The street cache (``read_street_cache``).
        keys: ``street_key_table(ways)``, built once per run.
        lines: Every shape of the matched route as ``[lon, lat]`` lists,
            both directions.

    Returns:
        ``(point, issues)``; exactly one of them is empty/``None``, except
        that a ``None`` place gives ``(None, ())`` (parse already flagged
        an unrecognized start; a blank one is normal). Otherwise:

        - a segment: not placed (either end could be the start), one
          issue;
        - no ``lines``: nothing to check against, one issue;
        - the two streets never share an OSM node, or none of the
          crossings is within ``ROUTE_RADIUS_M`` of a line, or several
          are: one issue each, naming the streets as written. Never
          guesses between several.
    """
    if place is None:
        return None, ()
    if not isinstance(place, Intersection):
        return None, ("start: segments are not placed yet",)
    if not lines:
        return None, ("start: route has no shapes to compare with",)

    first_name, second_name = place.streets
    first, second = split_shared_ways(
        street_matches(keys, first_name), street_matches(keys, second_name)
    )
    streets = f"'{first_name}' and '{second_name}'"
    crossings = find_crossings(ways, first, second)
    if not crossings:
        return None, (f"start: no crossing of {streets} in OSM",)

    near = crossings_near_route(crossings, lines)
    within = f"within {ROUTE_RADIUS_M:g} m of the route"
    if not near:
        return None, (f"start: no crossing of {streets} {within}",)
    if len(near) > 1:
        return None, (f"start: {len(near)} crossings of {streets} {within}",)

    (crossing,) = near
    point = RoutePoint(node_id=crossing.node_id, lon=crossing.lon, lat=crossing.lat)
    return point, ()


def find_rejoin_point(
    steps: Sequence[Step],
    ways: pl.DataFrame,
    keys: pl.DataFrame,
    lines: Sequence[Line],
) -> RoutePoint | None:
    """Find where a detour rejoins its route: its last two streets' crossing.

    ``"..., Right on Passyunk, Left on 17th, Reg Rt"``: the bus turns onto
    17th at Passyunk, and 17th is the route, so that crossing is the
    rejoin. It counts only when it lies within ``REJOIN_RADIUS_M`` of
    ``lines``; otherwise the last street isn't the route and the real
    rejoin is somewhere further along it, unknown.

    Args:
        steps: The notice's ``route_steps``.
        ways: The street cache.
        keys: ``street_key_table(ways)``.
        lines: The shapes the detour affects (its direction's), as
            ``[lon, lat]`` lists: the rejoin is on the route it left.

    Returns:
        The crossing, or ``None`` when there are fewer than two steps, no
        crossing within the radius (always, with no lines), or several
        (never guessed).
        No issue either way: the rejoin is best effort, and a missing one
        is normal (stop closures, layovers, messy messages).
    """
    if len(steps) < 2:
        return None
    return _crossing_on_route(steps[-2], steps[-1], ways, keys, lines)


def find_turn_off_point(
    steps: Sequence[Step],
    ways: pl.DataFrame,
    keys: pl.DataFrame,
    lines: Sequence[Line],
) -> RoutePoint | None:
    """Find where a detour leaves its route: its first two streets' crossing.

    ``"EB via Batrum Ave, Right on 89th St, ..."``: the bus is on Bartram,
    its route, and turns off at 89th. The message's own start, for when
    ``location_start`` can't be placed or names somewhere else (route
    37's says Tinicum & 90th). Like ``find_rejoin_point``, it counts only
    within ``REJOIN_RADIUS_M`` of ``lines``: the bus is still on its
    route there.

    Args:
        steps: The notice's ``route_steps``.
        ways: The street cache.
        keys: ``street_key_table(ways)``.
        lines: The shapes the detour affects, as ``[lon, lat]`` lists.

    Returns:
        The crossing, or ``None`` when there are fewer than two steps, or
        not exactly one crossing within the radius (never guessed).
    """
    if len(steps) < 2:
        return None
    return _crossing_on_route(steps[0], steps[1], ways, keys, lines)


def _crossing_on_route(
    first_step: Step,
    second_step: Step,
    ways: pl.DataFrame,
    keys: pl.DataFrame,
    lines: Sequence[Line],
) -> RoutePoint | None:
    """The one crossing of two steps' streets within ``REJOIN_RADIUS_M``."""
    first, second = split_shared_ways(
        street_matches(keys, first_step.street),
        street_matches(keys, second_step.street),
    )
    crossings = find_crossings(ways, first, second)
    near = crossings_near_route(crossings, lines, REJOIN_RADIUS_M)
    if len(near) != 1:
        return None
    (crossing,) = near
    return RoutePoint(node_id=crossing.node_id, lon=crossing.lon, lat=crossing.lat)
