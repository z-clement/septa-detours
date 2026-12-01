"""Where the pipeline's files live (shared, not a stage).

One stage writes what another reads, so the locations they agree on live
here rather than in either stage. Every path is relative to the repo root:
run the commands from there.
"""

from pathlib import Path

RAW_ALERTS_DIR = Path("data/raw/alerts")
"""Alerts API snapshots, saved by ``ingest`` and read by ``match``."""

RAW_GTFS_DIR = Path("data/raw/gtfs")
"""SEPTA's GTFS releases (``gtfs_public-<tag>.zip``), saved by ``ingest``."""

RAW_OSM_DIR = Path("data/raw/osm")
"""Geofabrik extracts (``<region>-<YYMMDD>.osm.pbf``), saved by ``ingest``."""

GTFS_DIR = Path("data/gtfs")
"""The unpacked GTFS feeds: ``<feed>/<table>.txt``."""

PROCESSED_DIR = Path("data/processed")
"""``match``'s output (``detours-<stamp>.json``) and the street cache."""

STREET_CACHE = PROCESSED_DIR / "streets.parquet"
"""The streets of every extract, clipped to SEPTA's area (``streets/``)."""

WEB_DIR = Path("web")
"""The map page."""

WEB_DATA_DIR = WEB_DIR / "data"
"""The data contract ``export site`` writes for the page."""

GEOFABRIK_REGIONS = ("pennsylvania", "new-jersey", "delaware")
"""The Geofabrik extracts (US states) that SEPTA's routes touch. ``ingest
osm`` downloads them in this order, biggest first, so a failure on the one
that matters most shows up first."""
