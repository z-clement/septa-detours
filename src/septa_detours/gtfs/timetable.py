"""A feed's scheduled stop times on given service dates (shared, not a stage).

Reads one release's tables (``TIMETABLE_TABLES``, as ``unpack.extract_tables``
writes them): which dates it covers (``covered_days``), then, for one
date, every trip running on it with its stop times (``load_timetable``).
Times are POSIX seconds (``times.py``).
"""

from collections.abc import Sequence
from datetime import date
from pathlib import Path

import polars as pl
from polars.exceptions import ColumnNotFoundError

from septa_detours.gtfs.load import (
    Feed,
    feed_dir,
    load_calendar,
    load_calendar_dates,
    load_feed_info,
    load_stops,
    load_trips,
)
from septa_detours.gtfs.service import running_services
from septa_detours.gtfs.times import gtfs_seconds, service_day_origin
from septa_detours.paths import GTFS_DIR, gtfs_date

TIMETABLE_TABLES = (
    "feed_info",
    "calendar",
    "calendar_dates",
    "trips",
    "stops",
    "stop_times",
)
"""The tables ``covered_days`` and ``load_timetable`` read."""

TIMETABLE_SCHEMA = pl.Schema(
    {
        "route_id": pl.String,
        "service_date": pl.Date,
        "trip_id": pl.String,
        "direction_id": pl.Int8,
        "trip_headsign": pl.String,
        "stop_id": pl.String,
        "stop_sequence": pl.Int32,
        "arrival": pl.Int64,
        "departure": pl.Int64,
        "pickup_type": pl.Int8,
        "drop_off_type": pl.Int8,
        "timepoint": pl.Int8,
        "feed": pl.String,
    }
)
"""What ``load_timetable`` returns: one row per stop time per service date."""

_STOP_TIME_COLUMNS = (
    "trip_id",
    "arrival_time",
    "departure_time",
    "stop_id",
    "stop_sequence",
    "pickup_type",
    "drop_off_type",
    "timepoint",
)

# GTFS's legal values and what an empty one means ("0 or empty", "1 or
# empty"): (column, empty, largest).
_ENUMS = (("pickup_type", 0, 3), ("drop_off_type", 0, 3), ("timepoint", 1, 1))


def covered_days(
    feed: Feed, days: Sequence[date], root: Path = GTFS_DIR
) -> tuple[str, dict[date, pl.DataFrame]]:
    """The feed's ``feed_version``, and the services of each day it covers.

    A day is covered when it's within ``feed_info.txt``'s start and end
    dates and some service runs on it (``service.running_services``); a
    release saved past its calendar covers nothing there.

    Returns:
        The version, and for each covered day in ``days`` (in order) its
        running services (``service.SERVICES_SCHEMA``).

    Raises:
        ValueError: ``feed_info.txt`` doesn't have exactly one row with a
            version and real start and end dates (the release can't be
            identified or bounded), or a calendar can't be read
            (``running_services``).
        FileNotFoundError: A table is missing.
    """
    info = load_feed_info([feed], root)
    if info.height != 1:
        msg = f"{feed} feed_info.txt has {info.height} rows, not 1"
        raise ValueError(msg)
    [row] = info.iter_rows(named=True)
    version = row["feed_version"]
    start = gtfs_date(row["feed_start_date"] or "")
    end = gtfs_date(row["feed_end_date"] or "")
    if version is None or start is None or end is None:
        msg = f"{feed} feed_info.txt lacks a version or its dates: {row}"
        raise ValueError(msg)
    calendar = load_calendar([feed], root)
    calendar_dates = load_calendar_dates([feed], root)
    covered = {}
    for day in days:
        if start <= day <= end:
            services = running_services(calendar, calendar_dates, day)
            if not services.is_empty():
                covered[day] = services
    return version, covered


