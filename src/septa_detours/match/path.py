"""A detour's own path, from its message's steps.

``"SB via 17th, Left on Washington, Right on Broad, Right on Reed, Left on
17th, Reg Rt"``: from the start (17th & Washington), along Washington to
Broad, Broad to Reed, Reed to 17th, then 17th back onto the route. Each
leg follows one street's OSM ways (``walk.py``) to its nearest crossing
with the next street (``crossings.py``), or, for the turn onto the last
street, the one crossing that leads back to the route; every turn must
agree with the message. Any doubt: no path, never a guess.
"""

import itertools
from collections.abc import Iterable, Sequence
from typing import NamedTuple

import networkx as nx
import polars as pl

from septa_detours.geo import Line, distance_to_line_m
from septa_detours.match.crossings import find_crossings
from septa_detours.match.place import REJOIN_RADIUS_M
from septa_detours.match.streets import split_shared_ways, street_matches
from septa_detours.match.walk import street_graph, turn_side, walk_street
from septa_detours.model import RoutePoint, Step, Turn


class Leg(NamedTuple):
    """The part of a detour on one street.

    Attributes:
        street: The street as written in the message.
        nodes: OSM node IDs in travel order (one when the bus turns off at
            the corner it turned on at).
        points: Each node's ``(lon, lat)``.
    """

    street: str
    nodes: tuple[int, ...]
    points: tuple[tuple[float, float], ...]


class DetourPath(NamedTuple):
    """Where a detour goes, from its start to where it's back on the route.

    Attributes:
        line: ``(lon, lat)`` points in travel order, at least two. It
            begins where the bus leaves the route when the start is off
            it and the lead-in can be walked (``walk_lead_in``), else at
            the start.
        rejoin: Where it gets back on the route: the last two streets'
            crossing (``place.find_rejoin_point``), or the node
            ``walk_to_route`` reached.
    """

    line: tuple[tuple[float, float], ...]
    rejoin: RoutePoint


def detour_path(
    steps: Sequence[Step],
    start: RoutePoint,
    rejoin: RoutePoint | None,
    ways: pl.DataFrame,
    keys: pl.DataFrame,
    lines: Sequence[Line],
) -> DetourPath | None:
    """Walk a detour's message from its start back onto its route.

    ``walk_turns`` for the streets in between, ``walk_to_route`` for the
    last one; the turn onto the last street must agree too. If that
    fails, ``_walk_further`` tries turning onto the last street at a
    crossing past the nearest one. The legs
    join into one line: a corner shared by two legs appears once (a wide
    crossing's two nodes both stay: a jump of a few metres).

    A start off the route gets a lead-in (``walk_lead_in``) in front when
    the turn at the start, onto ``steps[1]``'s street, agrees with the
    message. Without one (it can't be walked, or the turn disagrees) the
    line begins at the start: it's still the detour, just in mid-air,
    and the reader can usually tell where it leaves the route.

    Args:
        steps: The notice's ``route_steps``.
        start: The detour's start point.
        rejoin: The last two streets' crossing
            (``place.find_rejoin_point``), or ``None``. One at the start itself
            (a two-street path's last two streets cross at the start) is
            treated as ``None``.
        ways: The street cache.
        keys: ``street_key_table(ways)``.
        lines: The affected shapes, as ``[lon, lat]`` lists.

    Returns:
        The path, or ``None`` (never a guess) when there are fewer than
        two steps, a walk fails or a turn disagrees (see ``walk_turns``
        and ``walk_to_route``), or the path is a single point.
    """
    if len(steps) < 2:
        return None
    rejoin_node = None if rejoin is None else rejoin.node_id
    if rejoin_node == start.node_id:
        rejoin_node = None
    walked = walk_turns(steps, {start.node_id}, ways, keys)
    ending = None
    if walked is not None:
        ending = _walk_ending(steps, *walked, ways, keys, lines, rejoin_node)
    if ending is None:
        ending = _walk_further(steps, start.node_id, ways, keys, lines, rejoin_node)
    if ending is None:
        return None
    *legs, last = ending
    if len(_join(ending)) < 2:
        return None
    lead_in = walk_lead_in(steps, start.node_id, ways, keys, lines)
    first = legs[0] if legs else last
    if lead_in is not None and _turn_agrees(lead_in, first, steps[1].turn):
        line = _join((lead_in, *legs, last))
    else:
        line = _join((*legs, last))
    lon, lat = last.points[-1]
    return DetourPath(
        line=line,
        rejoin=RoutePoint(node_id=last.nodes[-1], lon=lon, lat=lat),
    )


