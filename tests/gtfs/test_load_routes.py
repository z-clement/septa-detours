"""Tests for ``gtfs.load.load_routes`` over small files in ``tmp_path``.

Rows are copied from the real ``v202611220`` feeds (L1's long
``route_desc`` shortened). The rail file has fewer columns.
"""

from pathlib import Path

import polars as pl
import pytest

from septa_detours.gtfs.load import load_routes

BUS_ROUTES = (
    "route_id,agency_id,route_short_name,route_long_name,route_desc,route_type,"
    "route_url,route_color,route_text_color,route_sort_order,network_id,"
    "route_color_dark,route_text_color_dark\n"
    "124,1,124,Chesterbrook to 13th-Market,,3,https://www.septa.org/schedules/124,"
    "1A1818,FFFFFF,21240,bus_metro,1A1818,FFFFFF\n"
    "L1,1,L1,Market-Frankford Line All Stops,Every 10 minutes or less,1,"
    "https://www.septa.org/schedules/L1,0097D6,FFFFFF,10011,bus_metro,007BB2,FFFFFF\n"
)
RAIL_ROUTES = (
    "route_id,agency_id,route_short_name,route_long_name,route_type,route_url,"
    "route_color,route_text_color,route_color_dark,route_text_color_dark\n"
    "AIR,SEPTA,AIR,Airport Line,2,https://www.septa.org/schedules/AIR,"
    "4F758B,FFFFFF,3F5E6F,FFFFFF\n"
)

OUTPUT_SCHEMA = {
    "route_id": pl.String,
    "route_short_name": pl.String,
    "route_long_name": pl.String,
    "route_type": pl.Int16,
    "route_color": pl.String,
    "route_text_color": pl.String,
    "feed": pl.String,
}


def write_feed(root: Path, feed: str, text: str) -> None:
    """Write ``text`` as ``root/<feed>/routes.txt``."""
    (root / feed).mkdir(parents=True, exist_ok=True)
    (root / feed / "routes.txt").write_text(text)


@pytest.fixture
def gtfs_root(tmp_path: Path) -> Path:
    write_feed(tmp_path, "bus", BUS_ROUTES)
    write_feed(tmp_path, "rail", RAIL_ROUTES)
    return tmp_path


def test_loads_both_feeds_in_order(gtfs_root: Path):
    """Bus then rail, file order and column order kept; ``124`` stays text."""
    expected = [
        ("124", "124", "Chesterbrook to 13th-Market", 3, "1A1818", "FFFFFF", "bus"),
        ("L1", "L1", "Market-Frankford Line All Stops", 1, "0097D6", "FFFFFF", "bus"),
        ("AIR", "AIR", "Airport Line", 2, "4F758B", "FFFFFF", "rail"),
    ]
    assert expected == load_routes(root=gtfs_root).rows()


def test_output_schema(gtfs_root: Path):
    assert load_routes(root=gtfs_root).schema == OUTPUT_SCHEMA
