"""Tests for match/path.py: a detour's path from its steps.

A hand-built grid near 17th & Washington (lon ~ -75, lat ~ 40): 17th and
Broad run north-south, Washington and Reed east-west. Route 2's real
detour has this shape: "SB via 17th, Left on Washington, Right on Broad,
Right on Passyunk, Left on 17th, Reg Rt" (Reed stands in for Passyunk,
which runs diagonally).
"""

import polars as pl
import pytest

from septa_detours.geo import Line, NearLine
from septa_detours.match.path import (
    DetourPath,
    Leg,
    detour_path,
    walk_lead_in,
    walk_to_route,
    walk_turns,
)
from septa_detours.match.place import REJOIN_RADIUS_M
from septa_detours.match.streets import street_key_table
from septa_detours.model import RoutePoint, Step, Turn
from septa_detours.streets.load import STREET_WAYS_SCHEMA

LON, LAT = -75.1716, 39.9385
STEP = 0.001
"""One grid block: ~85 m east-west, ~111 m north-south."""


def node(x: int, y: int) -> int:
    """The node ID at grid point ``(x, y)`` (x east, y north; -1..3)."""
    return 1000 + 10 * (x + 1) + (y + 2)


def point(x: int, y: int) -> tuple[float, float]:
    return (LON + x * STEP, LAT + y * STEP)


def make_ways(ways: list[tuple[int, str, list[tuple[int, int]]]]) -> pl.DataFrame:
    """A street-cache frame from ``(way_id, osm_name, [(x, y), ...])``."""
    rows = [
        (
            way_id,
            name,
            "residential",
            [node(x, y) for x, y in grid],
            [list(point(x, y)) for x, y in grid],
        )
        for way_id, name, grid in ways
    ]
    return pl.DataFrame(rows, schema=STREET_WAYS_SCHEMA, orient="row")


SOUTH = [2, 1, 0, -1, -2]
EAST = [-1, 0, 1, 2, 3]
GRID = make_ways(
    [
        (1, "South 17th Street", [(0, y) for y in SOUTH]),
        (2, "South Broad Street", [(2, y) for y in SOUTH]),
        (3, "Washington Avenue", [(x, 0) for x in EAST]),
        (4, "Reed Street", [(x, -1) for x in EAST]),
    ]
)
KEYS = street_key_table(GRID)
START = node(0, 0)  # 17th & Washington


def steps(*pairs: tuple[Turn, str]) -> list[Step]:
    return [Step(turn=turn, street=street) for turn, street in pairs]


ROUTE_2 = steps(
    ("via", "17th"),
    ("left", "Washington"),
    ("right", "Broad"),
    ("right", "Reed"),
    ("left", "17th"),
)


def leg(street: str, *grid: tuple[int, int]) -> Leg:
    return Leg(
        street=street,
        nodes=tuple(node(x, y) for x, y in grid),
        points=tuple(point(x, y) for x, y in grid),
    )


def test_route_2_walks_each_street_to_the_next() -> None:
    assert walk_turns(ROUTE_2, {START}, GRID, KEYS) == (
        (
            leg("Washington", (0, 0), (1, 0), (2, 0)),
            leg("Broad", (2, 0), (2, -1)),
            leg("Reed", (2, -1), (1, -1), (0, -1)),
        ),
        frozenset({node(0, -1)}),
    )


def test_two_steps_have_no_legs() -> None:
    path = steps(("via", "17th"), ("left", "Washington"))
    assert walk_turns(path, {START}, GRID, KEYS) == ((), frozenset({START}))


def test_a_turn_against_the_message_is_no_path() -> None:
    # East on Washington, then south on Broad: a right, not a left.
    wrong = [*ROUTE_2[:2], Step(turn="left", street="Broad"), *ROUTE_2[3:]]
    assert walk_turns(wrong, {START}, GRID, KEYS) is None


def test_the_first_turn_is_not_checked_here() -> None:
    # Onto Washington from the route: the caller's job (needs the route).
    first_wrong = [ROUTE_2[0], Step(turn="right", street="Washington"), *ROUTE_2[2:]]
    assert walk_turns(first_wrong, {START}, GRID, KEYS) is not None


