"""Ingest stage: fetch raw data and save it untouched, never parsed.

Alerts snapshots, GTFS releases and OSM extracts go to ``data/raw/``;
``store`` also keeps each changed alerts snapshot on the ``snapshots``
branch (hosted job only).
"""
