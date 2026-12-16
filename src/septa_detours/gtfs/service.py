"""Which GTFS services run on a date (shared, not a stage).

A trip runs on a date when its ``service_id`` does: ``calendar.txt`` gives
each service a weekly pattern between two dates, and ``calendar_dates.txt``
adds (exception 1) or removes (exception 2) single dates, overriding it.
SEPTA uses both: on Thanksgiving its weekday services are removed and its
Sunday ones added.
"""

from datetime import date

import polars as pl

from septa_detours.paths import gtfs_date

WEEKDAYS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)
"""``calendar.txt``'s weekday columns, in ``date.weekday()`` order."""

SERVICES_SCHEMA = pl.Schema({"feed": pl.String, "service_id": pl.String})
"""What ``running_services`` returns."""

_ADDED = 1
_REMOVED = 2


def running_services(
    calendar: pl.DataFrame, calendar_dates: pl.DataFrame, day: date
) -> pl.DataFrame:
    """Every ``(feed, service_id)`` that runs on ``day``, sorted.

    Args:
        calendar: As ``load.load_calendar`` returns.
        calendar_dates: As ``load.load_calendar_dates`` returns.
        day: The service date.

    Returns:
        Columns ``SERVICES_SCHEMA``, one row per service.

    Raises:
        ValueError: A table can't be read with certainty: a date that
            isn't a real ``YYYYMMDD``, a weekday flag that isn't 0 or 1, an
            exception type that isn't 1 or 2, or a service both added and
            removed on ``day``. A wrong timetable is worse than none.
    """
    _check_dates(calendar, ("start_date", "end_date"), "calendar")
    _check_dates(calendar_dates, ("date",), "calendar_dates")
    _check_values(calendar, WEEKDAYS, (0, 1), "calendar")
    _check_values(
        calendar_dates, ("exception_type",), (_ADDED, _REMOVED), "calendar_dates"
    )

    stamp = day.strftime("%Y%m%d")
    weekly = calendar.filter(
        (pl.col("start_date") <= stamp)
        & (pl.col("end_date") >= stamp)
        & (pl.col(WEEKDAYS[day.weekday()]) == 1)
    ).select(SERVICES_SCHEMA.names())
    exceptions = calendar_dates.filter(pl.col("date") == stamp)
    keys = SERVICES_SCHEMA.names()
    conflicts = (
        exceptions.group_by(keys)
        .agg(pl.col("exception_type").n_unique().alias("types"))
        .filter(pl.col("types") > 1)
    )
    if not conflicts.is_empty():
        services = sorted(conflicts.select(keys).rows())
        msg = f"calendar_dates adds and removes the same service on {stamp}: {services}"
        raise ValueError(msg)
    added = exceptions.filter(pl.col("exception_type") == _ADDED).select(keys)
    removed = exceptions.filter(pl.col("exception_type") == _REMOVED).select(keys)
    return (
        pl.concat([weekly, added])
        .join(removed, on=keys, how="anti")
        .unique()
        .sort(keys)
        .cast(SERVICES_SCHEMA)
    )


def _check_dates(frame: pl.DataFrame, columns: tuple[str, ...], table: str) -> None:
    """Raise unless every value in ``columns`` is a real ``YYYYMMDD`` date.

    After this, the dates compare correctly as strings.
    """
    for column in columns:
        for text in frame[column].unique().to_list():
            if text is None or gtfs_date(text) is None:
                msg = f"{table}.txt: {column} {text!r} isn't a YYYYMMDD date"
                raise ValueError(msg)


def _check_values(
    frame: pl.DataFrame, columns: tuple[str, ...], allowed: tuple[int, ...], table: str
) -> None:
    """Raise unless every value in ``columns`` is one of ``allowed``."""
    for column in columns:
        bad = set(frame[column].unique().to_list()) - set(allowed)
        if bad:
            values = sorted(bad, key=repr)
            msg = f"{table}.txt: {column} has {values}, not one of {list(allowed)}"
            raise ValueError(msg)