@pytest.mark.parametrize(
    "path",
    [
        # Washington and Reed never cross.
        steps(
            ("via", "17th"), ("left", "Washington"), ("right", "Reed"), ("left", "17th")
        ),
        # No such street.
        steps(
            ("via", "17th"), ("left", "Walnut"), ("right", "Broad"), ("left", "17th")
        ),
        steps(
            ("via", "17th"),
            ("left", "Washington"),
            ("right", "Walnut"),
            ("left", "17th"),
        ),
    ],
)
def test_streets_that_dont_meet_are_no_path(path: list[Step]) -> None:
    assert walk_turns(path, {START}, GRID, KEYS) is None


def test_start_off_the_first_street_is_no_path() -> None:
    # Broad & Reed isn't on Washington.
    assert walk_turns(ROUTE_2, {node(2, -1)}, GRID, KEYS) is None


def test_nearest_crossing_from_the_start() -> None:
    # From Washington at x=-1, east: 17th is the first crossing, not Broad.
    path = steps(("via", "Reed"), ("left", "Washington"), ("right", "17th"))
    assert walk_turns(path, {node(-1, 0)}, GRID, KEYS) == (
        (leg("Washington", (-1, 0), (0, 0)),),
        frozenset({node(0, 0)}),
    )


def extra_way(way_id: int, name: str, nodes: list[tuple[int, float, float]]):
    """One more way with free node IDs and points: ``(node, lon, lat)``."""
    return pl.DataFrame(
        [
            (
                way_id,
                name,
                "residential",
                [n for n, _, _ in nodes],
                [[lon, lat] for _, lon, lat in nodes],
            )
        ],
        schema=STREET_WAYS_SCHEMA,
        orient="row",
    )


def test_next_leg_starts_from_the_nearest_node_of_a_wide_crossing() -> None:
    # A Washington slip road joins Broad at node 5000, ~55 m north of the
    # main corner: the crossing has two nodes. Heading north to Federal,
    # the Broad leg starts at the slip road's node, the nearer one.
    slip = (5000, LON + 2 * STEP, LAT + 0.5 * STEP)
    broad = [(node(2, y), *point(2, y)) for y in (2, 1)]
    broad += [slip] + [(node(2, y), *point(2, y)) for y in (0, -1, -2)]
    ways = pl.concat(
        [
            GRID.filter(pl.col("way_id") != 2),
            extra_way(2, "South Broad Street", broad),
            extra_way(5, "Washington Avenue", [(node(1, 0), *point(1, 0)), slip]),
            extra_way(6, "Federal Street", [(node(x, 1), *point(x, 1)) for x in EAST]),
        ]
    )
    path = steps(
        ("via", "17th"), ("left", "Washington"), ("left", "Broad"), ("left", "Federal")
    )
    result = walk_turns(path, {START}, ways, street_key_table(ways))
    assert result is not None
    legs, corner = result
    assert [leg.nodes for leg in legs] == [
        (node(0, 0), node(1, 0), node(2, 0)),
        (5000, node(2, 1)),
    ]
    assert corner == frozenset({node(2, 1)})


def test_a_turn_that_cant_be_told_is_accepted() -> None:
    # Passyunk runs diagonally through 17th & Washington: the Washington
    # leg is one node (the turn off it is at the corner it turned on at),
    # so the turn onto Passyunk can't be told, whatever the message says.
    passyunk = [(node(x, -x), *point(x, -x)) for x in (-1, 0, 1)]
    ways = pl.concat([GRID, extra_way(5, "East Passyunk Avenue", passyunk)])
    path = steps(
        ("via", "17th"),
        ("left", "Washington"),
        ("right", "Passyunk"),
        ("right", "Reed"),
    )
    result = walk_turns(path, {START}, ways, street_key_table(ways))
    assert result is not None
    legs, corner = result
    assert [leg.nodes for leg in legs] == [(START,), (START, node(1, -1))]
    assert corner == frozenset({node(1, -1)})


def divided(*ways: tuple[int, str, list[tuple[int, float, float]]]) -> pl.DataFrame:
    """Ways from ``(way_id, osm_name, [(node, x, y)])``, in grid blocks."""
    return pl.concat(
        [
            extra_way(way_id, name, [(n, *point_at(x, y)) for n, x, y in nodes])
            for way_id, name, nodes in ways
        ]
    )


