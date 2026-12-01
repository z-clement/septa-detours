"""Tests for ``gtfs.load.load_trips`` over small files in ``tmp_path``.

Rows are copied from the real ``v202611220`` feeds. The rail file has
extra (empty) shape columns, and its ``shape_id``s have leading zeros.
"""

from pathlib import Path

import polars as pl
import pytest

from septa_detours.gtfs.load import load_trips

BUS_TRIPS = (
    "route_id,service_id,trip_id,trip_headsign,trip_short_name,direction_id,"
    "block_id,shape_id,wheelchair_accessible,bikes_allowed\n"
    "124,28,840883,Chesterbrook via King of Prussia,,0,6171,319702,1,1\n"
    "L1,16,980057,Frankford Transit Center,,0,70002,319891,1,1\n"
)
RAIL_TRIPS = (
    "route_id,service_id,trip_id,trip_headsign,trip_short_name,direction_id,"
    "block_id,shape_id,wheelchair_accessible,bikes_allowed,shape_pt_lat,"
    "shape_pt_lon,shape_pt_sequence\n"
    "AIR,SID189800,AIR2409_20261018_SID189800,Airport Terminals E & F,AIR2409,1,"
    "2409,007401,1,0,,,\n"
)

OUTPUT_SCHEMA = {
    "route_id": pl.String,
    "service_id": pl.String,
    "trip_id": pl.String,
    "trip_headsign": pl.String,
    "direction_id": pl.Int8,
    "shape_id": pl.String,
    "feed": pl.String,
}


def write_feed(root: Path, feed: str, text: str) -> None:
    """Write ``text`` as ``root/<feed>/trips.txt``."""
    (root / feed).mkdir(parents=True, exist_ok=True)
    (root / feed / "trips.txt").write_text(text)


@pytest.fixture
def gtfs_root(tmp_path: Path) -> Path:
    write_feed(tmp_path, "bus", BUS_TRIPS)
    write_feed(tmp_path, "rail", RAIL_TRIPS)
    return tmp_path


def test_loads_both_feeds_in_order(gtfs_root: Path):
    """Bus then rail, in order; the rail ``shape_id`` keeps its zeros."""
    expected = [
        ("124", "28", "840883", "Chesterbrook via King of Prussia", 0, "319702", "bus"),
        ("L1", "16", "980057", "Frankford Transit Center", 0, "319891", "bus"),
        (
            "AIR",
            "SID189800",
            "AIR2409_20261018_SID189800",
            "Airport Terminals E & F",
            1,
            "007401",
            "rail",
        ),
    ]
    assert expected == load_trips(root=gtfs_root).rows()


def test_output_schema(gtfs_root: Path):
    assert load_trips(root=gtfs_root).schema == OUTPUT_SCHEMA
