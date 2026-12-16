"""Tests for ``load_calendar`` and ``load_calendar_dates`` over files in ``tmp_path``.

Rows copied from the real v202611220 feeds (bus, rail).
"""

from pathlib import Path

import polars as pl
import pytest

from septa_detours.gtfs.load import (
    CALENDAR_DATES_SCHEMA,
    CALENDAR_SCHEMA,
    load_calendar,
    load_calendar_dates,
)

CALENDAR_HEADER = (
    "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,"
    "start_date,end_date\n"
)
BUS_CALENDAR = (
    CALENDAR_HEADER
    + "940,1,1,1,1,1,0,0,20261122,20261219\n"
    + "13,0,0,0,0,0,0,1,20261122,20270220\n"
)
RAIL_CALENDAR = CALENDAR_HEADER + "SID190146,1,1,1,1,1,0,0,20261122,20261206\n"
DATES_HEADER = "service_id,date,exception_type\n"
BUS_DATES = DATES_HEADER + "13,20261126,1\n10,20261126,2\n"
RAIL_DATES = DATES_HEADER + "SID189800,20261126,1\n"


def write(root: Path, feed: str, table: str, text: str) -> None:
    (root / feed).mkdir(parents=True, exist_ok=True)
    (root / feed / f"{table}.txt").write_text(text)


@pytest.fixture
def gtfs_root(tmp_path: Path) -> Path:
    write(tmp_path, "bus", "calendar", BUS_CALENDAR)
    write(tmp_path, "rail", "calendar", RAIL_CALENDAR)
    write(tmp_path, "bus", "calendar_dates", BUS_DATES)
    write(tmp_path, "rail", "calendar_dates", RAIL_DATES)
    return tmp_path


def test_calendar_loads_both_feeds(gtfs_root: Path) -> None:
    output = load_calendar(root=gtfs_root)
    assert output.schema == CALENDAR_SCHEMA
    assert output.rows() == [
        ("940", 1, 1, 1, 1, 1, 0, 0, "20261122", "20261219", "bus"),
        ("13", 0, 0, 0, 0, 0, 0, 1, "20261122", "20270220", "bus"),
        ("SID190146", 1, 1, 1, 1, 1, 0, 0, "20261122", "20261206", "rail"),
    ]


def test_calendar_dates_load_both_feeds(gtfs_root: Path) -> None:
    output = load_calendar_dates(root=gtfs_root)
    assert output.schema == CALENDAR_DATES_SCHEMA
    assert output.rows() == [
        ("13", "20261126", 1, "bus"),
        ("10", "20261126", 2, "bus"),
        ("SID189800", "20261126", 1, "rail"),
    ]


def test_missing_calendar_raises(tmp_path: Path) -> None:
    write(tmp_path, "bus", "calendar_dates", BUS_DATES)
    with pytest.raises(FileNotFoundError):
        load_calendar(["bus"], root=tmp_path)


def test_non_numeric_flag_fails_the_cast(tmp_path: Path) -> None:
    write(
        tmp_path,
        "bus",
        "calendar",
        CALENDAR_HEADER + "940,x,1,1,1,1,0,0,20261122,20261219\n",
    )
    with pytest.raises(pl.exceptions.InvalidOperationError):
        load_calendar(["bus"], root=tmp_path)