def point_at(x: float, y: float) -> tuple[float, float]:
    return (LON + x * STEP, LAT + y * STEP)


# Tinicum Blvd: two carriageways 0.3 blocks (~25 m) apart, x=0 (west,
# southbound) and x=0.3 (east, northbound), joined only by 90th (y=0) and
# 88th (y=2). Each cross street's two corners are one crossing.
TINICUM = divided(
    (1, "Tinicum Boulevard", [(10, 0, 3), (12, 0, 2), (11, 0, 0), (13, 0, -1)]),
    (2, "Tinicum Boulevard", [(23, 0.3, -1), (21, 0.3, 0), (22, 0.3, 2), (20, 0.3, 3)]),
    (3, "South 90th Street", [(30, -1, 0), (11, 0, 0), (21, 0.3, 0), (31, 1, 0)]),
    (4, "South 88th Street", [(40, -1, 2), (12, 0, 2), (22, 0.3, 2), (41, 1, 2)]),
)


def test_a_u_turn_across_a_divided_road() -> None:
    # Route 37 WB: south on the west carriageway to 90th, left (east)
    # across the median, left (north) up the east one, left on 88th.
    path = steps(
        ("via", "Tinicum Blvd"),
        ("left", "90th St"),
        ("left", "Tinicum Blvd"),
        ("left", "88th St"),
    )
    result = walk_turns(path, {11}, TINICUM, street_key_table(TINICUM))
    assert result is not None
    legs, corner = result
    assert [leg.nodes for leg in legs] == [(11, 21), (21, 22)]
    assert corner == frozenset({12, 22})


# Vine St: carriageways at y=0 (eastbound) and y=0.3 (westbound), both
# crossing Broad (x=0) and 13th (x=2). 13th leans, so from Broad the
# westbound carriageway reaches it first: a walk that didn't look ahead
# would take the wrong one. The bus comes up Broad from Race (y=-1).
VINE = divided(
    (1, "North Broad Street", [(10, 0, -1), (11, 0, 0), (12, 0, 0.3), (13, 0, 1)]),
    (5, "Race Street", [(50, -1, -1), (10, 0, -1), (51, 1, -1)]),
    (2, "Vine Street", [(11, 0, 0), (21, 2.05, 0)]),
    (3, "Vine Street", [(22, 2, 0.3), (12, 0, 0.3)]),
    (4, "North 13th Street", [(30, 2.1, -1), (21, 2.05, 0), (22, 2, 0.3), (31, 2, 1)]),
)
VINE_KEYS = street_key_table(VINE)


def vine_steps(back_onto_vine: Turn, then: Turn) -> list[Step]:
    return steps(
        ("via", "Race"),
        ("left", "Broad"),
        ("right", "Vine"),
        ("left", "13th"),
        (back_onto_vine, "Vine"),
        (then, "Broad"),
    )


def test_a_u_turn_picks_the_carriageway_its_turns_agree_with() -> None:
    # Route 27: north on Broad, right on Vine (east, the south
    # carriageway), left on 13th (north), left on Vine (west), right on
    # Broad (north).
    result = walk_turns(vine_steps("left", "right"), {10}, VINE, VINE_KEYS)
    assert result is not None
    legs, corner = result
    assert [leg.nodes for leg in legs] == [(10, 11), (11, 21), (21, 22), (22, 12)]
    assert corner == frozenset({11, 12})


def test_a_u_turn_back_onto_the_street_written_another_way() -> None:
    # "Right on Vine St, ..., Left on Vine", and "Vine" also matches a
    # Vine Avenue far off.
    ways = pl.concat([VINE, divided((9, "Vine Avenue", [(90, 40, 40), (91, 41, 40)]))])
    path = vine_steps("left", "right")
    path[2] = Step(turn="right", street="Vine St")
    result = walk_turns(path, {10}, ways, street_key_table(ways))
    assert result is not None
    assert [leg.nodes for leg in result[0]] == [(10, 11), (11, 21), (21, 22), (22, 12)]