def _walk_ending(
    steps: Sequence[Step],
    legs: tuple[Leg, ...],
    corner: Iterable[int],
    ways: pl.DataFrame,
    keys: pl.DataFrame,
    lines: Sequence[Line],
    rejoin_node: int | None,
) -> tuple[Leg, ...] | None:
    """``legs`` and the last street walked from ``corner`` back to the route.

    ``None`` when ``walk_to_route`` fails or the turn onto the last street
    disagrees with the message.
    """
    last = walk_to_route(steps, corner, ways, keys, lines, rejoin_node)
    if last is None:
        return None
    if legs and not _turn_agrees(legs[-1], last, steps[-1].turn):
        return None
    return (*legs, last)


def _walk_further(
    steps: Sequence[Step],
    start: int,
    ways: pl.DataFrame,
    keys: pl.DataFrame,
    lines: Sequence[Line],
    rejoin_node: int | None,
) -> tuple[Leg, ...] | None:
    """Every leg, turning onto the last street wherever it leads back.

    For when the nearest crossing of the last two streets doesn't:
    ``"Right on Walnut, Left on 6th, Left on Washington"`` means
    Washington Avenue, but South Washington Square crosses 6th first.
    Each crossing the street before the last one reaches is tried; only a
    single one from which ``_walk_ending`` succeeds, with the turn onto
    that street agreeing too, counts.

    ``None`` with fewer than three steps (no street between the route and
    the last one), when the last street is the one two steps before it
    (a U-turn: ``_walk_back``'s case), or unless exactly one crossing
    works.
    """
    if len(steps) < 3 or _same_street(keys, steps[-3].street, steps[-1].street):
        return None
    walked = walk_turns(steps[:-1], {start}, ways, keys)
    if walked is None:
        return None
    legs, corner = walked
    step = steps[-2]
    street, last_street = split_shared_ways(
        street_matches(keys, step.street), street_matches(keys, steps[-1].street)
    )
    graph = street_graph(ways, street)
    endings = []
    for crossing in find_crossings(ways, street, last_street):
        nodes = walk_street(graph, corner, crossing.node_ids)
        if nodes is None:
            continue
        leg = _leg(graph, step.street, nodes)
        if legs and not _turn_agrees(legs[-1], leg, step.turn):
            continue
        ending = _walk_ending(
            steps, (*legs, leg), crossing.node_ids, ways, keys, lines, rejoin_node
        )
        if ending is not None:
            endings.append(ending)
    return endings[0] if len(endings) == 1 else None


def _join(legs: Iterable[Leg]) -> tuple[tuple[float, float], ...]:
    """The legs' points as one line, a corner shared by two legs once."""
    line: list[tuple[float, float]] = []
    for leg in legs:
        for point in leg.points:
            if not line or line[-1] != point:
                line.append(point)
    return tuple(line)


