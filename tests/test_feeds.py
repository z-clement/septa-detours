"""Tests for ``feeds.py``: the GTFS feeds' names."""

import subprocess
import sys
from typing import get_args

from septa_detours.feeds import ALL_FEEDS, Feed
from septa_detours.gtfs import load


def test_all_feeds_is_every_feed_once_bus_first() -> None:
    assert ALL_FEEDS == ("bus", "rail")
    assert get_args(Feed.__value__) == ALL_FEEDS


def test_gtfs_load_re_exports_them() -> None:
    assert load.Feed is Feed
    assert load.ALL_FEEDS is ALL_FEEDS


def test_the_models_import_without_polars() -> None:
    code = "import sys, septa_detours.model; sys.exit('polars' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0