def test_a_u_turn_whose_turns_never_agree_is_no_path() -> None:
    # Right off Vine onto 13th then right back onto Vine: from either
    # carriageway one of the two turns is a left.
    assert walk_turns(vine_steps("right", "right"), {10}, VINE, VINE_KEYS) is None


def test_a_u_turn_checks_the_turn_onto_the_leg_walked_again() -> None:
    # The eastbound carriageway leaves Broad heading west and loops round
    # to 13th, so walked again to end there, the Vine leg is a left off
    # Broad, not the message's right. The westbound one's turn onto 13th
    # is a right. Neither choice agrees.
    loop = [(11, 0, 0), (60, -0.5, 0), (61, -0.5, -0.6), (62, 2, -0.6), (21, 2.05, 0)]
    ways = pl.concat(
        [VINE.filter(pl.col("way_id") != 2), divided((2, "Vine Street", loop))]
    )
    path = vine_steps("left", "right")
    assert walk_turns(path, {10}, ways, street_key_table(ways)) is None


def test_a_corner_that_cant_be_walked_is_not_a_choice() -> None:
    # 13th is broken between the carriageways, and a Vine slip road
    # (y=0.6) is a third corner of the crossing. From 21, 13th leads
    # nowhere; the Vine leg can't reach 24; so 22 is the only choice.
    ways = pl.concat(
        [
            VINE.filter(pl.col("way_id") != 4),
            divided(
                (4, "North 13th Street", [(30, 2.1, -1), (21, 2.05, 0)]),
                (6, "North 13th Street", [(22, 2, 0.3), (24, 2, 0.6), (31, 2, 1)]),
                (7, "Vine Street", [(24, 2, 0.6), (70, 1, 0.6)]),
            ),
        ]
    )
    path = vine_steps("left", "right")[:-1]
    result = walk_turns(path, {10}, ways, street_key_table(ways))
    assert result is not None
    assert [leg.nodes for leg in result[0]] == [(10, 11), (12, 22), (22, 24)]


def test_a_leg_walked_back_keeps_where_it_started() -> None:
    # Round the block east of 13th and back: right on Vine (the loop from
    # the westbound carriageway to the eastbound), then right on 13th.
    # Walking the first 13th leg again must not shrink it to its end.
    loop = [(22, 2, 0.3), (71, 3.5, 0.3), (70, 3.5, 0), (21, 2.05, 0)]
    ways = pl.concat(
        [
            VINE,
            divided(
                (6, "Vine Street", loop),
                (8, "Callowhill Street", [(13, 0, 1), (31, 2, 1)]),
            ),
        ]
    )
    path = steps(
        ("via", "Race"),
        ("left", "Broad"),
        ("right", "Vine"),
        ("left", "13th"),
        ("right", "Vine"),
        ("right", "13th"),
        ("right", "Callowhill"),
    )
    result = walk_turns(path, {10}, ways, street_key_table(ways))
    assert result is not None
    assert [leg.nodes for leg in result[0]] == [
        (10, 11),
        (11, 21),
        (21, 22),
        (22, 71, 70, 21),
        (21, 22, 31),
    ]


def test_a_u_turn_that_two_corners_agree_on_is_no_path() -> None:
    # Started from both Broad & Vine corners at once, with no leg before
    # 13th to tell them apart (Vine is the via street): never a guess.
    path = steps(
        ("via", "Vine"), ("left", "13th"), ("left", "Vine"), ("right", "Broad")
    )
    assert walk_turns(path, {21, 22}, VINE, VINE_KEYS) is None


def route(*lines: Line) -> list[NearLine]:
    """The affected shapes as the matcher passes them."""
    return [NearLine(line, REJOIN_RADIUS_M) for line in lines]


# walk_to_route. Route lines as [lon, lat] lists, along grid streets.
ON_17TH = [list(point(0, 2)), list(point(0, -2))]
ON_BROAD = [list(point(2, 2)), list(point(2, -2))]


def test_known_rejoin_at_the_corner_is_a_one_node_leg() -> None:
    # Route 2: "..., Right on Reed, Left on 17th": back on 17th at Reed.
    rejoin = node(0, -1)
    assert walk_to_route(ROUTE_2, {rejoin}, GRID, KEYS, route(ON_17TH), rejoin) == leg(
        "17th", (0, -1)
    )


