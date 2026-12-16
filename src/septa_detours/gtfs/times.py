"""GTFS stop times as POSIX seconds (shared, not a stage).

A GTFS time (``arrival_time``, ``departure_time``) counts from "noon minus
12 hours" on the service date, in the feed's zone: midnight on most days,
but 1:00 or 23:00 the day before on the days the clocks change, so the
times of those days still come out right. It may pass ``24:00:00`` for a
trip that runs past midnight.
"""

from datetime import date, datetime

import polars as pl

from septa_detours.clock import SEPTA_ZONE

_TIME = r"^(?P<h>[0-9]{1,3}):(?P<m>[0-5][0-9]):(?P<s>[0-5][0-9])$"
"""``H:MM:SS`` or ``HH:MM:SS`` (hours may pass 24), ASCII digits only."""


def service_day_origin(day: date) -> int:
    """POSIX seconds of noon minus 12 hours on ``day``, in SEPTA's zone."""
    noon = datetime(day.year, day.month, day.day, 12, tzinfo=SEPTA_ZONE)
    return int(noon.timestamp()) - 12 * 3600


def gtfs_seconds(column: str) -> pl.Expr:
    """Seconds after ``service_day_origin`` of a GTFS time column (Int32).

    Null for an empty value or one that isn't ``H:MM:SS`` (spaces,
    ``5:00``, ``12:60:00``): it isn't guessed at.
    """
    parts = pl.col(column).str.extract_groups(_TIME)
    return (
        parts.struct.field("h").cast(pl.Int32) * 3600
        + parts.struct.field("m").cast(pl.Int32) * 60
        + parts.struct.field("s").cast(pl.Int32)
    )