def walk_turns(
    steps: Sequence[Step],
    sources: Iterable[int],
    ways: pl.DataFrame,
    keys: pl.DataFrame,
) -> tuple[tuple[Leg, ...], frozenset[int]] | None:
    """Walk the streets between the route and the last one: ``steps[1:-1]``.

    ``steps[0]`` is the route (``"via 17th"``) and the last step's street
    leads back onto it (walked by the caller, from the returned corner).
    Each street in between is walked from the corner the bus turned onto
    it at to its nearest crossing with the next street.

    Args:
        steps: The notice's ``route_steps``.
        sources: Where the walk starts: the start point's node(s).
        ways: The street cache.
        keys: ``street_key_table(ways)``.

    A street that leads back onto the one before it (``"Left on 90th,
    Left on Tinicum"`` from Tinicum) is a U-turn across a divided road
    or a jog: see ``_walk_back``.

    Returns:
        ``(legs, corner)``: one ``Leg`` per street in ``steps[1:-1]``, and
        the nodes of the crossing where the bus turns onto the last
        street (``sources`` itself when there are no legs, e.g. two
        steps; after a ``_walk_back`` leg, only its end). ``None`` when a
        street doesn't reach the next one along its ways (no crossing,
        or none reachable, or two equally near), or a turn between two
        legs disagrees with the message (``turn_side``; a turn it can't
        tell is accepted).
    """
    legs: list[Leg] = []
    walked: list[_Walk] = []
    corner = frozenset(sources)
    for index, (step, following) in enumerate(itertools.pairwise(steps[1:]), 1):
        street, next_street = split_shared_ways(
            street_matches(keys, step.street), street_matches(keys, following.street)
        )
        crossings = find_crossings(ways, street, next_street)
        graph = street_graph(ways, street)
        targets = frozenset(node for c in crossings for node in c.node_ids)
        walk = _Walk(graph, corner, step)
        if _same_street(keys, steps[index - 1].street, following.street):
            back = _walk_back(
                walk,
                targets,
                walked[-1] if walked else None,
                legs[-2] if len(legs) > 1 else None,
            )
            if back is None:
                return None
            before, leg = back
            if before is not None:
                legs[-1] = before
            # Where it actually started: walking it again must not move it.
            walk = walk._replace(sources=frozenset(leg.nodes[:1]))
            corner = frozenset(leg.nodes[-1:])
        else:
            nodes = walk_street(graph, corner, targets)
            if nodes is None:
                return None
            leg = _leg(graph, step.street, nodes)
            if legs and not _turn_agrees(legs[-1], leg, step.turn):
                return None
            (crossing,) = (c for c in crossings if nodes[-1] in c.node_ids)
            corner = frozenset(crossing.node_ids)
        legs.append(leg)
        walked.append(walk)
    return tuple(legs), corner


class _Walk(NamedTuple):
    """One street to walk: its graph, where the bus may start, its step."""

    graph: nx.Graph
    sources: frozenset[int]
    step: Step


def _same_street(keys: pl.DataFrame, first: str, second: str) -> bool:
    """Whether two names are one street: they match an OSM way in common.

    Not the same set: ``"Vine St"`` and ``"Vine"`` are one street, though
    ``"Vine"`` also matches a Vine Avenue elsewhere.
    """
    return not set(street_matches(keys, first)["way_id"]).isdisjoint(
        street_matches(keys, second)["way_id"]
    )


def _walk_back(
    walk: _Walk,
    targets: frozenset[int],
    previous: _Walk | None,
    turned_from: Leg | None,
) -> tuple[Leg | None, Leg] | None:
    """Walk a street that leads back onto the one the bus came from.

    The bus turns off a street and back onto it, so it can't turn back on
    where it turned off: the leg goes from one node of ``walk.sources``
    (the corner) to the nearest other target. On a divided road, the
    corner's nodes are the two carriageways' crossings, and which one the
    bus is on decides which way the leg goes. So each is tried in turn,
    with the previous leg walked again to end there, and only a single
    choice whose turns agree with the message is kept.

    Args:
        walk: This street.
        targets: Its crossings' nodes with the street after it.
        previous: The street walked before it, from where its leg
            started; ``None`` when this is the first leg.
        turned_from: The leg before that one, if any, to check the turn
            onto the previous leg walked again.

    Returns:
        ``(before, leg)``: the previous leg walked again (``None`` when
        this is the first leg), and this one, of at least two nodes.
        ``None`` when no choice or several agree.
    """
    choices = []
    for node in sorted(walk.sources & walk.graph.nodes):
        nodes = walk_street(walk.graph, {node}, targets - {node})
        if nodes is None:
            continue
        leg = _leg(walk.graph, walk.step.street, nodes)
        before = None
        if previous is not None:
            to_node = walk_street(previous.graph, previous.sources, {node})
            if to_node is None:
                continue
            before = _leg(previous.graph, previous.step.street, to_node)
            if not _turn_agrees(before, leg, walk.step.turn):
                continue
            if turned_from is not None and not _turn_agrees(
                turned_from, before, previous.step.turn
            ):
                continue
        choices.append((before, leg))
    if len(choices) != 1:
        return None
    return choices[0]


def _leg(graph: nx.Graph, street: str, nodes: tuple[int, ...]) -> Leg:
    """A ``Leg`` along ``nodes`` of ``graph``, with their points."""
    points = tuple((graph.nodes[n]["lon"], graph.nodes[n]["lat"]) for n in nodes)
    return Leg(street=street, nodes=nodes, points=points)


def _turn_agrees(before: Leg, after: Leg, turn: Turn) -> bool:
    """Whether turning from ``before`` onto ``after`` is ``turn``.

    A turn ``turn_side`` can't tell (a one-node leg, or straight on)
    counts as agreeing.
    """
    side = turn_side(before.points, after.points)
    return side is None or side == turn