def test_known_rejoin_further_along_the_last_street() -> None:
    assert walk_to_route(
        ROUTE_2, {node(0, -1)}, GRID, KEYS, route(ON_17TH), node(0, -2)
    ) == leg("17th", (0, -1), (0, -2))


def test_known_rejoin_off_the_last_street_is_no_leg() -> None:
    assert (
        walk_to_route(ROUTE_2, {node(0, -1)}, GRID, KEYS, route(ON_17TH), node(2, -1))
        is None
    )


# Route on Broad; the detour comes down 17th and turns onto Reed, which
# isn't the route: Reed is walked east until it's back on Broad.
VIA_BROAD = steps(
    ("via", "Broad"), ("right", "Washington"), ("left", "17th"), ("left", "Reed")
)


def test_no_rejoin_walks_the_last_street_back_to_the_route() -> None:
    assert walk_to_route(
        VIA_BROAD, {node(0, -1)}, GRID, KEYS, route(ON_BROAD), None
    ) == leg("Reed", (0, -1), (1, -1), (2, -1))


def test_no_rejoin_the_route_counts_within_the_rejoin_radius() -> None:
    # A line 0.0002 deg (~17 m) east of Broad: Broad's nodes are in reach.
    near = [[lon + 0.0002, lat] for lon, lat in ON_BROAD]
    assert walk_to_route(
        VIA_BROAD, {node(0, -1)}, GRID, KEYS, route(near), None
    ) == leg("Reed", (0, -1), (1, -1), (2, -1))
    # ~51 m east (0.0006 deg): out of reach, and so is x=3 (~34 m beyond).
    far = [[lon + 0.0006, lat] for lon, lat in ON_BROAD]
    assert walk_to_route(VIA_BROAD, {node(0, -1)}, GRID, KEYS, route(far), None) is None


def test_no_rejoin_any_line_will_do() -> None:
    assert walk_to_route(
        VIA_BROAD, {node(0, -1)}, GRID, KEYS, route(ON_17TH[:1] * 2, ON_BROAD), None
    ) == leg("Reed", (0, -1), (1, -1), (2, -1))


def test_no_rejoin_and_no_lines_is_no_leg() -> None:
    assert walk_to_route(VIA_BROAD, {node(0, -1)}, GRID, KEYS, route(), None) is None


def test_no_rejoin_from_a_corner_on_the_route_is_no_leg() -> None:
    # "via 17th, Left on Washington": the corner is on 17th, the route; where
    # the bus gets back on isn't said. (Washington meets 17th only there.)
    path = steps(("via", "17th"), ("left", "Washington"))
    assert walk_to_route(path, {START}, GRID, KEYS, route(ON_17TH), None) is None
    # Even when the street reaches the route again further on.
    assert (
        walk_to_route(path, {START}, GRID, KEYS, route(ON_17TH, ON_BROAD), None) is None
    )


def test_corner_may_be_any_iterable() -> None:
    corner = (n for n in [node(0, -1)])
    assert walk_to_route(VIA_BROAD, corner, GRID, KEYS, route(ON_BROAD), None) == leg(
        "Reed", (0, -1), (1, -1), (2, -1)
    )


# walk_lead_in. Like route 79's "EB via Graysferry, Right on Washington":
# the route comes east on Washington and turns north up 17th, but the alert
# names the start where the detour turns, at Broad, two blocks further east.
EAST_THEN_NORTH = [list(point(-1, 0)), list(point(0, 0)), list(point(0, 2))]
LEAD_IN = steps(("via", "Washington"), ("right", "Broad"), ("left", "Reed"))


def test_lead_in_walks_the_via_street_from_the_route_to_the_start() -> None:
    # Nearest of the two Washington nodes on the route: 17th, not x=-1.
    assert walk_lead_in(LEAD_IN, node(2, 0), GRID, KEYS, route(EAST_THEN_NORTH)) == leg(
        "Washington", (0, 0), (1, 0), (2, 0)
    )


