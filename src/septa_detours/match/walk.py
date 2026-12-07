"""Walk a detour along one named street at a time.

The message says which streets to take (``"Left on Washington, Right on
Broad"``); each leg follows one street's OSM ways from where the bus
turned onto it to where it turns off. So each leg's graph is that street
alone (plus the short links that join it to itself at a junction), a few
dozen nodes: never a routing engine choosing its own streets.

Graphs are networkx ``Graph`` objects: nodes are OSM node IDs with
``lon``/``lat`` attributes, edges join consecutive nodes of a way and
carry their ``length_m``.
"""

import itertools
from collections.abc import Iterable
from typing import Literal

import networkx as nx
import polars as pl

from septa_detours.geo import Line, LonLat, metres_between

JUNCTION_LINK_M = 50.0
"""Longest way of another name that can join a street to itself.

At Tinicum Blvd & 89th St, Tinicum's ways meet only through a loop about
30 m across whose pieces OSM names 89th St. A link starts and ends on
the street, so it can't take the bus anywhere new; the cap keeps it to
a junction, not a side street that happens to come back.
"""


def street_graph(ways: pl.DataFrame, selected: pl.DataFrame) -> nx.Graph:
    """Build the graph of the selected ways: one street, as the bus can walk it.

    Undirected: the cache has no one-way tags, and the message already says
    which streets the bus takes. A node shared by two ways (where one way
    ends and the next begins, or a crossing of two selected ways) is one
    graph node, which is what joins the ways into a street. Also joined
    in: links, the ways of other names whose two ends are both on the
    street and that are at most ``JUNCTION_LINK_M`` long.

    Args:
        ways: The street cache (``streets.cache.read_street_cache``).
        selected: The street's ways (``way_id`` column, e.g. from
            ``streets.street_matches``).

    Returns:
        The graph; empty when no way is selected. A way's lone node (a
        one-node way) is a node with no edges. Nothing changes a graph
        once built, so one can be shared (``lookup.StreetLookup``).
    """
    graph = nx.Graph()
    rows = ways.join(selected.select("way_id"), on="way_id", how="semi")
    for node_ids, coordinates in rows.select("node_ids", "coordinates").iter_rows():
        _add_way(graph, node_ids, coordinates)
    ends = pl.Series(list(graph.nodes), dtype=pl.Int64).implode()
    candidates = ways.join(rows, on="way_id", how="anti").filter(
        pl.col("node_ids").list.first().is_in(ends)
        & pl.col("node_ids").list.last().is_in(ends)
    )
    for node_ids, coordinates in candidates.select(
        "node_ids", "coordinates"
    ).iter_rows():
        lengths = map(metres_between, coordinates, coordinates[1:])
        if sum(lengths) <= JUNCTION_LINK_M:
            _add_way(graph, node_ids, coordinates)
    return graph


def _add_way(graph: nx.Graph, node_ids: list[int], coordinates: Line) -> None:
    """Add one way's nodes and the edges between consecutive ones."""
    for node_id, (lon, lat) in zip(node_ids, coordinates, strict=True):
        graph.add_node(node_id, lon=lon, lat=lat)
    for (a, a_point), (b, b_point) in itertools.pairwise(
        zip(node_ids, coordinates, strict=True)
    ):
        graph.add_edge(a, b, length_m=metres_between(a_point, b_point))


def walk_street(
    graph: nx.Graph, sources: Iterable[int], targets: Iterable[int]
) -> tuple[int, ...] | None:
    """The shortest walk along ``graph`` from any source to the nearest target.

    ``sources`` is where the bus is (the nodes of the crossing it turned
    onto this street at); ``targets`` is where it may turn off (the nodes
    of every crossing with the next street). The nearest target by
    ``length_m`` is the turn: "Left on Washington, Right on Broad" means
    the first Broad.

    Args:
        graph: One street, from ``street_graph``.
        sources: Node IDs; those not on the street are ignored.
        targets: Node IDs; those not on the street are ignored.

    Returns:
        The walk's node IDs, source first, target last. One node when a
        source is itself a target (the next turn is at the same corner).
        ``None`` when no source is on the street, no target can be reached
        from one, or two targets are exactly as near (never guessed).
    """
    starts = {node for node in sources if node in graph}
    if not starts:
        return None
    lengths, paths = nx.multi_source_dijkstra(graph, starts, weight="length_m")
    reached = sorted((lengths[node], node) for node in set(targets) if node in lengths)
    if not reached:
        return None
    if len(reached) > 1 and reached[0][0] == reached[1][0]:
        return None
    return tuple(paths[reached[0][1]])


TURN_LOOK_M = 100.0
"""How far along each walk a turn's directions are read.

Not just the segments at the corner: ``South Penn Square`` leaves 15th
St almost straight south for ~45 m before curving east, so the first
segments say "right" where the turn is "left". Read anywhere from 30
to 200 m out, every real turn checked agrees with its message.
"""


type Side = Literal["left", "right"]
"""Which way a turn goes (``model.Turn`` without ``"via"``)."""


def turn_side(incoming: Line, outgoing: Line) -> Side | None:
    """Which way the bus turns where ``incoming`` ends and ``outgoing`` starts.

    Directions are read over ``TURN_LOOK_M``: from the first point at
    least that far back along ``incoming`` to the corner, and from the
    corner to the first point at least that far along ``outgoing`` (a
    shorter walk: its far end). Left or right is the sign of their cross
    product (positive: left, as x is east and y north); scaling longitude
    to metres wouldn't change the sign.

    Args:
        incoming: ``[lon, lat]`` points in travel order, ending at the
            corner.
        outgoing: ``[lon, lat]`` points in travel order, starting at the
            corner (``outgoing[0]`` is the corner used).

    Returns:
        ``"left"``, ``"right"``, or ``None`` when either walk has fewer
        than two points (no direction) or the directions are exactly in
        line.
    """
    if len(incoming) < 2 or len(outgoing) < 2:
        return None
    corner = outgoing[0]
    back = _point_along(incoming[::-1])
    ahead = _point_along(outgoing)
    cross = (corner[0] - back[0]) * (ahead[1] - corner[1]) - (corner[1] - back[1]) * (
        ahead[0] - corner[0]
    )
    if cross == 0:
        return None
    return "left" if cross > 0 else "right"


def _point_along(points: Line) -> LonLat:
    """The first point at least ``TURN_LOOK_M`` along ``points``, else the last."""
    walked = 0.0
    for previous, point in itertools.pairwise(points):
        walked += metres_between(previous, point)
        if walked >= TURN_LOOK_M:
            return point
    return points[-1]
