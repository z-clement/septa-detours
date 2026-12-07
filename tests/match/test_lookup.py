"""Tests for match/lookup.py: each street's ways and graph built once per run.

Ways are hand-built near 17th & Washington (lon ~ -75, lat ~ 40).
"""

import networkx as nx
import polars as pl
import pytest
from polars.testing import assert_frame_equal

from septa_detours.match.lookup import StreetLookup
from septa_detours.match.streets import street_key_table, street_matches
from septa_detours.match.walk import street_graph
from septa_detours.streets.load import STREET_WAYS_SCHEMA

LON, LAT = -75.1716, 39.9385

# South 17th Street in two ways (1, 2) meeting at node 11, and Washington
# Avenue across it there (3).
WAYS = pl.DataFrame(
    [
        (
            1,
            "South 17th Street",
            "residential",
            [10, 11],
            [[LON, LAT + 0.001], [LON, LAT]],
        ),
        (
            2,
            "South 17th Street",
            "residential",
            [11, 12],
            [[LON, LAT], [LON, LAT - 0.001]],
        ),
        (
            3,
            "Washington Avenue",
            "secondary",
            [30, 11, 31],
            [[LON - 0.001, LAT], [LON, LAT], [LON + 0.002, LAT]],
        ),
    ],
    schema=STREET_WAYS_SCHEMA,
    orient="row",
)


def selected(*way_ids: int) -> pl.DataFrame:
    return pl.DataFrame({"way_id": list(way_ids)}, schema={"way_id": pl.Int64})


def test_keys_are_derived_from_the_ways_unless_given() -> None:
    lookup = StreetLookup(WAYS)
    assert lookup.ways is WAYS
    assert_frame_equal(lookup.keys, street_key_table(WAYS))
    keys = street_key_table(WAYS.head(1))
    assert StreetLookup(WAYS, keys).keys is keys


@pytest.mark.parametrize("name", ["17th", "S 17th St", "Washington Ave", "Reed"])
def test_matches_are_street_matches_built_once(name: str) -> None:
    lookup = StreetLookup(WAYS)
    first = lookup.matches(name)
    assert_frame_equal(first, street_matches(lookup.keys, name))
    assert lookup.matches(name) is first


def test_matches_of_different_names_are_kept_apart() -> None:
    lookup = StreetLookup(WAYS)
    assert lookup.matches("17th")["way_id"].to_list() == [1, 2]
    assert lookup.matches("Washington")["way_id"].to_list() == [3]
    assert lookup.matches("17th")["way_id"].to_list() == [1, 2]


def test_a_blank_name_raises_every_time() -> None:
    lookup = StreetLookup(WAYS)
    for _ in range(2):
        with pytest.raises(ValueError, match="blank"):
            lookup.matches(" ")


def graph_data(graph: nx.Graph) -> tuple[list, list]:
    return list(graph.nodes(data=True)), list(graph.edges(data=True))


def test_graph_is_street_graph_built_once_per_set_of_ways() -> None:
    lookup = StreetLookup(WAYS)
    graph = lookup.graph(selected(1, 2))
    assert graph_data(graph) == graph_data(street_graph(WAYS, selected(1, 2)))
    assert lookup.graph(selected(2, 1)) is graph
    assert lookup.graph(selected(1, 2, 2)) is graph


def test_graphs_of_different_ways_are_kept_apart() -> None:
    lookup = StreetLookup(WAYS)
    seventeenth = lookup.graph(selected(1, 2))
    washington = lookup.graph(selected(3))
    assert sorted(seventeenth.nodes) == [10, 11, 12]
    assert sorted(washington.nodes) == [11, 30, 31]
    assert sorted(lookup.graph(selected(1)).nodes) == [10, 11]
    assert lookup.graph(selected(1, 2)) is seventeenth


def test_lookups_do_not_share_what_they_built() -> None:
    first, second = StreetLookup(WAYS), StreetLookup(WAYS)
    assert first.graph(selected(1, 2)) is not second.graph(selected(1, 2))
    assert first.matches("17th") is not second.matches("17th")
