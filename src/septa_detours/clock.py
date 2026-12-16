"""SEPTA's time zone and today's date in it (shared, not a stage)."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

SEPTA_ZONE = ZoneInfo("America/New_York")
"""SEPTA's local time: alert times and GTFS service dates are in it."""

TIMETABLE_DAYS = (-1, 0, 1)
"""The service dates timetables are published for, in days from today:
yesterday's trips still run after midnight, and tomorrow's first ones are
wanted tonight."""


def septa_today() -> date:
    """Today's date in ``SEPTA_ZONE``, whatever the machine's zone (UTC on CI)."""
    return datetime.now(SEPTA_ZONE).date()


def timetable_dates(today: date) -> tuple[date, ...]:
    """The service dates of ``TIMETABLE_DAYS`` around ``today``, in order."""
    return tuple(today + timedelta(days=offset) for offset in TIMETABLE_DAYS)
