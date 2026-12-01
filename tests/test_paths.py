"""Tests for ``paths.py``: where the pipeline's files live."""

from pathlib import Path

from septa_detours.paths import (
    GEOFABRIK_REGIONS,
    GTFS_DIR,
    PROCESSED_DIR,
    RAW_ALERTS_DIR,
    RAW_GTFS_DIR,
    RAW_OSM_DIR,
    STREET_CACHE,
    WEB_DATA_DIR,
    WEB_DIR,
)


def test_layout() -> None:
    # The README, the hosted workflow and .gitignore name these paths too.
    layout = {
        "raw alerts": RAW_ALERTS_DIR,
        "raw gtfs": RAW_GTFS_DIR,
        "raw osm": RAW_OSM_DIR,
        "gtfs": GTFS_DIR,
        "processed": PROCESSED_DIR,
        "street cache": STREET_CACHE,
        "web": WEB_DIR,
        "web data": WEB_DATA_DIR,
    }
    assert layout == {
        "raw alerts": Path("data/raw/alerts"),
        "raw gtfs": Path("data/raw/gtfs"),
        "raw osm": Path("data/raw/osm"),
        "gtfs": Path("data/gtfs"),
        "processed": Path("data/processed"),
        "street cache": Path("data/processed/streets.parquet"),
        "web": Path("web"),
        "web data": Path("web/data"),
    }


def test_regions_biggest_first() -> None:
    assert GEOFABRIK_REGIONS == ("pennsylvania", "new-jersey", "delaware")
