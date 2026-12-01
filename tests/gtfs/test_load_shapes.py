"""Tests for ``gtfs.load.load_shapes`` over small files in ``tmp_path``.

Rows are copied from the real ``v202611220`` feeds. Only the bus file has
``shape_dist_traveled``; the rail ``shape_id``s have leading zeros.
"""

from pathlib import Path

import polars as pl
import pytest

from septa_detours.gtfs.load import load_shapes

BUS_SHAPES = (
    "shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence,shape_dist_traveled\n"
    "319702,39.95276,-75.16127,1,0.0\n"
    "319702,39.953009,-75.161239,2,0.0281\n"
)
RAIL_SHAPES = (
    "shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence\n"
    "007401,39.981274,-75.149438,1\n"
    "007401,39.981195,-75.149447,2\n"
)

OUTPUT_SCHEMA = {
    "shape_id": pl.String,
    "shape_pt_lat": pl.Float64,
    "shape_pt_lon": pl.Float64,
    "shape_pt_sequence": pl.Int32,
    "feed": pl.String,
}


def write_feed(root: Path, feed: str, text: str) -> None:
    """Write ``text`` as ``root/<feed>/shapes.txt``."""
    (root / feed).mkdir(parents=True, exist_ok=True)
    (root / feed / "shapes.txt").write_text(text)


@pytest.fixture
def gtfs_root(tmp_path: Path) -> Path:
    write_feed(tmp_path, "bus", BUS_SHAPES)
    write_feed(tmp_path, "rail", RAIL_SHAPES)
    return tmp_path


def test_loads_both_feeds_in_order(gtfs_root: Path):
    """Bus then rail, file order kept (no sorting)."""
    expected = [
        ("319702", 39.95276, -75.16127, 1, "bus"),
        ("319702", 39.953009, -75.161239, 2, "bus"),
        ("007401", 39.981274, -75.149438, 1, "rail"),
        ("007401", 39.981195, -75.149447, 2, "rail"),
    ]
    assert expected == load_shapes(root=gtfs_root).rows()


def test_output_schema(gtfs_root: Path):
    assert load_shapes(root=gtfs_root).schema == OUTPUT_SCHEMA