def load_timetable(
    feed: Feed,
    day: date,
    services: pl.DataFrame,
    root: Path = GTFS_DIR,
) -> pl.DataFrame:
    """Every stop time of the trips running on ``day``.

    One day at a time: a weekday is about 900,000 stop times.

    Args:
        feed: The feed to read.
        day: The service date.
        services: Its running services, as ``covered_days`` returns them.
        root: Directory containing the feed directories.

    Returns:
        Columns ``TIMETABLE_SCHEMA``, sorted by route, the trip's first
        departure (trips with none last), ``trip_id`` and
        ``stop_sequence``. ``arrival`` and ``departure`` are POSIX
        seconds; null when the GTFS time is empty or unreadable.
        ``pickup_type``, ``drop_off_type`` and ``timepoint`` are GTFS's,
        an empty one as GTFS defines it (0, 0 and 1), null when not a
        legal value. ``stop_sequence`` is null when not a non-negative
        integer. A stop time whose trip isn't in ``trips.txt`` is dropped.

    Raises:
        ValueError: A stop time names a ``stop_id`` that isn't in
            ``stops.txt``, or two running trips share a ``trip_id`` (the
            release disagrees with itself), or a column is missing.
        FileNotFoundError: A table is missing.
    """
    trips = (
        load_trips([feed], root)
        .join(services, on=["feed", "service_id"])
        .select("route_id", "trip_id", "direction_id", "trip_headsign", "feed")
    )
    repeated = sorted(set(trips.filter(pl.col("trip_id").is_duplicated())["trip_id"]))
    if repeated:
        msg = f"{feed} trips.txt repeats trip_ids running on {day}: {repeated[:5]}"
        raise ValueError(msg)
    stop_times = _read_stop_times(feed, root, trips.select("trip_id"))
    _check_stops(stop_times, load_stops([feed], root), feed)
    origin = service_day_origin(day)
    return (
        trips.join(stop_times, on="trip_id")
        .with_columns(
            pl.lit(day).alias("service_date"),
            (origin + pl.col("arrival_s").cast(pl.Int64)).alias("arrival"),
            (origin + pl.col("departure_s").cast(pl.Int64)).alias("departure"),
        )
        .with_columns(pl.col("departure").min().over("trip_id").alias("first"))
        .sort(["route_id", "first", "trip_id", "stop_sequence"], nulls_last=True)
        .select(TIMETABLE_SCHEMA.names())
        .cast(TIMETABLE_SCHEMA)
    )


def _read_stop_times(feed: Feed, root: Path, trip_ids: pl.DataFrame) -> pl.DataFrame:
    """The stop times of ``trip_ids``, read while scanning the large file.

    Columns: ``trip_id``, ``stop_id``, ``stop_sequence``, ``arrival_s`` and
    ``departure_s`` (seconds after the service day's origin), and the
    three ``_ENUMS``.
    """
    source = feed_dir(feed, root) / "stop_times.txt"
    if not source.is_file():
        msg = f"{feed} feed has no stop_times.txt"
        raise FileNotFoundError(msg)
    raw = pl.col(pl.String).replace("", None)
    sequence = pl.col("stop_sequence").cast(pl.Int32, strict=False)
    frame = (
        pl.scan_csv(source, infer_schema=False)
        .select(_STOP_TIME_COLUMNS)
        .with_columns(raw)
        .join(trip_ids.lazy(), on="trip_id", how="semi")
        .with_columns(
            gtfs_seconds("arrival_time").alias("arrival_s"),
            gtfs_seconds("departure_time").alias("departure_s"),
            pl.when(sequence >= 0).then(sequence).alias("stop_sequence"),
            *(_enum(column, empty, top) for column, empty, top in _ENUMS),
        )
        .drop("arrival_time", "departure_time")
    )
    try:
        return frame.collect(engine="streaming")
    except ColumnNotFoundError as err:
        msg = f"{feed} feed's stop_times.txt is missing an expected column."
        raise ValueError(msg) from err


def _enum(column: str, empty: int, top: int) -> pl.Expr:
    """A GTFS code from 0 to ``top``: ``empty`` when empty, null if illegal."""
    value = pl.col(column).cast(pl.Int8, strict=False)
    return (
        pl.when(pl.col(column).is_null())
        .then(pl.lit(empty, pl.Int8))
        .when(value.is_between(0, top))
        .then(value)
        .otherwise(None)
        .alias(column)
    )


def _check_stops(stop_times: pl.DataFrame, stops: pl.DataFrame, feed: Feed) -> None:
    """Raise if a stop time's ``stop_id`` isn't in ``stops.txt``."""
    unknown = (
        stop_times.select("stop_id")
        .drop_nulls()
        .unique()
        .join(stops.select("stop_id"), on="stop_id", how="anti")
        .sort("stop_id")["stop_id"]
        .to_list()
    )
    if unknown:
        shown = ", ".join(unknown[:5]) + (", ..." if len(unknown) > 5 else "")
        msg = (
            f"{feed} stop_times.txt names {len(unknown)} stops not in "
            f"stops.txt: {shown}"
        )
        raise ValueError(msg)
