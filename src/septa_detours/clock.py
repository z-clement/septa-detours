"""SEPTA's time zone and today's date in it (shared, not a stage)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

SEPTA_ZONE = ZoneInfo("America/New_York")
"""SEPTA's local time: alert times and GTFS service dates are in it."""


def septa_today() -> date:
    """Today's date in ``SEPTA_ZONE``, whatever the machine's zone (UTC on CI)."""
    return datetime.now(SEPTA_ZONE).date()