def test_no_lead_in_from_a_start_on_the_route() -> None:
    assert walk_lead_in(LEAD_IN, node(2, 0), GRID, KEYS, route(ON_BROAD)) is None
    # Even when the via street is on the route further back too.
    assert (
        walk_lead_in(LEAD_IN, node(2, 0), GRID, KEYS, route(EAST_THEN_NORTH, ON_BROAD))
        is None
    )


def test_no_lead_in_from_a_start_off_the_via_street() -> None:
    # Broad & Reed isn't on Washington.
    assert (
        walk_lead_in(LEAD_IN, node(2, -1), GRID, KEYS, route(EAST_THEN_NORTH)) is None
    )


def test_no_lead_in_when_the_via_street_never_meets_the_route() -> None:
    on_reed = [list(point(-1, -1)), list(point(3, -1))]  # ~111 m south
    assert walk_lead_in(LEAD_IN, node(2, 0), GRID, KEYS, route(on_reed)) is None
    assert walk_lead_in(LEAD_IN, node(2, 0), GRID, KEYS, route()) is None


def test_lead_in_leaves_out_ways_the_next_street_claims() -> None:
    # As in walk_turns: a way both names match goes to the more specific
    # one ("Washington Ave" names a type), so Washington isn't the via
    # street here and the start isn't on it.
    path = steps(("via", "Washington"), ("right", "Washington Ave"))
    assert walk_lead_in(path, node(2, 0), GRID, KEYS, route(EAST_THEN_NORTH)) is None


def test_lead_in_route_counts_within_the_rejoin_radius() -> None:
    # The route ~17 m (0.00015 deg lat) south of Washington: in reach.
    near = [[lon, lat - 0.00015] for lon, lat in EAST_THEN_NORTH[:2]]
    assert walk_lead_in(LEAD_IN, node(2, 0), GRID, KEYS, route(near)) == leg(
        "Washington", (0, 0), (1, 0), (2, 0)
    )
    # ~33 m (0.0003 deg): out of reach.
    far = [[lon, lat - 0.0003] for lon, lat in EAST_THEN_NORTH[:2]]
    assert walk_lead_in(LEAD_IN, node(2, 0), GRID, KEYS, route(far)) is None


# detour_path.


def start_at(x: int, y: int) -> RoutePoint:
    lon, lat = point(x, y)
    return RoutePoint(node_id=node(x, y), lon=lon, lat=lat)


def test_route_2_path_to_its_known_rejoin() -> None:
    rejoin = start_at(0, -1)
    path = detour_path(ROUTE_2, start_at(0, 0), rejoin, GRID, KEYS, route(ON_17TH))
    assert path == DetourPath(
        line=tuple(
            point(x, y) for x, y in [(0, 0), (1, 0), (2, 0), (2, -1), (1, -1), (0, -1)]
        ),
        rejoin=rejoin,
    )


def test_path_without_a_rejoin_finds_one() -> None:
    # From Broad & Washington: west, down 17th, east on Reed back to Broad.
    path = detour_path(VIA_BROAD, start_at(2, 0), None, GRID, KEYS, route(ON_BROAD))
    assert path == DetourPath(
        line=tuple(
            point(x, y) for x, y in [(2, 0), (1, 0), (0, 0), (0, -1), (1, -1), (2, -1)]
        ),
        rejoin=start_at(2, -1),
    )


def test_the_turn_onto_the_last_street_must_agree() -> None:
    # South on 17th, then east on Reed: a left.
    wrong = [*VIA_BROAD[:-1], Step(turn="right", street="Reed")]
    assert detour_path(wrong, start_at(2, 0), None, GRID, KEYS, route(ON_BROAD)) is None


def test_a_rejoin_at_the_start_counts_as_none() -> None:
    # Round the block back to 17th & Washington, the start: tier B's rejoin
    # would be the start itself. Without it, the corner is on the route.
    loop = [
        *ROUTE_2[:4],
        Step(turn="right", street="17th"),
        Step(turn="right", street="Washington"),
    ]
    start = start_at(0, 0)
    assert detour_path(loop, start, start, GRID, KEYS, route(ON_17TH)) is None


