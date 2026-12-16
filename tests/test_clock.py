"""Tests for ``clock.py``: today's date in SEPTA's zone."""

from datetime import UTC, date, datetime, tzinfo

import pytest

from septa_detours import clock
from septa_detours.parse import times


@pytest.mark.parametrize(
    ("utc", "today"),
    [
        # Winter, UTC-5: New York's day starts at 05:00 UTC.
        (datetime(2026, 11, 22, 2, 0, tzinfo=UTC), date(2026, 11, 21)),
        (datetime(2026, 11, 22, 4, 59, tzinfo=UTC), date(2026, 11, 21)),
        (datetime(2026, 11, 22, 5, 0, tzinfo=UTC), date(2026, 11, 22)),
        # Summer, UTC-4: at 04:00 UTC.
        (datetime(2027, 7, 2, 3, 59, tzinfo=UTC), date(2027, 7, 1)),
        (datetime(2027, 7, 2, 4, 0, tzinfo=UTC), date(2027, 7, 2)),
    ],
)
def test_septa_today_is_new_yorks_date(
    monkeypatch: pytest.MonkeyPatch, utc: datetime, today: date
) -> None:
    class FixedNow:
        """Stands in for ``clock.datetime``, whose ``now`` is all it uses."""

        @staticmethod
        def now(tz: tzinfo | None = None) -> datetime:
            assert tz is not None  # a naive now() is the machine's zone
            return utc.astimezone(tz)

    monkeypatch.setattr(clock, "datetime", FixedNow)
    assert clock.septa_today() == today


def test_parse_reads_alert_times_in_the_same_zone() -> None:
    assert times.SEPTA_ZONE is clock.SEPTA_ZONE
    assert str(clock.SEPTA_ZONE) == "America/New_York"


def test_timetable_dates_cross_a_year() -> None:
    assert clock.timetable_dates(date(2027, 1, 1)) == (
        date(2026, 12, 31),
        date(2027, 1, 1),
        date(2027, 1, 2),
    )
