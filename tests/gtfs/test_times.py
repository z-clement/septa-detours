"""Tests for ``gtfs.times``: GTFS times to POSIX seconds.

Times from the real v202611220 bus ``stop_times.txt`` (trip 840861 at
15:05:00; trip 840895 past midnight at 24:00:36).
"""

from datetime import UTC, date, datetime

import polars as pl
import pytest

from septa_detours.gtfs.times import gtfs_seconds, service_day_origin


def utc(*parts: int) -> int:
    return int(datetime(*parts, tzinfo=UTC).timestamp())


def seconds(values: list[str | None]) -> list[int | None]:
    frame = pl.DataFrame({"time": values}, schema={"time": pl.String})
    output = frame.select(gtfs_seconds("time").alias("time"))
    assert output.schema == pl.Schema({"time": pl.Int32})
    return output["time"].to_list()


@pytest.mark.parametrize(
    ("day", "origin"),
    [
        # EST: local midnight is 05:00 UTC.
        (date(2026, 12, 16), utc(2026, 12, 16, 5)),
        # EDT: local midnight is 04:00 UTC.
        (date(2026, 7, 1), utc(2026, 7, 1, 4)),
        # Clocks go forward at 02:00: noon is EDT, so the origin is
        # 23:00 EST the day before (04:00 UTC).
        (date(2026, 3, 8), utc(2026, 3, 8, 4)),
        # Clocks go back at 02:00: noon is EST, so the origin is 01:00
        # EDT (05:00 UTC), an hour after midnight.
        (date(2026, 11, 1), utc(2026, 11, 1, 5)),
    ],
)
def test_service_day_origin(day: date, origin: int) -> None:
    assert service_day_origin(day) == origin


def test_eight_in_the_morning_is_right_on_both_clock_change_days() -> None:
    [eight] = seconds(["08:00:00"])
    assert eight is not None
    assert service_day_origin(date(2026, 3, 8)) + eight == utc(2026, 3, 8, 12)
    assert service_day_origin(date(2026, 11, 1)) + eight == utc(2026, 11, 1, 13)


def test_real_times() -> None:
    assert seconds(["15:05:00", "24:00:36", "00:00:00"]) == [54300, 86436, 0]


def test_past_midnight_lands_on_the_next_calendar_day() -> None:
    [late] = seconds(["24:00:36"])
    assert late is not None
    # 00:00:36 EST on Thursday 12-17 for Wednesday 12-16's service.
    assert service_day_origin(date(2026, 12, 16)) + late == utc(2026, 12, 17, 5, 0, 36)


def test_one_digit_hour_and_long_service_days() -> None:
    assert seconds(["5:07:09", "100:00:00"]) == [18429, 360000]


@pytest.mark.parametrize(
    "bad",
    [None, "", " 5:00:00", "05:00", "05:60:00", "05:00:60", "1000:00:00", "05:00:00 "],
)
def test_unreadable_time_is_null(bad: str | None) -> None:
    assert seconds([bad]) == [None]