def walk_to_route(
    steps: Sequence[Step],
    corner: Iterable[int],
    ways: pl.DataFrame,
    keys: pl.DataFrame,
    lines: Sequence[Line],
    rejoin_node: int | None,
) -> Leg | None:
    """Walk the last street from ``corner`` back onto the route.

    With a known rejoin (the last two streets' crossing, so usually
    ``corner`` itself), the walk must end on it. Without one, the
    last street isn't the route itself ("Right on Ridge, Left on Francis,
    Reg Rt"): the walk goes to its nearest node within
    ``REJOIN_RADIUS_M`` of ``lines``, and that node is the rejoin. But
    if ``corner`` is itself that near the route, where the bus gets back
    on can't be told (it would "rejoin" where it turned): no leg. The
    usual case is a two-street path ("via Harbison Ave, Right on
    Frankford"), whose corner is the start, on the route.

    Args:
        steps: The notice's ``route_steps``; at least two (the last
            street and the one before it, which ``corner`` is on).
        corner: Where the bus turns onto the last street (from
            ``walk_turns``).
        ways: The street cache.
        keys: ``street_key_table(ways)``.
        lines: The affected shapes, as ``[lon, lat]`` lists.
        rejoin_node: The known rejoin's node, or ``None``.

    Returns:
        The last leg (one node when the bus is back on the route at
        ``corner``), or ``None``: the rejoin or the route isn't reachable
        along the last street, two targets are equally near, or (no
        rejoin) ``corner`` is already near the route.
    """
    corner = frozenset(corner)
    _, last = split_shared_ways(
        street_matches(keys, steps[-2].street), street_matches(keys, steps[-1].street)
    )
    graph = street_graph(ways, last)
    if rejoin_node is not None:
        targets: set[int] = {rejoin_node}
    else:
        targets = _near_route(graph, lines)
        if targets & corner:
            return None
    nodes = walk_street(graph, corner, targets)
    if nodes is None:
        return None
    return _leg(graph, steps[-1].street, nodes)


def walk_lead_in(
    steps: Sequence[Step],
    start: int,
    ways: pl.DataFrame,
    keys: pl.DataFrame,
    lines: Sequence[Line],
) -> Leg | None:
    """Walk the ``via`` street from where it leaves the route to the start.

    The start (the crossing the alert names) can sit off the route: route
    79's "EB via Graysferry, Right on Washington" starts at Grays Ferry &
    Washington, ~390 m past where the route leaves Grays Ferry. The lead-in
    is ``steps[0]``'s street walked from the start to its nearest node
    within ``REJOIN_RADIUS_M`` of ``lines``, then reversed. Real starts sit
    either within 30 m of their shapes or about 70-400 m off, so the
    radius tells the two apart.

    Not checked here: the nearest node can be *ahead* of the start, where
    the route meets the street again; the turn at the start (``steps[1]``)
    is what tells.

    Args:
        steps: The notice's ``route_steps``; at least two (the ``via``
            street and the one turned onto at the start).
        start: The start point's node.
        ways: The street cache.
        keys: ``street_key_table(ways)``.
        lines: The affected shapes, as ``[lon, lat]`` lists.

    Returns:
        The lead-in leg in travel order, ending at ``start``; or ``None``
        when the start is itself within ``REJOIN_RADIUS_M`` of ``lines``
        (no lead-in needed), isn't on the ``via`` street, or the street
        doesn't reach the route (or reaches two places equally near).
    """
    via, _ = split_shared_ways(
        street_matches(keys, steps[0].street), street_matches(keys, steps[1].street)
    )
    graph = street_graph(ways, via)
    targets = _near_route(graph, lines)
    if start in targets:
        return None
    nodes = walk_street(graph, {start}, targets)
    if nodes is None:
        return None
    return _leg(graph, steps[0].street, nodes[::-1])


def _near_route(graph: nx.Graph, lines: Sequence[Line]) -> set[int]:
    """The nodes of ``graph`` within ``REJOIN_RADIUS_M`` of any of ``lines``."""
    return {
        node
        for node, data in graph.nodes(data=True)
        if any(
            distance_to_line_m(data["lon"], data["lat"], line) <= REJOIN_RADIUS_M
            for line in lines
        )
    }
