"""Tests for ``gtfs.load.load_route_stops`` over small files in ``tmp_path``.

Rows are copied from the real feeds (release v202611220).
"""

from pathlib import Path

import polars as pl
import pytest

from septa_detours.gtfs.load import load_route_stops

BUS_ROUTE_STOPS = (
    "route_id,direction_id,stop_id,route_stop_sort_order\n"
    "21,1,32259,1\n"
    "21,1,20972,2\n"
    "L1,0,416,1\n"
)
RAIL_ROUTE_STOPS = (
    "route_id,direction_id,stop_id,route_stop_sort_order\n"
    "AIR,1,90007,1\n"
    "AIR,1,90006,2\n"
)

OUTPUT_SCHEMA = {
    "route_id": pl.String,
    "direction_id": pl.Int8,
    "stop_id": pl.String,
    "route_stop_sort_order": pl.Int32,
    "feed": pl.String,
}


def write_feed(root: Path, feed: str, text: str) -> None:
    """Write ``text`` as ``root/<feed>/route_stops.txt``."""
    (root / feed).mkdir(parents=True, exist_ok=True)
    (root / feed / "route_stops.txt").write_bytes(text.encode("utf-8"))


@pytest.fixture
def gtfs_root(tmp_path: Path) -> Path:
    write_feed(tmp_path, "bus", BUS_ROUTE_STOPS)
    write_feed(tmp_path, "rail", RAIL_ROUTE_STOPS)
    return tmp_path


def test_loads_both_feeds_in_order(gtfs_root: Path):
    """Bus rows then rail rows, file order kept, each tagged with its feed."""
    expected = [
        ("21", 1, "32259", 1, "bus"),
        ("21", 1, "20972", 2, "bus"),
        ("L1", 0, "416", 1, "bus"),
        ("AIR", 1, "90007", 1, "rail"),
        ("AIR", 1, "90006", 2, "rail"),
    ]
    assert expected == load_route_stops(root=gtfs_root).rows()


def test_output_schema(gtfs_root: Path):
    """``direction_id`` is Int8, matching ``load_trips`` so they join."""
    assert load_route_stops(root=gtfs_root).schema == OUTPUT_SCHEMA


def test_ids_stay_strings(tmp_path: Path):
    """Numeric-looking IDs keep their exact text (no ``007`` -> ``7``)."""
    write_feed(
        tmp_path,
        "bus",
        "route_id,direction_id,stop_id,route_stop_sort_order\n007,0,0416,1\n",
    )
    output = load_route_stops(["bus"], root=tmp_path)
    assert output.select("route_id", "stop_id").rows() == [("007", "0416")]


def test_missing_file_raises(tmp_path: Path):
    """If SEPTA drops the extension, loading fails loudly."""
    write_feed(tmp_path, "bus", BUS_ROUTE_STOPS)
    with pytest.raises(FileNotFoundError):
        load_route_stops(root=tmp_path)  # no rail/route_stops.txt


def test_missing_column_raises(tmp_path: Path):
    write_feed(tmp_path, "bus", "route_id,direction_id,stop_id\n21,1,32259\n")
    with pytest.raises(ValueError, match=r"bus feed's route_stops\.txt"):
        load_route_stops(["bus"], root=tmp_path)