@pytest.mark.parametrize(
    "path",
    [
        [],
        steps(("via", "17th")),
        # A middle street that doesn't reach the next one.
        steps(
            ("via", "17th"), ("left", "Washington"), ("right", "Reed"), ("left", "17th")
        ),
    ],
)
def test_no_path(path: list[Step]) -> None:
    assert (
        detour_path(path, start_at(0, 0), start_at(0, -1), GRID, KEYS, route(ON_17TH))
        is None
    )


def test_last_street_failing_is_no_path() -> None:
    # The known rejoin isn't on 17th.
    assert (
        detour_path(
            ROUTE_2, start_at(0, 0), start_at(2, -2), GRID, KEYS, route(ON_17TH)
        )
        is None
    )


# Route on Broad; the detour goes west on Washington, down 17th and east on
# Reed back to Broad. Reed Square, a dead end, crosses 17th first, like
# South Washington Square for route 57's "Left on 6th, Left on Washington".
FURTHER = [
    (1, "South 17th Street", [(0, y) for y in SOUTH]),
    (2, "South Broad Street", [(2, y) for y in SOUTH]),
    (3, "Washington Avenue", [(x, 2) for x in EAST]),
    (4, "Reed Square", [(-1, 1), (0, 1)]),
    (5, "Reed Street", [(0, 0), (1, 0), (2, 0)]),
]
VIA_BROAD_FROM_WASHINGTON = steps(
    ("via", "Broad"), ("right", "Washington"), ("left", "17th"), ("left", "Reed")
)


def further_path(
    path: list[Step], ways: list[tuple[int, str, list[tuple[int, int]]]]
) -> DetourPath | None:
    frame = make_ways(ways)
    keys = street_key_table(frame)
    return detour_path(path, start_at(2, 2), None, frame, keys, route(ON_BROAD))


def test_the_last_turn_is_at_the_crossing_that_leads_back() -> None:
    assert further_path(VIA_BROAD_FROM_WASHINGTON, FURTHER) == DetourPath(
        line=line_of((2, 2), (1, 2), (0, 2), (0, 1), (0, 0), (1, 0), (2, 0)),
        rejoin=start_at(2, 0),
    )


def test_a_crossing_the_street_doesnt_reach_is_skipped() -> None:
    # Another 17th and Reed, which the 17th walked never reaches.
    elsewhere = [
        (6, "17th Street", [(3, -1), (3, -2)]),
        (7, "Reed Avenue", [(3, -2), (1, -2)]),
    ]
    assert further_path(VIA_BROAD_FROM_WASHINGTON, [*FURTHER, *elsewhere]) == (
        further_path(VIA_BROAD_FROM_WASHINGTON, FURTHER)
    )


def test_two_crossings_that_lead_back_are_no_path() -> None:
    also = (6, "Reed Avenue", [(0, -1), (1, -1), (2, -1)])
    assert further_path(VIA_BROAD_FROM_WASHINGTON, [*FURTHER, also]) is None


def test_a_further_crossing_checks_the_turn_before_it() -> None:
    # West on Washington, then south on 17th: a left, not a right.
    wrong = [*VIA_BROAD_FROM_WASHINGTON[:2], Step(turn="right", street="17th")]
    assert further_path([*wrong, VIA_BROAD_FROM_WASHINGTON[3]], FURTHER) is None


def test_a_further_crossing_checks_the_turn_onto_the_last_street() -> None:
    # South on 17th, then east on Reed: a left, not a right.
    wrong = [*VIA_BROAD_FROM_WASHINGTON[:3], Step(turn="right", street="Reed")]
    assert further_path(wrong, FURTHER) is None


def test_no_further_crossing_back_onto_the_street_before() -> None:
    # Back onto Washington, which 17th crosses once: _walk_back's case,
    # never a U-turn walked as two legs of one street.
    back = [*VIA_BROAD_FROM_WASHINGTON[:3], Step(turn="left", street="Washington")]
    assert further_path(back, FURTHER) is None


def test_a_single_point_is_no_path() -> None:
    # Node 9999 sits exactly on the start (OSM has such duplicates): walking
    # to it goes nowhere.
    lon, lat = point(0, 0)
    ways = pl.concat(
        [GRID, extra_way(5, "Washington Avenue", [(START, lon, lat), (9999, lon, lat)])]
    )
    rejoin = RoutePoint(node_id=9999, lon=lon, lat=lat)
    two = steps(("via", "17th"), ("left", "Washington"))
    keys = street_key_table(ways)
    assert walk_to_route(two, {START}, ways, keys, route(ON_17TH), 9999) == Leg(
        "Washington", (START, 9999), (point(0, 0), point(0, 0))
    )
    assert detour_path(two, start_at(0, 0), rejoin, ways, keys, route(ON_17TH)) is None


# detour_path with a start off the route, like route 79: the route comes
# east on Washington and turns south down 17th; the alert's start is two
# blocks further east, at Broad, and the detour comes back round the block.
EAST_THEN_SOUTH = [list(point(-1, 0)), list(point(0, 0)), list(point(0, -2))]
ROUND_THE_BLOCK = steps(
    ("via", "Washington"), ("right", "Broad"), ("right", "Reed"), ("left", "17th")
)


def line_of(*grid: tuple[int, int]) -> tuple[tuple[float, float], ...]:
    return tuple(point(x, y) for x, y in grid)


def test_off_route_start_gets_a_lead_in() -> None:
    rejoin = start_at(0, -1)
    path = detour_path(
        ROUND_THE_BLOCK, start_at(2, 0), rejoin, GRID, KEYS, route(EAST_THEN_SOUTH)
    )
    assert path == DetourPath(
        line=line_of((0, 0), (1, 0), (2, 0), (2, -1), (1, -1), (0, -1)),
        rejoin=rejoin,
    )


def test_lead_in_turn_is_checked_against_the_first_leg() -> None:
    # East of the start this time, up a 15th Street a block east of Broad:
    # Broad (the first leg) is a right from the lead-in; Reed, heading east,
    # would read as a left.
    ways = pl.concat(
        [GRID, make_ways([(5, "South 15th Street", [(3, y) for y in SOUTH])])]
    )
    east = steps(
        ("via", "Washington"), ("right", "Broad"), ("left", "Reed"), ("left", "15th")
    )
    path = detour_path(
        east,
        start_at(2, 0),
        start_at(3, 0),
        ways,
        street_key_table(ways),
        route(EAST_THEN_SOUTH),
    )
    assert path is not None
    assert path.line == line_of((0, 0), (1, 0), (2, 0), (2, -1), (3, -1), (3, 0))


def test_lead_in_whose_turn_disagrees_is_left_off() -> None:
    # East on Washington, then south on Broad: a right, not a left. (The
    # lead-in may have reached the route ahead of the start instead.)
    wrong = [
        ROUND_THE_BLOCK[0],
        Step(turn="left", street="Broad"),
        *ROUND_THE_BLOCK[2:],
    ]
    path = detour_path(
        wrong, start_at(2, 0), start_at(0, -1), GRID, KEYS, route(EAST_THEN_SOUTH)
    )
    assert path is not None
    assert path.line == line_of((2, 0), (2, -1), (1, -1), (0, -1))


@pytest.mark.parametrize(
    ("turn", "line"),
    [
        ("right", line_of((0, 0), (1, 0), (2, 0), (2, -1))),
        ("left", line_of((2, 0), (2, -1))),
    ],
)
def test_two_steps_check_the_lead_in_against_the_last_leg(
    turn: Turn, line: tuple[tuple[float, float], ...]
) -> None:
    two = steps(("via", "Washington"), (turn, "Broad"))
    path = detour_path(
        two, start_at(2, 0), start_at(2, -1), GRID, KEYS, route(EAST_THEN_SOUTH)
    )
    assert path is not None
    assert path.line == line


def test_lead_in_that_cant_be_walked_keeps_the_path() -> None:
    # The route only on 17th south of Reed: Washington never comes near it.
    south_of_reed = [list(point(0, -1)), list(point(0, -2))]
    path = detour_path(
        ROUND_THE_BLOCK,
        start_at(2, 0),
        start_at(0, -1),
        GRID,
        KEYS,
        route(south_of_reed),
    )
    assert path is not None
    assert path.line == line_of((2, 0), (2, -1), (1, -1), (0, -1))
